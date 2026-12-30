# Agent Turbo

A Claude Code plugin with a lean worker agent, for coding and data tasks that need only a shell and files. Per finished task it used **79% fewer tokens** and cost **57% less** than plain Claude Code.

Measured on 42 tasks with automatic pass checks, each run twice with each setup on Claude Haiku 5.5. 73/84 runs passed with it, 74/84 without. The 95% interval is 75% to 82% for tokens and 52% to 62% for cost.

**The strongest simple rival does as well.** The same short prompt with [two switches typed by hand](#by-hand), and no plugin, needed 59,125 tokens per finished task. Agent Turbo needed 63,410, which is no proven difference (-7%, range -27% to 9%). The saving comes from leaving out what Claude Code sends with every request. The plugin puts that into one command and adds a helper for web forms.

Against one common way to do it by hand, a one paragraph prompt and four tools, Agent Turbo used 30% fewer tokens (16% to 40%) at about the same cost (6% lower, -5% to 16%). On Claude Sonnet 5.6 that lead is not proven.

## Install

```
/plugin marketplace add Jeneidi/agent-turbo
/plugin install agent-turbo@agent-turbo
```

Then start Claude Code with the lean worker. **The saving comes only when the worker runs as the main agent, as here:**

```
claude --agent agent-turbo:worker --settings '{"includeGitInstructions": false}'
```

The worker has one tool, the shell. For web search, MCP servers or file edits that you approve one by one, start `claude` as usual. Installing the plugin changes little there: on 22 development tasks Claude never handed work to the worker by itself, and no saving is proven (17%, range -11% to 40%, 19 of 22 passed with and without).

To make the lean worker the default in one project, put this into its `.claude/settings.json` and start `claude` there:

```json
{"agent": "agent-turbo:worker", "includeGitInstructions": false}
```

It needs `python3`. `turbo-test` needs pytest, and `turbo-form` needs [agent-browser](https://github.com/vercel-labs/agent-browser).

## Where the tokens go

Every request sends the whole conversation again, and each one starts with the system prompt and the descriptions of the tools. So the size of the start counts five or ten times per task.

| Setup | Start of every request | Tokens per finished task |
| --- | ---: | ---: |
| Plain Claude Code | 27,120 | 296,394 |
| One paragraph prompt, four tools | 7,240 | 90,189 |
| Only the shell, no git instructions | 2,985 | 59,125 |

The last step is the one that is easy to miss. The description of the `Bash` tool carries about 2,000 tokens of commit and pull request instructions for this model, and `Read`, `Edit` and `Write` add about 1,800. The shell can read and edit files on its own.

What did not help on the development tasks: long working rules, a code search helper, an edit helper and a wait helper. Version 4 had them all, and four tools. Version 5 without them used 33% fewer tokens than version 4 (15% to 46%) on the final tasks.

## What is in the plugin

* [`worker`](agents/worker.md): the lean agent. Its prompt also keeps the safety rules that matter without the git instructions: no force push, no skipped hooks, no way around a denied command.
* [`turbo-form`](bin/turbo-form): fills a web form from your JSON or CSV file, every page and every record. It stops and asks when it cannot match a question, when two columns have the same name, and when the page does not show that a record was sent. It uploads only the files that you name with `--upload`, and without `--confirm` it says no when a page asks "are you sure?" and does not press a button that deletes or cancels something. A final button with unusual words has to be named with `--button`. It never prints passwords, keys and other answers whose name says that they are secret. The worker adds `--submit` only when the task says to send the form.
* [`turbo-test`](bin/turbo-test): runs pytest and prints the source of the functions most linked to the failures. In this test it did not save tokens for certain: 4% (-16% to 19%) on bug repair, against the same setup without the plugin. Like pytest, it runs the project's own code with your rights, so use it only in a project whose tests you would run yourself.

## Results

Everything except web forms. Tokens and cost are per finished task, and failed runs count towards them. Requests and the start of a request are averages per run.

| Setup | Passed | Tokens | Listed cost | Requests per run | Start of a request |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plain Claude Code | 74/84 | 296,394 | $0.0097 | 7.3 | 27,120 |
| Agent Turbo 4, the version before (once per task) | 36/42 | 94,680 | $0.0052 | 5.5 | 8,343 |
| By hand: a one paragraph prompt and four tools | 73/84 | 90,189 | $0.0045 | 6.0 | 7,240 |
| By hand: the same prompt, only the shell, no git instructions | 74/84 | 59,125 | $0.0039 | 5.9 | 2,985 |
| **Agent Turbo 5** | 73/84 | **63,410** | **$0.0042** | 5.9 | 3,306 |

By kind of work:

| Work | Tasks | Written by | Passed plain | Passed by hand | Passed with plugin | Tokens saved against plain | Tokens saved against by hand | Cost saved against by hand |
| --- | ---: | --- | ---: | ---: | ---: | --- | --- | --- |
| GitHub issues | 20 | Other people | 30/40 | 29/40 | 30/40 | 78% (73% to 83%) | 28% (8% to 42%) | 8% (-10% to 21%) |
| Exercises | 8 | Other people | 16/16 | 16/16 | 16/16 | 79% (74% to 83%) | 26% (15% to 36%) | 0% (-9% to 9%) |
| Bug repair in real packages | 6 | Script | 12/12 | 12/12 | 12/12 | 80% (76% to 83%) | 42% (22% to 56%) | 15% (-11% to 31%) |
| Data questions | 5 | Me, on public files | 10/10 | 10/10 | 10/10 | 84% (82% to 86%) | 48% (38% to 56%) | 15% (4% to 23%) |
| Rollouts | 3 | Me | 6/6 | 6/6 | 5/6 | 78% (63% to 82%) | 25% (-24% to 47%) | -4% (-64% to 21%) |
| **All of these** | 42 |  | 74/84 | 73/84 | 73/84 | 79% (75% to 82%) | 30% (16% to 40%) | 6% (-5% to 16%) |
| Web forms, measured apart | 6 | A model | 18/18 | 18/18 | 18/18 | 72% (64% to 79%) | 26% (15% to 35%) | 8% (-1% to 15%) |

"By hand" is the one paragraph prompt with four tools. A range that includes zero means that the test does not show a difference.

* If every task counts the same, however long it is: 82% (79% to 84%) fewer tokens than plain, 36% (28% to 42%) fewer than by hand.
* Time per finished task: 35 seconds with Agent Turbo, 44 with plain Claude Code (21% less, range 9% to 32%), and 30 by hand. So it was slower than the setup by hand (18% more time, range 2% to 36%).
* On the web forms there is no saving against the same setup without the plugin: -2% (-16% to 11%) for tokens, 18 of 18 passed with both. An earlier version of this page said 49%, from one run per form. I measured again with three runs per form ([forms.jsonl](bench/results/forms.jsonl)) and it did not repeat. The worker used `turbo-form` in only 2 of the 18 runs, because the task names `agent-browser` as the tool.
* On Claude Sonnet 5.6, the 20 issues once each: 67% (56% to 75%) fewer tokens and 46% (37% to 56%) lower cost than plain, 18 of 20 passed against 17. Against the setup by hand there is no proven difference: 8% (-19% to 31%) fewer tokens, -5% (-19% to 7%) lower cost, and 19 of 20 passed by hand.

The tasks, the measure and the win rule are in [PLAN.md](PLAN.md). The plugin was frozen first (commit d64866a), and the final tasks were made after that (27a6baf). Every run is in [bench/results](bench/results).

These are the numbers of version 5.0.0. Version 5.0.1 has the same worker and start command. In its prompt two sentences changed for safety: when to run a project's tests, and to send a form only when asked. The two helpers got more checks, and `turbo-form` no longer misses a button on the lower edge of the window. With the column names given it now sends all 18 development forms correctly, 16 before: `python3 bench/form_check.py`, which calls no model.

### The tasks

* **GitHub issues.** 20 real issues in 20 real projects, drawn by script from SWE-rebench. The project's own later tests decide, and the agent does not see them.
* **Exercises.** Eight Exercism modules, as collected for the Aider benchmark.
* **Bug repair.** Two one-operator bugs, set by script, in each of six real packages. The package's own tests decide.
* **Data questions.** Computed answers about five public data files.
* **Rollouts.** Three simulated fleets with three broken units each.
* **Web forms.** Six multi-page forms written by a model that was not told about this plugin. The data has other column names than the form.

### By hand

This gives you the same setup without the plugin. It is the row "only the shell, no git instructions" above:

```
claude --tools Bash --settings '{"includeGitInstructions": false}' --system-prompt "You are a careful software engineer who works through a terminal. Do the whole task you are given and nothing else, check it, and report briefly what you did and what you could not check. Be efficient: use as few tokens and tool calls as you can while still doing the task correctly."
```

## Limits

* The lower cost against a lean setup by hand is not proven on either model, and on Sonnet the lower token count is not proven either. Tokens fall more than cost, because repeated context is billed at a lower cache price.
* The worker gives up most of Claude Code's own system prompt and tools. It passed about as many tasks here, but that is a trade. Permission rules for the `Edit` tool do not cover a script that the shell runs, so keep a sandbox or ask-first mode for work you do not trust.
* The runs are short, mostly under 15 requests, with no other plugins, MCP servers or project instructions loaded. Your own setup changes the numbers.
* The size of the tool descriptions depends on the model and on the version of Claude Code (here 2.1.285).
* I wrote the plugin, the data questions, the rollouts and the benchmark code. The issues and exercises are public and can be in the training data of the model, for every setup alike.
* The check for peeking counted one correct rollout by Agent Turbo as failed, because it misread the command `ctl.py apply catalogue`. I left it as failed.
* The worker does not always use `turbo-form`. On six development forms it did so once by itself, and on four of them when the task said "Use turbo-form for it". On the others it typed into the page, and one of those runs sent a wrong digit. So name `turbo-form` in your request.
* `turbo-form` stops instead of guessing. It also stops when a page keeps the form open after saving. Custom date or tag widgets need agent-browser directly.

### Earlier claims

They are withdrawn. Version 1 had no saved evidence. Version 2 claimed 56%, but its form helper only worked with the exact words of the form. Version 3 claimed 64%, but 76% of the tokens it saved came from web forms, and its rule for rollouts held an example shaped like the benchmark's own tool. In that test I also ran two pages again and replaced a third in every arm after models had run on it, which broke the plan's own rule against replacing tasks. Version 4 claimed 64% again, and 34% against a setup by hand, but that setup still carried the full system prompt.

## Reproduce

```sh
sh bench/fetch.sh data                       # public issues, packages, files and exercises, into ./data
python3 bench/oracle.py data final           # every task is solvable, untouched folders fail
python3 bench/run.py --data data --split final --reps 2 --out rows.jsonl --work /tmp/turbo --arms none,short,strip,v5
python3 bench/analyze.py bench/results/final.jsonl
```

The third step makes real model calls, about $2 at list price. It needs macOS or Linux, `claude`, `agent-browser`, `uv` and Python 3.12. It runs code by strangers and lets a model use the shell without asking, so:

* On macOS a sandbox closes your home folder and other copies of the packages to every run. Chrome runs inside it too. The Keychain is closed too, so Claude Code signs in with a token that you set as `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token` makes one) or `ANTHROPIC_API_KEY`. It hides that from the model's shell. The runs with the model still need the network.
* The checks run what a model or a stranger wrote, so they have a sandbox of their own: no network, no home folder, and writes only to the folder of that run. One development issue, `ably__ably-python-161`, needs the internet for its tests and cannot be graded this way.
* The pages of the web forms may run no script and send nothing elsewhere.
* An issue is used only if its text, patches and packages are the ones I tested, by fingerprint.
* On Linux nothing starts until you set `AGENT_TURBO_IN_CONTAINER=1`. Do that only in a container without your files and keys.
* Of your environment variables a run sees only `PATH`, `HOME` and seven others like `LANG`, never your other keys.

The runs in `final.jsonl` were made before these rules, with a sandbox that closed only the personal folders, on the repair, issue and exercise tasks. The web form runs in `forms.jsonl` were made with all of them but one: the Keychain was still open. All final tasks still grade the same.

Tests: `python3 -B -m unittest discover -s tests -v`. They call no model.

## Data

The scripts download everything. This repo holds only the questions of the generated forms, the ids of the issues and the names of their tests.

* Issues: [SWE-rebench](https://huggingface.co/datasets/nebius/SWE-rebench) (Badertdinov et al., 2025), CC BY 4.0. Each project keeps its own licence.
* Exercises: [Exercism](https://github.com/exercism/python), MIT, from the [Aider polyglot benchmark](https://github.com/Aider-AI/polyglot-benchmark).
* Data files: [vega-datasets](https://github.com/vega/vega-datasets), BSD, with the sources it names.
* Development also used [FormFactory](https://github.com/formfactory-ai/formfactory) (Li et al., arXiv 2506.01520, its repo names no licence), [Loghub](https://github.com/logpai/loghub) samples (Zhu et al., ISSRE 2023) and web server logs from [elastic/examples](https://github.com/elastic/examples), Apache 2.0. The questions of FormFactory were also taken out of this repo's history, so the commits after the first form pages were written again with new ids and their old dates.

## License

MIT
