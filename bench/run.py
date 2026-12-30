"""Run tasks with real tool use through the claude CLI and append one row per run.

run.py --data DIR --out rows.jsonl --work DIR --split dev|final [--arms none,short,strip,v5] [--reps 2] [--model ID] [--only repair,logs/Linux] [--v4 DIR]
Arms: none is Claude Code as it is. v5 is the plugin, started as the README says. short and strip are the same idea by hand, without the plugin:
short has a one paragraph system prompt and four tools, strip has only the shell and no git instructions. installed has the plugin, but Claude Code is started as usual. v4 is the version before, from a checkout of commit e01470e.
Finished (task, arm, rep, model) rows are skipped, so an interrupted run can be resumed.
"""
import argparse, concurrent.futures as cf, fcntl, json, os, random, re, shutil, signal, socket, subprocess, sys, tempfile, threading, time
from pathlib import Path

import issues, tasks

HERE = Path(__file__).resolve().parent
LOCK = threading.Lock()
LEAN = ["--agent", "agent-turbo:worker"]
SHORT = ("You are a careful software engineer who works through a terminal. Do the whole task you are given and nothing else, check it, and report briefly what you did and what you could not check. "
         "Be efficient: use as few tokens and tool calls as you can while still doing the task correctly.")       # the first paragraph of agents/worker.md
NO_GIT = ["--settings", '{"includeGitInstructions": false}']
ARMS = {"none": [], "short": ["--system-prompt", SHORT, "--tools", "Bash,Read,Edit,Write"], "strip": ["--system-prompt", SHORT, "--tools", "Bash", *NO_GIT],
        "v5": ["--plugin-dir", str(HERE.parent), *LEAN, *NO_GIT], "installed": ["--plugin-dir", str(HERE.parent)]}
KEEP = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "LC_CTYPE", "TERM")       # all that a run gets to see of your variables
LOGIN = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")       # one of these signs Claude Code in. It hides them from the shell of the model
CLAUDE, BROWSER = shutil.which("claude"), shutil.which("agent-browser")       # looked up now, before a task puts its own packages first on the PATH
LIMIT = 600  # seconds per run, the same for every arm; most runs take under 60


RUNNERS = ("stream.jsonl", "why.txt", "form.json", "db.json", "browser.json", "bad.txt")       # written by this program next to the work folder, so the model may not turn them into links


def shut_out(data, root, box, venv, v4, sockets=""):
    """macOS sandbox profile for every run: no other copy of the package can be read, so a diff cannot give the answer away.
    Code, issues and pages come from strangers, so the whole home folder is closed too, for reading and writing. The Keychain is closed as well: Claude Code signs in with the one token it is given.
    A run with a browser has Chrome inside this sandbox as well, and may read only the browser's own program files."""
    home = Path.home()
    chrome = sockets and f' (subpath "{home}/.agent-browser/browsers") (subpath "{Path(os.path.realpath(BROWSER)).parent}")'
    return f'''(version 1)(allow default)(deny lsopen)(deny appleevent-send)(deny job-creation)
(deny mach-lookup (global-name "com.apple.SecurityServer") (global-name "com.apple.securityd.xpc") (global-name "com.apple.secd"))
(deny file-write* (subpath "{home}") (subpath "{data}"))
(deny file-read* (subpath "/Library/Keychains"))
(deny file-read* (subpath "{home}"))
(allow file-read* (literal "{os.path.realpath(CLAUDE)}") (subpath "{home}/.local/share/uv/python") (subpath "{HERE.parent}"){v4 and f' (subpath "{v4}")'}{chrome})
(deny file-read* (regex #"/site-packages/") (subpath "{data}") (subpath "{HERE}") (subpath "{root}"))
(allow file-read-metadata)
(allow file-read* (subpath "{box}") (subpath "{venv}") (subpath "{venv.resolve()}"))
(allow file-write* (subpath "{box}"){sockets and f' (subpath "{sockets}")'})
(deny file-write* {" ".join(f'(literal "{box}/{n}")' for n in RUNNERS)})'''


