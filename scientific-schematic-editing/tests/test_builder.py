"""Synthetic success/failure regression tests; no official case content."""
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_schematic
import edit_svg
import validate_common
import validate_delivery
from svg_common import fit_text, rectangle_overlap_count, segment_hits_rectangle, shape_boundary


def fixture():
    return {
        "width": 640,
        "height": 360,
        "title": "Synthetic schematic",
        "metadata": {"synthetic": True},
        "nodes": [
            {"id": "a", "label": "A", "x": 60, "y": 80, "width": 140, "height": 70, "evidence": ["S1:p1"]},
            {"id": "b", "label": "B", "x": 390, "y": 80, "width": 140, "height": 70, "evidence": ["S1:p1"]},
        ],
        "edges": [{"id": "ab", "source": "a", "target": "b", "kind": "directed", "evidence": ["S1:p1"]}],
    }


def png_bytes():
    def chunk(kind, payload):
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xffffffff)
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00\x00")) + chunk(b"IEND", b"")


def pdf_bytes(xref_offset=None):
    prefix = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    offset = len(prefix) if xref_offset is None else xref_offset
    xref = b"xref\n0 2\n0000000000 65535 f \n0000000009 00000 n \ntrailer\n<< /Root 1 0 R >>\n"
    return prefix + xref + b"startxref\n" + str(offset).encode() + b"\n%%EOF\n"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class SchematicBuilderTests(unittest.TestCase):
    def test_editable_svg_and_explicit_arrow(self):
        spec = build_schematic.parse_spec(fixture())
        warnings = []
        svg = build_schematic.build(spec, warnings)
        root = ET.fromstring(svg)
        self.assertEqual(warnings, [])
        self.assertTrue(any(element.get("data-endpoint") == "arrow" for element in root.iter()))
        self.assertIn('id="node-a"', svg)
        self.assertIn("data-evidence", svg)
        self.assertEqual(svg, build_schematic.build(build_schematic.parse_spec(fixture()), []))

    def test_unlabeled_decorative_group_builds_and_validates(self):
        raw = fixture()
        raw["groups"] = [{"id": "panel", "label": "", "x": 30, "y": 40,
                          "width": 560, "height": 180}]
        svg = build_schematic.build(build_schematic.parse_spec(raw), [])
        root = ET.fromstring(svg)
        group = next(element for element in root.iter() if element.get("id") == "group-panel")
        self.assertEqual(group.get("data-decorative"), "true")
        self.assertNotIn("data-evidence", group.attrib)
        with tempfile.TemporaryDirectory() as directory:
            spec_path, svg_path = Path(directory) / "spec.json", Path(directory) / "out.svg"
            spec_path.write_text(json.dumps(raw), encoding="utf-8")
            svg_path.write_text(svg, encoding="utf-8")
            report = validate_delivery.Report()
            required = validate_delivery.validate_spec(spec_path, svg_path, report)
            validate_delivery.validate_svg(svg_path, report)
        self.assertIn("group-panel", required)
        self.assertTrue(report.ok, report.checks)

    def test_packaged_synthetic_example_rebuilds_exactly(self):
        raw = json.loads((ROOT / "examples" / "synthetic-spec.json").read_text(encoding="utf-8"))
        warnings = []
        svg = build_schematic.build(build_schematic.parse_spec(raw), warnings)
        self.assertEqual(warnings, [])
        self.assertEqual(svg, (ROOT / "examples" / "synthetic.svg").read_text(encoding="utf-8"))

    def test_missing_evidence_is_rejected(self):
        raw = fixture()
        raw["edges"][0]["evidence"] = []
        with self.assertRaisesRegex(build_schematic.SpecError, "evidence"):
            build_schematic.parse_spec(raw)

    def test_missing_node_is_rejected(self):
        raw = fixture()
        raw["edges"][0]["target"] = "absent"
        with self.assertRaisesRegex(build_schematic.SpecError, "missing source/target"):
            build_schematic.parse_spec(raw)

    def test_text_fit_shrinks_and_rejects_impossible_box(self):
        fitted = fit_text("A long synthetic label with several words", 120, 44, 18, 8)
        self.assertLessEqual(fitted["width"], 108)
        self.assertLessEqual(fitted["height"], 32)
        with self.assertRaisesRegex(Exception, "cannot fit|too small"):
            fit_text("unbreakable-synthetic-label", 24, 20, 18, 12, allow_shrink=True)
        with self.assertRaisesRegex(Exception, "cannot fit"):
            fit_text("several word label", 90, 24, 18, 8, allow_shrink=False)
        raw = fixture()
        raw["text_fit"] = "error"
        raw["nodes"][0]["label"] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        with self.assertRaisesRegex(build_schematic.SpecError, "cannot fit"):
            build_schematic.parse_spec(raw)

    def test_rounded_diagonal_boundary_uses_corner_arc(self):
        node = {"x": 0, "y": 0, "width": 100, "height": 60}
        point = shape_boundary(node, (100, 60), "rounded")
        self.assertLess(point[0], 100)
        self.assertLess(point[1], 60)
        self.assertGreater(point[0], 90)
        self.assertGreater(point[1], 50)

    def test_named_ports_and_via_are_orthogonal(self):
        raw = fixture()
        raw["edges"][0].update({"source_port": "south", "target_port": "north", "via": [[295, 230]]})
        edge = build_schematic.parse_spec(raw)["edges"][0]
        self.assertEqual(edge["points"][0], (130, 150))
        self.assertEqual(edge["points"][-1], (460, 80))
        self.assertIn((295, 230), edge["points"])
        for start, end in zip(edge["points"], edge["points"][1:]):
            self.assertTrue(abs(start[0] - end[0]) < 1e-7 or abs(start[1] - end[1]) < 1e-7)

    def test_auto_ports_follow_via_direction(self):
        raw = fixture()
        raw["edges"][0]["via"] = [[295, 300]]
        points = build_schematic.parse_spec(raw)["edges"][0]["points"]
        self.assertEqual(points[0], (130, 150))
        self.assertEqual(points[-1], (460, 150))
        self.assertIn((295, 300), points)

    def test_automatic_route_avoids_unrelated_node(self):
        raw = fixture()
        raw["nodes"].append({"id": "blocker", "label": "Block", "x": 270, "y": 70,
                             "width": 60, "height": 90, "evidence": ["S1:p1"]})
        points = build_schematic.parse_spec(raw)["edges"][0]["points"]
        self.assertGreater(len(points), 2)
        rectangle = (270, 70, 330, 160)
        self.assertFalse(any(segment_hits_rectangle(a, b, rectangle) for a, b in zip(points, points[1:])))

    def test_full_points_must_touch_shape_boundaries(self):
        raw = fixture()
        raw["edges"][0]["points"] = [[130, 115], [460, 115]]
        with self.assertRaisesRegex(build_schematic.SpecError, "shape boundaries"):
            build_schematic.parse_spec(raw)

    def test_crossing_and_annotation_overlap_are_warnings(self):
        raw = fixture()
        raw["routing"] = "straight"
        raw["nodes"] = [
            {"id": "a", "label": "A", "x": 60, "y": 50, "width": 100, "height": 50, "evidence": ["S1:p1"]},
            {"id": "b", "label": "B", "x": 400, "y": 50, "width": 100, "height": 50, "evidence": ["S1:p1"]},
            {"id": "c", "label": "C", "x": 60, "y": 260, "width": 100, "height": 50, "evidence": ["S1:p1"]},
            {"id": "d", "label": "D", "x": 400, "y": 260, "width": 100, "height": 50, "evidence": ["S1:p1"]},
        ]
        raw["edges"] = [
            {"id": "ad", "source": "a", "target": "d", "evidence": ["S1:p1"]},
            {"id": "bc", "source": "b", "target": "c", "evidence": ["S1:p1"]},
        ]
        raw["legend"] = [{"label": "Synthetic directed relation", "kind": "directed"}]
        warnings = []
        build_schematic.build(build_schematic.parse_spec(raw), warnings)
        self.assertTrue(any("crossing" in warning for warning in warnings))
        self.assertTrue(any("annotation region" in warning for warning in warnings))

    def test_node_overlap_is_a_warning_but_touching_is_allowed(self):
        raw = fixture()
        raw["edges"] = []
        raw["nodes"][1]["x"] = 150
        warnings = []
        build_schematic.build(build_schematic.parse_spec(raw), warnings)
        self.assertTrue(any("node bounding-box overlap" in warning for warning in warnings))
        raw["nodes"][1]["x"] = 200
        self.assertEqual(rectangle_overlap_count(build_schematic.parse_spec(raw)["nodes"]), 0)

    def test_strict_cli_retains_svg_but_fails_on_warnings(self):
        raw = fixture()
        raw["nodes"][1]["y"] = 250
        raw["legend"] = [{"label": "Synthetic relation", "kind": "directed"}]
        with tempfile.TemporaryDirectory() as directory:
            spec_path, svg_path = Path(directory) / "spec.json", Path(directory) / "out.svg"
            spec_path.write_text(json.dumps(raw), encoding="utf-8")
            command = [sys.executable, str(ROOT / "scripts" / "build_schematic.py"), "--spec", str(spec_path),
                       "--output", str(svg_path), "--strict"]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertTrue(svg_path.exists())
            self.assertIn("WARNING", result.stderr)


