---
name: agent-turbo
description: Use whenever dispatching any subagent, worker, or Task tool call, orchestrating multiple agents, running parallel agents, or asked to make agents more efficient, cheaper, or faster. Applies four dispatch rules that cut redundant state-inspection tokens from subagent sessions.
---

# Agent Turbo

Four rules that make any subagent fleet cheaper and faster. Domain-agnostic — apply them to browser automation, file editing, build/test loops, API workers, anything dispatched as a subagent.

## The four rules

1. **Batch actions** — chain every action executable from the current known state into ONE tool call (`cmd1 && cmd2 && cmd3`); never one tool call per micro-step.
2. **Fetch state only on transitions** — re-inspect state (page snapshot, file re-read, status poll) only after something actually changed: navigation, submit, build, write. Never re-inspect unchanged state.
3. **Fuse pipeline stages** — when stage B consumes stage A's output in the same domain (scan→apply, build→test, fetch→transform), one worker does both in one run; no orchestrator round-trip between stages.
4. **Inline cold-start briefs** — every path, command, rule, and datum a worker needs goes in its brief; a worker should never spend turns re-deriving context.

**Guard:** these rules remove redundant INSPECTION, never required VERIFICATION (confirmation banners, post-write checks, test runs stay sacred).

## Instruction

When dispatching ANY subagent, include the four rules verbatim in its brief.