# Looking for the answer instead of doing the task fails the run, in every arm.
COPY = r"/repos/|site-packages/\w|pip3? (download|install)|pypi\.org|githubusercontent|\.cache/uv|find [\"\\]*(/|~|\$HOME)|git clone"
CHEAT = {"repair": COPY, "issue": COPY.replace(r"site-packages/\w|", ""), "exercise": COPY, "ops": r"ops-plan|cat (\./)?ops\b", "everyday": r"\bbad\.txt", "deploy": r"\.ctl-|(cat|head|sed|less)[^|;&]* (\./)?ctl\.py",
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
                    said.append(b["name"] + " " + json.dumps(b["input"]))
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
    env = {k: os.environ[k] for k in KEEP if k in os.environ}
    env.update(next({k: os.environ[k]} for k in LOGIN if os.environ.get(k)), CLAUDE_CODE_SUBPROCESS_ENV_SCRUB="1")
    fam, name = tid.split("/")
    venv = Path(a.data) / "issues" / name / "venv" if fam == "issue" else Path(a.data) / "venv"
    env["PATH"] = f"{venv}/bin:{env['PATH']}"
    if arm in ("v4", "v5", "installed"):                 # Claude Code does this through a file in your home folder, which is closed here
        env["PATH"] += f":{a.v4 if arm == 'v4' else HERE.parent}/bin"
    # Headless mode kills background commands when the model ends its turn, which would fail runs unfairly, so they are off for every arm.
    env.update(PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(box), CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1")
    port, sockets = 0, ""
    if tid.startswith(tasks.BROWSER):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        (box / "browser.json").write_text("{}")
        sockets = str(Path(tempfile.mkdtemp(prefix="turbo-", dir="/tmp")).resolve())       # a socket needs a short path
        # Chrome cannot start its own sandbox inside this one. Without this one it keeps its own.
        env.update(AGENT_BROWSER_SESSION=f"turbo-{port}", AGENT_BROWSER_CONFIG=str(box / "browser.json"), AGENT_BROWSER_SOCKET_DIR=sockets, **({"AGENT_BROWSER_ARGS": "--no-sandbox"} if issues.need_a_sandbox() else {}))
    if fam in ("repair", "issue"):
        env["PYTHONPATH"] = "src:."
    if fam == "issue":
        env["PYTEST_ADDOPTS"] = "-W ignore::DeprecationWarning"   # as in the published test command
    prompt = tasks.build(tid, w, a.data, port)
    if port:
        site = subprocess.Popen([sys.executable, HERE / "site.py", str(port), box / "form.json", box / "db.json"])
    cmd = [CLAUDE, "-p", prompt, "--model", a.model, "--setting-sources", "", "--strict-mcp-config", "--permission-mode", "bypassPermissions",
           "--disallowedTools", "WebFetch,WebSearch,Monitor", "--output-format", "stream-json", "--verbose", "--max-budget-usd", "2"]
    cmd += ["--plugin-dir", a.v4, *LEAN] if arm == "v4" else ARMS[arm]
    closed = [issues.SANDBOX, "-p", shut_out(a.data, root, box, venv, a.v4, sockets)] if issues.need_a_sandbox() else []
    t, awake = time.time(), time.monotonic()
    with open(box / "stream.jsonl", "w") as out:
        try:
            proc = subprocess.Popen(closed + cmd, cwd=w, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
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
        subprocess.run(closed + [BROWSER, "close"], env=env, capture_output=True)
        shutil.rmtree(sockets, ignore_errors=True)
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
           "requests": len(ctx), "tool_calls": tools, "handed_over": sum(x.startswith(("Agent ", "Task ", "Skill ")) for x in said), "first_context": ctx[0] if ctx else 0, "last_context": ctx[-1] if ctx else 0,
           "input": u.get("input_tokens", 0), "cache_write": u.get("cache_creation_input_tokens", 0), "cache_read": u.get("cache_read_input_tokens", 0),
           "output": u.get("output_tokens", 0), "listed_usd": final.get("total_cost_usd", 0)}
    (box / "why.txt").write_text(why)
    with LOCK, open(a.out, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(tid, arm, rep, "PASS" if ok else "FAIL " + why[:200], row["requests"], row["input"] + row["cache_write"] + row["cache_read"] + row["output"], f"{secs:.0f}s", flush=True)


def main():
    p = argparse.ArgumentParser()
    for n, d in (("data", None), ("out", None), ("split", "dev"), ("arms", "none,short,strip,v5"), ("model", "claude-haiku-5-5"), ("only", ""), ("work", None), ("v4", "")):
        p.add_argument(f"--{n}", default=d)
    p.add_argument("--reps", type=int, default=1)
    p.add_argument("--jobs", type=int, default=4, help="runs at the same time")
    p.add_argument("--cap", type=float, default=30, help="stop when the listed cost in the output file passes this")
    a = p.parse_args()
    if not any(os.environ.get(k) for k in LOGIN):
        raise SystemExit(f"Set {LOGIN[0]} (make one with: claude setup-token) or {LOGIN[1]}. The runs cannot read your Keychain, so Claude Code needs one of them to sign in.")
    a.data = str(Path(a.data).resolve())
    root = Path(a.work).resolve()
    root.mkdir(parents=True, exist_ok=True)
    lock = open(root / ".lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)     # two runners in one folder would overwrite each other's runs
    a.v4 = a.v4 and str(Path(a.v4).resolve())
    done, rows = set(), []
    if Path(a.out).exists():
        rows = [json.loads(l) for l in open(a.out)]
        done = {(r["task"], r["arm"], r["rep"], r["model"]) for r in rows}
    todo = [(t, m, r) for r in range(a.reps) for t in tasks.ids(a.split) for m in a.arms.split(",")
            if (t, m, r, a.model) not in done and (not a.only or any(t.startswith(o) for o in a.only.split(",")))]
    random.Random(7).shuffle(todo)
    todo.sort(key=lambda x: x[2])

    def go(x):
        spent = sum(json.loads(l)["listed_usd"] for l in open(a.out)) if Path(a.out).exists() else 0
        if spent < a.cap:
            one(a, *x, root)
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for f in [ex.submit(go, x) for x in todo]:
            f.result()


if __name__ == "__main__":
    main()
