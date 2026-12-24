#!/usr/bin/env python3
"""Deterministic validator for self-contained SVG architecture diagrams.

Usage:
    python3 validate-svg.py <svg-path> [--only check1,check2] [--json]

Exit codes:
    0  no ERROR (WARN and INFO are allowed)
    1  at least one ERROR
    2  usage error or file read failure

Known blind spots (covered by the semantic reviewer and visual self-review):
- Same-colored shapes that truly overlap can be missed by the same-color exemption.
- Text width is an estimate based on character code points and font size.
- Grid alignment and whether arrow heads stop at shape edges are not checked here.
- Decorative paths larger than 32x32 without data-role="decoration" may be
  treated as connections.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
import xml.etree.ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"
PLUGIN_ROOT = Path(__file__).resolve().parents[1]
MESSAGES_PATH = PLUGIN_ROOT / "resources" / "messages.json"
MESSAGES: Dict[str, str] = json.loads(MESSAGES_PATH.read_text(encoding="utf-8"))

CHECKS: List[str] = [
    "xml-valid",
    "encoding",
    "emoji-pua",
    "self-contained",
    "structure",
    "id-prefix",
    "id-duplicate",
    "coord-int",
    "text-attrs",
    "text-overflow",
    "box-overlap",
    "text-overlap",
    "arrow-through-text",
    "box-crossing",
    "fold-points",
    "contrast",
    "layer-order",
    "label-pad-misalign",
    "legend-position",
    "legend-overlap",
    "legend-contrast",
    "legend-shape-encoding",
]

ALLOWED_ID_PREFIXES = ("ce-", "ei-", "ob-")
FORBIDDEN_ELEMENTS = {
    "script",
    "image",
    "foreignobject",
    "iframe",
    "audio",
    "video",
    "animate",
    "animatemotion",
    "animatetransform",
    "set",
}
SKIP_TAGS = {
    "defs",
    "marker",
    "filter",
    "clippath",
    "mask",
    "symbol",
    "pattern",
    "lineargradient",
    "radialgradient",
    "title",
    "desc",
    "metadata",
    "style",
    "namedview",
    "script",
    "image",
    "foreignobject",
    "iframe",
    "audio",
    "video",
    "animate",
    "animatemotion",
    "animatetransform",
    "set",
}
COORD_ATTRS = (
    "x",
    "y",
    "cx",
    "cy",
    "r",
    "rx",
    "ry",
    "x1",
    "x2",
    "y1",
    "y2",
    "width",
    "height",
)

Number = Tuple[float, float]
BBox = Tuple[float, float, float, float]
Matrix = Tuple[float, float, float, float, float, float]
IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)

NUM_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")
EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001FAFF\uE000-\uF8FF\u2190-\u21FF\u2300-\u23FF\u25A0-\u27BF\uFE0F]"
)
URL_RE = re.compile(r"url\(\s*(['\"]?)(?P<value>.*?)\1\s*\)", re.IGNORECASE)
TRANSFORM_RE = re.compile(r"([a-zA-Z]+)\s*\(([^)]*)\)")
TOKEN_RE = re.compile(r"[A-Za-z]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")
DECL_RE = re.compile(r"<!(?:DOCTYPE|ENTITY)\b|<\?xml-stylesheet\b", re.IGNORECASE)

NAMED_COLORS = {
    "white": (255, 255, 255),
    "black": (0, 0, 0),
    "red": (255, 0, 0),
    "green": (0, 128, 0),
    "blue": (0, 0, 255),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
}


def msg(key: str, **values: object) -> str:
    template = MESSAGES[key]
    return template.format(**values) if values else template


def diag(
    severity: str,
    code: str,
    message_key: str,
    hint_key: str,
    **values: object,
) -> Dict[str, str]:
    return {
        "severity": severity,
        "code": code,
        "message": msg(message_key, **values),
        "hint": msg(hint_key, **values),
    }


def local_name(tag: object) -> str:
    if not isinstance(tag, str):
        return ""
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    if ":" in tag:
        return tag.rsplit(":", 1)[1]
    return tag


def parse_style(value: Optional[str]) -> Dict[str, str]:
    result: Dict[str, str] = {}
    if not value:
        return result
    for item in value.split(";"):
        if ":" not in item:
            continue
        key, raw = item.split(":", 1)
        key = key.strip().lower()
        raw = raw.strip()
        if key:
            result[key] = raw
    return result


def parse_float(value: Optional[str], default: Optional[float] = None) -> Optional[float]:
    if value is None:
        return default
    match = NUM_RE.search(str(value))
    if not match:
        return default
    try:
        number = float(match.group(0))
    except ValueError:
        return default
    if not math.isfinite(number):
        return default
    return number


def parse_opacity(value: Optional[str]) -> float:
    number = parse_float(value, 1.0)
    if number is None:
        return 1.0
    return max(0.0, min(1.0, number))


def mat_mul(left: Matrix, right: Matrix) -> Matrix:
    a1, b1, c1, d1, e1, f1 = left
    a2, b2, c2, d2, e2, f2 = right
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def apply_matrix(matrix: Matrix, x: float, y: float) -> Number:
    a, b, c, d, e, f = matrix
    return (a * x + c * y + e, b * x + d * y + f)


def parse_transform(value: Optional[str]) -> Matrix:
    if not value:
        return IDENTITY
    matrix = IDENTITY
    for match in TRANSFORM_RE.finditer(value):
        name = match.group(1).lower()
        numbers = [float(item) for item in NUM_RE.findall(match.group(2))]
        local = IDENTITY
        if name == "matrix" and len(numbers) >= 6:
            local = tuple(numbers[:6])  # type: ignore[assignment]
        elif name == "translate":
            tx = numbers[0] if numbers else 0.0
            ty = numbers[1] if len(numbers) > 1 else 0.0
            local = (1.0, 0.0, 0.0, 1.0, tx, ty)
        elif name == "scale":
            sx = numbers[0] if numbers else 1.0
            sy = numbers[1] if len(numbers) > 1 else sx
            local = (sx, 0.0, 0.0, sy, 0.0, 0.0)
        elif name == "rotate":
            angle = math.radians(numbers[0] if numbers else 0.0)
            cos_value = math.cos(angle)
            sin_value = math.sin(angle)
            rotate = (cos_value, sin_value, -sin_value, cos_value, 0.0, 0.0)
            if len(numbers) >= 3:
                cx, cy = numbers[1], numbers[2]
                local = mat_mul(
                    mat_mul((1.0, 0.0, 0.0, 1.0, cx, cy), rotate),
                    (1.0, 0.0, 0.0, 1.0, -cx, -cy),
                )
            else:
                local = rotate
        elif name == "skewx":
            angle = math.radians(numbers[0] if numbers else 0.0)
            local = (1.0, 0.0, math.tan(angle), 1.0, 0.0, 0.0)
        elif name == "skewy":
            angle = math.radians(numbers[0] if numbers else 0.0)
            local = (1.0, math.tan(angle), 0.0, 1.0, 0.0, 0.0)
        matrix = mat_mul(matrix, local)
    return matrix


def transform_bbox(bbox: BBox, matrix: Matrix) -> BBox:
    x, y, w, h = bbox
    corners = [
        apply_matrix(matrix, x, y),
        apply_matrix(matrix, x + w, y),
        apply_matrix(matrix, x, y + h),
        apply_matrix(matrix, x + w, y + h),
    ]
    xs = [point[0] for point in corners]
    ys = [point[1] for point in corners]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    return (min_x, min_y, max_x - min_x, max_y - min_y)


def estimate_text_width(text: str, font_size: float) -> float:
    units = 0.0
    for char in text:
        units += 14.0 if ord(char) > 0x2E7F else 8.0
    return units * font_size / 12.0


def parse_color(value: Optional[str]) -> Optional[Tuple[int, int, int]]:
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text or text in {"none", "transparent", "currentcolor"}:
        return None
    if text in NAMED_COLORS:
        return NAMED_COLORS[text]
    if text.startswith("#"):
        hex_value = text[1:]
        if len(hex_value) == 3 and all(ch in "0123456789abcdef" for ch in hex_value):
            hex_value = "".join(ch * 2 for ch in hex_value)
        if len(hex_value) in (6, 8) and all(ch in "0123456789abcdef" for ch in hex_value):
            try:
                return (
                    int(hex_value[0:2], 16),
                    int(hex_value[2:4], 16),
                    int(hex_value[4:6], 16),
                )
            except ValueError:
                return None
        return None
    rgb_match = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", text)
    if rgb_match:
        values = tuple(min(255, int(item)) for item in rgb_match.groups())
        return values  # type: ignore[return-value]
    return None


def to_hex(rgb: Sequence[float]) -> str:
    return "#{:02X}{:02X}{:02X}".format(
        max(0, min(255, int(round(rgb[0])))),
        max(0, min(255, int(round(rgb[1])))),
        max(0, min(255, int(round(rgb[2])))),
    )


def blend_color(
    foreground: Tuple[int, int, int],
    background: Tuple[int, int, int],
    alpha: float,
) -> Tuple[int, int, int]:
    alpha = max(0.0, min(1.0, alpha))
    return tuple(
        int(round(foreground[index] * alpha + background[index] * (1.0 - alpha)))
        for index in range(3)
    )  # type: ignore[return-value]


def relative_luminance(rgb: Sequence[float]) -> float:
    channels = []
    for channel in rgb[:3]:
        value = max(0.0, min(255.0, float(channel))) / 255.0
        if value <= 0.03928:
            value = value / 12.92
        else:
            value = ((value + 0.055) / 1.055) ** 2.4
        channels.append(value)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(first: Sequence[float], second: Sequence[float]) -> float:
    l1 = relative_luminance(first)
    l2 = relative_luminance(second)
    lighter = max(l1, l2)
    darker = min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def parse_viewbox(value: Optional[str]) -> Optional[BBox]:
    if value is None:
        return None
    parts = [item for item in re.split(r"[\s,]+", value.strip()) if item]
    if len(parts) != 4:
        return None
    numbers: List[float] = []
    for part in parts:
        if not re.fullmatch(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?", part):
            return None
        try:
            number = float(part)
        except ValueError:
            return None
        if not math.isfinite(number):
            return None
        numbers.append(number)
    x, y, width, height = numbers
    if width <= 0 or height <= 0:
        return None
    return (x, y, width, height)


@dataclass
class Shape:
    tag: str
    bbox: BBox
    fill: str
    stroke: str
    opacity: float
    in_legend: bool
    order: int
    is_label_pad: bool = False


@dataclass
class TextNode:
    text: str
    bbox: BBox
    fill: str
    in_legend: bool
    order: int
    font_size: float


@dataclass
class Connection:
    tag: str
    segments: List[Tuple[float, float, float, float]]
    folds: int
    in_legend: bool
    order: int


def bbox_area(bbox: BBox) -> float:
    return max(0.0, bbox[2]) * max(0.0, bbox[3])


def bbox_contains(outer: BBox, inner: BBox, tolerance: float = 0.5) -> bool:
    ox, oy, ow, oh = outer
    ix, iy, iw, ih = inner
    return (
        ix >= ox - tolerance
        and iy >= oy - tolerance
        and ix + iw <= ox + ow + tolerance
        and iy + ih <= oy + oh + tolerance
    )


def bbox_overlap_area(first: BBox, second: BBox) -> Tuple[float, float]:
    ax, ay, aw, ah = first
    bx, by, bw, bh = second
    overlap_width = min(ax + aw, bx + bw) - max(ax, bx)
    overlap_height = min(ay + ah, by + bh) - max(ay, by)
    if overlap_width <= 0 or overlap_height <= 0:
        return (0.0, 0.0)
    return (overlap_width, overlap_height)


def bbox_partial_overlap(first: BBox, second: BBox) -> bool:
    overlap_width, overlap_height = bbox_overlap_area(first, second)
    if overlap_width <= 0 or overlap_height <= 0:
        return False
    return not bbox_contains(first, second) and not bbox_contains(second, first)


def point_in_rect(rect: BBox, x: float, y: float, tolerance: float = 0.0) -> bool:
    rx, ry, rw, rh = rect
    return (
        rx - tolerance <= x <= rx + rw + tolerance
        and ry - tolerance <= y <= ry + rh + tolerance
    )


def seg_rect_hit(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    rect: BBox,
) -> bool:
    dx = x2 - x1
    dy = y2 - y1
    rx, ry, rw, rh = rect
    t0 = 0.0
    t1 = 1.0
    for p, q in (
        (-dx, x1 - rx),
        (dx, rx + rw - x1),
        (-dy, y1 - ry),
        (dy, ry + rh - y1),
    ):
        if p == 0:
            if q < 0:
                return False
        else:
            t = q / p
            if p < 0:
                if t > t1:
                    return False
                if t > t0:
                    t0 = t
            else:
                if t < t0:
                    return False
                if t < t1:
                    t1 = t
    return True


def parse_path_data(path_data: Optional[str]) -> Tuple[List[Tuple[float, float, float, float]], int]:
    """Parse SVG path data into line segments and fold count.

    M/L/T/H/V/Z generate straight segments. C/S/Q/A only take their endpoint
    and reset the direction chain.
    """
    tokens = TOKEN_RE.findall(path_data or "")
    segments: List[Tuple[float, float, float, float]] = []
    folds = 0
    prev_dir: Optional[Tuple[int, int]] = None
    current: Tuple[float, float] = (0.0, 0.0)
    start: Tuple[float, float] = (0.0, 0.0)
    index = 0
    command: Optional[str] = None

    def add_segment(p1: Tuple[float, float], p2: Tuple[float, float], track_direction: bool = True) -> None:
        nonlocal folds, prev_dir
        if p1 == p2:
            return
        segments.append((p1[0], p1[1], p2[0], p2[1]))
        if not track_direction:
            return
        dx = int(round(p2[0] - p1[0]))
        dy = int(round(p2[1] - p1[1]))
        if dx == 0 and dy == 0:
            return
        divisor = math.gcd(abs(dx), abs(dy))
        direction = (dx // divisor, dy // divisor)
        if prev_dir is not None and direction != prev_dir:
            folds += 1
        prev_dir = direction

    def take_numbers(count: int) -> Optional[List[float]]:
        nonlocal index
        values: List[float] = []
        for _ in range(count):
            if index >= len(tokens) or tokens[index].isalpha():
                return None
            try:
                values.append(float(tokens[index]))
            except ValueError:
                return None
            index += 1
        return values

    while index < len(tokens):
        token = tokens[index]
        if token.isalpha():
            command = token
            index += 1
            if command in "Zz":
                if current != start:
                    add_segment(current, start)
                current = start
                continue
        if command is None:
            index += 1
            continue
        upper = command.upper()
        relative = command.islower()
        if upper == "M":
            values = take_numbers(2)
            if values is None:
                break
            nx, ny = values
            if relative:
                nx += current[0]
                ny += current[1]
            current = (nx, ny)
            start = current
            prev_dir = None
            command = "l" if relative else "L"
            continue
        if upper == "L":
            values = take_numbers(2)
            if values is None:
                break
            nx, ny = values
            if relative:
                nx += current[0]
                ny += current[1]
            add_segment(current, (nx, ny))
            current = (nx, ny)
            continue
        if upper == "H":
            values = take_numbers(1)
            if values is None:
                break
            nx = values[0]
            if relative:
                nx += current[0]
            add_segment(current, (nx, current[1]))
            current = (nx, current[1])
            continue
        if upper == "V":
            values = take_numbers(1)
            if values is None:
                break
            ny = values[0]
            if relative:
                ny += current[1]
            add_segment(current, (current[0], ny))
            current = (current[0], ny)
            continue
        if upper == "T":
            values = take_numbers(2)
            if values is None:
                break
            nx, ny = values
            if relative:
                nx += current[0]
                ny += current[1]
            add_segment(current, (nx, ny))
            current = (nx, ny)
            continue
        if upper in {"C", "S", "Q", "A"}:
            count = {"C": 6, "S": 4, "Q": 4, "A": 7}[upper]
            values = take_numbers(count)
            if values is None:
                break
            nx, ny = values[-2], values[-1]
            if relative:
                nx += current[0]
                ny += current[1]
            add_segment(current, (nx, ny), track_direction=False)
            current = (nx, ny)
            prev_dir = None
            continue
        break
    return segments, folds


def collect_geometry(
    root: ET.Element,
    viewbox: BBox,
) -> Tuple[List[Shape], List[TextNode], List[Connection], Tuple[float, float, float]]:
    shapes: List[Shape] = []
    texts: List[TextNode] = []
    connections: List[Connection] = []
    counter = {"value": 0}

    def next_order() -> int:
        counter["value"] += 1
        return counter["value"]

    def walk(
        element: ET.Element,
        parent_matrix: Matrix,
        inherited_fill: str,
        inherited_stroke: str,
        inherited_opacity: float,
        in_legend: bool,
    ) -> None:
        tag = local_name(element.tag).lower()
        if tag in SKIP_TAGS:
            return
        attrs: Dict[str, str] = {}
        for key, raw in element.attrib.items():
            attrs[local_name(key)] = raw
        style = parse_style(attrs.get("style"))

        def prop(name: str, default: Optional[str] = None) -> Optional[str]:
            if name in style:
                return style[name]
            if name in attrs:
                return attrs[name]
            return default

        fill = prop("fill", inherited_fill) or "none"
        stroke = prop("stroke", inherited_stroke) or "none"
        opacity = inherited_opacity * parse_opacity(prop("opacity", "1"))
        local_matrix = parse_transform(prop("transform", ""))
        matrix = mat_mul(parent_matrix, local_matrix)
        element_id = attrs.get("id", "") or ""
        current_legend = in_legend or ("legend" in element_id.lower())

        if tag == "rect":
            x = parse_float(attrs.get("x"), 0.0) or 0.0
            y = parse_float(attrs.get("y"), 0.0) or 0.0
            width = parse_float(attrs.get("width"), 0.0) or 0.0
            height = parse_float(attrs.get("height"), 0.0) or 0.0
            if width > 0 and height > 0:
                shapes.append(
                    Shape("rect", transform_bbox((x, y, width, height), matrix), fill, stroke, opacity, current_legend, next_order())
                )
        elif tag == "circle":
            cx = parse_float(attrs.get("cx"), 0.0) or 0.0
            cy = parse_float(attrs.get("cy"), 0.0) or 0.0
            radius = parse_float(attrs.get("r"), 0.0) or 0.0
            if radius > 0:
                shapes.append(
                    Shape("circle", transform_bbox((cx - radius, cy - radius, radius * 2, radius * 2), matrix), fill, stroke, opacity, current_legend, next_order())
                )
        elif tag == "ellipse":
            cx = parse_float(attrs.get("cx"), 0.0) or 0.0
            cy = parse_float(attrs.get("cy"), 0.0) or 0.0
            rx = parse_float(attrs.get("rx"), 0.0) or 0.0
            ry = parse_float(attrs.get("ry"), 0.0) or 0.0
            if rx > 0 and ry > 0:
                shapes.append(
                    Shape("ellipse", transform_bbox((cx - rx, cy - ry, rx * 2, ry * 2), matrix), fill, stroke, opacity, current_legend, next_order())
                )
        elif tag == "polygon":
            numbers = [float(item) for item in NUM_RE.findall(attrs.get("points", ""))]
            pairs = [(numbers[i], numbers[i + 1]) for i in range(0, len(numbers) - 1, 2)]
            if pairs:
                xs = [point[0] for point in pairs]
                ys = [point[1] for point in pairs]
                local_bbox = (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
                shapes.append(
                    Shape("polygon", transform_bbox(local_bbox, matrix), fill, stroke, opacity, current_legend, next_order())
                )
        elif tag == "line":
            x1 = parse_float(attrs.get("x1"), 0.0) or 0.0
            y1 = parse_float(attrs.get("y1"), 0.0) or 0.0
            x2 = parse_float(attrs.get("x2"), 0.0) or 0.0
            y2 = parse_float(attrs.get("y2"), 0.0) or 0.0
            start_point = apply_matrix(matrix, x1, y1)
            end_point = apply_matrix(matrix, x2, y2)
            length = math.hypot(end_point[0] - start_point[0], end_point[1] - start_point[1])
            marker_end = (prop("marker-end", "") or "").strip().lower()
            if (marker_end not in ("", "none")) or length >= 20:
                connections.append(
                    Connection(
                        "line",
                        [(start_point[0], start_point[1], end_point[0], end_point[1])],
                        0,
                        current_legend,
                        next_order(),
                    )
                )
        elif tag == "path":
            local_segments, folds = parse_path_data(attrs.get("d", ""))
            if local_segments:
                world_segments = []
                xs: List[float] = []
                ys: List[float] = []
                for x1, y1, x2, y2 in local_segments:
                    start_point = apply_matrix(matrix, x1, y1)
                    end_point = apply_matrix(matrix, x2, y2)
                    world_segments.append((start_point[0], start_point[1], end_point[0], end_point[1]))
                    xs.extend([start_point[0], end_point[0]])
                    ys.extend([start_point[1], end_point[1]])
                bbox = (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
                data_role = (prop("data-role", "") or "").strip().lower()
                has_marker = any(
                    ((prop(name, "") or "").strip().lower() not in ("", "none"))
                    for name in ("marker-start", "marker-mid", "marker-end")
                )
                fill_value = (fill or "").strip().lower()
                stroke_value = (stroke or "").strip().lower()
                if (
                    stroke_value not in ("", "none")
                    and fill_value in ("", "none")
                    and not current_legend
                    and data_role != "decoration"
                    and (
                        data_role == "connection"
                        or has_marker
                        or bbox[2] > 32
                        or bbox[3] > 32
                    )
                ):
                    connections.append(
                        Connection("path", world_segments, folds, current_legend, next_order())
                    )
        elif tag == "text":
            content = re.sub(r"\s+", " ", "".join(element.itertext())).strip()
            if content:
                font_size = parse_float(prop("font-size", "12"), 12.0) or 12.0
                x = parse_float(attrs.get("x"), 0.0) or 0.0
                y = parse_float(attrs.get("y"), 0.0) or 0.0
                width = estimate_text_width(content, font_size)
                anchor = (prop("text-anchor", "start") or "start").strip().lower()
                if anchor == "middle":
                    left = x - width / 2.0
                elif anchor == "end":
                    left = x - width
                else:
                    left = x
                baseline = (prop("dominant-baseline", "") or "").strip().lower()
                center_y = y if baseline == "central" else y - 0.35 * font_size
                top = center_y - font_size / 2.0
                bbox = transform_bbox((left, top, width, font_size), matrix)
                texts.append(
                    TextNode(content, bbox, fill, current_legend, next_order(), font_size)
                )
            return

        for child in element:
            walk(child, matrix, fill, stroke, opacity, current_legend)

    walk(root, IDENTITY, "#000000", "none", 1.0, False)

    viewbox_area = viewbox[2] * viewbox[3]
    background_shape: Optional[Shape] = None
    background_area = 0.0
    for shape in shapes:
        if shape.tag != "rect" or shape.in_legend:
            continue
        area = bbox_area(shape.bbox)
        if area > 0.5 * viewbox_area and area > background_area:
            background_area = area
            background_shape = shape
    background_rgb = (255, 255, 255)
    if background_shape is not None:
        parsed = parse_color(background_shape.fill)
        if parsed is not None:
            background_rgb = parsed

    body_texts = [item for item in texts if not item.in_legend and item.text.strip()]
    for shape in shapes:
        if shape.in_legend or shape.opacity < 0.5 or shape.tag != "rect":
            continue
        if shape.bbox[3] > 20.0 + 1e-6:
            continue
        if any(bbox_overlap_area(shape.bbox, text.bbox)[0] > 0 for text in body_texts):
            shape.is_label_pad = True

    return shapes, texts, connections, background_rgb


def check_self_contained(root: ET.Element) -> List[Dict[str, str]]:
    diagnostics: List[Dict[str, str]] = []

    def check_css(value: str) -> None:
        if "@import" in value.lower():
            diagnostics.append(
                diag("error", "self-contained", "external_style", "external_style_hint", value="@import")
            )
        for match in URL_RE.finditer(value):
            target = (match.group("value") or "").strip()
            if not target.startswith("#"):
                diagnostics.append(
                    diag("error", "self-contained", "external_url", "external_url_hint", value=target)
                )

    for element in root.iter():
        tag = local_name(element.tag)
        tag_lower = tag.lower()
        if tag_lower in FORBIDDEN_ELEMENTS:
            diagnostics.append(
                diag("error", "self-contained", "forbidden_element", "forbidden_element_hint", tag=tag)
            )
        if tag_lower == "style":
            check_css("".join(element.itertext()))
        for raw_name, raw_value in element.attrib.items():
            name = local_name(raw_name)
            lowered = name.lower()
            if lowered.startswith("on") and len(lowered) > 2:
                diagnostics.append(
                    diag("error", "self-contained", "event_attr", "event_attr_hint", attr=name)
                )
            if lowered == "style":
                check_css(raw_value)
            elif lowered == "href":
                if not raw_value.strip().startswith("#"):
                    diagnostics.append(
                        diag("error", "self-contained", "external_href", "external_href_hint", value=raw_value)
                    )
            else:
                for match in URL_RE.finditer(raw_value):
                    target = (match.group("value") or "").strip()
                    if not target.startswith("#"):
                        diagnostics.append(
                            diag("error", "self-contained", "external_url", "external_url_hint", value=target)
                        )
    return diagnostics


def check_emoji(root: ET.Element, raw_text: str) -> List[Dict[str, str]]:
    found: Optional[str] = None
    for line in raw_text.splitlines():
        match = EMOJI_RE.search(line)
        if match:
            found = "U+{:04X}".format(ord(match.group(0)))
            break
    if found is None:
        for element in root.iter():
            candidates: List[str] = []
            if element.text:
                candidates.append(element.text)
            if element.tail:
                candidates.append(element.tail)
            candidates.extend(element.attrib.values())
            for candidate in candidates:
                match = EMOJI_RE.search(candidate)
                if match:
                    found = "U+{:04X}".format(ord(match.group(0)))
                    break
            if found is not None:
                break
    if found is None:
        return []
    return [diag("error", "emoji-pua", "emoji_found", "emoji_hint", sample=found)]


def short_text(text: str, limit: int = 24) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    return cleaned if len(cleaned) <= limit else cleaned[:limit]


def check_document(root: ET.Element, raw_text: str) -> List[Dict[str, str]]:
    diagnostics: List[Dict[str, str]] = []

    # structure
    root_tag = root.tag
    is_svg_root = root_tag == "{%s}svg" % SVG_NS
    if not is_svg_root:
        diagnostics.append(
            diag("error", "structure", "structure_root", "structure_root_hint", tag=root_tag)
        )
    viewbox = parse_viewbox(root.get("viewBox"))
    if viewbox is None:
        diagnostics.append(
            diag("error", "structure", "structure_viewbox", "structure_viewbox_hint", value=root.get("viewBox") or "")
        )
        viewbox = (0.0, 0.0, 800.0, 600.0)
    preserve = root.get("preserveAspectRatio")
    if not preserve or not preserve.strip():
        diagnostics.append(
            diag("error", "structure", "structure_preserve", "structure_preserve_hint")
        )
    child_names = {local_name(child.tag) for child in list(root)}
    if "title" not in child_names:
        diagnostics.append(diag("error", "structure", "structure_title", "structure_title_hint"))
    if "desc" not in child_names:
        diagnostics.append(diag("error", "structure", "structure_desc", "structure_desc_hint"))

    diagnostics.extend(check_emoji(root, raw_text))
    diagnostics.extend(check_self_contained(root))

    # ids
    id_values: List[str] = []
    for element in root.iter():
        value = element.get("id")
        if value:
            id_values.append(value)
    bad_prefixes = [value for value in id_values if not value.startswith(ALLOWED_ID_PREFIXES)]
    for bad in bad_prefixes[:5]:
        diagnostics.append(diag("warn", "id-prefix", "id_prefix", "id_prefix_hint", id=bad))
    seen: Dict[str, int] = {}
    for value in id_values:
        seen[value] = seen.get(value, 0) + 1
    for value, count in seen.items():
        if count > 1:
            diagnostics.append(diag("error", "id-duplicate", "id_duplicate", "id_duplicate_hint", id=value))

    # coord-int
    decimal_records: List[Tuple[str, str, str]] = []
    for element in root.iter():
        tag = local_name(element.tag)
        for attr in COORD_ATTRS:
            raw = element.get(attr)
            if raw is None:
                continue
            number = parse_float(raw)
            if number is None:
                continue
            if abs(number - round(number)) > 1e-9:
                decimal_records.append((tag, attr, raw))
        for attr in ("points", "d"):
            raw = element.get(attr)
            if raw is None:
                continue
            values = [float(item) for item in NUM_RE.findall(raw)]
            if any(abs(value - round(value)) > 1e-9 for value in values):
                decimal_records.append((tag, attr, raw[:40]))
    for tag, attr, value in decimal_records[:8]:
        diagnostics.append(
            diag("warn", "coord-int", "coord_decimal", "coord_decimal_hint", tag=tag, attr=attr, value=value)
        )

    # text-attrs
    for element in root.iter():
        if local_name(element.tag) != "text":
            continue
        attrs: Dict[str, str] = {}
        for key, raw in element.attrib.items():
            attrs[local_name(key)] = raw
        style = parse_style(attrs.get("style"))
        missing: List[str] = []
        for name in ("font-family", "font-size", "fill", "dominant-baseline"):
            has_attr = bool((attrs.get(name) or "").strip())
            has_style = bool((style.get(name) or "").strip())
            if not has_attr and not has_style:
                missing.append(name)
        if missing:
            diagnostics.append(
                diag("warn", "text-attrs", "text_attrs", "text_attrs_hint", attrs=", ".join(missing))
            )

    shapes, texts, connections, background_rgb = collect_geometry(root, viewbox)
    viewbox_area = viewbox[2] * viewbox[3]
    solid_shapes = [shape for shape in shapes if not shape.in_legend and shape.opacity >= 0.5]
    body_texts = [text for text in texts if not text.in_legend and text.text.strip()]
    body_connections = [conn for conn in connections if not conn.in_legend]

    def is_label_pad(shape: Shape) -> bool:
        return shape.is_label_pad

    def is_same_paint(first: Shape, second: Shape) -> bool:
        return (
            first.fill.strip().lower() == second.fill.strip().lower()
            and first.stroke.strip().lower() == second.stroke.strip().lower()
        )

    def is_cylinder_exemption(first: Shape, second: Shape) -> bool:
        ellipse_shape: Optional[Shape] = None
        rect_shape: Optional[Shape] = None
        for candidate in (first, second):
            if candidate.tag in ("circle", "ellipse"):
                ellipse_shape = candidate
            elif candidate.tag == "rect":
                rect_shape = candidate
        if ellipse_shape is None or rect_shape is None:
            return False
        ry = ellipse_shape.bbox[3] / 2.0
        if ry > 16.0:
            return False
        if abs(ellipse_shape.bbox[2] - rect_shape.bbox[2]) > 4.0:
            return False
        ellipse_cx = ellipse_shape.bbox[0] + ellipse_shape.bbox[2] / 2.0
        rect_cx = rect_shape.bbox[0] + rect_shape.bbox[2] / 2.0
        return abs(ellipse_cx - rect_cx) <= 4.0

    # text-overflow
    for text in body_texts:
        containing: List[Shape] = []
        for shape in shapes:
            if shape.in_legend or shape.is_label_pad:
                continue
            if bbox_contains(shape.bbox, text.bbox):
                if parse_color(shape.fill) is None:
                    continue
                containing.append(shape)
        if not containing:
            continue
        container = min(containing, key=lambda item: bbox_area(item.bbox))
        if container.bbox[2] >= 0.9 * viewbox[2]:
            continue
        text_width = text.bbox[2]
        if text_width > container.bbox[2] - 8.0:
            diagnostics.append(
                diag(
                    "warn",
                    "text-overflow",
                    "text_overflow",
                    "text_overflow_hint",
                    text_width=text_width,
                    shape_width=container.bbox[2],
                    text=short_text(text.text),
                )
            )

    # box-overlap
    for first_index in range(len(solid_shapes)):
        first = solid_shapes[first_index]
        for second_index in range(first_index + 1, len(solid_shapes)):
            second = solid_shapes[second_index]
            if is_label_pad(first) or is_label_pad(second):
                continue
            if not bbox_partial_overlap(first.bbox, second.bbox):
                continue
            if is_same_paint(first, second):
                continue
            if is_cylinder_exemption(first, second):
                continue
            diagnostics.append(
                diag(
                    "error",
                    "box-overlap",
                    "box_overlap",
                    "box_overlap_hint",
                    tag_a=first.tag,
                    bbox_a="({:.0f},{:.0f},{:.0f},{:.0f})".format(*first.bbox),
                    tag_b=second.tag,
                    bbox_b="({:.0f},{:.0f},{:.0f},{:.0f})".format(*second.bbox),
                )
            )

    # text-overlap
    for first_index in range(len(texts)):
        first = texts[first_index]
        for second_index in range(first_index + 1, len(texts)):
            second = texts[second_index]
            if not first.text.strip() or not second.text.strip():
                continue
            if bbox_overlap_area(first.bbox, second.bbox)[0] > 0:
                diagnostics.append(
                    diag(
                        "warn",
                        "text-overlap",
                        "text_overlap",
                        "text_overlap_hint",
                        text_a=short_text(first.text),
                        text_b=short_text(second.text),
                    )
                )

    # arrow-through-text
    for connection in body_connections:
        for x1, y1, x2, y2 in connection.segments:
            for text in body_texts:
                if seg_rect_hit(x1, y1, x2, y2, text.bbox):
                    diagnostics.append(
                        diag(
                            "warn",
                            "arrow-through-text",
                            "arrow_through_text",
                            "arrow_through_text_hint",
                            text=short_text(text.text),
                        )
                    )

    # box-crossing
    for connection in body_connections:
        for x1, y1, x2, y2 in connection.segments:
            for shape in solid_shapes:
                if is_label_pad(shape):
                    continue
                inside_start = point_in_rect(shape.bbox, x1, y1, tolerance=2.0)
                inside_end = point_in_rect(shape.bbox, x2, y2, tolerance=2.0)
                if inside_start or inside_end:
                    continue
                if seg_rect_hit(x1, y1, x2, y2, shape.bbox):
                    diagnostics.append(
                        diag(
                            "error",
                            "box-crossing",
                            "box_crossing",
                            "box_crossing_hint",
                            tag=shape.tag,
                            bbox="({:.0f},{:.0f},{:.0f},{:.0f})".format(*shape.bbox),
                        )
                    )

    # fold-points
    total_folds = 0
    for connection in body_connections:
        total_folds += connection.folds
        if connection.folds > 2:
            diagnostics.append(
                diag("error", "fold-points", "fold_single", "fold_single_hint", count=connection.folds)
            )
    if total_folds > 8:
        diagnostics.append(
            diag("warn", "fold-points", "fold_total", "fold_total_hint", count=total_folds)
        )

    # contrast
    for text in body_texts:
        foreground = parse_color(text.fill)
        if foreground is None:
            continue
        containing = [
            shape
            for shape in shapes
            if not shape.in_legend
            and bbox_contains(shape.bbox, text.bbox)
            and parse_color(shape.fill) is not None
        ]
        if containing:
            container = min(containing, key=lambda item: bbox_area(item.bbox))
            fill_rgb = parse_color(container.fill)
            assert fill_rgb is not None
            background = blend_color(fill_rgb, background_rgb, container.opacity)
        else:
            background = background_rgb
        ratio = contrast_ratio(foreground, background)
        if ratio < 4.5:
            diagnostics.append(
                diag(
                    "error",
                    "contrast",
                    "contrast_low",
                    "contrast_low_hint",
                    fg=to_hex(foreground),
                    bg=to_hex(background),
                    ratio=ratio,
                    text=short_text(text.text),
                )
            )

    # layer-order
    shape_orders = [
        shape.order
        for shape in shapes
        if not shape.in_legend and not shape.is_label_pad
    ]
    if body_connections and shape_orders:
        last_shape_order = max(shape_orders)
        offending = [conn for conn in body_connections if conn.order < last_shape_order]
        if offending:
            diagnostics.append(
                diag(
                    "warn",
                    "layer-order",
                    "layer_order",
                    "layer_order_hint",
                    conn_order=min(conn.order for conn in offending),
                    shape_order=last_shape_order,
                )
            )

    # label-pad-misalign
    label_pads = [shape for shape in solid_shapes if shape.is_label_pad]
    for pad in label_pads:
        pad_cx = pad.bbox[0] + pad.bbox[2] / 2.0
        pad_cy = pad.bbox[1] + pad.bbox[3] / 2.0
        intersecting = [
            text
            for text in body_texts
            if bbox_overlap_area(pad.bbox, text.bbox)[0] > 0
        ]
        if not intersecting:
            continue
        aligned = False
        best_dx = 0.0
        best_dy = 0.0
        for text in intersecting:
            text_cx = text.bbox[0] + text.bbox[2] / 2.0
            text_cy = text.bbox[1] + text.bbox[3] / 2.0
            dx = abs(pad_cx - text_cx)
            dy = abs(pad_cy - text_cy)
            if aligned is False or dx + dy < best_dx + best_dy:
                best_dx, best_dy = dx, dy
            if dx <= 6.0 and dy <= 6.0:
                aligned = True
        if not aligned:
            diagnostics.append(
                diag(
                    "warn",
                    "label-pad-misalign",
                    "label_pad_misalign",
                    "label_pad_misalign_hint",
                    dx=best_dx,
                    dy=best_dy,
                )
            )

    # legend container
    legend_shapes = [shape for shape in shapes if shape.in_legend]
    legend_rects = [shape for shape in legend_shapes if shape.tag == "rect"]
    legend_container = max(legend_rects, key=lambda item: bbox_area(item.bbox)) if legend_rects else None

    if legend_container is None:
        diagnostics.append(
            diag("info", "legend-position", "legend_none", "legend_none_hint")
        )
    else:
        lx, ly, lw, lh = legend_container.bbox
        vx, vy, vw, vh = viewbox
        right_margin = (vx + vw) - (lx + lw)
        bottom_margin = (vy + vh) - (ly + lh)
        top_margin = ly - vy
        right_ok = abs(right_margin - 16.0) <= 4.0
        bottom_ok = abs(bottom_margin - 16.0) <= 4.0
        top_ok = abs(top_margin - 16.0) <= 4.0
        if right_ok and bottom_ok:
            diagnostics.append(
                diag(
                    "info",
                    "legend-position",
                    "legend_position_ok",
                    "legend_position_ok_hint",
                    right=right_margin,
                    edge=MESSAGES["legend_edge_bottom"],
                    margin=bottom_margin,
                )
            )
        elif right_ok and top_ok:
            diagnostics.append(
                diag(
                    "info",
                    "legend-position",
                    "legend_position_ok",
                    "legend_position_ok_hint",
                    right=right_margin,
                    edge=MESSAGES["legend_edge_top"],
                    margin=top_margin,
                )
            )
        else:
            diagnostics.append(
                diag(
                    "error",
                    "legend-position",
                    "legend_position_bad",
                    "legend_position_bad_hint",
                    right=right_margin,
                    bottom=bottom_margin,
                    top=top_margin,
                )
            )

        # legend-overlap
        for shape in solid_shapes:
            if shape.in_legend:
                continue
            if shape.tag == "rect" and bbox_area(shape.bbox) > 0.5 * viewbox_area:
                continue
            if bbox_overlap_area(legend_container.bbox, shape.bbox)[0] > 0:
                diagnostics.append(
                    diag(
                        "error",
                        "legend-overlap",
                        "legend_overlap_shape",
                        "legend_overlap_shape_hint",
                        tag=shape.tag,
                        bbox="({:.0f},{:.0f},{:.0f},{:.0f})".format(*shape.bbox),
                    )
                )
        for text in body_texts:
            if bbox_overlap_area(legend_container.bbox, text.bbox)[0] > 0:
                diagnostics.append(
                    diag(
                        "error",
                        "legend-overlap",
                        "legend_overlap_text",
                        "legend_overlap_text_hint",
                        text=short_text(text.text),
                    )
                )
        for connection in body_connections:
            crossed = any(
                seg_rect_hit(x1, y1, x2, y2, legend_container.bbox)
                for x1, y1, x2, y2 in connection.segments
            )
            if crossed:
                diagnostics.append(
                    diag("error", "legend-overlap", "legend_overlap_line", "legend_overlap_line_hint")
                )

        # legend-contrast
        legend_fill = parse_color(legend_container.fill) or background_rgb
        legend_background = blend_color(legend_fill, background_rgb, legend_container.opacity)
        for text in texts:
            if not text.in_legend or not text.text.strip():
                continue
            foreground = parse_color(text.fill)
            if foreground is None:
                continue
            ratio = contrast_ratio(foreground, legend_background)
            if ratio < 4.5:
                diagnostics.append(
                    diag(
                        "error",
                        "legend-contrast",
                        "legend_contrast",
                        "legend_contrast_hint",
                        fg=to_hex(foreground),
                        bg=to_hex(legend_background),
                        ratio=ratio,
                        text=short_text(text.text),
                    )
                )

    # legend-shape-encoding
    non_rect_nodes = [
        shape
        for shape in shapes
        if not shape.in_legend
        and not shape.is_label_pad
        and shape.tag in ("circle", "ellipse", "polygon")
    ]
    legend_non_rect = [shape for shape in legend_shapes if shape.tag in ("circle", "ellipse", "polygon")]
    if non_rect_nodes and not legend_non_rect:
        diagnostics.append(
            diag(
                "warn",
                "legend-shape-encoding",
                "legend_shape_encoding",
                "legend_shape_encoding_hint",
            )
        )

    return diagnostics


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="validate-svg.py",
        description="Validate a self-contained SVG architecture diagram.",
    )
    parser.add_argument("svg_path", help="path to the SVG file")
    parser.add_argument(
        "--only",
        default=None,
        help="comma-separated check names to report (calculations still run for all checks)",
    )
    parser.add_argument("--json", action="store_true", help="print JSON output")
    return parser.parse_args(argv)


def evaluate_file(path: Path) -> List[Dict[str, str]]:
    try:
        raw = path.read_bytes()
    except OSError as error:
        print(f"File read error: {error}", file=sys.stderr)
        raise SystemExit(2) from error
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        return [diag("error", "encoding", "encoding_error", "encoding_hint", detail=str(error))]
    forbidden = DECL_RE.search(text)
    if forbidden:
        return [
            diag(
                "error",
                "self-contained",
                "prohibited_decl",
                "prohibited_decl_hint",
                match=forbidden.group(0),
            )
        ]
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        return [diag("error", "xml-valid", "xml_invalid", "xml_invalid_hint", detail=str(error))]
    return check_document(root, text)


def output_text(diagnostics: List[Dict[str, str]]) -> None:
    for item in diagnostics:
        severity = item["severity"].upper()
        print(f"[{severity}] {item['code']}: {item['message']}")
        if item.get("hint"):
            print(f"        {msg('suggestion_prefix')}{item['hint']}")
    summary = summarize(diagnostics)
    print(
        msg(
            "summary_line",
            error=summary["error"],
            warning=summary["warning"],
            info=summary["info"],
        )
    )
    print(
        msg(
            "summary_compact",
            error=summary["error"],
            warning=summary["warning"],
            info=summary["info"],
        )
    )


def summarize(diagnostics: Iterable[Dict[str, str]]) -> Dict[str, int]:
    summary = {"error": 0, "warning": 0, "info": 0}
    for item in diagnostics:
        severity = item["severity"]
        key = "warning" if severity == "warn" else severity
        if key in summary:
            summary[key] += 1
    return summary


def output_json(diagnostics: List[Dict[str, str]]) -> None:
    summary = summarize(diagnostics)
    payload = {
        "passed": summary["error"] == 0,
        "summary": summary,
        "diagnostics": [
            {
                "severity": item["severity"],
                "code": item["code"],
                "message": item["message"],
                "hint": item["hint"],
            }
            for item in diagnostics
        ],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    selected: Optional[List[str]] = None
    if args.only is not None:
        selected = [item.strip() for item in args.only.split(",") if item.strip()]
        unknown = [item for item in selected if item not in CHECKS]
        if unknown:
            print("Unknown check: " + ", ".join(unknown), file=sys.stderr)
            print("Available checks: " + ", ".join(CHECKS), file=sys.stderr)
            return 2
    diagnostics = evaluate_file(Path(args.svg_path))
    if selected is not None:
        diagnostics = [item for item in diagnostics if item["code"] in selected]
    if args.json:
        output_json(diagnostics)
    else:
        output_text(diagnostics)
    summary = summarize(diagnostics)
    return 1 if summary["error"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
