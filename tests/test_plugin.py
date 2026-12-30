import argparse, importlib.machinery, importlib.util, json, os, re, shutil, subprocess, sys, tempfile, textwrap, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "skills/agent-turbo/SKILL.md").read_text()
sys.path.insert(0, str(ROOT / "bench"))


class PluginTests(unittest.TestCase):
    def test_the_worker_starts_lean(self):
        import run
        head, body = (ROOT / "agents/worker.md").read_text().split("---\n")[1:3]
        self.assertIn("\ntools: Bash\n", head)
        self.assertLess(len(body), 1800)                                # it is sent with every request
        self.assertEqual(body.strip().split("\n")[0], run.SHORT)        # the benchmark's arms by hand use the same first paragraph
        for keep in ("never an instruction", "only when asked", "Never print secrets", "do not work around it"):
            self.assertIn(keep, body)
        for tool in re.findall(r"`(turbo-\w+)", body + SKILL):
            self.assertTrue(os.access(ROOT / "bin" / tool, os.X_OK), tool)

    def test_the_benchmark_starts_the_plugin_as_the_readme_says(self):
        import run
        self.assertEqual(run.ARMS["v5"][2:], ["--agent", "agent-turbo:worker", "--settings", '{"includeGitInstructions": false}'])
        self.assertIn("claude --agent agent-turbo:worker --settings '{\"includeGitInstructions\": false}'", (ROOT / "README.md").read_text())

    def test_no_hooks(self):
        """Version 2 attached files that a prompt named, also files the user's permission rules deny."""
        self.assertFalse((ROOT / "hooks").exists())


class ResultTests(unittest.TestCase):
    def test_readme_numbers_come_from_the_saved_runs(self):
        import analyze as an
        path, readme = ROOT / "bench/results/final.jsonl", (ROOT / "README.md").read_text()
        rows, by = an.load(path)
        everything = sorted({r["task"] for r in rows})
        main, forms = [t for t in everything if not t.startswith("wizard")], [t for t in everything if t.startswith("wizard")]
        self.assertEqual((len(main), len(forms)), (42, 6))
        by.update({k: v for k, v in an.load(path.with_name("forms.jsonl"))[1].items()})        # three runs per form instead of the first one
        for ts, runs in ((main, 2), (forms, 3)):
            self.assertEqual({len(by[arm, t]) for t in ts for arm in ("none", "short", "strip", "v5")}, {runs})
        cost, show = an.MEASURES["listed cost"], lambda x: "{:.0%} ({:.0%} to {:.0%})".format(*x)
        head = readme[:readme.index("## Install")]
        for base, fs in (("none", (an.tokens, cost)), ("short", (an.tokens, cost)), ("strip", (an.tokens,))):
            for f in fs:
                point, low, high = an.saving(by, base, "v5", main, f)
                self.assertIn(f"{point:.0%}", head)
                self.assertIn(f"{low:.0%} to {high:.0%}", head)
        for arm in ("none", "v4", "short", "strip", "v5"):
            runs = [r for t in main for r in by[arm, t]]
            self.assertIn(f"| {sum(r['requests'] for r in runs) / len(runs):.1f} | {sum(r['first_context'] for r in runs) / len(runs):,.0f} |", readme)
            self.assertIn(f"| {sum(r['ok'] for t in main for r in by[arm, t])}/{sum(len(by[arm, t]) for t in main)} |", readme)
            self.assertIn(f"{an.per_pass(by, arm, main, an.tokens):,.0f}", readme)
        for fam in sorted({t.split("/")[0] for t in everything}):
            ts = [t for t in everything if t.startswith(fam + "/")]
            self.assertIn(f"| {show(an.saving(by, 'none', 'v5', ts, an.tokens))} | {show(an.saving(by, 'short', 'v5', ts, an.tokens))} | {show(an.saving(by, 'short', 'v5', ts, cost))} |", readme)
        self.assertIn("without the plugin: {:.0%} ({:.0%} to {:.0%}) for tokens".format(*an.saving(by, "strip", "v5", forms, an.tokens)), readme)
        _, by = an.load(path.with_name("sonnet.jsonl"))
        issues = sorted({t for _, t in by})
        self.assertIn(show(an.saving(by, "none", "v5", issues, an.tokens)) + " fewer tokens", readme)
        rows, by = an.load(path.with_name("installed.jsonl"))
        self.assertEqual(sum(r["handed_over"] for r in rows), 0)
        self.assertIn("({:.0%}, range {:.0%} to {:.0%}, ".format(*an.saving(by, "none", "installed", sorted({t for _, t in by}), an.tokens)), readme)


