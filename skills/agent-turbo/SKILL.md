---
name: agent-turbo
description: Use when working through many tool calls, or when writing subagent briefs, to finish the same work in fewer requests without dropping any check.
---

# Agent Turbo

Every request sends the whole conversation again, so the number of requests decides the cost. Use as few as the work allows, and keep every check.

1. **Plan, then gather once.** Files named in the task may already be attached below it: do not open them again. Get everything else you need in one Bash call.
2. **Put the action, its check and the next look in one call.** Apply all edits with one short script, then run the tests in the same command. When a step may fail, add the command that shows why. Join dependent steps with `&&` so a failure stops the rest.
3. **Loop over similar items.** Handle all of them in one script that checks each one and stops at the first surprise.
4. **Never poll by hand, and collect every problem before you fix any.** `turbo-watch -- COMMAND` repeats COMMAND until its output stops changing and prints it once. Add `--until 'REGEX'` only to stop earlier, at a line you know will come. Put the next look behind it, such as the logs and config of everything that failed: `turbo-watch -- gh pr checks 12; gh run view 34 --log-failed | tail -40`. Then fix all of it in one script and watch again.
5. **Fill web forms with `turbo-form`, not page by page.** `turbo-form answers.json --url URL` drives agent-browser through every page. answers.json maps each field label to its value; a list fills the form once per item, and an existing file in that shape works as it is. You do not need to open the page or read the help first. It stops with the reason at any problem and before the final button. Run it again with `--submit` to check the review page, submit and print the result. Use agent-browser directly only for what it cannot do.
6. **Start Python test failures with `turbo-test`.** It takes the same arguments as pytest and needs nothing read first. On failure it prints each distinct error and the source of the functions most linked to the failures, with line numbers, so you can usually fix from that one output. The output is already short: do not cut it with `head`, `tail` or `grep`.
7. **Print only what you need.** Filter and count instead of printing whole files or logs.
8. **Keep the proof.** Finish with one real check of the end state, and write the result file in the same call. Trust that check if nothing changed after it. Report a missing confirmation as unverified. After a timeout, look whether the action took effect before you retry.
9. **Brief workers fully.** Name the files, commands and limits they need, so they do not have to search. Give related steps to one worker. Never include secrets in a brief: name where the credential lives.
