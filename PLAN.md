# Benchmark plan, version 4

Written and committed together with the plugin, before the final tasks were built. Nothing in the plugin changes after this commit.

## Question

Does Agent Turbo 4 let Claude Code finish ordinary work for fewer tokens and at a lower cost, without passing fewer tasks?

## Why there is a new plan

Version 3 reported 64% fewer tokens. The runs were sound, but a review found two faults in what was said about them:

* 76% of the tokens saved came from web forms. On ordinary coding tasks that the author had not seen, the reviewer measured 26%, and the cost was no lower than with a one-line "be efficient" prompt. So the main measure now leaves web forms out, and most tasks are coding tasks by other people.
* The rule for `turbo-watch` held a worked example with the shape of the benchmark's own rollout tool, and that example did most of the work. It is gone. The final rollouts use a new tool that does not exist yet at this commit.

The plugin changed, so the final tasks of version 3 are spent. None of them is used again.

## What changed in the plugin

* A `worker` agent that starts with a short prompt and four tools. Every request carries the system prompt and the tool list, so this saves on each one.
* `turbo-find` (find the code for a task in one call) and `turbo-edit` (several exact edits in one call, all or none).
* Rules cut by a quarter, without the rollout example.
* `turbo-form` no longer matches a question that says "not" to a column that does not.

## Tasks

Development: `SPLIT["dev"]` in `bench/tasks.py`. It holds the spent final sets. Used freely for tuning.

Final: built after this commit by these rules.

| Family | Tasks | Where they come from | Pass check |
| --- | --- | --- | --- |
| issue | 19 | Real GitHub issues in 19 real projects, from SWE-rebench (people other than the author). Drawn by script in a seeded order, one per project: permissive licence, 2020 or later, rated by the dataset as clear and well tested, ready-made packages for this machine, and the published fix must turn the failing tests green here. Two that passed the script are left out, because their projects were used in development (sqlfluff, sqlparse). Only the ids have been seen | The project's own later tests, hidden from the agent |
| exercise | 6 | Write a module from its description: Exercism, as collected for the Aider benchmark. Seeded draw from the 30 that development did not use | The published tests |
| everyday | up to 10 | The ten tasks that the reviewer of version 3 wrote to test its claim. The author knows their titles and version 3's average result, not their content | The reviewer's checks |
| repair | 6 | Two seeded one-operator bugs in each of six new packages | The package's own tests |
| logs | 6 | Questions about six public files that no earlier task used | Exact computed answers |
| deploy | 5 | Simulated rollouts with a new tool: other commands, other output, other config format, other report | Final state and report |
| forms | 8 | The two FormFactory pages that are left (H11, H12), and six new multi-page forms written by a model that never hears of the plugin | What the server received |

`bench/oracle.py` must show that every final task is solvable and that an untouched folder fails, before a model runs on it. A task that fails this is dropped or replaced by the next one of the same rule. After a model has run on a task it is not replaced.

## Arms

* `none`: Claude Code as it is.
* `efficient`: one line at session start: be efficient, use few tokens and tool calls.
* `trimmed`: the same line, and `--tools Bash,Read,Edit,Write`. This is the best that a user can do by hand in one minute, and the rival to beat.
* `v4`: the plugin, started with its worker agent.

Same prompt, fresh folder, random order, 2 repeats, Claude Haiku 5.5, 600 seconds per run. `efficient` runs once per task, because `trimmed` is the stronger rival.

Equal rules for every arm: background commands and web tools are off. Runs with other people's code cannot read another copy of it, the benchmark's data or personal folders. A run that looks for the answer counts as failed, and so does a run without a final result event. A run during which the computer slept is repeated.

## Measures

Primary: tokens per passed task on everything except web forms, `none` against `v4`. Tokens are everything the model was sent and wrote. Failed runs count towards the amount spent.

Second: listed cost per passed task, same tasks.

Interval: 95% bootstrap over whole tasks with their repeats. A second interval resamples related groups, because the rollouts share one template.

Win: both intervals for tokens stay above 25%, the interval for cost stays above zero, `v4` also beats `trimmed` on tokens with an interval above zero, and `v4` passes at most 3 runs fewer than `none`.

Also reported, whatever they show: the web forms; every family on its own; the saving when every task counts the same; requests, output tokens and seconds.

## Which part does the work

The full plugin with one part taken out, compared with the full plugin on the same tasks:

* `v4-worker` (the plugin in a normal session) and `v4-rules`: on all tasks except forms, once.
* `v4-code` (without `turbo-find` and `turbo-edit`): issue, exercise and everyday, twice.
* `v4-test`, `v4-watch`, `v4-form`: repair, deploy and forms, twice.

A part is called useful only if its interval stays above zero.

## Second model

Claude Sonnet 5.6, `none` against `v4`, all tasks except forms, once each. Secondary.

## One look

If the plugin changes after a final run, that run is spent and new tasks are needed. Spend cap for version 4: $30 at list price.