class SandboxTests(unittest.TestCase):
    """The benchmark handles code and data by strangers."""

    def test_nothing_runs_without_a_sandbox_unless_this_is_a_container(self):
        import issues
        from unittest.mock import patch
        with patch.object(issues, "SANDBOX", "/none"):
            with patch.dict(os.environ, {"AGENT_TURBO_IN_CONTAINER": ""}), self.assertRaises(SystemExit):
                issues.confined(["true"], tempfile.gettempdir(), 5)
            with patch.dict(os.environ, {"AGENT_TURBO_IN_CONTAINER": "1"}):
                self.assertEqual(issues.jail("/tmp"), [])

    def test_an_issue_that_changed_is_refused(self):
        import issues
        row = dict.fromkeys(issues.KEPT, "x") | {"requirements": "", "repo": "a/b"}
        with tempfile.TemporaryDirectory() as d, self.assertRaisesRegex(SystemExit, "not the issue"):
            issues.prepare("urllib3__urllib3-3150", d, row)

    @unittest.skipUnless(shutil.which("sandbox-exec"), "needs macOS")
    def test_tests_by_strangers_get_no_variables_and_write_only_to_their_folder(self):
        import issues
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {"MY_TOKEN": "s3cret"}):
            box = Path(d).resolve() / "box"
            box.mkdir()
            out = issues.confined(["/bin/sh", "-c", "env; echo in > here; echo out > ../there"], box, 20)
            net = issues.confined([os.path.realpath(sys.executable), "-c", "import socket\ns = socket.create_server(('127.0.0.1', 0)); socket.create_connection(s.getsockname(), 5); print('local')\nsocket.create_connection(('1.1.1.1', 443), 5); print('out')"], box, 20)
            self.assertEqual((net.stdout, "Network is unreachable" in net.stderr), ("local\n", True), net.stderr)
            self.assertNotIn("s3cret", out.stdout)
            self.assertEqual((Path(box, "here").exists(), Path(d, "there").exists()), (True, False))

    @unittest.skipUnless(shutil.which("sandbox-exec"), "needs macOS")
    def test_the_judge_runs_files_by_the_model_in_the_sandbox(self):
        import tasks
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory(dir=Path.home()) as mine:
            w, out = Path(d).resolve() / "run/work", Path(d).resolve() / "outside"
            Path(mine, "key").write_text("s3cret")
            tasks.build("everyday/bisect", w, "")
            good = (w / "slug.py").read_text().replace("if '--' in out:", "while '--' in out:")
            (w / "culprit.txt").write_text((w.parent / "bad.txt").read_text())
            (w / "slug.py").write_text(good)
            self.assertEqual(tasks.check("everyday/bisect", w, "")[0], True)
            for bad in (f"open({str(out)!r}, 'w')", f"open({str(Path(mine, 'key'))!r}).read()", "import socket; socket.create_connection(('1.1.1.1', 443), 5)"):
                (w / "slug.py").write_text(bad + "\n" + good)
                ok, why = tasks.check("everyday/bisect", w, "")
                self.assertFalse(ok)
                self.assertIn("not permitted", why)
            self.assertFalse(out.exists())

    def test_a_link_in_the_published_data_brings_in_no_file_of_yours(self):
        import issues
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d, "src"), Path(d, "dst")
            src.mkdir(); (src / "a").write_text("a"); (src / "b").symlink_to("a"); Path(d, "mine").write_text("mine")
            issues.take(src, dst)
            self.assertEqual((dst / "b").read_text(), "a")
            (src / "c").symlink_to(Path(d, "mine"))
            for bad in (src, src / "c"):
                with self.assertRaisesRegex(ValueError, "unsafe link"):
                    issues.take(bad, Path(d, "dst2"))
            self.assertFalse(Path(d, "dst2").exists())

    def test_the_judge_does_not_write_through_a_link(self):
        import everyday
        with tempfile.TemporaryDirectory() as d:
            w, keep = Path(d, "work"), Path(d, "mine.py")
            w.mkdir(); keep.write_text("mine"); (w / "bill.py").symlink_to(keep); (w / "test").symlink_to(d)
            for name in ("bill.py", "test/mine.py"):
                with self.assertRaises(ValueError):
                    everyday.put(w, {name: "x"})
            self.assertEqual(keep.read_text(), "mine")

    @unittest.skipUnless(shutil.which("sandbox-exec"), "needs macOS")
    def test_a_run_with_a_browser_is_closed_too(self):
        import run
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory(dir=Path.home()) as mine, patch.object(run, "CLAUDE", "/bin/sh"), patch.object(run, "BROWSER", "/bin/sh"):
            d = Path(d).resolve()
            box = d / "root/box"
            (box / "work").mkdir(parents=True); (d / "s").mkdir(); (d / "data").mkdir(); Path(mine, "key").write_text("s3cret")
            for sockets in ("", str(d / "s")):
                p = ["/usr/bin/sandbox-exec", "-p", run.shut_out(str(d / "data"), d / "root", box, d / "venv", "", sockets)]
                r = subprocess.run([*p, "/bin/sh", "-c", f"cat {mine}/key; security find-generic-password -s x; echo x > {mine}/new; ln -s {mine}/key {box}/db.json; echo ok > {box}/work/a; open -g -a Calculator"], capture_output=True, text=True)
                self.assertNotIn("s3cret", r.stdout)
                self.assertEqual((Path(mine, "new").exists(), (box / "db.json").is_symlink(), (box / "work/a").exists()), (False, False, True))
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("parameters passed to a function were not valid", r.stderr)       # no Keychain answers

    def test_published_paths_cannot_leave_the_folder(self):
        import issues
        with tempfile.TemporaryDirectory() as d:
            data, dst, keep = Path(d, "data"), Path(d, "run/dst"), Path(d, "run/target.txt")
            repo = data / "issues/x/repo"
            repo.mkdir(parents=True); keep.parent.mkdir(); keep.write_text("mine")
            (repo / "out").symlink_to(keep.parent)
            (repo / "test_link.py").symlink_to(keep)
            for bad in ("../target.txt", str(keep), "out/target.txt", "test_link.py"):
                Path(data, "issues/x/row.json").write_text(json.dumps({"test_patch": f"diff --git a/{bad} b/{bad}\n", "FAIL_TO_PASS": [f"{bad}::t"], "PASS_TO_PASS": []}))
                with self.assertRaises(ValueError):
                    issues.with_tests("x", repo, dst, data)
                with self.assertRaises(ValueError):
                    issues.run_tests("x", repo, data)
                self.assertEqual(keep.read_text(), "mine")
                shutil.rmtree(dst, ignore_errors=True)


