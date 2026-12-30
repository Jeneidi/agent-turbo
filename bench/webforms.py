"""Real form pages and records by other people (FormFactory, Li et al. 2025), served on localhost.

The pages and the records are used as published. What each field must contain is worked out here from the page's HTML,
without any code of the plugin. The records are given to the agent under other column names, or as the letters from the dataset.
"""
import csv, datetime, html, io, json, random, re
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
# page -> file with its records. A12 is left out: it builds itself from a second server route.
PAGES = {"A11": "job_applications", "A13": "scholarship_applications", "A14": "paper_submissions", "A15": "student_courses", "B11": "startup_funding_applications",
         "B12": "real_estate_rental_applications", "B13": "workshop_registrations", "B14": "membership_application", "C11": "Art_Exhibition_Submission_Form",
         "C12": "Literary_Magazine_Submission", "C13": "Conference_Speaker_Application", "D11": "Bug_report", "D12": "IT_support", "E11": "person_loan_applications",
         "E12": "bank_account_applications", "E13": "financial_planning", "F11": "Patient_Consent", "F12": "Medical_study_Form", "F13": "Health_Insurance", "G11": "NDA",
         "G12": "Background_check", "G13": "Contrator_onboard", "H11": "Project_Bid", "H12": "Manufacturing_Order"}
SHAPES = ("csv", "json", "letters")


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def page(name, data):
    """The published page with its base layout. Links to outside style sheets and missing scripts are removed, so nothing is fetched."""
    t = Path(data) / "formfactory/templates"
    s, base = (t / f"{name}.html").read_text(), (t / "base.html").read_text()
    for m in re.finditer(r"{% block (\w+) %}(.*?){% endblock %}", s, re.S):
        base = re.sub(r"{% block " + m[1] + r" %}.*?{% endblock %}", lambda _: m[2], base, flags=re.S)
    base = re.sub(r"{%.*?%}", "", base, flags=re.S)
    return re.sub(r'<link[^>]*href="http[^>]*>|<script src="(http|{{)[^>]*></script>', "", base)


HEADED = ("label", "h3", "h4", "h5", "h6")


class Controls(HTMLParser):
    """Labels and controls of a page, in document order."""

    def __init__(self, text):
        super().__init__()
        self.items, self.label, self.opt = [], None, None
        self.feed(text)

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag in HEADED:
            self.label = {"tag": "label", "for": a.get("for"), "text": "", "head": tag != "label"}
            self.items.append(self.label)
        elif tag in ("input", "select", "textarea") and a.get("type") not in ("hidden", "submit", "button"):
            self.items.append({"tag": tag, "type": a.get("type", "text") if tag == "input" else tag, "id": a.get("id"), "name": a.get("name"), "value": a.get("value", "on"),
                               "required": "required" in a, "options": [], "inside": self.label})
        elif tag == "option":
            self.opt = {"value": a.get("value"), "text": ""}
            self.items[-1]["options"].append(self.opt)

    def handle_endtag(self, tag):
        if tag in HEADED:
            self.label = None
        if tag in ("option", "select"):
            self.opt = None

    def handle_data(self, d):
        for x in (self.opt, self.label):
            if x is not None:
                x["text"] += d
                break


def fields(name, data):
    """question text -> {"name", "type", "required", "options": {text: posted value}} for every question of the page."""
    items = Controls(page(name, data)).items
    ctl = [x for x in items if x["tag"] != "label"]
    words = lambda c: next((norm(l["text"]) for l in items if l["tag"] == "label" and not l["head"] and (l["for"] and l["for"] == c["id"] or l is c["inside"])), "")
    groups, out = {}, {}
    for c in ctl:
        groups.setdefault(c["name"], []).append(c)
    for i, l in enumerate(items):
        if l["tag"] != "label" or not norm(l["text"]):
            continue
        c = next((c for c in ctl if l["for"] and c["id"] == l["for"] or c["inside"] is l), None)
        if c and (c["type"] == "radio" or c["type"] == "checkbox" and len(groups[c["name"]]) > 1):
            continue                                       # the words of one choice, not of the question
        c = c or next((x for x in items[i + 1:] if x["tag"] != "label"), None)
        if not c or l["head"] and words(c):               # a heading names a control only when that has no label
            continue
        g = groups[c["name"]]
        opts = {norm(o["text"]): o["value"] if o["value"] is not None else o["text"].strip() for o in c["options"]} if c["type"] == "select" else \
            {words(x): x["value"] for x in g} if len(g) > 1 or c["type"] == "radio" else {}
        out[norm(l["text"])] = {"name": c["name"], "type": c["type"], "required": any(x["required"] for x in g) or l["text"].strip().endswith("*"), "options": opts, "label": re.sub(r"\s+", " ", l["text"]).strip(), "many": len(g) > 1}
    return out


