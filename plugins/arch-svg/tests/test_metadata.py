import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = ROOT.parent.parent
SCRIPT = ROOT / "scripts" / "validate-svg.py"

SPEC = importlib.util.spec_from_file_location("validate_svg_meta", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

EXPECTED_STYLES = {"card-enterprise", "editorial-ink", "outline-blueprint"}
REMOVED_STYLES = {"morandi-soft", "tech-blue-gray", "mono-accent", "dark-tech"}


class MetadataTests(unittest.TestCase):
    def test_style_files_match_expected_set(self):
        files = {
            path.stem
            for path in (ROOT / "styles").glob("*.md")
            if path.name != "_principles.md"
        }
        self.assertEqual(files, EXPECTED_STYLES)

    def test_draw_style_options_cover_all_styles(self):
        draw = (ROOT / "commands" / "draw.md").read_text(encoding="utf-8")
        for style in EXPECTED_STYLES:
            self.assertIn(style, draw)
        for style in REMOVED_STYLES:
            self.assertNotIn(style, draw)
        self.assertIn("AskUserQuestion", draw)
        self.assertIn("multiSelect", draw)

    def test_plugin_description_and_readme_match_styles(self):
        plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertIn("3 \u79cd", plugin["description"])
        self.assertEqual(plugin["name"], "arch-svg")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for style in EXPECTED_STYLES:
            self.assertIn(style, readme)
        for style in REMOVED_STYLES:
            self.assertNotIn(style, readme)

    def test_example_svg_passes_with_zero_warnings(self):
        diagnostics = MODULE.evaluate_file(ROOT / "examples" / "card-enterprise-architecture.svg")
        errors = [item for item in diagnostics if item["severity"] in ("error", "warn")]
        self.assertEqual(errors, [])

    def test_draw_embedded_example_passes(self):
        draw = (ROOT / "commands" / "draw.md").read_text(encoding="utf-8")
        match = re.search(r"```xml\n(<svg.*?</svg>)\n```", draw, re.S)
        self.assertIsNotNone(match)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "embedded.svg"
            path.write_text(match.group(1), encoding="utf-8")
            diagnostics = MODULE.evaluate_file(path)
        errors = [item for item in diagnostics if item["severity"] in ("error", "warn")]
        self.assertEqual(errors, [])

    def test_messages_file_contains_all_used_keys(self):
        messages = json.loads((ROOT / "resources" / "messages.json").read_text(encoding="utf-8"))
        self.assertIn("summary_line", messages)
        self.assertIn("suggestion_prefix", messages)
        self.assertIn("legend_edge_bottom", messages)
        self.assertIn("legend_edge_top", messages)



if __name__ == "__main__":
    unittest.main()
