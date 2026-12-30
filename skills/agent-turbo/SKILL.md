---
name: agent-turbo
description: Use when working through many tool calls, or when writing subagent briefs, to finish the same work in fewer requests without dropping any check.
---

# Agent Turbo

Be efficient: use as few tokens, thoughts and tool calls as you can while still doing the task correctly. Every request sends the whole conversation again. Most tasks need three: look, change and check, report.

1. **Look once.** In one call print what the task names: text and code whole (`head -c 15000`), data and logs only their size and first lines. When a script can already compute the answer or list every problem, run it in that same call.
2. **Find code with `turbo-find NAME WORD...`** instead of grep and reading: the names and rare words of the task. It prints the source that fits best, what that source uses, and the tests that fit.
3. **Change and check in one call.** `turbo-edit` applies exact edits in any number of files, or none if one does not fit. Behind it run the example of the task and the tests of the changed code. An empty SEARCH part makes a new file.
   ```
   turbo-edit <<'END' && python -m pytest -q tests/test_it.py 2>&1 | tail -8
   path/to/file.py
   <<<<<<< SEARCH
   old lines, exact, just enough to find the place
   =======
   new lines
   >>>>>>> REPLACE
   END
   ```
   For data and config files write one script that makes all changes, writes every result file and prints the proof.
4. **Start Python test failures with `turbo-test`** and the arguments of pytest, before reading anything. It prints each error and the source of the functions most linked to the failures.
5. **Wait with `turbo-watch -- STATUS`.** It repeats a status command until its output stops changing, or until a line matches `--until 'REGEX'`, and prints it once. In the same call, start the work before it and collect what you need to know about failures after it.
6. **Fill web forms with `turbo-form DATA --url URL --submit`.** DATA is the JSON or CSV file you were given, as it is (for facts in prose, write a JSON file with one object per record). Do not open the page first. It fills every page for every record, sends nothing doubtful, and says how to go on when it stops.
7. **Keep the proof.** Finish with one real check of the end state, in the same call as the last change, and trust it if nothing changed after it. Report a missing confirmation as unverified. After a timeout, look whether the action took effect before you retry.
8. **Brief workers fully:** the files, commands and limits they need. Give work that needs only a shell and files to the `agent-turbo:worker` agent: it starts with far less context than a general one. Never include secrets in a brief: name where the credential lives.
9. **Report in two or three lines.**
