#!/usr/bin/env python3
# check_cover.py — 校验知乎封面 PNG 尺寸与封面 HTML 占位符。
# 文案与期望尺寸位于 ../config/zhihu-kit.json。

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PLUGIN_ROOT / "config" / "zhihu-kit.json"

with CONFIG_PATH.open(encoding="utf-8") as _fh:
    CONFIG: Dict[str, Any] = json.load(_fh)

COVER = CONFIG["cover"]
MSG = COVER["messages"]
DEFAULT_WIDTH = int(COVER["width"])
DEFAULT_HEIGHT = int(COVER["height"])
ALLOWED_COLOR_TYPES = set(int(x) for x in COVER["allowed_color_types"])
PLACEHOLDER_RE = re.compile(r"\{\{[A-Z0-9_]+\}\}")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass
class Issue:
    severity: str  # error | warning
    rule: str
    message: str


@dataclass
class PngInfo:
    width: int
    height: int
    bit_depth: int
    color_type: int


def inspect_png(data: bytes) -> Optional[PngInfo]:
    if len(data) < 33 or data[:8] != PNG_SIGNATURE:
        return None
    chunk_type = data[12:16]
    if chunk_type != b"IHDR":
        return None
    width, height, bit_depth, color_type = struct.unpack(">IIBB", data[16:26])
    return PngInfo(width=width, height=height, bit_depth=bit_depth, color_type=color_type)


def check_paths(
    png_path: Path,
    html_path: Optional[Path] = None,
    expected_width: int = DEFAULT_WIDTH,
    expected_height: int = DEFAULT_HEIGHT,
) -> Tuple[List[Issue], Optional[PngInfo], Optional[int]]:
    issues: List[Issue] = []
    info: Optional[PngInfo] = None
    size_bytes: Optional[int] = None

    if not png_path.is_file():
        issues.append(Issue("error", "png/missing", MSG["png.missing"].format(path=png_path)))
    else:
        data = png_path.read_bytes()
        size_bytes = len(data)
        info = inspect_png(data)
        if info is None:
            issues.append(Issue("error", "png/invalid", MSG["png.invalid"].format(path=png_path)))
        else:
            if info.width != expected_width or info.height != expected_height:
                issues.append(
                    Issue(
                        "error",
                        "png/size",
                        MSG["png.size"].format(
                            expected_width=expected_width,
                            expected_height=expected_height,
                            width=info.width,
                            height=info.height,
                        ),
                    )
                )
            if info.color_type not in ALLOWED_COLOR_TYPES:
                issues.append(
                    Issue(
                        "error",
                        "png/color",
                        MSG["png.color"].format(color_type=info.color_type),
                    )
                )

    if html_path is not None:
        if not html_path.is_file():
            issues.append(Issue("error", "html/missing", MSG["html.missing"].format(path=html_path)))
        else:
            text = html_path.read_text(encoding="utf-8", errors="ignore")
            tokens = []
            for match in PLACEHOLDER_RE.finditer(text):
                token = match.group(0)
                if token not in tokens:
                    tokens.append(token)
            for token in tokens:
                issues.append(
                    Issue("error", "html/placeholder", MSG["html.placeholder"].format(token=token))
                )
            if "data-safe" not in text or "data-fit" not in text:
                issues.append(Issue("warning", "html/markers", MSG["html.markers"]))

    return issues, info, size_bytes


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=MSG["cli.description"])
    parser.add_argument("png", help=MSG["cli.png"])
    parser.add_argument("--html", help=MSG["cli.html"])
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH, help=MSG["cli.width"])
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT, help=MSG["cli.height"])
    parser.add_argument("--json", action="store_true", help=MSG["cli.json"])
    args = parser.parse_args(argv)

    png_path = Path(args.png).expanduser()
    html_path = Path(args.html).expanduser() if args.html else None
    issues, info, size_bytes = check_paths(png_path, html_path, args.width, args.height)

    errors = sum(1 for i in issues if i.severity == "error")
    warnings = sum(1 for i in issues if i.severity == "warning")

    if args.json:
        payload: Dict[str, Any] = {
            "png": str(png_path),
            "html": str(html_path) if html_path else None,
            "errors": errors,
            "warnings": warnings,
            "issues": [
                {"severity": i.severity, "rule": i.rule, "message": i.message} for i in issues
            ],
        }
        if info is not None:
            payload["png_info"] = {
                "width": info.width,
                "height": info.height,
                "bit_depth": info.bit_depth,
                "color_type": info.color_type,
                "size_bytes": size_bytes,
            }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for issue in issues:
            label = "ERROR" if issue.severity == "error" else "WARN"
            print(f"[{label}] {issue.rule}: {issue.message}")
        if info is not None and errors == 0:
            size_kb = round((size_bytes or 0) / 1024.0, 1)
            print(
                MSG["png.ok"].format(
                    path=png_path, width=info.width, height=info.height, size_kb=size_kb
                )
            )
        print(MSG["summary"].format(errors=errors, warnings=warnings))

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
