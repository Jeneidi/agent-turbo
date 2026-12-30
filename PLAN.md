# Benchmark plan, version 5

Written and committed together with the plugin, before the final tasks were added or any of their text was read. Nothing in the plugin changes after this commit.

## Question

Does Agent Turbo 5 let Claude Code finish ordinary shell-and-files work for fewer tokens and at a lower cost, without passing fewer tasks? And is it better than what a user can type by hand?

## Why there is a new plan

Version 4 reported 64% fewer tokens than plain Claude Code and 34% fewer than a setup by hand. That rival was too weak: it kept Claude Code's long system prompt. On the development tasks a one paragraph system prompt with the same four tools used about as many tokens as version 4 (6% apart, range -29% to 31%) and cost less. So most of version 4 was not worth having.

Two causes came out of the requests themselves:

* Even in a lean session, the description of the `Bash` tool carries about 2,000 tokens of commit and pull request instructions, and `Read`, `Edit` and `Write` add about 1,800. Every request sends them again. Claude Code has a documented setting that removes the git part.
* The long rules of version 4, and longer ones that I tried for version 5, made the model write and read more, not less.

Version 5 is therefore smaller: a worker with one short prompt and only the shell, started without the git instructions, plus `turbo-test` and `turbo-form`. The hook, the rules in every session, `turbo-find`, `turbo-edit` and `turbo-watch` are gone.

The plugin changed, so the final tasks of version 4 are spent. None is used again.

## Tasks

Development: `SPLIT["dev"]` in `bench/tasks.py`, with all spent final sets. Used freely.

Final, added after this commit by these rules:

| Family | Tasks | Where they come from | Pass check |
| --- | --- | --- | --- |
| issue | 20 | GitHub issues in 20 projects that no earlier task used, from SWE-rebench. Drawn by script in a seeded order, one per project: permissive licence, 2020 or later, rated by the dataset as clear and well tested, ready-made packages for this machine, and the published fix turns the failing tests green here. The first 20 that pass the script. Only their ids have been seen | The project's own later tests, hidden from the agent |
| exercise | 8 | Exercism as collected for the Aider benchmark. Seeded draw from the 24 that no earlier task used | The published tests |
| repair | 6 | Two seeded one-operator bugs in each of six new packages: the first six that work of jsonpointer, wcwidth, textdistance, dacite, isodate, humanize, natsort, blinker, packaging, python-dotenv | The package's own tests |
| logs | 5 | Questions about five public data files that no earlier task used | Exact computed answers |
| deploy | 3 | Simulated rollouts, new seeds | Final state and report |
| forms, apart | 6 | New multi-page forms written by a model that never hears of the plugin | What the server received |

`bench/oracle.py` must show that every final task is solvable and that an untouched folder fails, before a model runs on it. A task that fails this is replaced by the next one of the same rule. After a model has run on a task it is not replaced and its grading is not changed.

Amended when the final tasks were built, before a model ran on any of them: the ten packages named for `repair` could not be used. Their own tests need packages that the test environment does not have, or `packaging` itself is installed there. A second list was tried in the same way (boltons, h11, hpack, colorama, intervaltree, tomli-w, unidiff, munch, pathvalidate, rfc3986, smmap, parsedatetime, cerberus, docopt-ng, editables) and gave colorama, unidiff, munch, smmap, parsedatetime and editables.

## Setups

* `none`: Claude Code as it is.
* `short`: by hand, the usual way: the first paragraph of the worker as `--system-prompt`, and four tools. This is the rival to beat.
* `v5`: the plugin, started as the README says.
* `strip`: everything in version 5 except the plugin: the same paragraph, only the shell, no git instructions. I expect it to be close to version 5 except on bug repair and forms. It shows what the setup does and what the helpers do.
* `v4`: the version before.

Same prompt, fresh folder, all setups mixed in one random order, Claude Haiku 5.5, 600 seconds per run. Two runs per task, one for `v4`. Forms: one run per task, without `v4`.

Equal rules for every setup: background commands and web tools are off. Runs with other people's code cannot read another copy of it, the benchmark's data or personal folders. A run that looks for the answer counts as failed, and so does a run without a final result event. A run during which the computer slept is repeated.

## Measures

Primary: tokens per passed task on everything except web forms, `none` against `v5`. Tokens are everything the model was sent and wrote. Failed runs count towards the amount spent.

Second: the same against `short`, and the listed cost against both.

Interval: 95% bootstrap over whole tasks with their repeats, and a second one over related groups, because the rollouts share one template.

Win: both intervals for tokens stay above 25% against `none` and above 10% against `short`, the interval for cost against `none` stays above zero, and `v5` passes at most 3 runs fewer than `none` and than `short`.

Also reported, whatever they show: the cost against `short`, `strip`, every family on its own, the coding tasks alone, web forms, and the saving when every task counts the same.

## Second model

Claude Sonnet 5.6 on the 20 issues, `none`, `short` and `v5`, once each. Secondary.

## One look

If the plugin changes after a final run, that run is spent and new tasks are needed. Spend cap for version 5: $12 at list price, all runs together.

## Added after the final test

Version 5.0.1 changes only the helpers, after a review: `turbo-form` refuses two columns with the same name, stops when the page still shows the same form after the final button, and shows control characters instead of printing them. `turbo-test` does the last one too. The worker, its prompt and the start command are the ones that were tested. The final numbers are those of version 5.0.0 and nothing here was chosen with them.

Two checks on development tasks, written down before they run. They decide nothing about the plugin:

* `installed`: the plugin is installed and Claude Code is started as usual, against `none`. The first 8 issues, 4 exercises, 4 repairs and 4 data files of `SPLIT["dev"]`, one run each. Does Claude hand work to the worker by itself, and is anything saved?
* The first 6 multi-page forms of `SPLIT["dev"]` with 5.0.1, one run each. All must still pass.

What came out, all rows in `bench/results/installed.jsonl` and `dev-forms.jsonl`:

* It became 22 tasks, not 20, because the filter matches the start of a name and so took both versions of three packages. The worker was called 0 times in 22 runs. 19 of 22 passed both ways. Tokens 17% lower, range -11% to 40%: not proven.
* 5 of the 6 forms passed. The failed one was typed by hand by the worker, with a wrong digit. The worker used `turbo-form` only once, so a second round added "Use turbo-form for it." to the task: 6 of 6 passed, 4 with the tool.
* Because that left the tool nearly untested, `bench/form_check.py` runs it on all 18 development forms without a model. It found that a button on the lower edge of the window was not pressed, in version 5.0.0 too (16 of 18). 5.0.1 scrolls to the button first (18 of 18).

A fourth review of the code, before 5.0.1 was published, led to these changes:

* Two sentences of the worker's prompt changed for safety: run a project's tests only where the task has you run them, and send a form only when the task says so. The wording for forms was picked from three on six development forms, two runs each: 9 of 12 runs used `turbo-form`, against 6 with the old wording and 0 with the first try. The main numbers were not measured again with it.
* A fifth review closed the Keychain to the runs too, so they sign in with a token now. No model has run with that last rule yet: only a wrong token was tried, and it was refused as it should be.
* The web forms were measured again on the six final forms with this prompt, three runs per form and setup, all in the closed sandbox (`bench/results/forms.jsonl`). It was written down here after the runs. The reason was that the saving of 49% against `strip`, from one run per form, did not repeat in a first look at six runs. Result: -2% (-16% to 11%). The old claim is withdrawn.
