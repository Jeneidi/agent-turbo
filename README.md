# Agent Turbo

A Claude Code plugin that finishes the same agent work with **56% fewer tokens**: 2.3 times as much work per token.

Measured on 40 tasks with automatic pass checks, each run 3 times with and without the plugin. It passed 111 of 120 runs. Without it, 112 of 120 passed. The 95% interval for the saving is 45% to 63%. The listed cost fell by 28% and the time by 18%.

## Why it works

Every request sends the whole conversation again. An agent that clicks, looks, clicks and looks pays for its full history each time. Agent Turbo cuts the number of requests from 10.9 to 5.0 per finished task and keeps the checks.

| Part | What it does |
| --- | --- |
| [Rules](skills/agent-turbo/SKILL.md) | Short working rules for the main session and for every subagent |
| [Attached files](hooks/turbo.py) | Files named in your prompt or in a subagent brief are added to it, so nobody spends a request opening them. Large files are shortened. Files that look like secrets and files outside the project are left out |
| [`turbo-form`](bin/turbo-form) | Fills a multi-page web form in one call with a real browser. It stops at any error, stops before the final button unless told to submit, and checks the review page first |
| [`turbo-test`](bin/turbo-test) | Runs pytest. On failure it also prints the functions most linked to the failing tests, ranked with the Ochiai score |
| [`turbo-watch`](bin/turbo-watch) | Waits in one call until a command's output matches a pattern or stops changing |
| [Output diffs](hooks/turbo.py) | When an output repeats an earlier one, only the changed lines are sent. The command still runs and the full copy stays on disk |

## Install

```
/plugin marketplace add Jeneidi/agent-turbo
/plugin install agent-turbo@agent-turbo
```

Start a new session afterwards. It needs `python3`. `turbo-form` also needs [agent-browser](https://github.com/vercel-labs/agent-browser), and `turbo-test` needs pytest.

## Results

Final test, Claude Haiku 5.5, 480 runs. Amounts are per passed task, and failed runs count towards them.

| | Passed | Tokens | Requests | Listed cost | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| No plugin | 112/120 | 370,333 | 10.9 | $0.0099 | 34.8 |
| "Be efficient" prompt | 114/120 | 349,260 | 10.5 | $0.0090 | 35.6 |
| Agent Turbo 1 (rules only) | 114/120 | 367,265 | 10.7 | $0.0099 | 35.8 |
| **Agent Turbo 2** | 111/120 | **163,785** | **5.0** | **$0.0071** | **28.6** |

Token saving against no plugin, by kind of work:

| Work | Saving | 95% interval |
| --- | ---: | --- |
| Web forms in a browser | 74% | 65% to 79% |
| Questions about real public logs | 42% | 30% to 56% |
| Rollouts and config changes | 42% | 31% to 53% |
| Bug repair in real Python packages | 19% | 4% to 35% |
| Everything except forms | 34% | 24% to 44% |

On Claude Sonnet 5.6, the same 40 tasks once each: 51% fewer tokens (39% to 60%), 29% lower cost, 39 of 40 passed against 37 of 40.

The tasks, the measure and the win rule were [written down](PLAN.md) before any run on the final tasks. Tuning used other tasks. Intervals resample whole tasks. Every run is in [bench/results](bench/results).

## Limits

- Cost falls less than tokens, because repeated context is billed at a lower cache price.
- The benchmark is mine. The packages and logs are real, the web forms and rollouts are simulated.
- 7 of the 9 failed plugin runs were forms with impossible dates that my generator made up. The agent stopped and asked. In a follow-up with sound dates it passed 29 of 30 and no plugin passed 30 of 30.
- That one failure happened on an overloaded computer: the shell did not find `turbo-form`, and the agent ran out of time. If you see "command not found", use the full path to the plugin's `bin` folder.
- `turbo-form` handles normal inputs, lists, radio buttons and checkboxes. It stops at custom widgets and at time pickers it cannot set.
- Output diffs rarely matter. In 400 of my own past worker sessions they would have cut 0.1% of the shell output.
- The version 1 README claimed 2.5 to 3 times more work per token from two sessions. Their logs are gone, and version 1 shows no saving here, so that claim stays withdrawn.

## Reproduce

```sh
sh bench/fetch.sh data                       # public packages and logs, into ./data
python3 bench/oracle.py data                 # every task is solvable, untouched folders fail
git worktree add ../turbo-v1 b680c20         # version 1 for comparison
python3 bench/run.py --data data --split final --reps 3 --out rows.jsonl --work /tmp/turbo --v1 ../turbo-v1
python3 bench/analyze.py rows.jsonl          # or bench/results/final.jsonl
```

This makes real model calls, about $4 at list price. Repair runs block other copies of the package with the macOS sandbox. On Linux a run that looks for one is still counted as failed.

Tests: `python3 -B -m unittest discover -s tests -v`. They call no model.

## Data

Logs: [Loghub](https://github.com/logpai/loghub) samples (Zhu et al., ISSRE 2023), free for research. Packages: more-itertools, inflection, tabulate, parse, cachetools, boltons, sqlparse, click, mistune and xmltodict, all MIT or BSD. The scripts download both. Nothing is copied into this repo.

## License

MIT
