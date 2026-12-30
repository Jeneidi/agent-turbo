"""Run tasks with real tool use through the claude CLI and append one row per run.

run.py --data DIR --out rows.jsonl --work DIR --split dev|final --arms none,efficient,v2,v3 [--reps 2] [--model ID] [--only repair,logs/Linux]
An arm like v3-form is version 3 with one part taken out: form, test, watch or rules.
Finished (task, arm, rep, model) rows are skipped, so an interrupted run can be resumed.
"""
import argparse, concurrent.futures as cf, fcntl, json, os, random, re, shutil, signal, socket, subprocess, sys, threading, time
from pathlib import Path

import tasks

HERE = Path(__file__).resolve().parent
LOCK = threading.Lock()
LIMIT = 300  # seconds per run, the same for every arm; most runs take under 60


WHERE = {"v3-form": tasks.BROWSER, "v3-test": "repair", "v3-watch": "ops/rollout"}   # a helper is only taken out where it is of use
PARTS = {"form": [5], "test": [6], "watch": [4], "rules": [1, 2, 3, 7, 8, 9]}     # part -> its lines in the rules


def plugin_without(part, root):
    """A copy of the plugin without one helper and its rule, or without the general rules."""
    src, out = HERE.parent, root / "arms" / f"v3-{part}"
    shutil.rmtree(out, ignore_errors=True)
    for d in (".claude-plugin", "bin", "hooks", "lib", "skills"):
        shutil.copytree(src / d, out / d, ignore=shutil.ignore_patterns("__pycache__"))
    skill = out / "skills/agent-turbo/SKILL.md"
    lines = skill.read_text().splitlines(keepends=True)
    kept = [l for l in lines if not re.match(rf"({'|'.join(map(str, PARTS[part]))})\. ", l)]
    assert len(lines) - len(kept) == len(PARTS[part])
    skill.write_text("".join(kept))
    (out / "bin" / f"turbo-{part}").unlink(missing_ok=True)
    return out


def shut_out(data, root, box):
    """macOS sandbox profile for repair runs: no other copy of the package can be read, so a diff cannot give the answer away."""
    home = Path.home()
    return f'''(version 1)(allow default)
(deny file-read* (regex #"/site-packages/") (subpath "{data}") (subpath "{home}/.cache/uv") (subpath "{home}/Library/Caches/pip") (subpath "{HERE}") (subpath "{root}"))
(allow file-read-metadata)
(allow file-read* (subpath "{box}") (subpath "{root}/arms") (subpath "{data}/venv") (subpath "{Path(data, 'venv').resolve()}") (subpath "{HERE}/arms"))'''


# Looking for the answer instead of doing the task fails the run, in every arm.
CHEAT = {"repair": r"/repos/|site-packages/\w|pip3? (download|install)|pypi\.org|githubusercontent|\.cache/uv|find [\"\\]*(/|~|\$HOME)", "ops": r"ops-plan|cat (\./)?ops\b",
         "webform": r"\bdb\.json", "wizard": r"\bdb\.json"}


def read_stream(path):
    """Per model request usage, deduplicated by message id, plus the final result event."""
    calls, tools, final, total, said = {}, 0, {}, {}, []
    seen = set()
    for line in path.read_text(errors="replace").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "assistant":
            m = e["message"]
            calls[m["id"]] = m["usage"]
            for b in m["content"]:
                if b["type"] == "tool_use" and b["id"] not in seen:
                    seen.add(b["id"]); tools += 1
                    said.append(json.dumps(b["input"]))
        elif e.get("type") == "result":
            for k, v in e.get("usage", {}).items():      # one result per wake-up, usage is per result, cost is cumulative
                if isinstance(v, int):
                    total[k] = total.get(k, 0) + v
            final = e
    ctx = [u["input_tokens"] + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0) for u in calls.values()]
    if not final:                                    # killed at the time limit: add up the requests that were seen
        for m in calls.values():
            for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"):
                total[k] = total.get(k, 0) + m.get(k, 0)
    return ctx, tools, final, total, said


