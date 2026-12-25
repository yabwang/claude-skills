#!/usr/bin/env python3
# zhihu_lint.py 的单元测试；测试数据位于 tests/fixtures/ 下的 Markdown 文件。

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = TESTS_DIR.parent
FIXTURES = TESTS_DIR / "fixtures"
SCRIPT = PLUGIN_ROOT / "scripts" / "zhihu_lint.py"


def load_module():
    spec = importlib.util.spec_from_file_location("zhihu_lint", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


MOD = load_module()


def rules_of(issues):
    return {issue.rule for issue in issues}


class ZhihuLintTest(unittest.TestCase):
    def test_valid_fixture_passes(self):
        text = (FIXTURES / "valid-zhihu.md").read_text(encoding="utf-8")
        issues = MOD.check_text(text)
        self.assertEqual([], [f"{i.rule}: {i.message}" for i in issues])

    def test_invalid_structure_reports_expected_rules(self):
        text = (FIXTURES / "invalid-structure.md").read_text(encoding="utf-8")
        issues = MOD.check_text(text)
        rules = rules_of(issues)
        expected = {
            "structure/frontmatter",
            "structure/topic-missing",
            "structure/lead-missing",
            "structure/h2",
            "structure/numbering",
            "structure/summary",
            "structure/h3-mismatch",
            "image/path",
            "image/caption",
            "link/wikilink",
            "link/local",
            "content/kb-ref",
            "content/path",
            "style/bold",
            "style/emoji",
            "style/second-person",
            "code/json-comment",
        }
        missing = expected - rules
        self.assertFalse(missing, f"missing rules: {sorted(missing)}")
        errors = [i for i in issues if i.severity == "error"]
        self.assertTrue(errors)
        self.assertIn("structure/h3-mismatch", rules_of([i for i in issues if i.severity == "warning"]))

    def test_caption_numbering_warning(self):
        text = (FIXTURES / "invalid-caption.md").read_text(encoding="utf-8")
        issues = MOD.check_text(text)
        self.assertEqual(["caption/numbering"], [i.rule for i in issues])
        self.assertEqual("warning", issues[0].severity)

    def test_deny_words(self):
        text = (FIXTURES / "valid-zhihu.md").read_text(encoding="utf-8")
        issues = MOD.check_text(text + "\nsecret-token\n", deny_words=["secret-token"])
        self.assertEqual(["content/deny"], [i.rule for i in issues])

    def test_cli_json_and_exit_codes(self):
        valid = FIXTURES / "valid-zhihu.md"
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), str(valid), "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, proc.returncode, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(0, payload["errors"])
        self.assertEqual(0, payload["warnings"])
        self.assertEqual(1, payload["files"])

        invalid = FIXTURES / "invalid-structure.md"
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), str(invalid), "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(1, proc.returncode)
        payload = json.loads(proc.stdout)
        self.assertGreater(payload["errors"], 0)
        self.assertEqual("fail", payload["results"][0]["status"])

    def test_missing_target_returns_two(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), str(FIXTURES / "does-not-exist.md")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(2, proc.returncode)


if __name__ == "__main__":
    unittest.main()
