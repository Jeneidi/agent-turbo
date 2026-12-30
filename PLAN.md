# Benchmark plan, version 3

Written and committed together with the plugin, before the final tasks existed.

## Question

Does Agent Turbo 3 let Claude Code finish the same work for fewer tokens, without passing fewer tasks?

## Why there is a new plan

Version 2 reported 56% fewer tokens. A review showed that this number leaned on the benchmark, so it is withdrawn:

* The form data used the exact words of the form's labels. The form helper only worked with such data. All forms came from one generator.
* The helper silently left out an answer that matched no question. It now stops and asks.
* The hook that attached files skipped Read deny rules. A hook cannot see every permission rule, so it was removed. So were the output diffs, which saved 0.1% on past sessions.

Reading the version 2 final runs to fix these points spent that final set. Its tasks are development tasks now. Version 3 needs new ones.

## Tasks

Development: `SPLIT["dev"]` in `bench/tasks.py`. It holds the earlier final sets. Used freely for tuning.

Final: made after this commit, by these rules, and the plugin is not touched again.

| Family | New final tasks | Pass check |
| --- | --- | --- |
| webform (10) | Form pages and records by other people (FormFactory, arXiv 2506.01520), none opened during development. A seeded draw of 10 from the 13 usable pages (A11, B11, B12, B14, C11, C12, C13, D11, E13, F13, G12, H11, H12) | What the server received equals the published record, and the reference codes |
| wizard (5) | Multi-page forms of five new kinds. A model that never hears of the plugin writes the forms | What the server received equals the record, and the codes |
| logs (10) | Questions about ten public log or data files that no earlier task used | Exact computed answers |
| repair (10) | Two seeded one-operator bugs in each of ten packages that no earlier task used | The package's own full test suite, restored from the original |
| ops (10) | 5 rollouts with new kinds of faults, 5 config clean-ups with 5 different new policies | Final state and report |

Form data comes as a CSV or JSON file with foreign column names, or as the letters that FormFactory publishes with its records. A model that saw only the list of questions, and no form, chose the column names. A seeded draw picks the shape for each page.

`bench/oracle.py` must show that every final task is solvable and that an untouched workspace fails, before any model runs on it. A task that fails this is replaced by the same rule. No task is replaced after a model has run on it.

## Arms

* `none`: no plugin.
* `efficient`: one line at session start: be efficient, use few tokens and tool calls. The best simple rival.
* `v2`: the version that was withdrawn.
* `v3`: this version.

Same prompt, same tools, fresh folder, random order, 2 repeats, Claude Haiku 5.5, 300 seconds per run.

Equal rules for every arm, as before: background commands and web tools are off; repair runs cannot read another copy of the package; a run that looks for the answer (another package copy, the server's records, the rollout tool's own files) counts as failed; a run without a final result event counts as failed; a run during which the computer slept is repeated.

## Measures

Primary: tokens per passed task, `none` against `v3`. Tokens are everything the model was sent and wrote: input, cache writes, cache reads and output. Failed runs count towards the amount spent.

Interval: 95% bootstrap over whole tasks with their repeats. A second interval resamples related groups, because the wizard, rollout and policy tasks share code.

Win: both intervals stay above 20%, and `v3` passes at most 2 runs fewer than `none` out of 90.

Also reported, whatever they show: listed cost, requests, output tokens and seconds; the saving when every task counts the same; the saving without forms; pass counts per family; `v3` against `efficient` and `v2`.

## Which part does the work

The full plugin with one part taken out, 2 repeats, compared with the full plugin on the same tasks:

* `v3-form`, `v3-test`, `v3-watch`: without that helper and its rule, on the form, repair and rollout tasks.
* `v3-rules`: without the general rules, on all tasks.

No part is credited unless its interval stays above zero.

## Second model

Claude Sonnet 5.6, `none` against `v3`, the final tasks once each. Secondary.

## One look

If the plugin changes after a final run, that run is spent and new tasks are needed. Spend cap: $30 at list price for all of version 3.