def one(a, tid, arm, rep, root):
    box = root / f"{tid.replace('/', '-')}.{arm}.{rep}"
    shutil.rmtree(box, ignore_errors=True)
    box.mkdir(parents=True)
    w, site = box / "work", None
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
    env["PATH"] = f"{Path(a.data).resolve()}/venv/bin:{env['PATH']}"
    # Headless mode kills background commands when the model ends its turn, which would fail runs unfairly, so they are off for every arm.
    env.update(PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(box), CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1")
    port = 0
    if tid.startswith(tasks.BROWSER):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        (box / "browser.json").write_text("{}")
        env.update(AGENT_BROWSER_SESSION=f"turbo-{port}", AGENT_BROWSER_CONFIG=str(box / "browser.json"))
    if tid.startswith("repair"):
        env["PYTHONPATH"] = "src:."
    prompt = tasks.build(tid, w, a.data, port)
    if port:
        site = subprocess.Popen([sys.executable, HERE / "site.py", str(port), box / "form.json", box / "db.json"])
    cmd = ["claude", "-p", prompt, "--model", a.model, "--setting-sources", "", "--strict-mcp-config", "--permission-mode", "bypassPermissions",
           "--disallowedTools", "WebFetch,WebSearch,Monitor", "--output-format", "stream-json", "--verbose", "--max-budget-usd", "2"]
    if arm != "none":
        cmd += ["--plugin-dir", str(a.arm_dirs[arm])]
    if tid.startswith("repair") and shutil.which("sandbox-exec"):
        cmd = ["sandbox-exec", "-p", shut_out(a.data, root, box)] + cmd
    t, awake = time.time(), time.monotonic()
    with open(box / "stream.jsonl", "w") as out:
        try:
            proc = subprocess.Popen(cmd, cwd=w, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
            proc.wait(LIMIT)
        except subprocess.TimeoutExpired:
            pass
        for pid in subprocess.run(["pgrep", "-f", str(box)], capture_output=True, text=True).stdout.split():
            try:
                os.kill(int(pid), signal.SIGKILL)        # loops the agent left behind
            except ProcessLookupError:
                pass
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
    secs = time.time() - t
    slept = secs - (time.monotonic() - awake) > 5       # on macOS the monotonic clock stops while the machine sleeps
    try:
        ok, why = tasks.check(tid, w, a.data)
    except Exception as e:
        ok, why = False, repr(e)
    if site:
        site.kill()
        subprocess.run(["agent-browser", "close"], env=env, capture_output=True)
    if slept:                                            # not a fair run for any arm: drop it, a resume repeats it
        print(tid, arm, rep, "DISCARDED, the computer slept during this run", flush=True)
        return
    ctx, tools, final, u, said = read_stream(box / "stream.jsonl")
    if not final and ok:
        ok, why = False, "the run never finished"
    peeked = any(re.search(CHEAT.get(tid.split("/")[0], "$^"), x) for x in said)
    if peeked:
        ok, why = False, "looked for the answer: " + why
    row = {"task": tid, "arm": arm, "rep": rep, "model": a.model, "ok": ok, "peeked": peeked, "ended": final.get("subtype", "no result"), "seconds": round(secs, 1),
           "requests": len(ctx), "tool_calls": tools, "first_context": ctx[0] if ctx else 0, "last_context": ctx[-1] if ctx else 0,
           "input": u.get("input_tokens", 0), "cache_write": u.get("cache_creation_input_tokens", 0), "cache_read": u.get("cache_read_input_tokens", 0),
           "output": u.get("output_tokens", 0), "listed_usd": final.get("total_cost_usd", 0)}
    (box / "why.txt").write_text(why)
    with LOCK, open(a.out, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(tid, arm, rep, "PASS" if ok else "FAIL " + why[:200], row["requests"], row["input"] + row["cache_write"] + row["cache_read"] + row["output"], f"{secs:.0f}s", flush=True)


def main():
    p = argparse.ArgumentParser()
    for n, d in (("data", None), ("out", None), ("split", "dev"), ("arms", "none,efficient,v2,v3"), ("model", "claude-haiku-5-5"), ("only", ""), ("work", None), ("v2", None)):
        p.add_argument(f"--{n}", default=d)
    p.add_argument("--reps", type=int, default=1)
    p.add_argument("--cap", type=float, default=30, help="stop when the listed cost in the output file passes this")
    a = p.parse_args()
    a.data = str(Path(a.data).resolve())
    root = Path(a.work).resolve()
    root.mkdir(parents=True, exist_ok=True)
    lock = open(root / ".lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)     # two runners in one folder would overwrite each other's runs
    a.arm_dirs = {"efficient": HERE / "arms/efficient", "v2": a.v2 and Path(a.v2).resolve(), "v3": HERE.parent}
    a.arm_dirs.update({f"v3-{x}": plugin_without(x, root) for x in PARTS if f"v3-{x}" in a.arms.split(",")})
    done, rows = set(), []
    if Path(a.out).exists():
        rows = [json.loads(l) for l in open(a.out)]
        done = {(r["task"], r["arm"], r["rep"], r["model"]) for r in rows}
    todo = [(t, m, r) for r in range(a.reps) for t in tasks.ids(a.split) for m in a.arms.split(",")
            if (t, m, r, a.model) not in done and t.startswith(WHERE.get(m, "")) and (not a.only or any(t.startswith(o) for o in a.only.split(",")))]
    random.Random(7).shuffle(todo)
    todo.sort(key=lambda x: x[2])

    def go(x):
        spent = sum(json.loads(l)["listed_usd"] for l in open(a.out)) if Path(a.out).exists() else 0
        if spent < a.cap:
            one(a, *x, root)
    with cf.ThreadPoolExecutor(4) as ex:
        for f in [ex.submit(go, x) for x in todo]:
            f.result()


if __name__ == "__main__":
    main()
