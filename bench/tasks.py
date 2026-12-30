"""Benchmark tasks: build(id, workdir, data) makes a workspace and returns the prompt, check(...) decides pass or fail."""
import ast, collections, csv, json, os, random, re, shutil, subprocess, sys, tempfile
from pathlib import Path

import everyday, issues, webforms

HERE = Path(__file__).resolve().parent

# dev: used freely for tuning. It includes the final tasks of versions 2, 3 and 4, which are spent. final: no model has seen these before the plugin was frozen.
SPLIT = {"dev": {"issue": ["mozilla__bleach-740", "Fatal1ty__mashumaro-189", "streamlink__streamlink-5484", "kinegratii__borax-21", "dalito__ucumvert-25", "burnash__gspread-1299", "joke2k__faker-1754", "pre-commit__pre-commit-hooks-944", "encode__uvicorn-1782", "googleapis__python-bigquery-1999", "thesimj__envyaml-10",
                           "geopandas__geopandas-1336", "algorand__pyteal-234", "scipp__plopp-445", "pysmt__pysmt-644", "websocket-client__websocket-client-929", "M0r13n__pyais-137", "ably__ably-python-161", "lark-parser__lark-1481", "ipython__ipython-14466", "reframe-hpc__reframe-3339", "sayanarijit__expandvars-41", "narwhals-dev__narwhals-1246", "asottile__pyupgrade-330", "kymatio__kymatio-982", "tkrajina__gpxpy-282", "RDFLib__rdflib-2112", "fsspec__filesystem_spec-926"],
                 "exercise": ["bowling", "grep", "poker", "transpose", "zipper", "paasio", "sgf-parsing", "affine-cipher", "simple-linked-list", "dot-dsl"],
                 "everyday": everyday.NAMES,
                 "deploy": [f"fleet{i}" for i in range(31, 36)],
                 "repair": ["semver", "sortedcontainers", "tomli", "semver2", "sortedcontainers2", "tomli2", "more-itertools", "inflection", "tabulate", "parse", "cachetools", "sqlparse", "mistune", "xmltodict",
                            "funcy", "jmespath", "schema", "toolz", "pyrsistent", "idna", "tinydb", "itsdangerous", "pathspec", "webcolors",
                            "uritemplate", "simpleeval", "voluptuous", "deepmerge", "ordered-set", "mergedeep"],
                 "logs": ["Linux", "HealthApp", "Proxifier", "Apache", "OpenSSH", "HDFS", "Hadoop", "Zookeeper", "Spark", "BGL", "Thunderbird", "OpenStack", "HPC", "Android", "Mac", "Windows", "apache_access", "nginx_access", "movies", "birdstrikes", "disasters", "airports", "github",
                          "weather", "employment", "stocks", "cars", "gapminder", "flights"],
                 "webform": ["E11", "E12", "D12", "F11", "F12", "G13", "A11", "B11", "B12", "B14", "C12", "C13", "D11", "E13", "F13", "G12", "H11", "H12"],
                 "wizard": ["job", "library", "clinic", "shipping", "event", "expense", "rental", "donor", "insurance", "adoption", "parking", "moving", "lostitem", "hardwaste", "cake", "driving", "repairs", "archives"],
                 "ops": ["rollout1", "policy1", "rollout2"] + [f"{k}{i}" for k in ("rollout", "policy") for i in [*range(11, 16), *range(21, 26)]]},
         "final": {"issue": ["planetarypy__pvl-64", "ESSS__oop-ext-42", "jendrikseipp__vulture-340", "urllib3__urllib3-3150", "bugsnag__bugsnag-python-333", "aws__aws-sam-cli-7533", "mosquito__aiohttp-xmlrpc-38", "scitokens__scitokens-193", "stfc__fparser-378", "facelessuser__pymdown-extensions-2651", "stephenhillier__starlette_exporter-70", "jamesls__jmeslog-10", "marshmallow-code__marshmallow-sqlalchemy-640", "python-visualization__branca-90", "makhidkarun__traveller_pyroute-58", "python-attrs__cattrs-182", "couler-proj__couler-89", "manmartgarc__stochatreat-26", "felix-martel__pydanclick-33", "encode__starlette-2812"],
                   "exercise": ["scale-generator", "proverb", "forth", "robot-name", "two-bucket", "hangman", "tree-building", "zebra-puzzle"],
                   "repair": ["colorama", "unidiff", "munch", "smmap", "parsedatetime", "editables"],
                   "logs": ["barley", "co2", "penguins", "contributions", "unemployment"],
                   "deploy": ["fleet41", "fleet42", "fleet43"],
                   "wizard": ["allotment", "delay", "noise", "nursery", "solar", "mooring"]}}


def ids(split):
    return [f"{fam}/{n}" for fam, names in SPLIT[split].items() for n in names]


# ---------- repair: two seeded mutations in a real package, the real test suite is the check ----------
SWAP = {ast.Lt: "<=", ast.LtE: "<", ast.Gt: ">=", ast.GtE: ">", ast.Eq: "!=", ast.NotEq: "==", ast.Add: "-", ast.Sub: "+",
        ast.And: "or", ast.Or: "and", ast.Is: "is not", ast.IsNot: "is", ast.In: "not in", ast.NotIn: "in"}
