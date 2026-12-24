import json
from pathlib import Path
import re
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "skills/agent-turbo/SKILL.md").read_text()
README = (ROOT / "README.md").read_text()


def start_session(root=ROOT):
    hooks = json.loads((ROOT / "hooks/hooks.json").read_text())["hooks"]
    (handler,) = hooks["SessionStart"][0]["hooks"]
    return subprocess.run(
        ["sh", "-c", handler["command"]], cwd=ROOT / "tests",
        env={"CLAUDE_PLUGIN_ROOT": str(root)}, capture_output=True, text=True,
    )


class PluginTests(unittest.TestCase):
    def test_reported_results(self):
        opening = "\n".join(README.splitlines()[:5])
        self.assertRegex(opening, r"(?i)reported.*3-5.*10-15")
        self.assertIn("no raw logs", opening.lower())
        self.assertIn("remain unverified", README)
        manifests = ROOT / ".claude-plugin"
        plugin = json.loads((manifests / "plugin.json").read_text())
        market = json.loads((manifests / "marketplace.json").read_text())
        for text in (plugin["description"], market["description"],
                     market["plugins"][0]["description"], SKILL):
            self.assertNotRegex(text, r"(?i)\d+(?:\.\d+)?[x×%]|cheaper|faster")

    def test_startup_rules(self):
        result = start_session()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), SKILL.strip())
        self.assertEqual(re.findall(r"^\d+\. \*\*(.+?)\.\*\*", SKILL, re.M), [
            "Batch actions", "Skip redundant checks", "Combine related steps",
            "Give workers context",
        ])

    def test_missing_skill(self):
        result = start_session(ROOT / "missing plugin")
        self.assertEqual(result.returncode, 2)
        self.assertTrue(result.stderr)
        self.assertEqual(result.stdout, "")

    def test_failure_guidance(self):
        rules = "\n".join(re.findall(r"^\d+\. .*", SKILL, re.M)).lower()
        self.assertIn("&&", rules)
        self.assertIn("stop", rules)
        self.assertIn("unverified", rules)
        self.assertIn("test runs", rules)

    def test_brief_secrets(self):
        self.assertRegex(SKILL, r"(?i)never (include|copy|paste) (credentials|secrets)")
