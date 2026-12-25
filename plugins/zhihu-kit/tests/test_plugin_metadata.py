#!/usr/bin/env python3
# 插件元数据与市场登记测试。

import json
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = TESTS_DIR.parent
REPO_ROOT = PLUGIN_ROOT.parent.parent


class PluginMetadataTest(unittest.TestCase):
    def test_plugin_manifest(self):
        manifest = json.loads(
            (PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        self.assertEqual("zhihu-kit", manifest["name"])
        self.assertTrue(manifest["description"])
        self.assertEqual("yabwang", manifest["author"]["name"])

    def test_marketplace_entry(self):
        marketplace_path = REPO_ROOT / ".claude-plugin" / "marketplace.json"
        if not marketplace_path.is_file():
            # 安装缓存中只有插件目录，没有仓库级 marketplace.json
            self.skipTest("marketplace.json is not present in the installed plugin cache")
        marketplace = json.loads(marketplace_path.read_text(encoding="utf-8"))
        entries = {item["name"]: item for item in marketplace["plugins"]}
        self.assertIn("zhihu-kit", entries)
        self.assertEqual("./plugins/zhihu-kit", entries["zhihu-kit"]["source"])

    def test_required_files_and_commands(self):
        for rel in (
            "commands/zhihu-lint.md",
            "commands/zhihu-cover.md",
            "commands/zhihu-publish.md",
            "skills/zhihu-cover/SKILL.md",
            "skills/publish-to-zhihu/SKILL.md",
            "scripts/zhihu_lint.py",
            "scripts/check_cover.py",
            "templates/cover.html",
            "config/zhihu-kit.json",
        ):
            self.assertTrue((PLUGIN_ROOT / rel).is_file(), rel)


if __name__ == "__main__":
    unittest.main()