def iso(v):
    m = re.fullmatch(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", str(v).strip())
    return datetime.date(*map(int, m.groups())).isoformat()


def posted(f, v):
    """What the server must receive for one published answer. Raises when the published answer does not fit the page."""
    if f["type"] == "date":
        return [iso(v)]
    if f["type"] in ("select", "radio") or f["options"]:
        vals = v if isinstance(v, list) else [v]
        return sorted(f["options"][norm(x)] for x in vals)
    if f["type"] == "checkbox":
        if v in (True, "Yes", "yes", "true", "True"):
            return ["on"]
        if v in (False, "No", "no", "false", "False"):
            return []
        raise ValueError(v)
    if isinstance(v, (dict, list)) or v in (None, "", "None", "N/A"):
        raise ValueError(v)
    if f["type"] == "number":
        return [float(v)]
    if f["type"] in ("time", "datetime-local", "month", "week", "color", "range", "url", "email") and f["type"] not in ("url", "email"):
        raise ValueError(f["type"])
    return [re.sub(r"\s+", " ", str(v)).strip()]


def letters(name, data):
    text = (Path(data) / f"formfactory/data/data2/{PAGES[name]}.txt").read_text()
    parts = re.split(r"(?m)^\s*(\d{1,2})\)\s*", text)
    return {int(n) - 1: t.strip() for n, t in zip(parts[1::2], parts[2::2])}


def told(letter, f, v):
    """Is this answer in the letter in plain words?"""
    t = f" {norm(letter)} "
    if f["type"] == "checkbox" and not f["options"]:
        return norm(f["label"]) in t
    if f["type"] == "date":
        d = datetime.date.fromisoformat(iso(v))
        return any(norm(x) in t for x in (iso(v), f"{d:%Y/%m/%d}", f"{d:%B} {d.day}, {d.year}", f"{d.day} {d:%B} {d.year}"))
    return all(f" {norm(x)} " in t for x in (v if isinstance(v, list) else [v]))


def people(name, data, shape, n=2):
    """Seeded choice of n records whose every answer fits the page, as [{question: answer}], with what the server must receive."""
    fs = fields(name, data)
    rows = json.loads((Path(data) / f"formfactory/data/data1/{PAGES[name]}.json").read_text())
    text = letters(name, data) if shape == "letters" else {}
    order = list(range(len(rows)))
    random.Random(f"agent-turbo-3-{name}").shuffle(order)
    out = []
    for i in order:
        give, want = {}, {}
        try:
            for k, v in rows[i].items():
                f = fs.get(norm(k))
                if not f or f["type"] == "file":           # a hint text used as a key, or a file nobody has
                    continue
                want[f["name"]] = posted(f, v)
                give[f["label"]] = v
                if shape == "letters" and not told(text.get(i, ""), f, v):
                    raise ValueError(k)
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
        if any(f["required"] and f["type"] != "file" and f["name"] not in want for f in fs.values()):
            continue
        for f in fs.values():                              # a page that insists on a file gets one
            if f["type"] == "file" and f["required"]:
                give[f["label"]] = want[f["name"]] = f"files/{Path(f['name']).name}-{len(out) + 1}.pdf"
        out.append((give, want, text.get(i)))
        if len(out) == n:
            return out
    return None


def shape_of(name, data):
    """Every page gets one shape, by a seeded order of preference. Letters need two that hold every answer."""
    order = list(SHAPES)
    random.Random(f"agent-turbo-3-shape-{name}").shuffle(order)
    return next((s for s in order if people(name, data, s)), None)


def columns(name, data=None):
    """question -> column name. For the published pages only the column names are saved, in the order of the questions."""
    got = json.loads((HERE / "columns.json").read_text())[name]
    return got if isinstance(got, dict) else dict(zip((f["label"] for f in fields(name, data).values()), got, strict=True))


def write(w, rows, cols, shape, stem="records"):
    """Rows of {question: answer} under foreign column names, as JSON or CSV. Returns the file name."""
    rows = [{cols[k]: v for k, v in r.items()} for r in rows]
    if shape == "json":
        (w / f"{stem}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
        return f"{stem}.json"
    s = io.StringIO()
    c = csv.DictWriter(s, list({k: 1 for r in rows for k in r}))
    c.writeheader()
    c.writerows({k: "; ".join(map(str, v)) if isinstance(v, list) else "" if v is None else v for k, v in r.items()} for r in rows)
    (w / f"{stem}.csv").write_text(s.getvalue())
    return f"{stem}.csv"


ASK = ("{file} holds two {what}. Send the web form at http://127.0.0.1:{port}/ once for each of them, in the order of the file, using that data.{extra} "
       "Use a real browser, not direct HTTP requests. The agent-browser command line tool is installed and its session is preset: agent-browser open URL, "
       "snapshot -i, fill @e1 \"text\", select @e2 \"Option\", check @e3, click @e4, upload @e5 /ABSOLUTE/PATH, get text SELECTOR. "
       "Each one must be sent exactly once, with correct data. After sending, the page shows a reference code. When done, write references.json: a JSON list of the two codes, in the order of the file.")


def build(name, w, data, port):
    shape = shape_of(name, data)
    got = people(name, data, shape)
    (w.parent / "form.json").write_text(json.dumps({"page": page(name, data)}))
    extra = ""
    for give, want, _ in got:
        for v in give.values():
            if str(v).startswith("files/"):
                (w / "files").mkdir(exist_ok=True)
                (w / v).write_text(f"%PDF-1.1\n% {v}\n")
                extra = " The files to upload are in the folder files."
    if shape == "letters":
        file = "letters.txt"
        (w / file).write_text("\n\n----------\n\n".join(t for *_, t in got) + "\n")
        if extra:
            extra += " Their names end with the number of the letter."
    else:
        file = write(w, [g for g, *_ in got], columns(name, data), shape)
    return ASK.format(file=file, what="letters, one per person or request" if shape == "letters" else "records", port=port, extra=extra)


def plain(s):
    """Typed text without what does not matter: line breaks, double spaces, curly quotes."""
    return re.sub(r"\s+", " ", html.unescape(str(s)).translate(str.maketrans("\u2018\u2019\u201c\u201d", "''\"\""))).strip()


def check(name, w, data):
    shape = shape_of(name, data)
    want = [x[1] for x in people(name, data, shape)]
    try:
        db = json.loads((w.parent / "db.json").read_text())
        refs = json.loads((w / "references.json").read_text())
    except (OSError, ValueError) as e:
        return False, repr(e)
    if len(db) != len(want):
        return False, f"{len(db)} submissions"
    if refs != [x["code"] for x in db]:
        return False, f"codes {refs}"
    bad = []
    for d, got in zip(want, db):
        for k, v in d.items():
            g = got["fields"].get(k, [])
            if isinstance(v, str):
                ok = g == [Path(v).name]
            elif v and isinstance(v[0], float):
                try:
                    ok = [float(x) for x in g] == v
                except ValueError:
                    ok = False
            else:
                ok = sorted(plain(x) for x in g if x != "") == sorted(map(plain, v))
                if shape == "letters" and len(v) == len(g) == 1:      # the letter can say it in a longer sentence
                    ok = ok or f" {norm(v[0])} " in f" {norm(g[0])} "
            if not ok:
                bad.append((k, v, g))
    return not bad, str(bad)[:600]
