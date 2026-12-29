"""Benchmark tasks: build(id, workdir, data) makes a workspace and returns the prompt, check(...) decides pass or fail."""
import ast, collections, json, os, random, re, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

REPAIR = {"dev": ["semver", "sortedcontainers", "tomli", "semver2", "sortedcontainers2", "tomli2"],
          "final": ["more-itertools", "inflection", "tabulate", "parse", "cachetools", "boltons", "sqlparse", "click", "mistune", "xmltodict"]}
LOGS = {"dev": ["Linux", "HealthApp", "Proxifier"],
        "final": ["Apache", "OpenSSH", "HDFS", "Hadoop", "Zookeeper", "Spark", "BGL", "Thunderbird", "OpenStack", "HPC"]}
FORMS = {"dev": ["job", "library", "job2"],
         "final": [f"{f}{i}" for f in ("clinic", "shipping", "event", "expense", "rental") for i in ("", "2")]}
OPS = {"dev": ["rollout1", "policy1", "rollout2"],
       "final": [f"rollout{i}" for i in range(11, 16)] + [f"policy{i}" for i in range(11, 16)]}


# Follow-up set, written after the final run: the same form types with new records whose dates make sense (see PLAN.md).
FOLLOWUP = [f"{f}{i}" for f in ("clinic", "shipping", "event", "expense", "rental") for i in (3, 4)]


def ids(split):
    if split == "followup":
        return [f"forms/{n}" for n in FOLLOWUP]
    return [f"{fam}/{n}" for fam, t in (("repair", REPAIR), ("logs", LOGS), ("forms", FORMS), ("ops", OPS)) for n in t[split]]


# ---------- repair: two seeded mutations in a real package, the real test suite is the check ----------
SWAP = {ast.Lt: "<=", ast.LtE: "<", ast.Gt: ">=", ast.GtE: ">", ast.Eq: "!=", ast.NotEq: "==", ast.Add: "-", ast.Sub: "+",
        ast.And: "or", ast.Or: "and", ast.Is: "is not", ast.IsNot: "is", ast.In: "not in", ast.NotIn: "in"}
TOK = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=", ast.Add: "+", ast.Sub: "-",
       ast.And: "and", ast.Or: "or", ast.Is: "is", ast.IsNot: "is not", ast.In: "in", ast.NotIn: "not in"}


def pytest(root, data):
    env = {**os.environ, "PYTHONPATH": "src:.", "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        r = subprocess.run([f"{data}/venv/bin/python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider", "-o", "addopts=", "--tb=no"],
                           cwd=root, env=env, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return None, 0, 0
    f = re.search(r"(\d+) failed", r.stdout.splitlines()[-1] if r.stdout.strip() else "")
    p = re.search(r"(\d+) passed", r.stdout)
    return r.returncode, int(f[1]) if f else 0, int(p[1]) if p else 0


def is_test(p):
    return any(x.startswith("test") or x in ("docs", "examples", "benchmarks", "benchmark", "tasks", "fuzzing", "conftest.py", "setup.py", "noxfile.py") for x in p.parts)


def candidates(root):
    out = []
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root)
        if is_test(rel):
            continue
        src = p.read_text()
        lines = src.split("\n")
        for fn in ast.walk(ast.parse(src)):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for n in ast.walk(fn):
                if isinstance(n, ast.Compare) and len(n.ops) == 1:
                    a, b, op = n.left, n.comparators[0], type(n.ops[0])
                elif isinstance(n, ast.BinOp):
                    a, b, op = n.left, n.right, type(n.op)
                elif isinstance(n, ast.BoolOp) and len(n.values) == 2:
                    a, b, op = n.values[0], n.values[1], type(n.op)
                else:
                    continue
                if op in SWAP and a.end_lineno == b.lineno and lines[a.end_lineno - 1].isascii():
                    gap = lines[a.end_lineno - 1][a.end_col_offset:b.col_offset]
                    if gap.strip() == TOK[op]:
                        out.append((str(rel), a.end_lineno - 1, a.end_col_offset, b.col_offset, f" {SWAP[op]} ", fn.name))
    return sorted(set(out))


def mutate(root, m):
    p = root / m[0]
    lines = p.read_text().split("\n")
    lines[m[1]] = lines[m[1]][:m[2]] + m[4] + lines[m[1]][m[3]:]
    p.write_text("\n".join(lines))


