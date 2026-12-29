#!/usr/bin/env python3
"""Agent Turbo hooks. Reads one hook event on stdin, prints one JSON answer. Any error leaves Claude Code's behaviour unchanged."""
import hashlib, json, os, re, sys, tempfile, time
from difflib import unified_diff
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = Path(tempfile.gettempdir()) / f"agent-turbo-{os.getuid() if hasattr(os, 'getuid') else 'u'}"
WHOLE, PART, FILES = 6000, 1500, 4        # characters of a named file to attach, and how many files
SMALL = 600                               # shorter outputs are never touched
SECRET = re.compile(r"(^|/)\.|secret|credential|passw|token|\.(pem|key|p12|pfx|env)$|id_(rsa|ed25519)", re.I)


def rules():
    text = (ROOT / "skills/agent-turbo/SKILL.md").read_text().split("---", 2)[2].strip()
    if not text:
        raise ValueError("the rules file is empty")
    return text


def attach(prompt, cwd):
    """Contents of the files a prompt names, so the worker does not spend a request on opening them."""
    out, seen = [], set()
    cwd = Path(cwd).resolve()
    for word in re.findall(r"[\w./~-]*\w\.\w{1,8}\b", prompt):
        p = (cwd / word).resolve()
        if p in seen or len(out) == FILES or not p.is_relative_to(cwd) or SECRET.search(str(p.relative_to(cwd))):
            continue
        seen.add(p)
        if not p.is_file() or os.access(p, os.X_OK) or p.stat().st_size > 50_000_000:
            continue
        data = p.read_bytes()
        if b"\0" in data[:4096]:
            continue
        text = data.decode("utf-8", "replace")
        n = len(text.splitlines())
        if len(text) <= WHOLE:
            out.append(f"--- {word} ({n} lines, complete)\n{text}")
        else:
            out.append(f"--- {word} ({n} lines, {len(text)} characters, only the start and end are shown)\n{text[:PART]}\n[...]\n{text[-PART // 3:]}")
    return "Files named in the task, read just now:\n" + "\n".join(out) if out else ""


def squeeze(e):
    """Send an output that repeats an earlier one as 'unchanged', or as a diff when that is much shorter."""
    r = e.get("tool_response")
    if not isinstance(r, dict) or not isinstance(r.get("stdout"), str) or r.get("isImage"):
        return None
    text = r["stdout"]
    if len(text) < SMALL:
        return None
    STATE.mkdir(mode=0o700, exist_ok=True)
    for old in STATE.iterdir():
        if time.time() - old.stat().st_mtime > 86400:
            old.unlink(missing_ok=True)
    who = re.sub(r"\W", "", f"{e.get('session_id')}_{e.get('agent_id') or 'main'}")
    past = sorted(STATE.glob(f"{who}.*.txt"), key=lambda p: p.stat().st_mtime)[-8:]
    name = STATE / f"{who}.{time.time_ns()}.txt"
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    lines, best = text.splitlines(), None
    for p in reversed(past):
        old = p.read_text()
        if old == text:
            return {**r, "stdout": f"[agent-turbo] The command ran. Output unchanged: the same {len(lines)} lines as before, starting with {lines[0][:80]!r}. Full copy: {name}"}
        diff = [l for l in unified_diff(old.splitlines(), lines, lineterm="", n=0)][2:]
        size = sum(len(l) + 1 for l in diff)
        if best is None or size < best[0]:
            best = size, diff, old.splitlines()[0][:80]
    if best and best[0] < len(text) * 0.4:
        return {**r, "stdout": f"[agent-turbo] The command ran. Same as your earlier output that starts with {best[2]!r}, except for these lines (- old, + new). Full copy: {name}\n" + "\n".join(best[1])}
    return None


def main():
    e = json.load(sys.stdin)
    ev = e.get("hook_event_name")
    out = {}
    if ev in ("SessionStart", "SubagentStart"):
        out["additionalContext"] = rules()
    elif ev == "UserPromptSubmit":
        out["additionalContext"] = attach(e.get("prompt", ""), e["cwd"])
    elif ev == "PreToolUse":
        got = attach(e["tool_input"].get("prompt", ""), e["cwd"])
        if got:
            out["updatedInput"] = {**e["tool_input"], "prompt": e["tool_input"]["prompt"] + "\n\n" + got}
    elif ev == "PostToolUse":
        new = squeeze(e)
        if new:
            out["updatedToolOutput"] = new
    elif ev == "PreCompact":     # after compaction the earlier outputs are gone, so nothing may be called unchanged
        for p in STATE.glob(re.sub(r"\W", "", str(e.get("session_id"))) + "_*"):
            p.unlink(missing_ok=True)
    if any(out.values()):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": ev, **out}}))


if __name__ == "__main__":
    try:
        main()
    except Exception as err:
        print(f"Agent Turbo hook failed, continuing without it: {err!r}", file=sys.stderr)
        sys.exit(1)