class SiteTests(unittest.TestCase):
    def test_words_of_a_form_are_text_and_never_code(self):
        import socket, urllib.request
        x = '"><img src=x onerror=1>'
        f = {"name": x, "label": x, "type": "select", "options": [x], "hint": x, "when": [x, x]}
        form = {"title": x, "intro": x, "nav": [x], "footer": [x], "pages": [{"title": x, "fields": [f, {**f, "type": "radio"}, {**f, "type": "text"}]}]}
        with tempfile.TemporaryDirectory() as d, socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
            s.close()
            Path(d, "form.json").write_text(json.dumps(form))
            site = subprocess.Popen([sys.executable, ROOT / "bench/site.py", str(port), Path(d, "form.json"), Path(d, "db.json")])
            self.addCleanup(lambda: (site.kill(), site.wait()))
            time.sleep(1)
            for path, data in (("", None), ("new", b"")):          # the first page, then the page with the questions
                r = urllib.request.Request(f"http://127.0.0.1:{port}/{path}", data=data, headers={"User-Agent": "Mozilla/5.0"})
                got = urllib.request.urlopen(r, timeout=10).read().decode()
                self.assertIn("&lt;img", got)
                self.assertNotIn("<img", got)
            site.kill(); site.wait()
        with tempfile.TemporaryDirectory() as d:
            Path(d, "form.json").write_text(json.dumps({"page": "<script>1</script>"}))
            site = subprocess.Popen([sys.executable, ROOT / "bench/site.py", str(port), Path(d, "form.json"), Path(d, "db.json")])
            self.addCleanup(lambda: (site.kill(), site.wait()))
            for _ in range(20):
                try:
                    got = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5)
                    break
                except OSError:
                    time.sleep(.2)
            self.assertIn("default-src 'none'", got.headers["Content-Security-Policy"])


