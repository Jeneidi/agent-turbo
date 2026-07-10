# Agent Turbo

Four dispatch rules that make any Claude Code subagent fleet 2.5–3× cheaper. Zero config.

## Install

```
/plugin marketplace add Jeneidi/agent-turbo
/plugin install agent-turbo@agent-turbo
```

## The four rules

1. **Batch actions** — chain every action executable from the current known state into one tool call; never one tool call per micro-step.
2. **Fetch state only on transitions** — re-inspect state only after something actually changed (navigation, submit, build, write).
3. **Fuse pipeline stages** — when one stage consumes another's output in the same domain, one worker does both in one run; no orchestrator round-trip between stages.
4. **Inline cold-start briefs** — every path, command, rule, and datum a worker needs goes in its brief.

Verification steps (confirmation banners, post-write checks, test runs) are never removed — only redundant inspection is.

## Benchmarks

Measured on real production subagent sessions (browser-automation workers doing multi-form web tasks), per subagent session:

- **Before:** 275,320 tokens for a 2-task session (~137k per task).
- **After:** 235,325 tokens for a session covering ~3× the work (5 searches + 13 page evaluations + 2 completed tasks) — **2.5–3× more work per token**.
- **Completed-task sessions:** ~100k+ tokens → ~75k (batched).
- **Wall-clock:** 30–50% faster end-to-end; model think-pauses per form page: 10–15 → 3–5.

Caveat: gains are largest for workloads dominated by repeated state inspection (browser snapshots, file re-reads, status polls); verification steps are never removed.

## Why it works

State dumps — page snapshots, file re-reads, status polls — dominate subagent context, not the actual work. Batching collapses N tool-call round-trips into one, and fetching state only on real transitions removes the inspections that were re-confirming nothing had changed.

## License

MIT
