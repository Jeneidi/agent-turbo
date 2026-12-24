---
name: agent-turbo
description: Use when writing Claude Code subagent briefs to group actions and avoid repeated state checks.
---

# Agent Turbo

Include these four rules in each subagent brief.

1. **Batch actions.** Group steps only when the current state tells you what to do next. Use `cmd1 && cmd2` for dependent shell commands. If a tool, file read or model call fails, stop dependent steps and report the failure.
2. **Skip redundant checks.** Reuse a snapshot only while it is current. Check again after changes or when the outcome is uncertain. Keep confirmation checks, post-write checks and test runs. Report missing confirmation as unverified. Check whether a timed-out action took effect before retrying.
3. **Combine related steps.** Let one worker handle both stages when the second uses the first result and no separate review is required.
4. **Give workers context.** Include the paths, commands, constraints and inputs they need. Name the credential source. Never include secrets in a brief.
