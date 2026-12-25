#!/usr/bin/env python3
# check_cover.py 的单元测试；测试用 PNG 由标准库现场生成。

import importlib.util
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = TESTS_DIR.parent
SCRIPT = PLUGIN_ROOT / "scripts" / "check_cover.py"
TEMPLATE = PLUGIN_ROOT / "templates" / "cover.html"


def load_module():
    spec = importlib.util.spec_from_file_location("check_cover", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


MOD = load_module()


def make_png(width, height, color_type=2):
    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    channels = 3 if color_type == 2 else 4
    raw = b"".join(b"\x00" + b"\xff" * (width * channels) for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


class CheckCoverTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write(self, name, data):
        path = self.dir / name
        if isinstance(data, bytes):
            path.write_bytes(data)
        else:
            path.write_text(data, encoding="utf-8")
        return path

    def test_valid_png_and_html(self):
        png = self.write("cover.png", make_png(1200, 800))
        html = self.write("cover.html", "<div data-safe data-fit>ok</div>")
        issues, info, size = MOD.check_paths(png, html)
        self.assertEqual([], issues)
        self.assertEqual((1200, 800), (info.width, info.height))
        self.assertEqual(2, info.color_type)
        self.assertGreater(size, 0)

    def test_template_has_required_markers(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        self.assertIn("data-safe", text)
        self.assertIn("data-fit", text)
        self.assertIn("window.__coverCheck", text)

    def test_wrong_size(self):
        png = self.write("cover.png", make_png(1200, 675))
        issues, info, _ = MOD.check_paths(png)
        self.assertEqual((1200, 675), (info.width, info.height))
        self.assertEqual(["png/size"], [i.rule for i in issues])

    def test_invalid_png(self):
        png = self.write("cover.png", b"not a png")
        issues, info, _ = MOD.check_paths(png)
        self.assertIsNone(info)
        self.assertEqual(["png/invalid"], [i.rule for i in issues])

    def test_html_placeholder_and_markers(self):
        png = self.write("cover.png", make_png(1200, 800))
        html = self.write("cover.html", "<div>{{BADGE}}</div>")
        issues, _, _ = MOD.check_paths(png, html)
        rules = [i.rule for i in issues]
        self.assertIn("html/placeholder", rules)
        self.assertIn("html/markers", rules)

    def test_cli_json(self):
        png = self.write("cover.png", make_png(1200, 800))
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), str(png), "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, proc.returncode, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(0, payload["errors"])
        self.assertEqual(1200, payload["png_info"]["width"])
        self.assertEqual(800, payload["png_info"]["height"])

        bad = self.write("bad.png", make_png(800, 600))
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), str(bad), "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(1, proc.returncode)


if __name__ == "__main__":
    unittest.main()