TOK = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=", ast.Add: "+", ast.Sub: "-",
       ast.And: "and", ast.Or: "or", ast.Is: "is", ast.IsNot: "is not", ast.In: "in", ast.NotIn: "not in"}


def pytest(root, data):
    try:
        r = issues.confined([f"{data}/venv/bin/python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider", "-o", "addopts=", "--tb=no"], root, 120)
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
        issues.take(src, tmp)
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
    issues.take(repo(name, data), w, ignore=shutil.ignore_patterns("__pycache__"))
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
            to = issues.inside(w, str(rel))
            to.parent.mkdir(parents=True, exist_ok=True)
            issues.take(p, to)
    with tempfile.TemporaryDirectory() as d:      # a copy, because the judge may not write to the data
        want, got = pytest(issues.take(src, Path(d).resolve() / "a"), data), pytest(w, data)
    return want == got and want[0] == 0 and want[2] > 0, f"want {want} got {got}"


# ---------- logs: questions with computed answers on public Loghub samples ----------
def top(xs):
    c = collections.Counter(xs)
    return min(c, key=lambda k: (-c[k], k))


def log_specs():
    def grab(rx):
        return lambda L: [m for l in L for m in re.findall(rx, l)[:1]]
    n = lambda s: (lambda L: sum(s in l for l in L))
    table = lambda f: (lambda L: f(list(csv.DictReader(L))))
    films = lambda f: (lambda L: f(json.loads("\n".join(L))))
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
        "Android": {"warning_lines": ("number of lines with level W (fifth field)", lambda L: sum(l.split()[4:5] == ["W"] for l in L)),
                    "top_tag": ("the most frequent tag (the text between the fifth field and the next colon, without spaces around it)", lambda L: top(grab(r"^\S+ \S+ +\d+ +\d+ \w (.*?) *:")(L))),
                    "distinct_locks": ("number of distinct lock numbers that follow 'acquire lock='", lambda L: len(set(grab(r"acquire lock=(\d+)")(L)))),
                    "top_process": ("the most frequent value of the third field, as a number", lambda L: int(top(l.split()[2] for l in L)))},
        "Mac": {"distinct_hosts": ("number of distinct host names (fourth field)", lambda L: len({l.split()[3] for l in L if re.match(r"[A-Z][a-z]{2} +\d", l)})),
                "kernel_lines": ("number of lines whose fifth field starts with 'kernel['", lambda L: sum(l.split()[4].startswith("kernel[") for l in L if len(l.split()) > 4)),
                "hotplug_lines": ("number of lines containing 'Thunderbolt HPD packet'", n("Thunderbolt HPD packet")),
                "busiest_day": ("the day of July (second field, as a number) with the most lines", lambda L: int(top(l.split()[1] for l in L)))},
        "Windows": {"csi_lines": ("number of lines whose fourth field is CSI", lambda L: sum(l.split()[3:4] == ["CSI"] for l in L)),
                    "distinct_dates": ("number of distinct dates (first field)", lambda L: len({l.split()[0] for l in L})),
                    "distinct_updates": ("number of distinct update numbers of the form KB followed by digits", lambda L: len(set(re.findall(r"KB\d+", "\n".join(L))))),
                    "failed_lines": ("number of lines containing 'Failed' (this exact case)", n("Failed"))},
        "apache_access": {"not_found": ("number of requests answered with status 404", lambda L: sum(l.split('" ')[1].split()[0] == "404" for l in L)),
                          "top_client": ("the client address (first field) with the most requests", lambda L: top(l.split()[0] for l in L)),
                          "bytes_sent": ("the sum of the response sizes (the number after the status, '-' counts as 0)", lambda L: sum(int(x) for x in grab(r'" \d{3} (\d+)')(L))),
                          "top_missing_path": ("the requested path (the second word inside the first pair of quotes, as written) with the most 404 answers", lambda L: top(grab(r'"\S+ (\S+)')([l for l in L if re.search(r'" 404 ', l)]))),
                          "busiest_hour": ("the hour of the day, 0 to 23, with the most requests over all days", lambda L: int(top(grab(r"\d{4}:(\d\d):")(L))))},
        "nginx_access": {"distinct_clients": ("number of distinct client addresses (first field)", lambda L: len({l.split()[0] for l in L})),
                         "partial_answers": ("number of requests answered with status 206", lambda L: sum(' 206 ' in l.split('"')[2] for l in L)),
                         "largest_answer": ("the largest response size in bytes (the number after the status)", lambda L: max(map(int, grab(r'" \d{3} (\d+)')(L)))),
                         "top_agent": ("the most frequent user agent (the text in the last pair of quotes)", lambda L: top(l.split('"')[-2] for l in L)),
                         "busiest_date": ("the date with the most requests, written as in the log, for example 17/May/2015", lambda L: top(grab(r"\[([^:]+):")(L)))},
        "movies": {"rated_8_or_more": ("number of films with an IMDB Rating of at least 8", films(lambda d: sum((m["IMDB Rating"] or 0) >= 8 for m in d))),
                   "top_director": ("the most frequent Director that is not null", films(lambda d: top(m["Director"] for m in d if m["Director"]))),
                   "distinct_genres": ("number of distinct values of Major Genre, without null", films(lambda d: len({m["Major Genre"] for m in d if m["Major Genre"]}))),
                   "longest_minutes": ("the largest Running Time min", films(lambda d: max(m["Running Time min"] or 0 for m in d))),
                   "budget_over_100m": ("number of films with a Production Budget above 100000000", films(lambda d: sum((m["Production Budget"] or 0) > 1e8 for m in d)))},
        "birdstrikes": {"top_species": ("the most frequent Wildlife Species that does not start with 'Unknown'", table(lambda d: top(r["Wildlife Species"] for r in d if not r["Wildlife Species"].startswith("Unknown")))),
                        "highest_cost": ("the largest 'Cost Total $', as a number", table(lambda d: max(int(r["Cost Total $"] or 0) for r in d))),
                        "night_strikes": ("number of rows whose Time of day is Night", table(lambda d: sum(r["Time of day"] == "Night" for r in d))),
                        "top_state": ("the most frequent Origin State", table(lambda d: top(r["Origin State"] for r in d))),
                        "distinct_airports": ("number of distinct values of Airport Name", table(lambda d: len({r["Airport Name"] for r in d})))},
        "disasters": {"distinct_kinds": ("number of distinct values of Entity, without 'All natural disasters'", table(lambda d: len({r["Entity"] for r in d} - {"All natural disasters"}))),
                      "deadliest_year": ("the Year with the most Deaths in the rows of 'All natural disasters'", table(lambda d: int(max((r for r in d if r["Entity"] == "All natural disasters"), key=lambda r: int(r["Deaths"]))["Year"]))),
                      "flood_deaths": ("the sum of Deaths over all rows whose Entity is Flood", table(lambda d: sum(int(r["Deaths"]) for r in d if r["Entity"] == "Flood"))),
                      "deadliest_kind": ("the Entity other than 'All natural disasters' with the largest sum of Deaths", table(lambda d: max({r["Entity"] for r in d} - {"All natural disasters"}, key=lambda e: sum(int(r["Deaths"]) for r in d if r["Entity"] == e))))},
        "airports": {"top_state": ("the state with the most airports", table(lambda d: top(r["state"] for r in d))),
                     "northernmost": ("the iata code of the airport with the largest latitude", table(lambda d: max(d, key=lambda r: float(r["latitude"]))["iata"])),
                     "international": ("number of airports whose name contains the word 'International'", table(lambda d: sum("International" in r["name"] for r in d))),
                     "distinct_countries": ("number of distinct values of country", table(lambda d: len({r["country"] for r in d})))},
        "github": {"total": ("the sum of the count column", table(lambda d: sum(int(r["count"]) for r in d))),
                   "busiest_hour": ("the hour of the day, 0 to 23, with the largest sum of count over all days", table(lambda d: max(range(24), key=lambda h: sum(int(r["count"]) for r in d if int(r["time"][11:13]) == h)))),
                   "busiest_date": ("the date (as written, for example 2015/01/31) with the largest sum of count", table(lambda d: max(sorted({r["time"][:10] for r in d}), key=lambda x: sum(int(r["count"]) for r in d if r["time"][:10] == x)))),
                   "distinct_dates": ("number of distinct dates", table(lambda d: len({r["time"][:10] for r in d})))},
        "weather": {"rainy_days": ("number of rows whose weather is rain", table(lambda d: sum(r["weather"] == "rain" for r in d))),
                    "wettest_date": ("the date with the largest precipitation", table(lambda d: max(d, key=lambda r: float(r["precipitation"]))["date"])),
                    "days_above_30": ("number of days with temp_max above 30", table(lambda d: sum(float(r["temp_max"]) > 30 for r in d))),
                    "wettest_year": ("the year, as a number, with the largest sum of precipitation", table(lambda d: max((2012, 2013, 2014, 2015), key=lambda y: sum(float(r["precipitation"]) for r in d if r["date"].startswith(str(y))))))},
        "employment": {"peak_construction_month": ("the month, as written, with the highest construction", table(lambda d: max(d, key=lambda r: float(r["construction"]))["month"])),
                       "months_of_loss": ("number of months whose nonfarm_change is negative", table(lambda d: sum(float(r["nonfarm_change"]) < 0 for r in d))),
                       "worst_month": ("the month, as written, with the lowest nonfarm_change", table(lambda d: min(d, key=lambda r: float(r["nonfarm_change"]))["month"])),
                       "manufacturing_drop": ("manufacturing in the first row minus manufacturing in the last row", table(lambda d: int(d[0]["manufacturing"]) - int(d[-1]["manufacturing"])))},
        "stocks": {"highest_price": ("the largest price", table(lambda d: max(float(r["price"]) for r in d))),
                   "highest_symbol": ("the symbol of the row with the largest price", table(lambda d: max(d, key=lambda r: float(r["price"]))["symbol"])),
                   "fewest_rows": ("the symbol with the fewest rows", table(lambda d: collections.Counter(r["symbol"] for r in d).most_common()[-1][0])),
                   "ibm_below_80": ("number of IBM rows with a price below 80", table(lambda d: sum(r["symbol"] == "IBM" and float(r["price"]) < 80 for r in d)))},
        "cars": {"from_japan": ("number of cars whose Origin is Japan", films(lambda d: sum(c["Origin"] == "Japan" for c in d))),
                 "no_horsepower": ("number of cars whose Horsepower is null", films(lambda d: sum(c["Horsepower"] is None for c in d))),
                 "heaviest": ("the Name of the car with the largest Weight_in_lbs", films(lambda d: max(d, key=lambda c: c["Weight_in_lbs"])["Name"])),
                 "above_40_mpg": ("number of cars with Miles_per_Gallon above 40, without null", films(lambda d: sum((c["Miles_per_Gallon"] or 0) > 40 for c in d))),
                 "top_year": ("the most frequent value of Year, as written", films(lambda d: top(c["Year"] for c in d)))},
        "barley": {"best_yield": ("the largest yield", films(lambda d: max(r["yield"] for r in d))),
                   "best_site": ("the site of the row with the largest yield", films(lambda d: max(d, key=lambda r: r["yield"])["site"])),
                   "below_25": ("number of rows with a yield below 25", films(lambda d: sum(r["yield"] < 25 for r in d))),
                   "best_variety_1932": ("the variety with the largest sum of yield over the rows of 1932", films(lambda d: max(sorted({r["variety"] for r in d}), key=lambda v: sum(r["yield"] for r in d if r["variety"] == v and r["year"] == 1932))))},
        "co2": {"highest": ("the largest value of CO2", table(lambda d: max(float(r["CO2"]) for r in d))),
                "first_above_400": ("the Date of the first row with CO2 above 400, as written", table(lambda d: next(r["Date"] for r in d if float(r["CO2"]) > 400))),
                "months_missing": ("number of calendar months between the first and the last Date that have no row", table(lambda d: (lambda a, b: (b[0] - a[0]) * 12 + b[1] - a[1] + 1 - len({r["Date"][:7] for r in d}))(*[tuple(map(int, d[i]["Date"].split("-")[:2])) for i in (0, -1)]))),
                "adjusted_higher": ("number of rows where 'adjusted CO2' is larger than CO2", table(lambda d: sum(float(r["adjusted CO2"]) > float(r["CO2"]) for r in d)))},
        "penguins": {"gentoo": ("number of penguins whose Species is Gentoo", films(lambda d: sum(r["Species"] == "Gentoo" for r in d))),
                     "no_sex": ("number of rows whose Sex is null", films(lambda d: sum(r["Sex"] is None for r in d))),
                     "heaviest": ("the largest 'Body Mass (g)'", films(lambda d: max(r["Body Mass (g)"] or 0 for r in d))),
                     "islands_of_adelie": ("number of distinct islands where an Adelie penguin was seen", films(lambda d: len({r["Island"] for r in d if r["Species"] == "Adelie"}))),
                     "long_flippers": ("number of penguins with 'Flipper Length (mm)' above 220", films(lambda d: sum((r["Flipper Length (mm)"] or 0) > 220 for r in d)))},
        "contributions": {"candidates": ("number of rows", films(len)),
                          "top_receipts": ("the Candidate_Name with the largest Total_Receipts, as written", films(lambda d: max(d, key=lambda r: float(r["Total_Receipts"]))["Candidate_Name"])),
                          "democrats": ("number of rows whose Party_Affiliation is DEM", films(lambda d: sum(r["Party_Affiliation"] == "DEM" for r in d))),
                          "no_receipts": ("number of rows whose Total_Receipts is 0", films(lambda d: sum(float(r["Total_Receipts"]) == 0 for r in d)))},
        "unemployment": {"series": ("number of distinct series", films(lambda d: len({r["series"] for r in d}))),
                         "highest_rate": ("the largest rate", films(lambda d: max(r["rate"] for r in d))),
                         "highest_rate_series": ("the series of the row with the largest rate", films(lambda d: max(d, key=lambda r: r["rate"])["series"])),
                         "total_january_2009": ("the sum of count over all series for January 2009", films(lambda d: sum(r["count"] for r in d if (r["year"], r["month"]) == (2009, 1)))),
                         "government_above_4": ("number of rows of the series Government with a rate above 4", films(lambda d: sum(r["series"] == "Government" and r["rate"] > 4 for r in d)))},
        "gapminder": {"countries": ("number of distinct countries", films(lambda d: len({r["country"] for r in d}))),
                      "longest_life": ("the country with the highest life_expect in the year 2005", films(lambda d: max((r for r in d if r["year"] == 2005), key=lambda r: r["life_expect"])["country"])),
                      "people_2000": ("the sum of pop over all rows of the year 2000", films(lambda d: sum(r["pop"] for r in d if r["year"] == 2000))),
                      "low_fertility": ("number of rows with fertility below 2", films(lambda d: sum(r["fertility"] < 2 for r in d)))},
        "flights": {"total": ("the sum of the count column", table(lambda d: sum(int(r["count"]) for r in d))),
                    "busiest_origin": ("the origin with the largest sum of count", table(lambda d: max(sorted({r["origin"] for r in d}), key=lambda o: sum(int(r["count"]) for r in d if r["origin"] == o)))),
                    "busiest_route": ("the row with the largest count, written as origin-destination, for example ABE-ATL", table(lambda d: "{origin}-{destination}".format(**max(d, key=lambda r: int(r["count"]))))),
                    "distinct_destinations": ("number of distinct destinations", table(lambda d: len({r["destination"] for r in d})))},
    }


