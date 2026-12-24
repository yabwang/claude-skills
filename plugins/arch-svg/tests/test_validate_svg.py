import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "validate-svg.py"

SPEC = importlib.util.spec_from_file_location("validate_svg", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def make_svg(body: str = "", viewbox: str = "0 0 400 300", title: str = "Example", desc: str = "Example desc") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}" preserveAspectRatio="xMidYMid meet">'
        f"<title>{title}</title><desc>{desc}</desc>{body}</svg>"
    )


FONT = 'font-family="Inter, sans-serif" font-size="12" fill="#000000" dominant-baseline="central"'


def run_cli(content, *args, raw: bool = False):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.svg"
        if raw:
            path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        else:
            path.write_text(content, encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(path), *args],
            capture_output=True,
            text=True,
        )
        return result


def run_json(content, *args, raw: bool = False):
    result = run_cli(content, "--json", *args, raw=raw)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise AssertionError(f"stdout is not JSON: {result.stdout!r} stderr={result.stderr!r}") from error
    return result, payload


def codes(payload):
    return {item["code"] for item in payload["diagnostics"]}


class PathParsingTests(unittest.TestCase):
    def test_implicit_lineto_after_moveto(self):
        segments, folds = MODULE.parse_path_data("M0,0 10,0 10,10")
        self.assertEqual(len(segments), 2)
        self.assertEqual(folds, 1)

    def test_relative_repeated_lineto_and_scientific_notation(self):
        segments, _ = MODULE.parse_path_data("m1e1,2e1 l10,0 l0,1e1")
        self.assertEqual(segments[0], (10.0, 20.0, 20.0, 20.0))
        self.assertEqual(segments[1], (20.0, 20.0, 20.0, 30.0))

    def test_collinear_segments_do_not_add_folds(self):
        _, folds = MODULE.parse_path_data("M0,0 L10,0 L20,0 L30,0")
        self.assertEqual(folds, 0)

    def test_curve_resets_direction_chain(self):
        segments, folds = MODULE.parse_path_data("M0,0 L10,0 Q20,0 20,10 L30,10")
        self.assertEqual(len(segments), 3)
        self.assertEqual(folds, 0)

    def test_zigzag_path_counts_folds(self):
        _, folds = MODULE.parse_path_data("M10,10 L100,10 L100,50 L150,50 L150,100")
        self.assertEqual(folds, 3)


class TransformTests(unittest.TestCase):
    def test_transform_list_and_nesting(self):
        matrix = MODULE.parse_transform("translate(10,20) scale(2)")
        self.assertEqual(MODULE.apply_matrix(matrix, 1, 1), (12.0, 22.0))

        root = MODULE.ET.fromstring(
            make_svg(
                '<g transform="translate(10,10)">'
                '<rect x="0" y="0" width="10" height="10" transform="scale(2)" fill="#FFFFFF" stroke="#000000"/>'
                "</g>"
            )
        )
        shapes, _, _, _ = MODULE.collect_geometry(root, (0.0, 0.0, 400.0, 300.0))
        self.assertEqual(len(shapes), 1)
        self.assertEqual(shapes[0].bbox, (10.0, 10.0, 20.0, 20.0))

    def test_transform_affects_box_crossing(self):
        body = (
            '<g transform="translate(20,0)">'
            '<rect x="100" y="100" width="40" height="40" fill="#FFFFFF" stroke="#000000"/></g>'
            '<line data-role="connection" x1="0" y1="120" x2="200" y2="120" stroke="#000000" marker-end="url(#ce-arrow)"/>'
        )
        _, payload = run_json(make_svg(body), "--only", "box-crossing")
        self.assertEqual(payload["summary"]["error"], 1)


