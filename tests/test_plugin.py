import argparse, importlib.machinery, importlib.util, json, os, re, shutil, subprocess, sys, tempfile, textwrap, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "skills/agent-turbo/SKILL.md").read_text()
sys.path.insert(0, str(ROOT / "bench"))


class HookTests(unittest.TestCase):
    def hook(self, event, root=ROOT, **data):
        """Run the command registered in hooks.json, the way Claude Code does."""
        (entry,) = json.loads((ROOT / "hooks/hooks.json").read_text())["hooks"][event]
        r = subprocess.run(["sh", "-c", entry["hooks"][0]["command"]], input=json.dumps({"hook_event_name": event, "session_id": "s1", **data}),
                           env={**os.environ, "CLAUDE_PLUGIN_ROOT": str(root)}, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]

    def test_main_session_and_workers_get_the_rules(self):
        for event in ("SessionStart", "SubagentStart"):
            text = self.hook(event)["additionalContext"]
            self.assertIn(f"{ROOT}/bin", text)                     # for a shell without the plugin on PATH
            self.assertNotIn("description:", text)
            for keep in ("one real check", "unverified", "Never include secrets"):
                self.assertIn(keep, text)

    def test_no_hook_sees_prompts_files_or_tool_output(self):
        """Version 2 attached files that a prompt named, also files the user's permission rules deny."""
        self.assertEqual(set(json.loads((ROOT / "hooks/hooks.json").read_text())["hooks"]), {"SessionStart", "SubagentStart"})

    def test_missing_rules_do_not_block_the_session(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(ROOT / "hooks", Path(d, "hooks"))
            r = subprocess.run([sys.executable, Path(d, "hooks/turbo.py")], input='{"hook_event_name": "SessionStart"}', capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (1, ""))      # 1 is a visible warning, 2 would block some events
        self.assertIn("continuing without it", r.stderr)


class ResultTests(unittest.TestCase):
    def test_readme_numbers_come_from_the_saved_runs(self):
        import analyze as an
        path, readme = ROOT / "bench/results/final.jsonl", (ROOT / "README.md").read_text()
        rows, by = an.load(path)
        everything = sorted({r["task"] for r in rows})
        main = [t for t in everything if not t.startswith(("webform", "wizard"))]
        self.assertEqual((len(everything), len(main)), (60, 52))
        self.assertEqual([{len(by[arm, t]) for t in everything} for arm in ("none", "trimmed", "v4", "efficient")], [{2}, {2}, {2}, {1}])
        cost, show = an.MEASURES["listed cost"], lambda x: "{:.0%} ({:.0%} to {:.0%})".format(*x)
        head = readme[:readme.index("## Install")]
        for base in ("none", "trimmed"):
            for f in (an.tokens, cost):
                point, low, high = an.saving(by, base, "v4", main, f)
                self.assertIn(f"{point:.0%}", head)
                self.assertIn(f"{low:.0%} to {high:.0%}", head)
        for arm in ("none", "efficient", "trimmed", "v4-worker", "v4"):
            self.assertIn(f"| {sum(r['ok'] for t in main for r in by[arm, t])}/{sum(len(by[arm, t]) for t in main)} |", readme)
            self.assertIn(f"{an.per_pass(by, arm, main, an.tokens):,.0f}", readme)
        for part in ("worker", "code", "test", "watch", "form", "rules"):
            ts = sorted({t for arm, t in by if arm == f"v4-{part}"})
            self.assertIn(f"| {show(an.saving(by, f'v4-{part}', 'v4', ts, an.tokens))} | {show(an.saving(by, f'v4-{part}', 'v4', ts, cost))} |", readme)
        for fam in sorted({t.split("/")[0] for t in main}):
            ts = [t for t in main if t.startswith(fam + "/")]
            for base in ("none", "trimmed"):
                self.assertIn(f"| {show(an.saving(by, base, 'v4', ts, an.tokens))} | {show(an.saving(by, base, 'v4', ts, cost))} |", readme)
        _, by = an.load(path.with_name("sonnet.jsonl"))
        self.assertIn(show(an.saving(by, "none", "v4", main, an.tokens)) + " fewer tokens", readme)


class HelperTests(unittest.TestCase):
    def watch(self, *a):
        return subprocess.run([ROOT / "bin/turbo-watch", *a], capture_output=True, text=True)

    def test_watch_waits_for_a_match_or_for_quiet(self):
        with tempfile.TemporaryDirectory() as d:
            count = f"n=$(cat {d}/n 2>/dev/null || echo 0); [ $n -lt 4 ] && n=$((n+1)); echo $n > {d}/n; echo step $n"
            r = self.watch("--until", "step 3", "--every", "0.05", "--", count)
            self.assertEqual((r.returncode, r.stdout.splitlines()[0]), (0, "step 3"))
            r = self.watch("--every", "0.05", "--settle", "0.4", "--", count)
            self.assertEqual((r.returncode, r.stdout.splitlines()[0]), (0, "step 4"))
            Path(d, "n").unlink()
            r = self.watch("--until", "step [0-9]", "--every", "0.05", "--settle", "0.4", "--", count)      # a pattern that matches from the start
            self.assertEqual((r.returncode, r.stdout.splitlines()[0]), (0, "step 4"))

    def test_watch_says_when_the_limit_was_reached(self):
        r = self.watch("--until", "never", "--every", "0.05", "--limit", "0.2", "--", "echo", "still going")
        self.assertEqual(r.returncode, 3)
        self.assertIn("NOT finished", r.stdout)

    @unittest.skipUnless(subprocess.run([sys.executable, "-c", "import pytest"], capture_output=True).returncode == 0, "needs pytest")
    def test_failing_tests_point_to_the_wrong_function(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "shop.py").write_text(textwrap.dedent('''
                def fee(x):
                    return 1
                def total(prices):
                    """Add everything up."""
                    return sum(prices) - fee(prices)
                def label(x):
                    return str(x)
                def pay(n):
                    assert n < 0
                    return n
            '''))
            Path(d, "test_shop.py").write_text("import shop\ndef test_total(): assert shop.total([1, 2]) == 4\ndef test_fee(): assert shop.fee(0) == 1\n"
                                               "def test_label(): assert shop.label(1) == '1'\ndef test_pay(): assert shop.pay(3) == 3\n")
            env = {**os.environ, "PYTHON": sys.executable, "PYTHONDONTWRITEBYTECODE": "1"}
            r = subprocess.run([ROOT / "bin/turbo-test"], cwd=d, env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertRegex(r.stdout, r"shop.py:4 total")
            self.assertRegex(r.stdout, r"RAISED HERE +10 +assert n < 0")
            self.assertNotIn("shop.py:7 label", r.stdout)
            self.assertIn("2 failed, 2 passed", r.stdout)
            r = subprocess.run([ROOT / "bin/turbo-test", "-k", "fee"], cwd=d, env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)
            self.assertNotIn("Functions most linked", r.stdout)


class CodeTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = Path(d.name).resolve()
        (self.d / "shop").mkdir()
        (self.d / "shop/cart.py").write_text("import re\n\nCODE_RE = re.compile('[a-z]+')\n\n\nclass Cart:\n    def total(self):\n        return 1\n\n    def apply_coupon(self, code):\n        return CODE_RE.match(code)\n")
        (self.d / "shop/other.py").write_text("def ship(x):\n    return x\n")
        (self.d / "ui.js").write_text("function showCoupon(code) {\n  return code;\n}\n")
        (self.d / "test_cart.py").write_text("def test_coupon():\n    apply_coupon('A1')\n")

    def run_in(self, tool, *a, text=""):
        return subprocess.run([ROOT / "bin" / tool, *a], cwd=self.d, input=text, capture_output=True, text=True)

    def test_find_prints_the_function_what_it_uses_and_the_test(self):
        out = self.run_in("turbo-find", "coupon", "code", "nowhere").stdout
        self.assertIn("not in the source: nowhere", out)
        self.assertIn("tests that fit: test_coupon test_cart.py:1", out)
        self.assertRegex(out, r"--- shop/cart.py:10 apply_coupon\n +10     def apply_coupon")
        self.assertIn("ui.js:1 showCoupon", out)
        self.assertRegex(out, r"--- shop/cart.py:3 CODE_RE.*\n +3 CODE_RE = ")
        self.assertNotIn("def ship", out)

    def edit(self, *blocks):
        return self.run_in("turbo-edit", text="".join(f"{p}\n<<<<<<< SEARCH\n{a}=======\n{b}>>>>>>> REPLACE\n" for p, a, b in blocks))

    def test_edit_changes_all_files_or_none(self):
        cart, other = self.d / "shop/cart.py", self.d / "shop/other.py"
        before = cart.read_text()
        r = self.edit(("shop/cart.py", "        return 1\n", "        return 2\n"), ("shop/other.py", "    return y\n", "    return z\n"))
        self.assertEqual((r.returncode, cart.read_text()), (1, before))
        self.assertIn("the closest place is:\n    1 def ship(x):\n    2     return x", r.stderr)
        r = self.edit(("shop/cart.py", "        return 1\n", "        return 2\n"), ("shop/other.py", "    return x\n", "    return z\n"), ("shop/new/a.txt", "", "hi\n"))
        self.assertEqual((r.returncode, r.stdout), (0, "shop/cart.py:8 changed\nshop/other.py:2 changed\nshop/new/a.txt:1 changed\n"))
        self.assertEqual((cart.read_text(), other.read_text(), (self.d / "shop/new/a.txt").read_text()), (before.replace("return 1", "return 2"), "def ship(x):\n    return z\n", "hi\n"))

    def test_edit_refuses_what_is_unclear_or_outside(self):
        (self.d / "two.txt").write_text("a\nb\na\n")
        for block, say in ((("two.txt", "a\n", "c\n"), "occur 2 times, at lines 1, 3"), (("../x.txt", "", "c\n"), "outside the current folder"), (("two.txt", "", "c\n"), "the file exists"), (("no.txt", "a\n", "c\n"), "no such file")):
            r = self.edit(block)
            self.assertEqual(r.returncode, 1)
            self.assertIn(say, r.stderr)
        self.assertEqual((self.d / "two.txt").read_text(), "a\nb\na\n")
        self.assertIn("not closed", self.run_in("turbo-edit", text="two.txt\n<<<<<<< SEARCH\na\n").stderr)

    def test_edit_keeps_line_ends_and_reports_broken_python(self):
        (self.d / "w.txt").write_bytes(b"a\r\nb\r\n")
        self.edit(("w.txt", "b\n", "c\nd\n"))
        self.assertEqual((self.d / "w.txt").read_bytes(), b"a\r\nc\r\nd\r\n")
        r = self.edit(("shop/other.py", "    return x\n", "    return (x\n"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("SYNTAX ERROR in shop/other.py:2", r.stderr)


def load_form():
    loader = importlib.machinery.SourceFileLoader("turbo_form", str(ROOT / "bin/turbo-form"))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("turbo_form", loader))
    loader.exec_module(m)
    return m


class FormRuleTests(unittest.TestCase):
    """The decisions of turbo-form, without a browser."""

    def setUp(self):
        self.m = load_form()

    def plan(self, raw, *fields, map={}, records=None):
        page = {"fields": [{"i": i, "type": "text", "label": "", "name": "", "group": "", "pick": False, "value": "", "shown": "", "checked": False, "required": False,
                            "bad": "", "max": -1, "options": [], **f} for i, f in enumerate(fields)]}
        for f in page["fields"]:
            f["ask"] = f["group"] if f["pick"] else f["label"]
        form = self.m.Form.__new__(self.m.Form)
        form.a = argparse.Namespace(map=map, ignore=[])
        form.known = {"map": {}, "ignore": [], "shown": [], "used": {}, "digits": []}
        form.start(raw, False, records or [raw])
        return form, *form.plan(page)

    def test_names_that_match_and_names_that_must_not(self):
        for a, b in (("acct_type", "Account Type"), ("mrn", "Medical Record Number"), ("dob", "Date of Birth"), ("birth", "Date of birth (YYYY-MM-DD)"), ("Allergies", "I have allergies")):
            self.assertGreater(self.m.overlap(a, b), 0, (a, b))
        for a, b in (("contract", "Contact name"), ("card_brand", "Card type"), ("id", "Paid"), ("company", "Full name")):
            self.assertEqual(self.m.overlap(a, b), 0, (a, b))

    def test_a_similar_name_is_used_and_reported(self):
        form, todo, _, wrong = self.plan({"email": "a@b.c", "Allergies": True}, {"label": "Email address"}, {"label": "I have allergies", "type": "checkbox"})
        self.assertEqual((todo, wrong), ([[0, "fill", "a@b.c"], [1, "click", ""]], []))
        self.assertEqual(len([k for k in form.notes if k.split(':')[0] not in self.m.MILD]), 2)

    def test_an_answer_nobody_used_is_reported_as_left(self):
        form, *_ = self.plan({"Name": "Ada", "secret handshake": "xyz", "note": "", "flag": False}, {"label": "Name"})
        self.assertEqual(form.left(), ["secret handshake"])

    def test_a_box_is_asked_for_when_a_yes_or_no_is_left_over(self):
        wrong = self.plan({"mktg": False}, {"label": "Send me the newsletter", "type": "checkbox"})[3]
        self.assertIn("newsletter", wrong[0])

    def test_a_question_that_says_not_is_never_matched_by_itself(self):
        """'newsletter: yes' must not tick 'Do not send me the newsletter'."""
        for label, name in (("Do not send me the newsletter", ""), ("Don\u2019t send me the newsletter", "newsletter"), ("Unsubscribe from the newsletter", "nl")):
            _, todo, _, wrong = self.plan({"newsletter": True}, {"label": label, "name": name, "type": "checkbox"})
            self.assertEqual(todo, [], label)
            self.assertIn("newsletter", wrong[0])
        choice = {"label": "Status", "type": "select", "options": [("Not employed", "n"), ("Employed", "e")]}
        self.assertEqual(self.plan({"status": "employed"}, choice)[1], [[0, "select", "e"]])
        self.assertEqual(self.plan({"months": 24}, {"label": "Months", "type": "select", "options": [("12 months", "12"), ("24 months", "24")]})[1], [[0, "select", "24"]])
        self.assertEqual(self.plan({"newsletter": True}, {"label": "Do not send me the newsletter", "type": "checkbox"}, map={"do not send me the newsletter": None})[1], [])
        self.assertEqual(self.plan({"do_not_send_newsletter": True}, {"label": "Do not send me the newsletter", "type": "checkbox"})[1], [[0, "click", ""]])

    def test_two_equal_candidates_are_a_question_not_a_guess(self):
        wrong = self.plan({"home phone": "1", "work phone": "2"}, {"label": "Phone", "required": True})[3]
        self.assertIn("no answer for 'Phone'", wrong[0])

    def test_choices_decide_between_similar_names(self):
        rows = [{"workshop": "Yes", "workshop_session": "Design"}, {"workshop": "No", "workshop_session": None}]
        radio = [{"label": x, "value": x, "type": "radio", "group": "Attend a workshop?", "pick": True} for x in ("Yes", "No")]
        select = {"label": "Workshop", "type": "select", "options": [("", ""), ("Databases", "1"), ("Design", "2")]}
        _, todo, _, wrong = self.plan(rows[0], *radio, select, records=rows)
        self.assertEqual((todo, wrong), ([[0, "click", ""], [2, "select", "2"]], []))

    def test_a_value_that_does_not_fit_stops(self):
        for field, value, say in (({"type": "checkbox"}, "maybe", "not yes or no"), ({"type": "select", "options": [("A", "a")]}, "B", "has no option"),
                                  ({"type": "date"}, "02/01/2027", "read in two ways"), ({"max": 3}, "abcd", "takes 3 characters"), ({"type": "file"}, "/no/such/file", "needs a file")):
            _, todo, files, wrong = self.plan({"Q": value}, {"label": "Q", **field})
            self.assertEqual((todo, files), ([], []))
            self.assertIn(say, wrong[0])

    def test_dates_times_and_numbers_get_the_form_the_browser_wants(self):
        for kind, given, want in (("date", "1951/09/28", "1951-09-28"), ("date", "Feb 1, 2027", "2027-02-01"), ("date", "28/09/1951", "1951-09-28"), ("time", "6:30 PM", "18:30"), ("time", "12:05 am", "00:05")):
            self.assertEqual(self.m.plain(kind, given), want)
        self.assertEqual(self.plan({"Pay": "$4,569.50"}, {"label": "Pay", "type": "number"})[1], [[0, "fill", "4569.50"]])


@unittest.skipUnless(shutil.which("agent-browser"), "needs agent-browser")
class FormBrowserTests(unittest.TestCase):
    PORT = 18473

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.box = Path(d.name).resolve()
        (self.box / "c.json").write_text("{}")
        self.env = {**os.environ, "AGENT_BROWSER_SESSION": f"turbo-test-{os.getpid()}", "AGENT_BROWSER_CONFIG": str(self.box / "c.json"), "TMPDIR": str(self.box)}
        self.addCleanup(lambda: subprocess.run(["agent-browser", "close"], env=self.env, capture_output=True))

    def form(self, rows, *a):
        (self.box / "a.json").write_text(json.dumps(rows))
        r = subprocess.run([ROOT / "bin/turbo-form", self.box / "a.json", *a], env=self.env, capture_output=True, text=True)
        self.assertIn(r.returncode, (0, 3), r.stderr)
        return r.stdout

    def test_records_with_other_names_are_asked_about_once_and_sent_once(self):
        import tasks
        (self.box / "form.json").write_text(json.dumps(tasks.form_def("job")))
        port = self.PORT
        site = subprocess.Popen([sys.executable, ROOT / "bench/site.py", str(port), self.box / "form.json", self.box / "db.json"])
        self.addCleanup(lambda: (site.kill(), site.wait()))
        time.sleep(1)
        want = tasks.form_records("job")
        rows = [{"applicant": d["full_name"], "email": d["email"], "phone": f"({d['phone'][:3]}) {d['phone'][3:]}", "country": d["country"], "school": d["school"], "degree": d["degree"], "sponsor": d["sponsor"],
                 "visa": d["visa"] or None, "motivation": d["why"], "start_month": d["start"], "wfh": bool(d["remote"]), "row_id": n} for n, d in enumerate(want, 1)]
        out = self.form(rows, "--url", f"http://127.0.0.1:{port}/", "--submit")
        self.assertIn("no answer for 'Full name'", out)
        out = self.form(rows, "--submit", "--resume", "1", "--ignore", "row_id",
                        "--map", '{"Full name": "applicant", "Why do you want this job?": "motivation", "I am open to remote work": "wfh"}')
        for _ in range(2):                                      # doubtful matches are shown once per new question
            if "SUBMITTED" in out.splitlines()[-1] or "[2/2] SUBMITTED" in out:
                break
            self.assertIn("Not sent yet", out)
            out = self.form(rows, "--submit", "--resume", re.search(r"--resume (\d)", out)[1])
        got = [{k: v for k, v in x.items() if k != "code"} for x in json.loads((self.box / "db.json").read_text())]
        self.assertEqual(got, want)

    def test_one_page_with_a_box_a_date_and_two_equal_questions(self):
        (self.box / "p.html").write_text("""<title>t</title><main><form onsubmit="event.preventDefault();document.querySelector('main').innerHTML='Done '+JSON.stringify([...new FormData(this)])">
            <label>Name<input name=n></label><label><input type=checkbox name=a> I have allergies</label><label>Visit<input type=date name=d></label><label>Card<input type=file name=f></label>
            <fieldset><legend>Billing</legend><label>City<input name=x></label></fieldset><fieldset><legend>Shipping</legend><label>City<input name=y></label></fieldset><button>Submit</button></form></main>""")
        url = (self.box / "p.html").as_uri()
        full = {"Name": "Ada", "Visit": "Feb 1, 2027", "Billing city": "Rome", "Shipping city": "Oslo"}
        out = self.form({**full, "I have allergies": True, "Totally unknown key": "xyz"}, "--url", url, "--submit")
        self.assertIn("Not sent. No question used these answers: {'Totally unknown key': 'xyz'}", out)
        out = self.form({**full, "I have allergies": True}, "--url", url, "--submit")
        self.assertIn('Done [["n","Ada"],["a","on"],["d","2027-02-01"]', out)
        self.assertIn('["x","Rome"],["y","Oslo"]', out)
        self.assertIn("no answer for 'Card', left empty", out)
        out = self.form(full, "--url", url, "--submit")
        self.assertIn("no answer for 'I have allergies', left unticked", out)


if __name__ == "__main__":
    unittest.main()
