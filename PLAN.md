# Benchmark plan

Written and committed before any run on the final tasks.

## Question

Does Agent Turbo 2 let Claude Code finish the same work for fewer tokens, without passing fewer tasks?

## Starting point

The version 1 README claimed 2.5 to 3 times more work per token from one session before and one session after. The original logs were looked for on 2026-12-29 and are gone: the oldest session log on the machine is from November 2026, the sessions were from July. That claim stays withdrawn. On the development tasks version 1 (four rules, no tools) saved nothing against no plugin: 361,693 against 322,508 tokens per passed task.

## Tasks

Four families, each with a check that needs no judgement.

| Family | Work | Pass check |
| --- | --- | --- |
| repair | Two seeded one-operator bugs in a real open source Python package | The package's own full test suite, restored from the original |
| logs | Four or five questions about a real public log (Loghub samples) | Exact computed answers |
| forms | Submit a multi-page web form on localhost for two people, in a real browser | The server's records and the confirmation codes |
| ops | Watch a simulated rollout and repair two crashes, or bring 18 configs in line with a policy | Final state and report |

* Development: 15 tasks (`tasks.ids("dev")`). Used freely for tuning.
* Final: 40 tasks, 10 per family (`tasks.ids("final")`). Other packages, other logs, other form types, other crash causes, other seeds. No model has been run on them. `bench/oracle.py` proved that each is solvable and that the untouched workspace fails.

## Arms

`none` (no plugin), `efficient` (one line at session start: be efficient, use few tokens and tool calls), `v1` (the plugin on main), `v2` (this branch). Same prompt, same tools, fresh folder, random order, 3 repeats, Claude Haiku 5.5, 300 seconds per run.

Equal rules for every arm:

* Background commands and web tools are off. Headless mode kills background commands when the model stops, which failed runs unfairly in development.
* Repair runs cannot read another copy of the package (macOS sandbox). A run that looks for one, or that reads the rollout tool's own files, counts as failed. In development 4 runs, in 3 arms, had copied the answer from a clean copy before this rule.
* A run during which the computer slept is dropped and repeated.

## Measures

Primary: tokens per passed task, `none` against `v2`. Tokens are everything the model was sent and wrote: input, cache writes, cache reads and output. The amount spent on failed runs counts too.

Also reported: listed cost, requests, output tokens and seconds per passed task, pass rates, and `v2` against `v1` and `efficient`.

Interval: 95% bootstrap that resamples whole tasks with all their repeats.

Win: the interval for the saving against `none` stays above 20%, and `v2` passes at least as many runs as `none`, or at most 2 of 120 fewer.

Second model, secondary: Claude Sonnet 5.6, `none` against `v2`, the same 40 tasks once each.

One look: if the plugin changes after the final run, that run is spent and new tasks are needed.

Spend cap: $30 at list price for everything.

## After the final run (2026-12-29)

The final run is reported as it came out. The plugin was not changed after it.

Reading the failed runs showed two mistakes in the benchmark itself, which hit all arms:

* The random form records contain impossible dates (a return before the departure in both expense tasks, birth dates in the future in the clinic tasks). Some runs stopped before submitting and asked, which is sensible, but counts as failed. All 7 failed `v2` form runs are of this kind.
* The Hadoop question about distinct `attempt_` ids has two fair readings, 14 or 15.

Follow-up, written before running it: 10 new form tasks (`tasks.ids("followup")`), the same five form types with new records and dates that make sense, `none` against `v2`, 3 repeats, same model and same frozen plugin. It answers one question: does `v2` pass forms as often as no plugin when the data is sound? It does not replace the headline number.
