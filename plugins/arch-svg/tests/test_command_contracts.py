import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CommandContractTests(unittest.TestCase):
    def test_draw_uses_plugin_root_for_resources(self):
        draw = (ROOT / "commands" / "draw.md").read_text(encoding="utf-8")
        for reference in (
            "${CLAUDE_PLUGIN_ROOT}/styles/",
            "${CLAUDE_PLUGIN_ROOT}/elements/",
            "${CLAUDE_PLUGIN_ROOT}/scripts/validate-svg.py",
        ):
            self.assertIn(reference, draw)

    def test_draw_requires_overwrite_confirmation(self):
        draw = (ROOT / "commands" / "draw.md").read_text(encoding="utf-8")
        self.assertIn("--out", draw)
        self.assertIn("\u8986\u76d6", draw)
        self.assertIn("AskUserQuestion", draw)

    def test_draw_frontmatter_tools(self):
        draw = (ROOT / "commands" / "draw.md").read_text(encoding="utf-8")
        frontmatter = draw.split("---", 2)[1]
        for tool in ("Bash", "Read", "Write", "Edit", "Grep", "Glob", "AskUserQuestion", "Agent"):
            self.assertIn(tool, frontmatter)

    def test_draw_has_no_upload_or_implicit_install(self):
        draw = (ROOT / "commands" / "draw.md").read_text(encoding="utf-8")
        self.assertNotIn("commands/upload", draw)
        self.assertNotIn("upload-workspace", draw)
        self.assertNotIn("npx -y", draw)
        self.assertNotIn("lark-cli", draw)

    def test_validator_has_no_upload_dependency(self):
        script = (ROOT / "scripts" / "validate-svg.py").read_text(encoding="utf-8")
        self.assertNotIn("upload", script.lower())
        self.assertNotIn("lark", script.lower())

    def test_validator_has_no_hardcoded_chinese(self):
        script = (ROOT / "scripts" / "validate-svg.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"[\u4e00-\u9fff]", script))


if __name__ == "__main__":
    unittest.main()