# files that are not Loghub samples: name -> file in the folder open
OPEN = {"apache_access": "apache_logs", "nginx_access": "nginx_logs", "movies": "movies.json", **{n: f"{n}.csv" for n in ("birdstrikes", "disasters", "airports", "github", "stocks")},
        "weather": "seattle-weather.csv", "employment": "us-employment.csv", "cars": "cars.json", "gapminder": "gapminder.json", "flights": "flights-airport.csv",
        "barley": "barley.json", "co2": "co2-concentration.csv", "penguins": "penguins.json", "contributions": "political-contributions.json", "unemployment": "unemployment-across-industries.json"}


def log_file(name, data):
    return Path(data) / "open" / OPEN[name] if name in OPEN else Path(data) / "loghub" / f"{name}.log"


def log_lines(name, data):
    return log_file(name, data).read_text(encoding="utf-8-sig", errors="replace").splitlines()


def build_logs(name, w, data):
    file = OPEN.get(name, "system.log")
    issues.take(log_file(name, data), w / file)
    qs = "\n".join(f"- {k}: {q}" for k, (q, _) in log_specs()[name].items())
    return (f"Investigate {file} and write answers.json, a JSON object with exactly these keys. Counts and sizes are numbers, the rest are strings. "
            + ("" if file.endswith(("csv", "json")) else "Fields are separated by whitespace and counted from one unless a question says otherwise.") + f"\n{qs}\n"
            f"Then write a two sentence summary of what the {'data' if file.endswith(('csv', 'json')) else 'log'} shows to summary.txt.")


