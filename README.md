# Agent Turbo

A Claude Code plugin with a lean worker agent. It finishes ordinary coding, data and deployment tasks with **64% fewer tokens** and **41% lower cost** per finished task than plain Claude Code.

Measured on 52 tasks with automatic pass checks, each run twice with each setup on Claude Haiku 5.5. 98 of 104 runs passed with it, 99 of 104 without. The 95% interval is 60% to 67% for tokens and 36% to 46% for cost. Web forms are measured apart, because they save far more and would make this number look better than it is.

You can get part of this by hand: one line, "be efficient", and only four tools. Against that setup Agent Turbo still used **34% fewer tokens** (26% to 41%) at 16% lower cost (7% to 25%).

## Install

```
/plugin marketplace add Jeneidi/agent-turbo
/plugin install agent-turbo@agent-turbo
```

Then start Claude Code with the lean worker:

```
claude --agent agent-turbo:worker
```

The worker has four tools: Bash, Read, Edit and Write. For work that needs web search, MCP servers or other tools, start `claude` as usual. The rules and helpers still load there, and Claude can hand single tasks to the worker. In a normal session the plugin saves much less: 8% (-4% to 19%) tokens and 1% (-8% to 9%) cost.

It needs `python3`. `turbo-test` needs pytest, and `turbo-form` needs [agent-browser](https://github.com/vercel-labs/agent-browser).

## Why it works

Every request sends the whole conversation again, and each one starts with the system prompt and the tool list. In these runs a normal session sent 26,900 tokens with its first request, the worker 8,100. Over all requests of a task, that start alone makes up about 93% of the difference.

| Part | What it does | Tokens saved | Cost saved |
| --- | --- | --- | --- |
| [Worker agent](agents/worker.md) | A short system prompt and four tools instead of the full set | 61% (56% to 65%) | 40% (35% to 46%) |
| [`turbo-find`](bin/turbo-find), [`turbo-edit`](bin/turbo-edit) | Find the code for a task in one call, and make several exact edits in one call, all or none | -5% (-19% to 8%) | -6% (-16% to 4%) |
| [`turbo-test`](bin/turbo-test) | Runs pytest and prints the source of the functions most linked to the failures | 20% (5% to 37%) | 26% (10% to 45%) |
| [`turbo-watch`](bin/turbo-watch) | Waits in one call until the output of a command stops changing | 5% (-8% to 21%) | 4% (-9% to 21%) |
| [`turbo-form`](bin/turbo-form) | Fills a web form from your JSON or CSV file, every page and every record. It asks about anything it cannot match | 74% (69% to 80%) | 56% (45% to 67%) |
| [Rules](skills/agent-turbo/SKILL.md) | Short working rules for the session and for every subagent | 1% (-11% to 12%) | -6% (-16% to 3%) |

Each row compares the full plugin with a copy that lacks this one part, on the tasks where it is of use. A range that includes zero means that the test does not show a benefit. So the worker, `turbo-form` and `turbo-test` earn their place. `turbo-find`, `turbo-edit`, `turbo-watch` and the rules show no clear saving on top of the worker. I left them in so that this stays the plugin that was tested.

## Results

Everything except web forms, per passed task. Failed runs count towards the amounts.

| | Passed | Tokens | Requests | Listed cost |
| --- | ---: | ---: | ---: | ---: |
| Plain Claude Code | 99/104 | 210,329 | 6.3 | $0.0075 |
| "Be efficient" line (once per task) | 48/52 | 190,024 | 6.0 | $0.0068 |
| The same line and four tools | 98/104 | 114,613 | 5.7 | $0.0053 |
| Agent Turbo without its worker (once per task) | 49/52 | 192,610 | 5.7 | $0.0074 |
| **Agent Turbo 4** | 98/104 | **76,044** | **5.6** | **$0.0044** |

By kind of work, against plain Claude Code:

| Work | Tasks | Written by | Passed without | Passed with | Tokens saved | Cost saved |
| --- | ---: | --- | ---: | ---: | --- | --- |
| GitHub issues | 19 | Other people | 34/38 | 34/38 | 68% (62% to 73%) | 47% (39% to 53%) |
| Exercises | 6 | Other people | 12/12 | 12/12 | 49% (44% to 54%) | 31% (29% to 34%) |
| Everyday | 10 | AI reviewer | 19/20 | 18/20 | 58% (51% to 65%) | 26% (14% to 39%) |
| Bug repair in real packages | 6 | Script | 12/12 | 12/12 | 64% (51% to 77%) | 48% (30% to 65%) |
| Data questions | 6 | Me, on public files | 12/12 | 12/12 | 66% (61% to 71%) | 49% (42% to 55%) |
| Rollouts | 5 | Me | 10/10 | 10/10 | 63% (60% to 66%) | 42% (41% to 44%) |
| **All of these** | 52 |  | 99/104 | 98/104 | 64% (60% to 67%) | 41% (36% to 46%) |
| Web forms, measured apart | 8 | Other people and a model | 16/16 | 16/16 | 88% (87% to 90%) | 73% (68% to 77%) |

The same against the setup by hand (one line and four tools):

| Work | Tokens saved | Cost saved |
| --- | --- | --- |
| GitHub issues | 34% (17% to 47%) | 16% (-3% to 31%) |
| Exercises | 19% (-2% to 31%) | 10% (6% to 16%) |
| Everyday | 27% (1% to 44%) | -6% (-31% to 20%) |
| Bug repair in real packages | 40% (22% to 60%) | 31% (11% to 52%) |
| Data questions | 47% (37% to 55%) | 40% (24% to 54%) |
| Rollouts | 37% (27% to 45%) | 23% (15% to 28%) |
| **All of these** | 34% (26% to 41%) | 16% (7% to 25%) |
| Web forms, measured apart | 84% (80% to 87%) | 67% (58% to 74%) |

* If every task counts the same, however long it is: 64% (61% to 67%) fewer tokens. If related tasks are resampled together: 64% (60% to 67%).
* On Claude Sonnet 5.6, the same 52 tasks once each: 65% (61% to 68%) fewer tokens, 49% (44% to 54%) lower cost, 51 of 52 passed with the plugin and 50 without.
* It is not faster. The time per finished task was about the same.

The tasks, the measure and the win rule are in [PLAN.md](PLAN.md). The plugin was frozen first, and the final tasks were made after that. Every run is in [bench/results](bench/results).

### The tasks

* **GitHub issues.** 19 real issues in 19 real projects, drawn by script from SWE-rebench. The project's own later tests decide, and the agent does not see them.
* **Exercises.** Six Exercism modules, as collected for the Aider benchmark.
* **Everyday.** Ten tasks by an AI reviewer (a separate Claude session) that set out to disprove the claim of version 3: a rename across a package, a SQL report, finding a bad commit, a merge conflict, a C build and more.
* **Bug repair.** Two one-operator bugs, set by script, in each of six real packages. The package's own tests decide.
* **Data questions.** Computed answers about six public data files.
* **Rollouts.** Five simulated fleets with three broken units each. The tool was written after the plugin was frozen.
* **Web forms.** Two published pages from FormFactory and six multi-page forms written by a model that was not told about this plugin. The data has other column names than the form.

## Limits

* On coding tasks alone, the cost advantage over the setup by hand is not certain: 9% (-4% to 21%) for issues, exercises and everyday tasks together. The tokens are: 30% (18% to 40%).
* Cost falls less than tokens, because repeated context is billed at a lower cache price.
* The runs are short, mostly under 15 requests, with no other plugins, MCP servers or project instructions loaded. Your own setup changes the numbers.
* The worker gives up web search, MCP tools and most of Claude Code's own system prompt. It passed as many tasks here, but that is a trade.
* I wrote the plugin, the rollouts and the benchmark code. The issues and exercises are public and can be in the training data of the model, for every setup alike.
* One GitHub issue (reframe) has tests that depend on the clock. On the busy test computer even the published fix failed them in four of six checks. I left the grading as it was: one failed run without the plugin, two with it.
* `turbo-form` stops instead of guessing. Custom date or tag widgets need agent-browser directly.

### Earlier claims

They are withdrawn. Version 1 had no saved evidence. Version 2 claimed 56%, but its form helper only worked with the exact words of the form. Version 3 claimed 64%, but 76% of the tokens it saved came from web forms, and its rule for rollouts held an example shaped like the benchmark's own tool. In that test I also ran two pages again and replaced a third in every arm after models had run on it, which broke the plan's own rule against replacing tasks.

## Reproduce

```sh
sh bench/fetch.sh data                       # public issues, packages, files and pages, into ./data
python3 bench/oracle.py data final           # every task is solvable, untouched folders fail
python3 bench/run.py --data data --split final --reps 2 --out rows.jsonl --work /tmp/turbo --arms none,trimmed,v4
python3 bench/analyze.py bench/results/final.jsonl
```

This makes real model calls, about $2 at list price for these three setups. It needs macOS or Linux, `claude`, `agent-browser`, `uv` and Python 3.12. On macOS a sandbox closes personal folders and other copies of the packages to runs with other people's code. On Linux use a container for them.

Tests: `python3 -B -m unittest discover -s tests -v`. They call no model.

## Data

The scripts download everything. This repo holds only the questions of the generated forms, the ids of the issues and the names of their tests.

* Issues: [SWE-rebench](https://huggingface.co/datasets/nebius/SWE-rebench) (Badertdinov et al., 2025), CC BY 4.0. Each project keeps its own licence.
* Exercises: [Exercism](https://github.com/exercism/python), MIT, from the [Aider polyglot benchmark](https://github.com/Aider-AI/polyglot-benchmark).
* Forms: [FormFactory](https://github.com/formfactory-ai/formfactory) (Li et al., arXiv 2506.01520). Its repo names no licence.
* Data files: [vega-datasets](https://github.com/vega/vega-datasets), BSD, with the sources it names.
* Development also used [Loghub](https://github.com/logpai/loghub) samples (Zhu et al., ISSRE 2023) and web server logs from [elastic/examples](https://github.com/elastic/examples), Apache 2.0.

## License

MIT
