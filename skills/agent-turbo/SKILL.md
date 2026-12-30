---
name: agent-turbo
description: Use to hand a well-described coding, data or web form task to the cheap agent-turbo:worker agent, to fill a web form from a JSON or CSV file, or to find the cause of failing Python tests.
---

# Agent Turbo

- **Hand over whole tasks.** Work that needs only the shell and files goes to the `agent-turbo:worker` agent. It starts with a fraction of the context of a general agent, and its reading stays out of this conversation. Give it the task, the files, the check that decides, and the limits. Never put a secret in a brief: say where it is kept.
- **Failing Python tests:** `turbo-test` with the arguments of pytest. It prints each error and the source of the functions most linked to it. Like pytest it runs the project's code, so use it only in a project whose tests the user wants run.
- **Web forms:** `turbo-form DATA --url URL`, without opening the page first. Add `--submit` only when the user wants the form sent. DATA is the JSON or CSV file as it is. It fills every page for every record, sends nothing doubtful, and says how to go on when it stops.
- If the shell does not find them, they are in ${CLAUDE_PLUGIN_ROOT}/bin.
