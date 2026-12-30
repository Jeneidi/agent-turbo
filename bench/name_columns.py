"""Give every form question a database column name, chosen by a model that sees only the list of questions.
name_columns.py DATA_DIR EMPTY_DIR. Saved in columns.json, so the benchmark itself never calls this."""
import json, re, subprocess, sys
from pathlib import Path

import tasks, webforms

OUT = Path(__file__).resolve().parent / "columns.json"
SAY = ("Another company keeps this information in its own database. For each item below, give the column name its developers would plausibly have chosen. They never saw this list or any form, "
       "so do not simply copy the words: use the short names, abbreviations and synonyms that are common in real tables. snake_case, all different. "
       "Answer with only one JSON object from the exact item text to the column name.\n\n")
have, cost = json.loads(OUT.read_text()) if OUT.exists() else {}, 0
lists = {n: [f["label"] for f in webforms.fields(n, sys.argv[1]).values()] for n in webforms.PAGES}
lists.update({n: [f["label"] for p in tasks.form_def(n)["pages"] for f in p["fields"]] for n in tasks.FORM})
for name, labels in lists.items():
    if name in have or not labels:
        continue
    for _ in range(4):
        r = subprocess.run(["claude", "-p", SAY + json.dumps(labels, ensure_ascii=False, indent=0), "--model", "claude-haiku-5-5", "--setting-sources", "", "--strict-mcp-config", "--tools", "", "--output-format", "json"],
                           cwd=sys.argv[2], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        d = json.loads(r.stdout)
        cost += d["total_cost_usd"]
        m = re.search(r"\{.*\}", d["result"], re.S)
        got = json.loads(m[0]) if m else {}
        if set(got) == set(labels) and len(set(got.values())) == len(labels):
            have[name] = got
            break
    print(name, len(labels), "ok" if name in have else "FAILED", flush=True)
    OUT.write_text(json.dumps(have, indent=1, ensure_ascii=False) + "\n")
print(f"listed cost ${cost:.3f}")
