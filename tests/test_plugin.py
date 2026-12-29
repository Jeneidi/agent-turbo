import json, os, shutil, subprocess, sys, tempfile, textwrap, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "skills/agent-turbo/SKILL.md").read_text()
sys.path.insert(0, str(ROOT / "bench"))


class HookTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.tmp = Path(self.dir.name).resolve()

    def hook(self, event, root=ROOT, **data):
        """Run the command registered in hooks.json, the way Claude Code does."""
        (entry,) = json.loads((ROOT / "hooks/hooks.json").read_text())["hooks"][event]
        r = subprocess.run(["sh", "-c", entry["hooks"][0]["command"]], input=json.dumps({"hook_event_name": event, "session_id": "s1", "cwd": str(self.tmp), **data}),
                           env={**os.environ, "CLAUDE_PLUGIN_ROOT": str(root), "TMPDIR": str(self.tmp)}, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout else {}

    def bash(self, text, **data):
        out = self.hook("PostToolUse", tool_name="Bash", tool_response={"stdout": text, "stderr": "", "interrupted": False}, **data)
        return out.get("updatedToolOutput", {}).get("stdout")

    def test_main_session_and_workers_get_the_rules(self):
        for event in ("SessionStart", "SubagentStart"):
            text = self.hook(event)["additionalContext"]
            self.assertIn("turbo-form", text)
            self.assertNotIn("description:", text)
            for keep in ("one real check", "unverified", "Never include secrets"):
                self.assertIn(keep, text)

    def test_missing_rules_do_not_block_the_session(self):
        copy = self.tmp / "plugin"
        shutil.copytree(ROOT / "hooks", copy / "hooks")
        r = subprocess.run([sys.executable, copy / "hooks/turbo.py"], input='{"hook_event_name": "SessionStart"}', capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (1, ""))      # 1 is a visible warning, 2 would block some events
        self.assertIn("continuing without it", r.stderr)

    def test_named_files_are_attached(self):
        (self.tmp / "small.csv").write_text("a,b\n1,2\n")
        (self.tmp / "big.log").write_text("first line\n" + "x" * 9000 + "\nlast line\n")
        text = self.hook("UserPromptSubmit", prompt="Compare small.csv with big.log, please.")["additionalContext"]
        self.assertIn("a,b\n1,2", text)
        self.assertIn("first line", text)
        self.assertIn("last line", text)
        self.assertLess(len(text), 3000)
        self.assertEqual(self.hook("UserPromptSubmit", prompt="Say hello."), {})

    def test_secrets_and_outside_files_are_not_attached(self):
        inner = self.tmp / "work"
        inner.mkdir()
        (self.tmp / "outside.txt").write_text("OUTSIDE")
        for name in (".env", "prod.env", "server.key", "my_credentials.json"):
            (inner / name).write_text("SECRET")
        self.assertEqual(self.hook("UserPromptSubmit", cwd=str(inner), prompt="Read ../outside.txt .env prod.env server.key my_credentials.json"), {})

    def test_a_worker_brief_gets_the_files_it_names(self):
        (self.tmp / "plan.md").write_text("step one")
        new = self.hook("PreToolUse", tool_name="Agent", tool_input={"prompt": "Follow plan.md", "subagent_type": "x"})["updatedInput"]
        self.assertTrue(new["prompt"].startswith("Follow plan.md"))
        self.assertIn("step one", new["prompt"])
        self.assertEqual(new["subagent_type"], "x")

    def test_repeated_output_is_shortened_and_still_readable_in_full(self):
        page = "\n".join(f"- item {i}" for i in range(100))
        self.assertIsNone(self.bash(page))
        again = self.bash(page)
        self.assertIn("Output unchanged", again)
        self.assertLess(len(again), len(page) / 2)
        changed = page.replace("item 50", "item fifty")
        diff = self.bash(changed)
        self.assertIn("-- item 50", diff)
        self.assertIn("+- item fifty", diff)
        self.assertEqual(Path(diff.split("Full copy: ")[1].splitlines()[0]).read_text(), changed)

    def test_a_worker_is_never_told_unchanged_about_output_it_did_not_see(self):
        page = "row\n" * 300
        self.bash(page)
        self.assertIsNone(self.bash(page, agent_id="worker-1"))
        self.hook("PreCompact")
        self.assertIsNone(self.bash(page))

    def test_short_and_new_outputs_are_untouched(self):
        self.assertIsNone(self.bash("ok"))
        self.assertIsNone(self.bash("ok"))
        self.bash("a\n" * 400)
        self.assertIsNone(self.bash("\n".join(str(i) for i in range(400))))


class ResultTests(unittest.TestCase):
    def test_readme_numbers_come_from_the_saved_runs(self):
        import analyze
        rows, by = analyze.load(ROOT / "bench/results/final.jsonl")
        tasks_run = sorted({r["task"] for r in rows})
        self.assertEqual((len(rows), len(tasks_run)), (480, 40))
        readme = (ROOT / "README.md").read_text()
        point, low, high = analyze.saving(by, "none", "v2", tasks_run, analyze.tokens)
        self.assertIn(f"**{point:.0%} fewer tokens**", readme)
        self.assertIn(f"{1 / (1 - point):.1f} times as much work per token", readme)
        self.assertIn(f"{int(low * 100)}% to {int(high * 100)}%", readme)
        for arm in ("none", "efficient", "v1", "v2"):
            passed = sum(r["ok"] for r in rows if r["arm"] == arm)
            self.assertIn(f"| {passed}/120 |", readme)
            self.assertIn(f"{analyze.per_pass(by, arm, tasks_run, analyze.tokens):,.0f}", readme)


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

    @unittest.skipUnless(shutil.which("agent-browser"), "needs agent-browser")
    def test_form_is_filled_checked_and_submitted_once(self):
        import tasks
        with tempfile.TemporaryDirectory() as d:
            box, port = Path(d).resolve(), 18473
            work = box / "work"
            work.mkdir()
            tasks.build_forms("job", work, None, port)
            (box / "c.json").write_text("{}")
            env = {**os.environ, "AGENT_BROWSER_SESSION": "turbo-test", "AGENT_BROWSER_CONFIG": str(box / "c.json")}
            site = subprocess.Popen([sys.executable, ROOT / "bench/site.py", str(port), box / "form.json", box / "db.json"])
            self.addCleanup(lambda: (site.kill(), site.wait(), subprocess.run(["agent-browser", "close"], env=env, capture_output=True)))
            time.sleep(1)
            form = lambda *a: subprocess.run([ROOT / "bin/turbo-form", work / "a.json", "--url", f"http://127.0.0.1:{port}/", *a], env=env, capture_output=True, text=True)
            rows = json.loads((work / "records.json").read_text())
            save = lambda: (work / "a.json").write_text(json.dumps(rows))
            save()
            r = form("--submit")
            self.assertEqual(r.returncode, 3)
            self.assertIn("Enter exactly 10 digits", r.stdout)
            for row in rows:
                row["Phone number"] = "".join(c for c in row["Phone number"] if c.isdigit())
            rows[0]["Country"] = "Atlantis"
            save()
            self.assertIn("has no option 'Atlantis'", form("--submit").stdout)
            rows[0]["Country"] = tasks.form_records("job")[0]["country"]
            save()
            r = form()
            self.assertEqual(r.stdout.count("READY, not submitted"), 2, r.stdout)
            self.assertFalse((box / "db.json").exists())
            self.assertEqual(form("--submit").stdout.count("SUBMITTED"), 2)
            got = json.loads((box / "db.json").read_text())
            self.assertEqual([{k: v for k, v in x.items() if k != "code"} for x in got], tasks.form_records("job"))


if __name__ == "__main__":
    unittest.main()