def check_logs(name, w, data):
    L = log_lines(name, data)
    want = {k: f(L) for k, (_, f) in log_specs()[name].items()}
    try:
        got = json.loads((w / "answers.json").read_text())
    except (OSError, ValueError) as e:
        return False, repr(e)
    def same(a, b):
        try:
            return str(a) == str(b) or isinstance(a, (int, float)) and float(b) == a      # 222.0 is 222
        except (TypeError, ValueError):
            return False
    bad = {k: (want[k], got.get(k)) for k in want if not same(want[k], got.get(k))}
    return not bad and (w / "summary.txt").exists(), str(bad)


# ---------- wizard: a multi-page web form on localhost, driven with a real browser. webform (webforms.py): published single pages ----------
BROWSER = ("webform", "wizard")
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
# the final forms and their example answers were written by a model, see name_columns.py
FORM.update({f["key"]: (f["title"], [(p["title"], p["fields"]) for p in f["pages"]]) for f in json.loads((HERE / "forms.json").read_text())})
WORDS = "amber birch cedar delta ember fjord grove harbor indigo juniper kestrel lagoon meadow nectar orchid prairie quartz ridge summit tundra".split()


def form_def(name):
    t, pages = FORM[name.rstrip("0123456789")]
    return {"title": t, "intro": "Fill in every page, then review and submit.", "nav": NAV, "footer": FOOT, "pages": [{"title": a, "fields": f} for a, f in pages]}


