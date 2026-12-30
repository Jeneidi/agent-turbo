#!/usr/bin/env python3
"""Agent Turbo hook: puts the working rules into every session and every subagent. It reads no other file and no tool output."""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rules():
    text = (ROOT / "skills/agent-turbo/SKILL.md").read_text().split("---", 2)[2].strip()
    if not text:
        raise ValueError("the rules file is empty")
    # The full path, because a busy computer can start a shell without the plugin's bin folder on PATH.
    return text if " " in str(ROOT) else text.replace("`turbo-", f"`{ROOT}/bin/turbo-")


if __name__ == "__main__":
    try:
        event = json.load(sys.stdin)["hook_event_name"]
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": rules()}}))
    except Exception as err:
        print(f"Agent Turbo hook failed, continuing without it: {err!r}", file=sys.stderr)
        sys.exit(1)