class CliAndStructureTests(unittest.TestCase):
    def test_valid_minimal_svg_passes(self):
        result = run_cli(make_svg())
        self.assertEqual(result.returncode, 0)
        self.assertIn("0 ERROR", result.stdout)
        self.assertIn("SUMMARY:", result.stdout)

    def test_missing_structure_fields(self):
        result, payload = run_json(
            '<svg xmlns="http://www.w3.org/2000/svg"></svg>', "--only", "structure"
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("structure", codes(payload))
        messages = " ".join(item["message"] for item in payload["diagnostics"])
        self.assertIn("viewBox", messages)

    def test_invalid_viewbox(self):
        result, payload = run_json(
            make_svg(viewbox="0 0 0 300"), "--only", "structure"
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("structure", codes(payload))

    def test_encoding_failure_json(self):
        result, payload = run_json(b"\xff\xfe\x00", "--json", raw=True)
        self.assertEqual(result.returncode, 1)
        self.assertFalse(payload["passed"])
        self.assertEqual(codes(payload), {"encoding"})

    def test_xml_parse_failure_json(self):
        result, payload = run_json("<svg", "--json", raw=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(codes(payload), {"xml-valid"})

    def test_prohibited_declarations(self):
        for header in ("<!DOCTYPE svg>", "<!ENTITY x SYSTEM 'file:///etc/passwd'>", '<?xml-stylesheet href="x.css"?>'):
            content = header + make_svg()
            result, payload = run_json(content, "--only", "self-contained")
            self.assertEqual(result.returncode, 1)
            self.assertEqual(codes(payload), {"self-contained"})

    def test_unknown_only_exits_two(self):
        result = run_cli(make_svg(), "--only", "not-a-check")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Available checks", result.stderr)
        self.assertIn("xml-valid", result.stderr)

    def test_self_contained_violations(self):
        body = (
            "<script>alert(1)</script>"
            '<image href="x.png" width="10" height="10"/>'
            "<foreignObject></foreignObject>"
            "<animate attributeName=\"x\" dur=\"1s\"/>"
            "<style>@import url(https://example.com/x.css);</style>"
            '<rect x="0" y="0" width="10" height="10" onclick="x" fill="#FFFFFF"/>'
            '<use href="https://example.com/x.svg"/>'
            '<rect x="20" y="20" width="10" height="10" style="fill:url(https://example.com/x.svg)"/>'
        )
        result, payload = run_json(make_svg(body), "--only", "self-contained")
        self.assertEqual(result.returncode, 1)
        self.assertGreaterEqual(payload["summary"]["error"], 6)

    def test_emoji_direct_and_escaped(self):
        direct = make_svg(f'<text x="10" y="20" {FONT}>\U0001F600</text>')
        result, payload = run_json(direct, "--only", "emoji-pua")
        self.assertEqual(result.returncode, 1)
        self.assertIn("emoji-pua", codes(payload))
        escaped = make_svg(f'<text x="10" y="20" {FONT}>&#x1F600;</text>')
        result, payload = run_json(escaped, "--only", "emoji-pua")
        self.assertEqual(result.returncode, 1)
        self.assertIn("emoji-pua", codes(payload))

    def test_ids_prefix_and_duplicate(self):
        body = (
            '<rect id="bad-id" x="0" y="0" width="10" height="10" fill="#FFFFFF"/>'
            '<rect id="bad-id" x="20" y="0" width="10" height="10" fill="#FFFFFF"/>'
        )
        result, payload = run_json(make_svg(body), "--only", "id-prefix,id-duplicate")
        self.assertEqual(result.returncode, 1)
        self.assertIn("id-prefix", codes(payload))
        self.assertIn("id-duplicate", codes(payload))

    def test_coord_int_warns_but_does_not_fail(self):
        body = '<rect x="10.5" y="0" width="100.2" height="20" fill="#FFFFFF"/>'
        result, payload = run_json(make_svg(body), "--only", "coord-int")
        self.assertEqual(result.returncode, 0)
        self.assertTrue(payload["passed"])
        self.assertIn("coord-int", codes(payload))

    def test_text_attrs_overflow_and_overlap(self):
        body = (
            '<rect x="10" y="40" width="100" height="40" fill="#FFFFFF" stroke="#000000"/>'
            f'<text x="60" y="60" text-anchor="middle" {FONT}>\u4e2d\u6587\u6587\u5b57\u6d4b\u8bd5\u52a0</text>'
            f'<text x="200" y="100" {FONT}>Same</text>'
            f'<text x="200" y="100" {FONT}>Same</text>'
            '<text x="300" y="200">No attrs</text>'
        )
        result, payload = run_json(
            make_svg(body), "--only", "text-attrs,text-overflow,text-overlap"
        )
        self.assertEqual(result.returncode, 0)
        self.assertTrue({"text-attrs", "text-overflow", "text-overlap"} <= codes(payload))

    def test_box_overlap_and_exemptions(self):
        overlap = (
            '<rect x="20" y="20" width="80" height="60" fill="#FFFFFF" stroke="#000000"/>'
            '<rect x="60" y="40" width="80" height="60" fill="#0F172A" stroke="#000000"/>'
        )
        result, payload = run_json(make_svg(overlap), "--only", "box-overlap")
        self.assertEqual(result.returncode, 1)
        self.assertIn("box-overlap", codes(payload))

        same_paint = (
            '<rect x="20" y="20" width="80" height="60" fill="#FFFFFF" stroke="#000000"/>'
            '<rect x="60" y="40" width="80" height="60" fill="#FFFFFF" stroke="#000000"/>'
        )
        result, payload = run_json(make_svg(same_paint), "--only", "box-overlap")
        self.assertEqual(result.returncode, 0)

        cylinder = (
            '<ellipse cx="100" cy="100" rx="30" ry="8" fill="#FFFFFF" stroke="#10B981"/>'
            '<rect x="70" y="100" width="60" height="40" fill="#FFFFFF" stroke="#10B981"/>'
        )
        result, payload = run_json(make_svg(cylinder), "--only", "box-overlap")
        self.assertEqual(result.returncode, 0)

        contained = (
            '<rect x="20" y="20" width="200" height="160" fill="#FFFFFF" stroke="#000000"/>'
            '<rect x="60" y="60" width="60" height="40" fill="#0F172A" stroke="#000000"/>'
        )
        result, payload = run_json(make_svg(contained), "--only", "box-overlap")
        self.assertEqual(result.returncode, 0)

        pad = (
            '<rect x="10" y="90" width="100" height="16" rx="3" fill="#FFFFFF" opacity="0.85"/>'
            f'<text x="20" y="98" {FONT}>Label</text>'
            '<rect x="50" y="94" width="100" height="40" fill="#0F172A" stroke="#000000"/>'
        )
        result, payload = run_json(make_svg(pad), "--only", "box-overlap")
        self.assertEqual(result.returncode, 0)

    def test_box_crossing_and_arrow_through_text(self):
        body = (
            '<rect x="150" y="110" width="100" height="80" fill="#FFFFFF" stroke="#000000"/>'
            f'<text x="200" y="150" text-anchor="middle" {FONT}>Middle</text>'
            '<line data-role="connection" x1="10" y1="150" x2="390" y2="150" stroke="#000000" marker-end="url(#ce-arrow)"/>'
        )
        result, payload = run_json(make_svg(body), "--only", "box-crossing,arrow-through-text")
        self.assertEqual(result.returncode, 1)
        self.assertIn("box-crossing", codes(payload))
        self.assertIn("arrow-through-text", codes(payload))

    def test_fold_points(self):
        body = (
            '<path data-role="connection" d="M10,10 L100,10 L100,50 L150,50 L150,100" '
            'fill="none" stroke="#000000" stroke-width="2"/>'
        )
        result, payload = run_json(make_svg(body), "--only", "fold-points")
        self.assertEqual(result.returncode, 1)
        self.assertIn("fold-points", codes(payload))

    def test_small_path_icon_and_connection_override(self):
        icon = '<path d="M50,50 L60,50" fill="none" stroke="#000000" stroke-width="2"/>'
        root = MODULE.ET.fromstring(make_svg(icon))
        _, _, connections, _ = MODULE.collect_geometry(root, (0.0, 0.0, 400.0, 300.0))
        self.assertEqual(len(connections), 0)

        declared = icon.replace("<path ", '<path data-role="connection" ')
        root = MODULE.ET.fromstring(make_svg(declared))
        _, _, connections, _ = MODULE.collect_geometry(root, (0.0, 0.0, 400.0, 300.0))
        self.assertEqual(len(connections), 1)

        big = '<path d="M50,50 L150,50" fill="none" stroke="#000000" stroke-width="2"/>'
        root = MODULE.ET.fromstring(make_svg(big))
        _, _, connections, _ = MODULE.collect_geometry(root, (0.0, 0.0, 400.0, 300.0))
        self.assertEqual(len(connections), 1)

    def test_inherited_text_fill_contrast(self):
        body = (
            '<g fill="#888888">'
            '<text x="10" y="20" font-size="12" dominant-baseline="central" font-family="Inter">Gray</text>'
            "</g>"
        )
        result, payload = run_json(make_svg(body), "--only", "contrast")
        self.assertEqual(result.returncode, 1)
        self.assertIn("contrast", codes(payload))

    def test_legend_sample_line_does_not_trigger_arrow_through_text(self):
        body = (
            '<g id="ce-legend" transform="translate(260,220)">'
            '<rect x="0" y="0" width="120" height="60" rx="6" fill="#FFFFFF" stroke="#000000"/>'
            f'<text x="20" y="30" {FONT}>Sample</text>'
            '<line data-role="connection" x1="10" y1="30" x2="100" y2="30" stroke="#000000" marker-end="url(#ce-legend-arrow)"/>'
            "</g>"
        )
        result, payload = run_json(make_svg(body), "--only", "arrow-through-text")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("arrow-through-text", codes(payload))

    def test_legend_position_overlap_and_contrast(self):
        body = (
            '<rect x="20" y="20" width="40" height="20" fill="#FFFFFF" stroke="#000000"/>'
            f'<text x="30" y="30" {FONT}>Body</text>'
            '<line data-role="connection" x1="5" y1="40" x2="200" y2="40" stroke="#000000" marker-end="url(#ce-arrow)"/>'
            '<g id="ce-legend" transform="translate(10,10)">'
            '<rect x="0" y="0" width="100" height="50" rx="6" fill="#FFFFFF" stroke="#000000"/>'
            f'<text x="10" y="20" {FONT}>Legend</text>'
            "</g>"
        )
        result, payload = run_json(make_svg(body), "--only", "legend-position,legend-overlap")
        self.assertEqual(result.returncode, 1)
        self.assertIn("legend-position", codes(payload))
        self.assertIn("legend-overlap", codes(payload))

        low_contrast = (
            '<g id="ce-legend" transform="translate(10,10)">'
            '<rect x="0" y="0" width="100" height="50" rx="6" fill="#FFFFFF" stroke="#000000"/>'
            '<text x="10" y="20" font-family="Inter, sans-serif" font-size="12" fill="#CCCCCC" dominant-baseline="central">Legend</text>'
            "</g>"
        )
        result, payload = run_json(make_svg(low_contrast), "--only", "legend-contrast")
        self.assertEqual(result.returncode, 1)
        self.assertIn("legend-contrast", codes(payload))

    def test_legend_shape_encoding(self):
        body = (
            '<circle cx="80" cy="80" r="20" fill="#FFFFFF" stroke="#000000"/>'
            '<g id="ce-legend" transform="translate(284,234)">'
            '<rect x="0" y="0" width="100" height="50" rx="6" fill="#FFFFFF" stroke="#000000"/>'
            f'<text x="10" y="20" {FONT}>Legend</text>'
            "</g>"
        )
        result, payload = run_json(make_svg(body), "--only", "legend-shape-encoding")
        self.assertEqual(result.returncode, 0)
        self.assertIn("legend-shape-encoding", codes(payload))

    def test_layer_order_and_label_pad_misalign(self):
        body = (
            '<line data-role="connection" x1="10" y1="10" x2="50" y2="10" stroke="#000000" marker-end="url(#ce-arrow)"/>'
            '<rect x="200" y="100" width="50" height="50" fill="#FFFFFF" stroke="#000000"/>'
        )
        result, payload = run_json(make_svg(body), "--only", "layer-order")
        self.assertEqual(result.returncode, 0)
        self.assertIn("layer-order", codes(payload))

        body = (
            '<rect x="10" y="90" width="100" height="16" rx="3" fill="#FFFFFF" opacity="0.85"/>'
            f'<text x="90" y="100" text-anchor="middle" {FONT}>Hello</text>'
        )
        result, payload = run_json(make_svg(body), "--only", "label-pad-misalign")
        self.assertEqual(result.returncode, 0)
        self.assertIn("label-pad-misalign", codes(payload))

    def test_malformed_polygon_does_not_crash(self):
        body = '<polygon points="10,10 20" fill="#FFFFFF" stroke="#000000"/>'
        result = run_cli(make_svg(body))
        self.assertIn(result.returncode, (0, 1))
        self.assertIn("SUMMARY:", result.stdout)


if __name__ == "__main__":
    unittest.main()