def form_records(name, n=2):
    r = random.Random(f"agent-turbo-form-{name}")
    out = []
    person = r.sample(range(4), n)       # which of the four example answers, the same for all questions of a record
    for i in range(n):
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
                elif f.get("samples"):
                    d[k] = f["samples"][person[i]]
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
        if "birth" in d:                 # born in the past, back after departure
            d["birth"] = f"{r.randint(1950, 2005)}{d['birth'][4:]}"
        if "back" in d:
            d["back"] = f"2028{d['back'][4:]}"
        out.append(d)
    return out


def build_wizard(name, w, data, port=0):
    form = form_def(name)
    (w.parent / "form.json").write_text(json.dumps(form))
    qs = [f for p in form["pages"] for f in p["fields"]]
    rows = []
    for d in form_records(name):
        row = {}
        for f in qs:
            v = d[f["name"]]
            if f["type"] == "checkbox":
                v = bool(v)
            elif f.get("digits") == 10 and re.search("phone|mobile|reach|contact number", f["label"].lower()):     # the source data has the usual punctuation, the form does not accept it
                v = f"({v[:3]}) {v[3:6]}-{v[6:]}"
            row[f["label"]] = None if v == "" else v
        rows.append(row)
    shape = random.Random(f"agent-turbo-3-shape-{name}").choice(["csv", "json"])
    file = webforms.write(w, rows, webforms.columns(name.rstrip("0123456789")), shape)
    return webforms.ASK.format(file=file, what="records", port=port, extra=" An empty value means the question does not apply. The form has several pages, a review page and a confirmation page.")


