"""The parts of the form tasks that a model wrote, so that the author of the plugin did not.
name_columns.py DATA_DIR EMPTY_DIR. First six new multi-page forms with example answers (added to forms.json, Sonnet; the first eleven in it are from versions 3 and 4), then a database column name for
every form question, chosen from the list of questions alone (columns.json, Haiku). Both are saved, so the benchmark itself never calls this."""
import json, re, subprocess, sys
from pathlib import Path

import tasks, webforms

OUT = Path(__file__).resolve().parent / "columns.json"
SAY = ("Another company keeps this information in its own database. For each item below, give the column name its developers would plausibly have chosen. They never saw this list or any form, "
       "so do not simply copy the words: use the short names, abbreviations and synonyms that are common in real tables. snake_case, all different. "
       "Answer with only one JSON object from the exact item text to the column name.\n\n")
FORMS = OUT.with_name("forms.json")
WRITE = """Write six web forms that six different real organisations could have on their sites. Every form has three or four pages with four to six questions per page.
Do not use these kinds: job application, library card, patient intake, shipping, event registration, expense claim, rental inquiry, blood or money donation, insurance claim, pet adoption, parking permit, moving home (water or energy account), lost property, waste collection, cake order, driving lessons, repair request, archive request.
Use the wording, the order and the kinds of questions that such organisations really use. Vary them between the forms, also how the person's name and contact details are asked for.

Answer with only a JSON list of six objects: {"key": one lower case word, "title": text, "pages": [{"title": text, "fields": [FIELD, ...]}]}.
FIELD is {"name": short lower case name, unique in the form, "label": the question as shown, "type": "text" | "textarea" | "select" | "radio" | "checkbox"} and:
- select and radio: "options": 2 to 8 texts.
- text and textarea: "samples": four realistic, different, fictional answers in the format the label asks for (email addresses at example.com).
- a text that must be only digits: also "digits": their exact number. Every form has one phone number like this, with "digits": 10.
- one or two questions per form that only apply after an earlier answer on the same page: "when": [name of that select or radio, the option that shows it].
- checkbox is one single box to tick, without options. Every form has one or two.
The first field of every form asks for the name of a person and has the name "full_name". No file uploads, passwords or payment card numbers."""
old = json.loads(FORMS.read_text())
if len(old) < 17:
    r = subprocess.run(["claude", "-p", WRITE, "--model", "claude-sonnet-5-6", "--setting-sources", "", "--strict-mcp-config", "--tools", "", "--output-format", "json"],
                       cwd=sys.argv[2], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    d = json.loads(r.stdout)
    FORMS.write_text(json.dumps(old + json.loads(re.search(r"\[.*\]", d["result"], re.S)[0]), indent=1, ensure_ascii=False) + "\n")
    sys.exit(f"wrote forms.json, listed cost ${d['total_cost_usd']:.3f}. Look at it, then run this again for the column names")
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
            have[name] = [got[x] for x in labels] if name in webforms.PAGES else got      # that repo names no licence, so its questions are not saved
            break
    print(name, len(labels), "ok" if name in have else "FAILED", flush=True)
    OUT.write_text(json.dumps(have, indent=1, ensure_ascii=False) + "\n")
print(f"listed cost ${cost:.3f}")
