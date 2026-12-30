# Agent Turbo

A Claude Code plugin that finishes the same agent work with **64% fewer tokens** and **37% lower cost** at list price: 2.7 times as much work per token.

Measured on 45 tasks with automatic pass checks, each run twice with and twice without the plugin. With it 89 of 90 runs passed, without it 87 of 90. The 95% interval is 55% to 70% for tokens and 27% to 46% for cost.

## Why it works

Every request sends the whole conversation again. An agent that clicks, looks, clicks and looks pays for its full history each time. Agent Turbo cuts the number of requests from 11.2 to 4.4 per finished task and keeps the checks.

| Part | What it does | Tokens saved where it applies |
| --- | --- | --- |
| [`turbo-form`](bin/turbo-form) | Fills a web form from your JSON or CSV file with a real browser, for every page and every record. It matches your column names to the questions, asks about anything it cannot match and never drops an answer silently | 74% (63% to 81%) |
| [`turbo-watch`](bin/turbo-watch) | Waits in one call until a command's output matches a pattern or stops changing | 50% (42% to 57%) |
| [`turbo-test`](bin/turbo-test) | Runs pytest. On failure it also prints the source of the functions most linked to the failing tests, with the suspicious lines marked | 29% (19% to 39%) |
| [Rules](skills/agent-turbo/SKILL.md) | Nine short working rules for the main session and for every subagent | 18% (6% to 31%) |

The last column compares the full plugin with a copy that has this one part removed, on the tasks where the part is of use. The rules alone do not clearly lower the cost: 3% (-6% to 12%).

## Install

```
/plugin marketplace add Jeneidi/agent-turbo
/plugin install agent-turbo@agent-turbo
```

Start a new session afterwards. It needs `python3`. `turbo-form` also needs [agent-browser](https://github.com/vercel-labs/agent-browser), and `turbo-test` needs pytest. Python 3.12 or newer lets it mark single lines.

The plugin only adds text at the start of a session and of a subagent. It does not read your prompts, files or tool outputs. The helpers are normal shell commands, so your Bash permission rules apply to them.

## Results

Final test, Claude Haiku 5.5. Amounts are per passed task, and failed runs count towards them.

| | Passed | Tokens | Requests | Listed cost | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| No plugin | 87/90 | 393,141 | 11.2 | $0.0102 | 46.0 |
| "Be efficient" prompt | 87/90 | 335,216 | 9.9 | $0.0088 | 43.5 |
| Agent Turbo 2 | 81/90 | 354,445 | 9.7 | $0.0107 | 62.2 |
| **Agent Turbo 3** | 89/90 | **143,194** | **4.4** | **$0.0064** | **38.3** |

By kind of work, against no plugin:

| Work | Passed without | Passed with | Tokens saved | Cost saved |
| --- | ---: | ---: | --- | --- |
| Published one-page web forms | 18/20 | 19/20 | 81% (72% to 86%) | 65% (52% to 73%) |
| Multi-page web forms | 10/10 | 10/10 | 67% (59% to 75%) | 48% (40% to 56%) |
| Rollouts and config changes | 20/20 | 20/20 | 56% (43% to 66%) | 19% (4% to 35%) |
| Bug repair in real Python packages | 20/20 | 20/20 | 32% (20% to 42%) | 19% (8% to 29%) |
| Questions about real logs and data files | 19/20 | 20/20 | 32% (27% to 38%) | 4% (-2% to 12%) |
| Everything except forms | 59/60 | 60/60 | 42% (33% to 51%) | 16% (8% to 25%) |

* Against the "be efficient" prompt: 57% fewer tokens (47% to 65%) and 27% lower cost (15% to 38%). Without the forms its cost is the same as the plugin's.
* If every task counts the same, however long it is: 55% fewer tokens (47% to 63%).
* If related tasks are resampled together: 64% (54% to 71%).
* On Claude Sonnet 5.6, the same tasks once each: 42% fewer tokens (34% to 49%), 21% lower cost (15% to 26%), 45 of 45 passed both ways. Sonnet wastes fewer requests to begin with.

The tasks, the measure and the win rule are in [PLAN.md](PLAN.md). The plugin was frozen first, and the final tasks were made after that. Every run is in [bench/results](bench/results).

### How the tasks were made

* **Web forms.** Ten form pages and their records come from FormFactory, a published benchmark by other people. Five multi-page forms were written by a model that was not told about this plugin. The data has other column names than the form, chosen by a model that saw only the questions.
* **Repair.** Two one-operator bugs in each of ten real packages. The package's own test suite decides.
* **Logs and data.** Questions with computed answers about ten public files.
* **Rollouts and configs.** Simulated services with crashes to find, and config files to bring in line with a written policy.

## Limits

* Cost falls less than tokens, because repeated context is billed at a lower cache price.
* I wrote the plugin and the benchmark. The pages, packages and data files are real. The rollouts and the multi-page forms are simulated.
* The benchmark had four mistakes, such as a required file that the data did not have. I corrected them during the final run, before any saving was computed, and ran three pages again in every arm. [PLAN.md](PLAN.md) lists them. With the first grading the result is 62% fewer tokens, 84 of 90 passed against 82 of 90.
* `turbo-form` handles normal inputs, lists, radio buttons, checkboxes, dates, times, colors and files. On two public practice pages (httpbin, Selenium) it filled every field, without sending. On two others it stopped at custom date or tag widgets and listed what was open. Those need agent-browser directly.
* With foreign column names it often stops once or more to ask which column belongs to which question. That is on purpose.
* Earlier claims are withdrawn. Version 1 claimed 2.5 to 3 times more work per token from two sessions whose logs are gone. Version 2 claimed 56%, but its form helper only worked when the data used the exact words of the form. In this test it passed 4 of 10 multi-page forms.

## Reproduce

```sh
sh bench/fetch.sh data                       # public pages, packages and files, into ./data
python3 bench/oracle.py data final           # every task is solvable, untouched folders fail
git worktree add ../turbo-v2 fcc892d         # version 2 for comparison
python3 bench/run.py --data data --split final --reps 2 --out rows.jsonl --work /tmp/turbo --v2 ../turbo-v2 \
  --arms none,efficient,v2,v3,v3-form,v3-test,v3-watch,v3-rules
python3 bench/analyze.py rows.jsonl          # or bench/results/final.jsonl, with --first for the first grading
```

This makes real model calls, about $5 at list price. It needs the `claude` and `agent-browser` commands, and `uv` or Python 3.12. Repair runs block other copies of the package with the macOS sandbox. On Linux a run that looks for one is still counted as failed.

Tests: `python3 -B -m unittest discover -s tests -v`. They call no model.

## Data

The scripts download everything. Nothing is copied into this repo except the questions of the forms.

* Forms: [FormFactory](https://github.com/formfactory-ai/formfactory) (Li et al., arXiv 2506.01520). Its repo names no licence.
* Logs: [Loghub](https://github.com/logpai/loghub) samples (Zhu et al., ISSRE 2023), free for research. Web server logs: [elastic/examples](https://github.com/elastic/examples), Apache 2.0.
* Data files: [vega-datasets](https://github.com/vega/vega-datasets), BSD, with the sources it names.
* Packages: funcy, jmespath, schema, toolz, pyrsistent, idna, tinydb, itsdangerous, pathspec and webcolors, under MIT, BSD or MPL 2.0.

## License

MIT
