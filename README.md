# Agent Turbo

Repeated page checks can slow down form filling. This Claude Code plugin suggests grouping actions and reusing current page snapshots when assigning work to subagents.
The original browser automation notes reported 3-5 model pauses per form page with batching versus 10-15 before.
The repository has no raw logs or matched page lists to show whether the plugin caused the difference.

## Install

Run these commands in Claude Code, then start a new session.

```
/plugin marketplace add Jeneidi/agent-turbo
/plugin install agent-turbo@agent-turbo
```

## How it works

The [session start hook](hooks/hooks.json) reads the [skill](skills/agent-turbo/SKILL.md) and gives Claude four rules to include in subagent briefs.

1. Group actions when the next step is already known. Stop dependent steps on failure.
2. Reuse current state. Keep required checks and report uncertain outcomes.
3. Give related steps to one worker when they need no separate review.
4. Supply the context a worker needs without copying secrets.

For example, a worker can fill several visible fields together. If choosing a country changes the address fields, it should inspect the new fields before continuing. After submitting, it should check for confirmation.

The hook supplies instructions. It cannot enforce them, operate a browser or count pauses. If the skill is missing or empty, the hook reports an error and Claude Code can continue without the rules.

## What the session notes show

The original [session notes](https://github.com/Jeneidi/agent-turbo/blob/46c7d3155fc3f8ee0748d3785ddb6662993223d8/README.md#benchmarks) reported these totals.

| Session | Tokens | Work described |
| --- | ---: | --- |
| Before | 275,320 | 2 tasks |
| With batching | 235,325 | 5 searches, 13 page evaluations and 2 completed tasks |

Only the second entry lists searches and page evaluations. The notes give no common unit of work, task inputs, success criteria or failure counts. The totals cannot establish the claimed 2.5-3x improvement in work per token or any cost saving.

The same notes estimated 100k+ tokens before batching versus about 75k after for sessions with completed tasks. They also described runs as 30-50% faster. There are no per-run records, timings or rules for counting pauses. These estimates and the pause ranges above remain unverified.

## Tests

```sh
python3 -B -m unittest discover -s tests -v
```

The tests run the hook locally and check the instructions and published wording. They do not call a model, test whether workers follow the rules or measure performance.

## License

MIT