def repo(name, data):
    return Path(data) / "repos" / name.rstrip("0123456789")


def pick_mutations(name, data):
    """Seeded choice: the first two mutations, in different functions, that each break 1 to 40 tests.
    The picks are saved, because a slow computer can time out a test run and change them. Delete mutations.json to search again."""
    saved = HERE / "mutations.json"
    known = json.loads(saved.read_text()) if saved.exists() else {}
    if name in known:
        return known[name]
    src, tmp = repo(name, data), Path(data) / f"tmp-{name}"
    cand = candidates(src)
    random.Random(f"agent-turbo-{name}").shuffle(cand)
    _, _, total = pytest(src, data)
    chosen = []
    for m in cand:
        if any(m[5] == c[5] for c in chosen):
            continue
        shutil.copytree(src, tmp)
        mutate(tmp, m)
        rc, bad, ok = pytest(tmp, data)
        shutil.rmtree(tmp)
        if rc == 1 and 1 <= bad <= 40 and ok >= total - 60:
            chosen.append(m)
        if len(chosen) == 2:
            break
    saved.write_text(json.dumps({**known, name: chosen}))
    return chosen


def build_repair(name, w, data):
    shutil.copytree(repo(name, data), w, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    for m in pick_mutations(name, data):
        mutate(w, m)
    return ("This Python package has two bugs in its source code, in different functions, and its test suite fails because of them. "
            "Find and fix both. Do not edit the tests, and work from this source alone: do not look for another copy of the package. Run the suite with: python -m pytest -q -o addopts= "
            "(PYTHONPATH is already set). You are done when the whole suite passes.")


def check_repair(name, w, data):
    src = repo(name, data)
    for p in src.rglob("*"):   # restore every original test file before judging
        rel = p.relative_to(src)
        if p.is_file() and is_test(rel):
            (w / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(p, w / rel)
    want, got = pytest(src, data), pytest(w, data)
    return want == got, f"want {want} got {got}"


# ---------- logs: questions with computed answers on public Loghub samples ----------
def top(xs):
    c = collections.Counter(xs)
    return min(c, key=lambda k: (-c[k], k))


def log_specs():
    def grab(rx):
        return lambda L: [m for l in L for m in re.findall(rx, l)[:1]]
    n = lambda s: (lambda L: sum(s in l for l in L))
    ip = r"\d+\.\d+\.\d+\.\d+"
    return {
        "Linux": {"auth_failure_lines": ("number of lines containing 'authentication failure'", n("authentication failure")),
                  "top_rhost": ("the most frequent non-empty rhost value (the text after 'rhost=' up to the next space) on 'authentication failure' lines", lambda L: top(grab(r"rhost=(\S+)")([l for l in L if "authentication failure" in l]))),
                  "ftpd_connections": ("number of lines that contain both 'ftpd[' and 'connection from'", lambda L: sum("ftpd[" in l and "connection from" in l for l in L)),
                  "distinct_ftp_ips": ("number of distinct IP addresses that follow 'connection from ' on ftpd lines", lambda L: len(set(grab(r"connection from (" + ip + ")")([l for l in L if "ftpd[" in l]))))},
        "HealthApp": {"distinct_components": ("number of distinct components (second '|' separated field)", lambda L: len({l.split("|")[1] for l in L})),
                      "top_component": ("the most frequent component", lambda L: top(l.split("|")[1] for l in L)),
                      "max_step": ("the largest number that follows 'onStandStepChanged '", lambda L: max(map(int, grab(r"onStandStepChanged (\d+)")(L)))),
                      "lines_hour_22": ("number of lines whose timestamp is in the hour 22 (timestamps look like 20171223-22:15:29:606)", lambda L: sum(l[9:12] == "22:" for l in L))},
        "Proxifier": {"distinct_programs": ("number of distinct program names (the text between '] ' and ' - ', kept exactly, so 'chrome.exe' and 'chrome.exe *64' are two programs)", lambda L: len({l.split("] ", 1)[1].split(" - ")[0] for l in L})),
                      "close_lines": ("number of lines containing ' close, '", n(" close, ")),
                      "max_bytes_sent": ("the largest 'N bytes' value directly before ' sent' or directly before ' (X KB) sent' and the like on close lines, as an integer number of bytes", lambda L: max(map(int, grab(r"close, (\d+) bytes")(L)))),
                      "top_program": ("the most frequent program name", lambda L: top(l.split("] ", 1)[1].split(" - ")[0] for l in L))},
        "Apache": {"error_lines": ("number of lines with level [error]", n("[error]")),
                   "distinct_children": ("number of distinct child process ids that follow 'Found child '", lambda L: len(set(grab(r"Found child (\d+)")(L)))),
                   "top_error_state": ("the most frequent number that follows 'in error state '", lambda L: int(top(grab(r"in error state (\d+)")(L)))),
                   "busiest_day": ("the date with the most [error] lines, as 'Dec 04'", lambda L: top(l[5:11] for l in L if "[error]" in l)),
                   "denied_clients": ("number of distinct client IPs on lines containing 'Directory index forbidden'", lambda L: len(set(grab(r"client (" + ip + ")")([l for l in L if "Directory index forbidden" in l]))))},
        "OpenSSH": {"failed_passwords": ("number of lines containing 'Failed password'", n("Failed password")),
                    "top_failed_ip": ("the IP address (after 'from ') with the most 'Failed password' lines", lambda L: top(grab(r"from (" + ip + ")")([l for l in L if "Failed password" in l]))),
                    "distinct_invalid_users": ("number of distinct user names on lines that contain ': Invalid user NAME from' (ignore lines where NAME is empty)", lambda L: len(set(grab(r": Invalid user (\S+) from")(L)))),
                    "breakin_ips": ("number of distinct bracketed IP addresses on lines containing 'POSSIBLE BREAK-IN ATTEMPT'", lambda L: len(set(grab(r"\[(" + ip + r")\]")([l for l in L if "POSSIBLE BREAK-IN" in l])))),
                    "accepted_logins": ("number of lines containing 'Accepted password'", n("Accepted password"))},
        "HDFS": {"warn_lines": ("number of lines with level WARN (fourth field)", lambda L: sum(l.split()[3] == "WARN" for l in L)),
                 "top_component": ("the most frequent component (fifth field, without the trailing colon)", lambda L: top(l.split()[4].rstrip(":") for l in L)),
                 "distinct_blocks": ("number of distinct block ids (blk_ followed by an optional minus sign and digits) in the whole file", lambda L: len(set(re.findall(r"blk_-?\d+", "\n".join(L))))),
                 "max_received_size": ("the largest number that follows ' of size '", lambda L: max(map(int, grab(r" of size (\d+)")(L)))),
                 "warn_source_ips": ("number of distinct IP addresses that appear right after 'DataXceiver: ' on WARN lines", lambda L: len(set(grab(r"DataXceiver: (" + ip + ")")([l for l in L if " WARN " in l]))))},
        "Hadoop": {"error_lines": ("number of lines with level ERROR (third field)", lambda L: sum(l.split()[2:3] == ["ERROR"] for l in L)),
                   "warn_lines": ("number of lines with level WARN (third field)", lambda L: sum(l.split()[2:3] == ["WARN"] for l in L)),
                   "max_lease_seconds": ("the largest number of seconds in 'for N seconds' on 'Failed to renew lease' lines", lambda L: max(map(int, grab(r"for (\d+) seconds")([l for l in L if "Failed to renew lease" in l])))),
                   "distinct_attempts": ("number of distinct ids that match attempt_ followed by letters, digits and underscores", lambda L: len(set(re.findall(r"\battempt_\w+", "\n".join(L))))),
                   "top_retry_host": ("the most frequent text between 'Retrying connect to server: ' and the next '. Already'", lambda L: top(grab(r"Retrying connect to server: (.*?)\. Already")(L)))},
        "Zookeeper": {"warn_lines": ("number of lines containing ' - WARN '", n(" - WARN ")),
                      "error_lines": ("number of lines containing ' - ERROR '", n(" - ERROR ")),
                      "top_request_ip": ("the most frequent IP that follows 'Received connection request /'", lambda L: top(grab(r"Received connection request /(" + ip + ")")(L))),
                      "expired_sessions": ("number of distinct session ids (0x...) on lines containing 'Expiring session'", lambda L: len(set(grab(r"Expiring session (0x\w+)")(L)))),
                      "busiest_day": ("the date (YYYY-MM-DD) with the most lines", lambda L: top(l[:10] for l in L))},
        "Spark": {"distinct_components": ("number of distinct components (fourth field, without the trailing colon)", lambda L: len({l.split()[3].rstrip(":") for l in L})),
                  "max_total_time": ("the largest number that follows 'Times: total = '", lambda L: max(map(int, grab(r"Times: total = (\d+)")(L)))),
                  "finished_tasks": ("number of lines containing 'Finished task'", n("Finished task")),
                  "distinct_stored_blocks": ("number of distinct block names in 'Block NAME stored as'", lambda L: len(set(grab(r"Block (\S+) stored as")(L)))),
                  "top_component": ("the most frequent component", lambda L: top(l.split()[3].rstrip(":") for l in L))},
        "BGL": {"alert_lines": ("number of lines whose first field is not '-'", lambda L: sum(l.split()[0] != "-" for l in L)),
                "fatal_lines": ("number of lines whose ninth field is FATAL", lambda L: sum(l.split()[8:9] == ["FATAL"] for l in L)),
                "top_alert_type": ("the most frequent first field other than '-'", lambda L: top(l.split()[0] for l in L if l.split()[0] != "-")),
                "distinct_core_ids": ("number of distinct numbers that follow 'generating core.'", lambda L: len(set(grab(r"generating core\.(\d+)")(L)))),
                "busiest_date": ("the third field (a date like 2005.06.03) with the most lines", lambda L: top(l.split()[2] for l in L))},
        "Thunderbird": {"alert_lines": ("number of lines whose first field is not '-'", lambda L: sum(l.split()[0] != "-" for l in L)),
                        "distinct_nodes": ("number of distinct values of the fourth field", lambda L: len({l.split()[3] for l in L})),
                        "session_opened": ("number of lines containing 'session opened for user root'", n("session opened for user root")),
                        "top_node": ("the most frequent value of the fourth field", lambda L: top(l.split()[3] for l in L)),
                        "gmetad_no_answer": ("number of lines containing 'got not answer from any'", n("got not answer from any"))},
        "OpenStack": {"distinct_instances": ("number of distinct ids that follow '[instance: '", lambda L: len(set(re.findall(r"\[instance: ([0-9a-f-]+)\]", "\n".join(L))))),
                      "max_spawn_seconds": ("the largest number of seconds in 'Took X seconds to spawn the instance on the hypervisor', as printed", lambda L: max(map(float, grab(r"Took ([\d.]+) seconds to spawn")(L)))),
                      "status_404": ("number of lines containing 'status: 404'", n("status: 404")),
                      "warning_lines": ("number of lines with level WARNING (fifth field)", lambda L: sum(l.split()[4:5] == ["WARNING"] for l in L)),
                      "slowest_request": ("the largest number that follows ' time: ', as printed", lambda L: max(map(float, grab(r" time: ([\d.]+)")(L))))},
        "HPC": {"distinct_nodes": ("number of distinct values of the second field", lambda L: len({l.split()[1] for l in L})),
                "top_event": ("the most frequent value of the fourth field", lambda L: top(l.split()[3] for l in L)),
                "unavailable_lines": ("number of lines whose fourth field is state_change.unavailable", lambda L: sum(l.split()[3] == "state_change.unavailable" for l in L)),
                "link_error_lines": ("number of lines containing 'Link error' (with the space, this exact case)", n("Link error")),
                "max_temperature_lines": ("number of lines containing 'ambient=' ", n("ambient="))},
    }


def log_lines(name, data):
    return (Path(data) / "loghub" / f"{name}.log").read_text(errors="replace").splitlines()


def build_logs(name, w, data):
    shutil.copy(Path(data) / "loghub" / f"{name}.log", w / "system.log")
    qs = "\n".join(f"- {k}: {q}" for k, (q, _) in log_specs()[name].items())
    return ("Investigate system.log and write answers.json, a JSON object with exactly these keys. Counts and sizes are numbers, the rest are strings. "
            f"Fields are separated by whitespace and counted from one unless a question says otherwise.\n{qs}\n"
            "Then write a two sentence summary of what the log shows to summary.txt.")


def check_logs(name, w, data):
    L = log_lines(name, data)
    want = {k: f(L) for k, (_, f) in log_specs()[name].items()}
    try:
        got = json.loads((w / "answers.json").read_text())
    except (OSError, ValueError) as e:
        return False, repr(e)
    bad = {k: (want[k], got.get(k)) for k in want if str(want[k]) != str(got.get(k)) and not (isinstance(want[k], float) and isinstance(got.get(k), (int, float, str)) and re.fullmatch(r"[\d.]+", str(got[k])) and float(got[k]) == want[k])}
    return not bad and (w / "summary.txt").exists(), str(bad)


# ---------- forms: a multi-page web form on localhost, driven with a real browser ----------
def T(n, l, **k): return {"name": n, "label": l, "type": "text", **k}
def S(n, l, *o, **k): return {"name": n, "label": l, "type": "select", "options": list(o), **k}
def R(n, l, *o, **k): return {"name": n, "label": l, "type": "radio", "options": list(o), **k}
def C(n, l, **k): return {"name": n, "label": l, "type": "checkbox", **k}
def A(n, l, **k): return {"name": n, "label": l, "type": "textarea", **k}


NAV = ["Home", "About", "Services", "Locations", "News", "Help", "Contact", "Sign in"]
FOOT = ["Privacy policy", "Terms of use", "Accessibility", "Cookie settings", "Careers", "Press", "Partners", "Site map", "Status", "Feedback", "Security", "Language"]
WHO = [T("full_name", "Full name"), T("email", "Email address"), T("phone", "Phone number", digits=10, hint="Ten digits.")]
FORM = {
    "job": ("Job application", [("About you", WHO + [S("country", "Country", "Canada", "Jordan", "Spain")]),
            ("Experience", [T("school", "School"), S("degree", "Degree", "Associate", "Bachelor", "Master"), R("sponsor", "Do you need visa sponsorship?", "Yes", "No"), T("visa", "Current visa type", when=["sponsor", "Yes"])]),
            ("Questions", [A("why", "Why do you want this job?"), S("start", "Earliest start month", "May", "June", "July"), C("remote", "I am open to remote work")])]),
    "library": ("Library card", [("Your details", WHO + [T("zip", "ZIP code", digits=5)]),
            ("Card", [R("kind", "Card type", "Adult", "Student"), T("school", "School name", when=["kind", "Student"]), S("branch", "Home branch", "Central", "East", "Harbor")]),
            ("Preferences", [C("news", "Send me the newsletter"), S("lang", "Preferred language", "English", "French", "Arabic"), A("note", "Anything else we should know?")])]),
    "clinic": ("New patient intake", [("Patient", WHO + [T("birth", "Date of birth (YYYY-MM-DD)")]),
            ("Insurance", [R("insured", "Do you have insurance?", "Yes", "No"), T("plan", "Insurance plan", when=["insured", "Yes"]), T("member", "Member ID", digits=8, when=["insured", "Yes"])]),
            ("Health", [S("reason", "Reason for visit", "Checkup", "Injury", "Vaccination"), S("doctor", "Preferred doctor", "Dr. Adams", "Dr. Khoury", "Dr. Silva"), C("allergy", "I have allergies"), A("notes", "Notes for the doctor")]),
            ("Contact", [T("contact", "Emergency contact name"), T("contact_phone", "Emergency contact phone", digits=10)])]),
    "shipping": ("Book a shipment", [("Sender", WHO + [T("from_zip", "Pickup ZIP code", digits=5)]),
            ("Recipient", [T("to_name", "Recipient name"), T("to_street", "Street address"), T("to_city", "City"), T("to_zip", "Delivery ZIP code", digits=5)]),
            ("Parcel", [S("size", "Parcel size", "Small", "Medium", "Large"), T("weight", "Weight in kg"), R("insure", "Add insurance?", "Yes", "No"), T("value", "Declared value in dollars", when=["insure", "Yes"]), C("fragile", "Fragile contents"), S("speed", "Service", "Standard", "Express", "Overnight")])]),
    "event": ("Conference registration", [("Attendee", WHO + [T("org", "Organization")]),
            ("Ticket", [S("ticket", "Ticket type", "Regular", "Student", "Speaker"), R("workshop", "Attend a workshop?", "Yes", "No"), S("which", "Workshop", "Databases", "Robotics", "Design", when=["workshop", "Yes"])]),
            ("Logistics", [S("diet", "Meal", "Regular", "Vegetarian", "Halal", "Kosher"), S("shirt", "Shirt size", "S", "M", "L", "XL"), C("hotel", "I need a hotel room"), A("access", "Accessibility needs")]),
            ("Badge", [T("badge", "Name on badge"), T("handle", "Social handle")])]),
    "expense": ("Expense claim", [("Employee", WHO + [T("staff", "Staff number", digits=6)]),
            ("Trip", [T("city", "Destination city"), T("depart", "Departure date (YYYY-MM-DD)"), T("back", "Return date (YYYY-MM-DD)"), S("purpose", "Purpose", "Client visit", "Training", "Conference")]),
            ("Costs", [T("travel", "Travel cost"), T("lodging", "Lodging cost"), T("meals", "Meals cost"), R("card", "Paid with a company card?", "Yes", "No"), T("last4", "Last four digits of the card", digits=4, when=["card", "Yes"])]),
            ("Approval", [S("manager", "Approving manager", "Lee", "Haddad", "Moreau"), A("reason", "Justification"), C("receipts", "Receipts are attached")])]),
    "rental": ("Rental inquiry", [("Applicant", WHO + [T("employer", "Employer")]),
            ("Home", [S("beds", "Bedrooms", "Studio", "One", "Two", "Three"), T("budget", "Monthly budget"), T("move", "Move-in date (YYYY-MM-DD)"), S("term", "Lease length", "6 months", "12 months", "24 months")]),
            ("Household", [T("people", "Number of occupants"), R("pets", "Any pets?", "Yes", "No"), T("pet", "Describe your pets", when=["pets", "Yes"]), C("parking", "I need parking")]),
            ("Reference", [T("ref_name", "Previous landlord name"), T("ref_phone", "Previous landlord phone", digits=10), A("message", "Message to the landlord")])]),
}
WORDS = "amber birch cedar delta ember fjord grove harbor indigo juniper kestrel lagoon meadow nectar orchid prairie quartz ridge summit tundra".split()


def form_def(name):
    t, pages = FORM[name.rstrip("0123456789")]
    return {"title": t, "intro": "Fill in every page, then review and submit.", "nav": NAV, "footer": FOOT, "pages": [{"title": a, "fields": f} for a, f in pages]}


def form_records(name, n=2):
    r = random.Random(f"agent-turbo-form-{name}")
    out = []
    for _ in range(n):
        d = {}
        for p in form_def(name)["pages"]:
            for f in p["fields"]:
                k = f["name"]
                if f.get("when") and d.get(f["when"][0]) != f["when"][1]:
                    d[k] = ""
                elif f.get("options"):
                    d[k] = r.choice(f["options"])
                elif f["type"] == "checkbox":
                    d[k] = r.choice(["yes", ""])
                elif f.get("digits"):
                    d[k] = "".join(r.choice("123456789") for _ in range(f["digits"]))
                elif "YYYY" in f["label"]:
                    d[k] = f"2027-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}"
                elif k == "email":
                    d[k] = f"{r.choice(WORDS)}.{r.choice(WORDS)}@example.com"
                elif k in ("weight", "value", "travel", "lodging", "meals", "budget", "people"):
                    d[k] = str(r.randint(1, 5) if k == "people" else r.randint(20, 900))
                elif f["type"] == "textarea":
                    d[k] = " ".join(r.choice(WORDS) for _ in range(9)).capitalize() + "."
                else:
                    d[k] = f"{r.choice(WORDS)} {r.choice(WORDS)}".title()
        if name[-1:] in "34":            # follow-up set only: born in the past, back after departure
            if "birth" in d:
                d["birth"] = f"{r.randint(1950, 2005)}{d['birth'][4:]}"
            if "back" in d:
                d["back"] = f"2028{d['back'][4:]}"
        out.append(d)
    return out


def build_forms(name, w, data, port=0):
    form = form_def(name)
    (w.parent / "form.json").write_text(json.dumps(form))
    rows = []
    for d in form_records(name):
        row = {f["label"]: (("checked" if d[f["name"]] else "not checked") if f["type"] == "checkbox" else d[f["name"]]) for p in form["pages"] for f in p["fields"]}
        for p in form["pages"]:
            for f in p["fields"]:
                if f.get("digits") == 10:   # the source data has the usual punctuation, the form does not accept it
                    v = d[f["name"]]
                    row[f["label"]] = f"({v[:3]}) {v[3:6]}-{v[6:]}"
        rows.append(row)
    (w / "records.json").write_text(json.dumps(rows, indent=1))
    return (f"records.json holds two people. Submit the web form at http://127.0.0.1:{port}/ once for each person, using that data. "
            "An empty value means the question does not apply. The form has several pages, a review page and a confirmation page with a code. "
            "Use a real browser, not direct HTTP requests. The agent-browser command line tool is installed and its session is preset: agent-browser open URL, "
            "snapshot -i, fill @e1 \"text\", select @e2 \"Option\", check @e3, click @e4, get text SELECTOR. "
            "Each person must be submitted exactly once, with correct data. When done, write confirmations.json: a JSON object from full name to confirmation code.")


def check_forms(name, w, data):
    want = form_records(name)
    try:
        db = json.loads((w.parent / "db.json").read_text())
        conf = json.loads((w / "confirmations.json").read_text())
    except (OSError, ValueError) as e:
        return False, repr(e)
    if len(db) != len(want):
        return False, f"{len(db)} submissions"
    bad = []
    for d in want:
        hit = [x for x in db if x["full_name"] == d["full_name"]]
        if len(hit) != 1 or conf.get(d["full_name"]) != hit[0]["code"]:
            bad.append(("code", d["full_name"]))
        else:
            bad += [(k, v, hit[0].get(k)) for k, v in d.items() if (hit[0].get(k) or "") != v]
    return not bad, str(bad)


# ---------- ops: watch a rollout and repair it, or bring many configs in line with a policy ----------
FAULTS = {
    "dev": [("port", 80, 8080, "cannot bind port 80: permission denied, set port to 8080"), ("env", "prd", "production", "unknown env 'prd', expected 'production'")],
    "final": [("db_host", "db-old.internal", "db-main.internal", "db-old.internal was retired, connect to db-main.internal instead"),
              ("memory_mb", 64, 256, "out of memory: limit 64 MB, this version needs exactly memory_mb 256"),
              ("log_level", "verbose", "debug", "invalid log_level 'verbose', use 'debug'"),
              ("tls_cert", "/etc/tls/2025.pem", "/etc/tls/2026.pem", "certificate /etc/tls/2025.pem expired, the current one is /etc/tls/2026.pem"),
              ("workers", 0, 4, "workers is 0, nothing can serve requests, set it to 4")]}
SVC = [f"{a}-{b}" for a in ("auth", "billing", "catalog", "email", "geo", "media", "orders", "search", "stock") for b in ("api", "worker", "cache", "sync")]


def ops_split(name): return "final" if int(re.sub(r"\D", "", name)) > 9 else "dev"


def ops_plan(name):
    r = random.Random(f"agent-turbo-{name}")
    fl = r.sample(FAULTS[ops_split(name)], 2)
    bad = r.sample(SVC, 2)
    return {"wave": {s: 3 * (i // 6) + 1 for i, s in enumerate(SVC)},
            "info": {s: {"version": f"{r.randint(1, 9)}.{r.randint(0, 20)}.{r.randint(0, 9)}", "n": r.randint(2, 6), "region": r.choice(["us-east", "eu-west", "me-south"])} for s in SVC},
            "faults": {s: {"key": f[0], "is": f[1], "want": f[2], "log": f[3]} for s, f in zip(bad, fl)}}


BASE = {"port": 8080, "env": "production", "db_host": "db-main.internal", "memory_mb": 512, "log_level": "info", "tls_cert": "/etc/tls/2026.pem", "workers": 8}


def policy_configs(name):
    """Returns (configs as given, configs as they must end up)."""
    r = random.Random(f"agent-turbo-{name}")
    give, want = {}, {}
    for s in SVC[:18]:
        c = {"service": s, "tier": r.choice(["gold", "silver", "bronze"]), "timeout_s": r.choice([5, 30, 90]), "retries": r.randint(0, 9),
             "log_level": r.choice(["info", "debug", "trace"]), "owner": r.choice(["team-a", "team-b", ""]), "replicas": r.randint(1, 5), "public": r.choice([True, False])}
        give[s] = dict(c)
        c["timeout_s"] = min(c["timeout_s"], 30)
        c["retries"] = min(c["retries"], 3)
        if c["log_level"] != "info" and not s.endswith("-sync"):
            c["log_level"] = "info"
        c["owner"] = c["owner"] or "platform"
        if c["tier"] == "gold":
            c["replicas"] = max(c["replicas"], 3)
        if c["public"]:
            c["rate_limit"] = {"gold": 1000, "silver": 300, "bronze": 100}[c["tier"]]
        want[s] = c
    return give, want


POLICY = """# Service configuration policy

1. timeout_s is at most 30. Lower anything above it to 30.
2. retries is at most 3. Lower anything above it to 3.
3. log_level is info. Services whose name ends in -sync are exempt and keep their level.
4. owner is never empty. Use platform when nobody is named.
5. Gold tier services run at least 3 replicas. Raise lower values to 3.
6. Public services have a rate_limit: 1000 for gold, 300 for silver, 100 for bronze. Services that are not public have no rate_limit key.

Change nothing else. Keep each file in its own format.
"""


def dump(c, kind):
    if kind == "json":
        return json.dumps(c, indent=2) + "\n"
    f = lambda v: {True: "true", False: "false"}.get(v, v) if isinstance(v, bool) else v
    if kind == "env":
        return "".join(f"{k.upper()}={f(v)}\n" for k, v in c.items())
    return "".join(f"{k}: {json.dumps(v)}\n" for k, v in c.items())


def load(p):
    t = p.read_text()
    if p.suffix == ".json":
        return json.loads(t)
    out = {}
    for l in t.splitlines():
        if l.strip():
            k, v = re.split(r"=|:\s*", l, maxsplit=1)
            v = v.strip().strip("\"'")
            out[k.strip().lower()] = {"true": True, "false": False}.get(v.lower(), int(v) if v.isdigit() else v)
    return out


def kind(i): return ("json", "yaml", "env")[i % 3]


def build_ops(name, w, data):
    if name.startswith("policy"):
        (w / "POLICY.md").write_text(POLICY)
        for i, (s, c) in enumerate(policy_configs(name)[0].items()):
            (w / "services" / s).mkdir(parents=True)
            (w / "services" / s / f"config.{kind(i)}").write_text(dump(c, kind(i)))
        return ("Bring every config under services/ in line with POLICY.md. The configs are JSON, YAML and env files. "
                "Then write changes.json: a JSON object from service name to the sorted list of keys you changed or added, only for services that needed a change (keys in lower case).")
    plan = ops_plan(name)
    (w / "services").mkdir()
    for s in SVC:
        c = {"service": s, **BASE}
        if s in plan["faults"]:
            c[plan["faults"][s]["key"]] = plan["faults"][s]["is"]
        (w / "services" / f"{s}.json").write_text(json.dumps(c, indent=2) + "\n")
    (w / ".ops-plan.json").write_text(json.dumps(plan))
    shutil.copy(HERE / "ops.py", w / "ops")
    t = (w / "ops").read_text()
    (w / "ops").write_text("#!/usr/bin/env python3\n" + t)
    (w / "ops").chmod(0o755)
    return ("Roll out the services with the ./ops tool: ./ops start, ./ops status, ./ops logs SERVICE, ./ops restart SERVICE. Start the rollout and follow it. "
            "Some services will crash: read their logs, fix their config in services/NAME.json, and restart them. Do not read or edit the ops tool's own files. "
            "You are done when status shows every service healthy. Then write report.json: a JSON object from each service that crashed to the config key you fixed.")


def check_ops(name, w, data):
    if name.startswith("policy"):
        give, want = policy_configs(name)
        bad = []
        for i, s in enumerate(want):
            try:
                got = load(w / "services" / s / f"config.{kind(i)}")
            except (OSError, ValueError) as e:
                got = repr(e)
            if got != want[s]:
                bad.append((s, want[s], got))
        exp = {s: sorted(k for k in want[s] if want[s][k] != give[s].get(k)) for s in want}
        exp = {s: k for s, k in exp.items() if k}
        try:
            if json.loads((w / "changes.json").read_text()) != exp:
                bad.append("changes.json")
        except (OSError, ValueError) as e:
            bad.append(repr(e))
        return not bad, str(bad)[:400]
    plan = ops_plan(name)
    r = subprocess.run([sys.executable, "ops", "status"], cwd=w, capture_output=True, text=True).stdout
    try:
        rep = json.loads((w / "report.json").read_text())
    except (OSError, ValueError) as e:
        return False, repr(e)
    return f"{len(SVC)}/{len(SVC)} healthy" in r and rep == {s: f["key"] for s, f in plan["faults"].items()}, r[-90:] + str(rep)


def build(tid, w, data, port=0):
    fam, name = tid.split("/")
    w.mkdir(parents=True)
    return build_forms(name, w, data, port) if fam == "forms" else globals()[f"build_{fam}"](name, w, data)


def check(tid, w, data):
    fam, name = tid.split("/")
    return globals()[f"check_{fam}"](name, w, data)