class SourceEditTests(unittest.TestCase):
    def test_sparse_edit_preserves_unrelated_source_exactly(self):
        source = '<svg xmlns="http://www.w3.org/2000/svg">\n<!--keep--><g id="g" data-x="01"><text id="label">Old &amp; label</text><rect id="box" fill="red" x="1"/></g></svg>'
        edited, changes = edit_svg.apply_edits(source, [
            {"id": "label", "text": "A&B <new>", "reason": "synthetic", "source_ids": ["S1"]},
            {"id": "box", "attribute": "fill", "value": "#ffffff"},
        ])
        expected = '<svg xmlns="http://www.w3.org/2000/svg">\n<!--keep--><g id="g" data-x="01"><text id="label">A&amp;B &lt;new&gt;</text><rect id="box" fill="#ffffff" x="1"/></g></svg>'
        self.assertEqual(edited, expected)
        self.assertEqual([change["after"] for change in changes], ["A&B <new>", "#ffffff"])
        ET.fromstring(edited)

    def test_edit_cli_writes_hashes_and_never_overwrites_original(self):
        source_text = '<svg><text id="label">Old</text><g id="untouched"/></svg>'
        with tempfile.TemporaryDirectory() as directory:
            source, operations = Path(directory) / "source.svg", Path(directory) / "ops.json"
            output, report = Path(directory) / "edited.svg", Path(directory) / "edit.json"
            source.write_text(source_text, encoding="utf-8")
            operations.write_text(json.dumps([{"id": "label", "text": "New"}]), encoding="utf-8")
            command = [sys.executable, str(ROOT / "scripts" / "edit_svg.py"), "--source", str(source),
                       "--operations", str(operations), "--output", str(output), "--report", str(report)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(source.read_text(encoding="utf-8"), source_text)
            payload = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(payload["source_sha256"], sha(source))
            self.assertEqual(payload["output_sha256"], sha(output))
            same_command = [sys.executable, str(ROOT / "scripts" / "edit_svg.py"), "--source", str(source),
                            "--operations", str(operations), "--output", str(source), "--report", str(report)]
            same = subprocess.run(same_command, capture_output=True, text=True)
            self.assertEqual(same.returncode, 2)
            self.assertEqual(source.read_text(encoding="utf-8"), source_text)

    def test_nested_markup_and_missing_id_fail_without_rewrite(self):
        with self.assertRaisesRegex(edit_svg.EditError, "non-tspan child markup"):
            edit_svg.apply_edits('<svg><text id="label"><a href="#x">Old</a></text></svg>',
                                 [{"id": "label", "text": "New"}])
        with self.assertRaisesRegex(edit_svg.EditError, "child markup"):
            edit_svg.apply_edits('<svg><g id="label"><rect/></g></svg>', [{"id": "label", "text": "New"}])
        with self.assertRaisesRegex(edit_svg.EditError, "missing/invalid id"):
            edit_svg.apply_edits("<svg/>", [{"id": "absent", "text": "New"}])
        with self.assertRaisesRegex(edit_svg.EditError, "stable id"):
            edit_svg.apply_edits('<svg><g id="old"/></svg>', [{"id": "old", "attribute": "id", "value": "new"}])


class DeliveryValidationTests(unittest.TestCase):
    def test_contract_type_success_and_failure(self):
        case = {"case_id": "synthetic", "output_contract": {"properties": {
            "status": {"type": "string"}, "count": {"type": "integer"}, "sources": {"type": "array"}}}}
        good = {"case_id": "synthetic", "status": "partial", "count": 1, "sources": []}
        bad = dict(good, count=True, sources="wrong")
        with tempfile.TemporaryDirectory() as directory:
            case_path, result_path = Path(directory) / "case.json", Path(directory) / "result.json"
            case_path.write_text(json.dumps(case), encoding="utf-8")
            for result, expected in ((good, True), (bad, False)):
                result_path.write_text(json.dumps(result), encoding="utf-8")
                checks = []
                validate_common.check_contract(case_path, result_path,
                                               lambda name, ok, detail: checks.append((name, ok, detail)))
                self.assertEqual(all(item[1] for item in checks), expected, checks)

    def test_png_crc_and_pdf_xref_success_and_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            png, pdf = Path(directory) / "a.png", Path(directory) / "a.pdf"
            png.write_bytes(png_bytes())
            pdf.write_bytes(pdf_bytes())
            checks = []
            validate_common.check_png(png, lambda *args: checks.append(args))
            validate_common.check_pdf(pdf, lambda *args: checks.append(args))
            self.assertTrue(all(item[1] for item in checks), checks)
            corrupted = bytearray(png_bytes())
            corrupted[40] ^= 1
            png.write_bytes(corrupted)
            pdf.write_bytes(pdf_bytes(xref_offset=2))
            checks = []
            validate_common.check_png(png, lambda *args: checks.append(args))
            validate_common.check_pdf(pdf, lambda *args: checks.append(args))
            self.assertFalse(any(item[1] for item in checks), checks)

    def test_complete_delivery_passes_then_corruption_fails_complete_status(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            raw = fixture()
            svg = build_schematic.build(build_schematic.parse_spec(raw), [])
            paths = {name: work / name for name in ("case.json", "result.json", "spec.json", "schematic.svg",
                                                    "schematic.pdf", "schematic.png", "provenance.json", "validation.json")}
            paths["spec.json"].write_text(json.dumps(raw), encoding="utf-8")
            paths["schematic.svg"].write_text(svg, encoding="utf-8")
            paths["schematic.pdf"].write_bytes(pdf_bytes())
            paths["schematic.png"].write_bytes(png_bytes())
            case = {"case_id": "synthetic-delivery", "output_contract": {"properties": {
                "status": {"type": "string"}, "main_result": {"type": "string"},
                "sources": {"type": "array"}, "uncertainty": {"type": "array"}, "changes": {"type": "array"}}}}
            result = {"case_id": "synthetic-delivery", "status": "complete", "main_result": "schematic.svg",
                      "sources": ["S1"], "uncertainty": [], "changes": [{"field": "initial"}]}
            paths["case.json"].write_text(json.dumps(case), encoding="utf-8")
            paths["result.json"].write_text(json.dumps(result), encoding="utf-8")
            elements = [{"svg_id": object_id, "source_ids": ["S1"], "locator": "synthetic:p1"}
                        for object_id in ("node-a", "node-b", "edge-ab")]
            exports = [{"path": str(paths[name]), "renderer": "synthetic-fixture", "version": "test-only",
                        "command": "generated test fixture", "source_sha256": sha(paths["schematic.svg"]),
                        "sha256": sha(paths[name])} for name in ("schematic.pdf", "schematic.png")]
            provenance = {"sources": [{"id": "S1", "path": "synthetic-source", "sha256": "0" * 64}],
                          "elements": elements, "changes": [{"object_id": "schematic", "field": "created",
                          "before": None, "after": "schematic.svg", "reason": "synthetic"}], "exports": exports}
            paths["provenance.json"].write_text(json.dumps(provenance), encoding="utf-8")
            command = [sys.executable, str(ROOT / "scripts" / "validate_delivery.py"),
                       "--case", str(paths["case.json"]), "--result", str(paths["result.json"]),
                       "--spec", str(paths["spec.json"]), "--svg", str(paths["schematic.svg"]),
                       "--pdf", str(paths["schematic.pdf"]), "--png", str(paths["schematic.png"]),
                       "--provenance", str(paths["provenance.json"]), "--report", str(paths["validation.json"])]
            first = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            paths["schematic.svg"].write_text(svg + "<!-- stale export -->\n", encoding="utf-8")
            second = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(second.returncode, 2, second.stdout + second.stderr)
            validation = json.loads(paths["validation.json"].read_text(encoding="utf-8"))
            failed = {check["name"] for check in validation["checks"] if check["status"] == "fail"}
            self.assertIn("provenance_exports", failed)
            self.assertIn("honest_complete_status", failed)


if __name__ == "__main__":
    unittest.main()