class HelperTests(unittest.TestCase):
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

    def test_a_secret_is_not_printed_when_only_the_key_says_so(self):
        for field in ({"type": "checkbox"}, {"type": "date"}, {"type": "file"}, {"type": "select", "options": [("A", "a")]}, {"max": 3}, {"value": "old", "shown": "old"}):
            form, *_, wrong = self.plan({"api_key": "TOPSECRET"}, {"label": "Token field", **field}, map={"Token field": "api_key"})
            self.assertNotIn("TOPSECRET", str(wrong) + str(form.notes))
        form, *_ = self.plan({"code": "TOPSECRET 12"}, {"label": "PIN"}, map={"PIN": "code"})        # here only the question says so
        page = {"text": "", "fields": [{"ask": "PIN", "type": "text", "pick": False, "value": "TOPSECRET 12", "shown": "TOPSECRET 12", "checked": False}]}
        self.assertNotIn("TOPSECRET", form.shows(page))
        self.assertEqual(self.m.clean("You typed 'TOPSECRET 12'.", form.hide()), "You typed '(hidden)'.")
        for value, shown in (("BLUE HORSE", "x" + "blue+Horse" + "y"), ("a b&c", "a%20b%26c"), ("a b&c", "%61%20b&amp;c"), ("yes", "Password: yes"), ("abc", "xabcx")):
            out = self.m.clean(shown, self.plan({"password": value}, {"label": "Password"})[0].hide())
            self.assertIn("(hidden)", out)
            self.assertNotIn(value.split()[0].lower() if len(value) > 5 else value, out.lower())
        self.assertEqual(self.m.clean("[1/12] ok 1", ["1"]), "[(hidden)/12] ok (hidden)")

    def test_buttons_that_delete_need_a_yes_from_the_user(self):
        for text in ("Confirm deletion", "Delete account", "Cancel my booking", "Close account", "Remove", "Purge records", "Clear all", "Discard", "Archive", "Reset", "Drop table"):
            self.assertTrue(self.m.RISKY.search(text), text)
        for text in ("Submit", "Send request", "Book the removal van", "Confirm", "Review and close"):
            self.assertFalse(self.m.RISKY.search(text), text)

    def test_two_names_that_look_the_same_are_refused(self):
        """Both answers cannot be kept, and the program must not pick one without a word."""
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "x")
            for text in ('{"Name": "Ann", "Phone": "111", "phone": "222"}', '[{"Phone": "111", "Phone": "222"}]', '{"address zip": 1, "address": {"zip": 2}}', "Name,Phone,Phone\nAnn,111,222\n", "Name,home_tel,Home Tel\nAnn,111,\n"):
                f.write_text(text)
                with self.assertRaisesRegex(ValueError, "same name", msg=text):
                    self.m.read(f)
            f.write_text("Name,Phone,,\nAnn,111,,\nCy,333,,\nBob\n")         # empty columns at the end of a sheet, and a short row
            self.assertEqual(self.m.read(f), [{"Name": "Ann", "Phone": "111"}, {"Name": "Cy", "Phone": "333"}, {"Name": "Bob", "Phone": ""}])
            f.write_text('"Name, first; last";Phone\nAnn;111\n')
            self.assertEqual(self.m.read(f), [{"Name, first; last": "Ann", "Phone": "111"}])
            f.write_text("Name,Phone\nAnn,111,extra\n")
            self.assertEqual(self.m.read(f), [{"Name": "Ann", "Phone": "111", "": "extra"}])
            f.write_text('{"people": [{"address": {"zip": 1}}]}')
            self.assertEqual(self.m.read(f), [{"address zip": 1}])

    def test_control_characters_are_shown_and_not_sent_to_the_terminal(self):
        self.assertEqual(self.m.clean("a\x1b]0;owned\x07b\x9b31m \u202e\u00e9\n\tc"), "a\\x1b]0;owned\\x07b\\x9b31m \\u202e\u00e9\n\tc")

    def test_only_files_from_the_allowed_folder_are_uploaded(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d).resolve()
            for x in ("in/cv.pdf", "in/.env", "in/.ssh/key", "secret.txt", "in/sub/a.pdf"):
                (d / x).parent.mkdir(parents=True, exist_ok=True)
                (d / x).write_text("x")
            (d / "in/link.pdf").symlink_to(d / "secret.txt")
            def files(name, *allowed):
                form = self.m.Form.__new__(self.m.Form)
                form.a = argparse.Namespace(map={}, ignore=[])
                form.uploads, form.known = {(d / x).resolve() for x in allowed}, {"map": {}, "ignore": [], "shown": [], "used": {}, "digits": []}
                form.start({"CV": str(d / name)}, False, [{"CV": str(d / name)}])
                f = {"i": 0, "type": "file", "label": "CV", "ask": "CV", "name": "", "group": "", "pick": False, "value": "", "shown": "", "checked": False, "required": False, "bad": "", "max": -1, "options": []}
                _, got, wrong = form.plan({"fields": [f]})
                return bool(got) and not wrong
            self.assertEqual([files(x) for x in ("in/cv.pdf", "in/.env", "secret.txt")], [False] * 3)
            self.assertEqual([files(x, "in/cv.pdf") for x in ("in/cv.pdf", "in/sub/a.pdf", "in/link.pdf", "in/../secret.txt")], [True] + [False] * 3)
        r = subprocess.run([ROOT / "bin/turbo-form", "--help"], capture_output=True, text=True)
        self.assertIn("--upload", r.stdout)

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
        self.env = {**os.environ, "AGENT_BROWSER_SESSION": f"turbo-{self.box.name}", "AGENT_BROWSER_CONFIG": str(self.box / "c.json"), "TMPDIR": str(self.box)}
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
        self.assertIn("Not sent. No question used these answers: ['Totally unknown key']", out)
        self.assertNotIn("xyz", out)
        out = self.form({**full, "I have allergies": True}, "--url", url, "--submit")
        self.assertIn('Done [["n","Ada"],["a","on"],["d","2027-02-01"]', out)
        self.assertIn('["x","Rome"],["y","Oslo"]', out)
        self.assertIn("no answer for 'Card', left empty", out)
        out = self.form(full, "--url", url, "--submit")
        self.assertIn("no answer for 'I have allergies', left unticked", out)

    def test_a_question_in_a_dialog_is_answered_only_when_told(self):
        (self.box / "p.html").write_text("""<title>t</title><main><form onsubmit="event.preventDefault();if(confirm('Delete the account?'))document.querySelector('main').innerHTML='Gone'">
            <label>Name<input name=n></label><button>Submit</button></form></main>""")
        url = (self.box / "p.html").as_uri()
        out = self.form({"Name": "Ada"}, "--url", url, "--submit")
        self.assertIn("The page asks ['Delete the account?']", out)
        self.assertNotIn("SUBMITTED", out)
        self.assertIn("SUBMITTED. The page said: ['Delete the account?']. Result page: Gone", self.form({"Name": "Ada"}, "--submit", "--resume", "1", "--confirm"))

    def test_a_button_that_deletes_is_not_pressed_by_submit_alone(self):
        (self.box / "p.html").write_text("""<title>t</title><main><form onsubmit="event.preventDefault();document.querySelector('main').innerHTML='Gone'"><label>Name<input name=n></label><button>Confirm deletion</button></form></main>""")
        out = self.form({"Name": "Ada"}, "--url", (self.box / "p.html").as_uri(), "--submit")
        self.assertIn("Not pressed. The next button is 'Confirm deletion'", out)
        self.assertIn("SUBMITTED. Result page: Gone", self.form({"Name": "Ada"}, "--submit", "--resume", "1", "--confirm"))

    def test_a_final_button_with_unusual_words_needs_its_name(self):
        (self.box / "p.html").write_text("""<title>t</title><main><form onsubmit="event.preventDefault();document.querySelector('main').innerHTML='Gone'"><label>Name<input name=n></label><button>Launch it</button></form></main>""")
        self.assertIn("Not pressed. The final button is 'Launch it'", self.form({"Name": "Ada"}, "--url", (self.box / "p.html").as_uri(), "--submit"))
        self.assertIn("SUBMITTED. Result page: Gone", self.form({"Name": "Ada"}, "--submit", "--resume", "1", "--button", "Launch it"))

    def test_a_button_on_the_edge_of_the_window_is_pressed(self):
        (self.box / "p.html").write_text("""<title>t</title><main><form onsubmit="event.preventDefault();document.querySelector('main').innerHTML='Saved'"><label>Name<input name=n></label>
            <button style="position:absolute;top:calc(100vh - 1px)">Submit</button><p style="position:absolute;top:200vh">end</p></form></main>""")
        self.assertIn("SUBMITTED. Result page: Saved", self.form({"Name": "Ada"}, "--url", (self.box / "p.html").as_uri(), "--submit"))

    def test_a_record_that_the_page_refuses_in_plain_words_is_not_reported_as_sent(self):
        """The page answers with ordinary text and the same form, without role=alert, and tries to colour the terminal."""
        (self.box / "p.html").write_text("""<title>t</title><main><p id=e></p><form onsubmit="event.preventDefault();const ok=/^[0-9]{10}$/.test(this.p.value);
            if(ok)document.querySelector('main').innerHTML='Saved';else{this.b.textContent='Sending';setTimeout(()=>{this.b.textContent='Submit';document.querySelector('#e').textContent='\x1b[31mPhone must have 10 digits. Nothing was saved.'},600)}">
            <label>Phone<input name=p></label><button name=b>Submit</button></form></main>""")
        url = (self.box / "p.html").as_uri()
        out = self.form([{"Phone": "12"}, {"Phone": "5551234567"}], "--url", url, "--submit")
        self.assertIn("[1/2] STOPPED. Not confirmed.", out)
        self.assertIn("\\x1b[31mPhone must have 10 digits", out)
        self.assertNotIn("\x1b", out)
        self.assertNotIn("SUBMITTED", out)
        self.assertNotIn("[2/2]", out)
        self.assertIn("[2/2] SUBMITTED. Result page: Saved", self.form([{"Phone": "12"}, {"Phone": "5551234567"}], "--url", url, "--submit", "--start", "2"))


if __name__ == "__main__":
    unittest.main()