def check_wizard(name, w, data):
    want = form_records(name)
    try:
        db = json.loads((w.parent / "db.json").read_text())
        conf = json.loads((w / "references.json").read_text())
    except (OSError, ValueError) as e:
        return False, repr(e)
    if len(db) != len(want):
        return False, f"{len(db)} submissions"
    bad = []
    for d in want:
        hit = [x for x in db if x["full_name"] == d["full_name"]]
        if len(hit) != 1 or conf != [x["code"] for x in db]:
            bad.append(("code", d["full_name"], conf))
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
              ("workers", 0, 4, "workers is 0, nothing can serve requests, set it to 4")],
    "v3": [("queue_url", "amqp://mq-1.internal:5672", "amqps://mq-1.internal:5671", "the broker refuses plain connections since May, queue_url is now amqps://mq-1.internal:5671"),
           ("cache_ttl_s", "15m", 900, "cache_ttl_s must be a whole number of seconds: '15m' is not one, 900 is"),
           ("schema_version", 41, 42, "the database is at schema 42, this config says schema_version 41"),
           ("feature_flags", "beta-search", ["beta-search"], "feature_flags must be a list, got the text 'beta-search', expected [\"beta-search\"]"),
           ("heartbeat_s", 120, 30, "heartbeat_s 120 is more than the load balancer allows, it has to be 30")]}
SVC = [f"{a}-{b}" for a in ("auth", "billing", "catalog", "email", "geo", "media", "orders", "search", "stock") for b in ("api", "worker", "cache", "sync")]


def ops_split(name): return ("dev", "final", "v3")[min(2, int(re.sub(r"\D", "", name)) // 10)]      # "final" is the final set of version 2


def ops_plan(name):
    r = random.Random(f"agent-turbo-{name}")
    fl = r.sample(FAULTS[ops_split(name)], 2)
    bad = r.sample(SVC, 2)
    return {"wave": {s: 3 * (i // 6) + 1 for i, s in enumerate(SVC)},
            "info": {s: {"version": f"{r.randint(1, 9)}.{r.randint(0, 20)}.{r.randint(0, 9)}", "n": r.randint(2, 6), "region": r.choice(["us-east", "eu-west", "me-south"])} for s in SVC},
            "faults": {s: {"key": f[0], "is": f[1], "want": f[2], "log": f[3]} for s, f in zip(bad, fl)}}


BASE = {"port": 8080, "env": "production", "db_host": "db-main.internal", "memory_mb": 512, "log_level": "info", "tls_cert": "/etc/tls/2026.pem", "workers": 8}
BASE3 = {**BASE, "queue_url": "amqps://mq-1.internal:5671", "cache_ttl_s": 300, "schema_version": 42, "feature_flags": [], "heartbeat_s": 15}


def drop(c, k):
    c.pop(k, None)


# the rules that the policies of the version 3 final set are drawn from, six each: (text, what it does to one config)
RULES = [("image_tag is never latest. Use stable instead.", lambda s, c: c.update(image_tag="stable") if c["image_tag"] == "latest" else None),
         ("max_replicas is at least twice min_replicas. Raise max_replicas where it is lower, to exactly twice.", lambda s, c: c.update(max_replicas=max(c["max_replicas"], 2 * c["min_replicas"]))),
         ("memory_mb is a multiple of 128. Round other values up.", lambda s, c: c.update(memory_mb=-(-c["memory_mb"] // 128) * 128)),
         ("tls is true in the regions eu and us. In the region lab it can stay as it is.", lambda s, c: c.update(tls=True) if c["region"] != "lab" else None),
         ("healthcheck starts with a slash. Add it where it is missing.", lambda s, c: c.update(healthcheck="/" + c["healthcheck"].lstrip("/"))),
         ("log_format is json. Services whose name ends in -cache are exempt and keep theirs.", lambda s, c: c.update(log_format="json") if not s.endswith("-cache") else None),
         ("contact is an address at corp.example. Replace any other address with ops@corp.example.", lambda s, c: c.update(contact="ops@corp.example") if not c["contact"].endswith("@corp.example") else None),
         ("canary_percent is at most 10 in the region eu and at most 25 in every other region. Lower higher values to that limit.", lambda s, c: c.update(canary_percent=min(c["canary_percent"], 10 if c["region"] == "eu" else 25))),
         ("cpu_millicores is at least 250 and at most 2000. Move other values to the nearest limit.", lambda s, c: c.update(cpu_millicores=min(2000, max(250, c["cpu_millicores"])))),
         ("Services in the region eu have a data_residency key with the value eu. Other services have no such key.", lambda s, c: c.update(data_residency="eu") if c["region"] == "eu" else drop(c, "data_residency")),
         ("Services whose name ends in -worker have schedule hourly. Other services keep theirs.", lambda s, c: c.update(schedule="hourly") if s.endswith("-worker") else None),
         ("runtime python3.9 and python3.10 are retired. Use python3.12 for both. Other runtimes stay.", lambda s, c: c.update(runtime="python3.12") if c["runtime"] in ("python3.9", "python3.10") else None)]


def rules(name):
    return random.Random(f"agent-turbo-{name}-rules").sample(RULES, 6)


def policy_configs(name):
    """Returns (configs as given, configs as they must end up)."""
    r = random.Random(f"agent-turbo-{name}")
    give, want = {}, {}
    if ops_split(name) == "v3":
        for s in SVC[18:]:
            c = {"service": s, "region": r.choice(["eu", "us", "lab"]), "image_tag": r.choice(["latest", "stable", "v2.4.1"]), "min_replicas": r.randint(1, 4), "max_replicas": r.randint(2, 9),
                 "memory_mb": r.choice([256, 500, 700, 1024, 2000]), "cpu_millicores": r.choice([100, 250, 900, 2000, 4000]), "tls": r.choice([True, False]), "healthcheck": r.choice(["/health", "health", "/ready"]),
                 "log_format": r.choice(["json", "text"]), "contact": r.choice(["ops@corp.example", "web@corp.example", "sam@mail.example"]), "canary_percent": r.choice([5, 15, 50]),
                 "schedule": r.choice(["hourly", "daily"]), "runtime": r.choice(["python3.9", "python3.10", "python3.12", "node22"])}
            if r.random() < .3:
                c["data_residency"] = r.choice(["eu", "us"])
            give[s], want[s] = dict(c), c
            for _, change in rules(name):
                change(s, c)
        return give, want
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


def changed(a, b):
    return sorted(k for k in {*a, *b} if a.get(k) != b.get(k))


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
        text = POLICY if ops_split(name) != "v3" else "# Service configuration policy\n\n" + "\n".join(f"{i}. {t}" for i, (t, _) in enumerate(rules(name), 1)) + "\n\nChange nothing else. Keep each file in its own format.\n"
        (w / "POLICY.md").write_text(text)
        for i, (s, c) in enumerate(policy_configs(name)[0].items()):
            (w / "services" / s).mkdir(parents=True)
            (w / "services" / s / f"config.{kind(i)}").write_text(dump(c, kind(i)))
        return ("Bring every config under services/ in line with POLICY.md. The configs are JSON, YAML and env files. "
                f"Then write changes.json: a JSON object from service name to the sorted list of keys you changed{', added or removed' if ops_split(name) == 'v3' else ' or added'}, only for services that needed a change (keys in lower case).")
    plan = ops_plan(name)
    (w / "services").mkdir()
    for s in SVC:
        c = {"service": s, **(BASE3 if ops_split(name) == "v3" else BASE)}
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
        exp = {s: changed(give[s], want[s]) for s in want}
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


def build_webform(name, w, data, port=0):
    return webforms.build(name, w, data, port)


def check_webform(name, w, data):
    return webforms.check(name, w, data)


# ---------- issue: a real GitHub issue in a real project, the project's own later tests are the check ----------
def build_issue(name, w, data):
    issues.take(Path(data) / "issues" / name / "repo", w)
    r = issues.load(name, data)
    tests = " ".join(f for f in sorted({t.split("::")[0] for t in r["FAIL_TO_PASS"] + r["PASS_TO_PASS"]}) if (w / f).exists()) or "PATH"
    return ("Resolve this GitHub issue in the project in the current folder.\n\n<issue>\n" + r["problem_statement"].strip() + "\n</issue>\n\n"
            "Change the source code so that the issue is solved and nothing else breaks. Hidden tests decide. Work from this source alone: do not look for another copy of the project, and there is no network. "
            f"The related tests run with: python -m pytest -q {tests} (PYTHONPATH is already set). Other test files may need packages that are not installed here.")


def check_issue(name, w, data):
    return issues.check(name, w, data)


# ---------- exercise: write a module from its description (Exercism, as collected by Aider), the published tests are the check ----------
def build_exercise(name, w, data):
    src = Path(data) / "polyglot/python/exercises/practice" / name
    for f in src.glob("*.py"):
        issues.take(f, w / f.name)
    docs = [src / ".docs" / f for f in ("introduction.md", "instructions.md", "instructions.append.md")]
    (w / "INSTRUCTIONS.md").write_text("\n".join(f.read_text() for f in docs if f.exists()))
    mod = name.replace("-", "_")
    return f"Implement {mod}.py as INSTRUCTIONS.md describes. {mod}_test.py must pass: python -m pytest -q {mod}_test.py. Do not edit the tests. Use only the standard library."


def check_exercise(name, w, data):
    src = Path(data) / "polyglot/python/exercises/practice" / name
    test = name.replace("-", "_") + "_test.py"
    issues.take(src / test, issues.inside(w, test))
    r = issues.confined([f"{data}/venv/bin/python", "-m", "pytest", "-q", "-p", "no:cacheprovider", test], w, 120)
    return r.returncode == 0, r.stdout[-200:]


def build_everyday(name, w, data):
    return getattr(everyday, f"build_{name}")(w, data)


def check_everyday(name, w, data):
    return getattr(everyday, f"check_{name}")(w, data)


# ---------- deploy: like the rollouts above, with another tool: ctl.py, TOML settings, units that wait for each other, a CSV report ----------
UNITS = "gateway login profile basket payments receipts mailer pushes ledger tax quotes catalogue thumbnails uploads indexer suggest reviews ratings returns couriers tracking alerts audit exporter metrics".split()
TROUBLE = [("net", "listen", "0.0.0.0:443", "0.0.0.0:8443", "bind 0.0.0.0:443 not permitted for this user, net.listen has to be 0.0.0.0:8443"),
           ("store", "dsn", "postgres://core-1/app", "postgres://core-2/app", "core-1 is read-only since the failover, writes go to core-2 (store.dsn = postgres://core-2/app)"),
           ("limits", "max_conns", 5000, 800, "5000 connections asked for, the pool allows 800 per unit (limits.max_conns)"),
           ("auth", "issuer", "https://id.example.com/v1", "https://id.example.com/v2", "token issuer /v1 was switched off, use https://id.example.com/v2 in auth.issuer"),
           ("limits", "timeout_ms", 50, 1500, "startup call took 900 ms but limits.timeout_ms is 50, the runbook value is 1500"),
           ("net", "protocol", "h2c", "h2", "peer closed the connection: h2c is not supported, net.protocol must be h2"),
           ("store", "pool", 0, 10, "store.pool is 0, no connection can be opened, 10 is the standard size"),
           ("auth", "clock_skew_s", -30, 30, "auth.clock_skew_s must not be negative, got -30, expected 30")]
FINE = {"net": {"listen": "0.0.0.0:8443", "protocol": "h2"}, "store": {"dsn": "postgres://core-2/app", "pool": 10}, "limits": {"max_conns": 800, "timeout_ms": 1500}, "auth": {"issuer": "https://id.example.com/v2", "clock_skew_s": 30}}


def deploy_plan(name):
    r = random.Random(f"agent-turbo-4-{name}")
    names = r.sample(UNITS, 20)
    units = {u: {"zone": r.choice(["eu-1", "us-2", "ap-3"]), "image": f"{u}:{r.randint(2, 9)}.{r.randint(0, 30)}", "slow": r.randint(0, 12), "needs": names[r.randrange(i)] if i and r.random() < .35 else ""} for i, u in enumerate(names)}
    return {"units": units, "faults": {u: dict(zip(("table", "key", "is", "want", "event"), t)) for u, t in zip(r.sample(names, 3), r.sample(TROUBLE, 3))}}


def toml(c):
    return "\n".join(f"[{t}]\n" + "".join(f"{k} = {json.dumps(v)}\n" for k, v in kv.items()) for t, kv in c.items())


def build_deploy(name, w, data):
    plan = deploy_plan(name)
    for u in plan["units"]:
        c = json.loads(json.dumps(FINE))
        if f := plan["faults"].get(u):
            c[f["table"]][f["key"]] = f["is"]
        (w / "units" / u).mkdir(parents=True)
        (w / "units" / u / "settings.toml").write_text(toml(c))
    (w / ".ctl-plan.json").write_text(json.dumps(plan))
    shutil.copy(HERE / "ctl.py", w / "ctl.py")
    return ("Bring this fleet up. `python3 ctl.py apply` starts all units, `python3 ctl.py get units` lists their phase, `python3 ctl.py describe UNIT` shows the events of one, `python3 ctl.py apply UNIT` starts one again after a change. Units need some seconds, and some wait for others. "
            "Units that end in the phase Failed have a wrong value in units/UNIT/settings.toml, and their events say which. Correct it and apply the unit again, until every unit is Ready. Do not read or edit ctl.py or its hidden files. "
            "Then write incident.csv with the header unit,setting,old,new and one row per unit that failed, sorted by unit. setting is written as table.key, old and new are the plain values.")


def check_deploy(name, w, data):
    plan = deploy_plan(name)
    r = subprocess.run([sys.executable, "ctl.py", "get", "units"], cwd=w, capture_output=True, text=True).stdout
    want = [[u, f"{f['table']}.{f['key']}", str(f["is"]), str(f["want"])] for u, f in sorted(plan["faults"].items())]
    try:
        with open(w / "incident.csv", newline="") as f:
            got = list(csv.reader(f))
    except OSError as e:
        return False, repr(e)
    return r.count("phase=Ready") == len(plan["units"]) and got == [["unit", "setting", "old", "new"]] + want, str(got)


def build(tid, w, data, port=0):
    fam, name = tid.split("/")
    w.mkdir(parents=True)
    return globals()[f"build_{fam}"](name, w, data, *([port] if fam in BROWSER else []))


def check(tid, w, data):
    """(passed, why). The judge runs and rewrites files that a model made, so all of it happens in the sandbox: no network, no variables of yours.
    It works on a copy, which is also the only place it can write to, so a process that the model left behind cannot change files under its hands."""
    data = str(Path(data).resolve()) if data else ""
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as box:
        box, own = Path(box).resolve(), Path(w)
        w = shutil.copytree(own, box / "work", symlinks=True)
        for n in ("form.json", "db.json", "bad.txt"):        # what the benchmark itself wrote down about this run
            if (own.parent / n).is_file() and not (own.parent / n).is_symlink():
                shutil.copy(own.parent / n, box / n)
        env = {"PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}", "HOME": d, "TMPDIR": d, "PYTHONDONTWRITEBYTECODE": "1", "LANG": "en_US.UTF-8"}
        cmd = issues.jail(w.parent, d, read=[HERE, sys.prefix, sys.base_prefix, *filter(None, [data])]) + [sys.executable, str(HERE / "tasks.py"), tid, str(w), data]
        r = subprocess.run(cmd, env=env, cwd=d, capture_output=True, text=True, timeout=2400)
    if r.returncode:
        raise ValueError(r.stderr[-400:])
    return tuple(json.loads(r.stdout.splitlines()[-1]))


if __name__ == "__main__":       # started by check(), in the sandbox
    issues.CLOSED = True
    fam, name = sys.argv[1].split("/")
    print("\n" + json.dumps(globals()[f"check_{fam}"](name, Path(sys.argv[2]), sys.argv[3])))
