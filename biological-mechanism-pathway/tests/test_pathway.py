"""Synthetic success/failure regression tests; no official biological case content."""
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
import build_pathway
import edit_svg
import validate_common
import validate_pathway
from svg_common import fit_text, rectangle_overlap_count, segment_hits_rectangle, shape_boundary


def fixture():
    evidence = ["S1:fig1A"]
    nodes = []
    for index, label in enumerate(("A", "B", "C")):
        nodes.append({"id": label.lower(), "label": label, "entity_type": "protein", "compartment": "cyto",
                      "x": 50 + index * 220, "y": 100, "width": 120, "height": 60, "evidence": evidence})
    return {
        "width": 800, "height": 420, "title": "Synthetic pathway", "metadata": {"synthetic": True},
        "compartments": [{"id": "cyto", "label": "Cytoplasm", "kind": "cytoplasm", "x": 20, "y": 50,
                          "width": 740, "height": 240, "evidence": evidence}],
        "nodes": nodes,
        "edges": [
            {"id": "activate", "source": "a", "target": "b", "relation": "activation", "evidence": evidence},
            {"id": "inhibit", "source": "b", "target": "c", "relation": "inhibition", "evidence": evidence},
        ],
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


def check_svg(raw, svg):
    report = validate_pathway.Report()
    with tempfile.TemporaryDirectory() as directory:
        spec_path, svg_path = Path(directory) / "spec.json", Path(directory) / "pathway.svg"
        spec_path.write_text(json.dumps(raw), encoding="utf-8")
        svg_path.write_text(svg, encoding="utf-8")
        validate_pathway.check_pathway(spec_path, svg_path, report)
    return report


class PathwayBuilderTests(unittest.TestCase):
    def test_build_and_validate_arrow_and_inhibition_bar(self):
        spec = build_pathway.parse(fixture())
        svg, warnings = build_pathway.build(spec)
        root = ET.fromstring(svg)
        endpoints = [element.get("data-endpoint") for element in root.iter() if element.get("data-endpoint")]
        self.assertEqual(endpoints.count("arrow"), 2)  # edge and legend
        self.assertEqual(endpoints.count("bar"), 2)
        self.assertEqual(warnings, [])
        self.assertTrue(check_svg(fixture(), svg).ok)
        self.assertEqual(svg, build_pathway.build(build_pathway.parse(fixture()))[0])

    def test_packaged_synthetic_example_rebuilds_exactly(self):
        raw = json.loads((ROOT / "examples" / "synthetic-spec.json").read_text(encoding="utf-8"))
        svg, warnings = build_pathway.build(build_pathway.parse(raw))
        self.assertEqual(warnings, [])
        self.assertEqual(svg, (ROOT / "examples" / "synthetic.svg").read_text(encoding="utf-8"))

    def test_directed_relation_cannot_be_undirected(self):
        raw = fixture()
        raw["edges"][0]["direction"] = "undirected"
        with self.assertRaisesRegex(build_pathway.PathwayError, "source_to_target"):
            build_pathway.parse(raw)

    def test_binding_is_not_directed(self):
        raw = fixture()
        raw["edges"][0].update({"relation": "binding", "direction": "undirected"})
        spec = build_pathway.parse(raw)
        svg, _ = build_pathway.build(spec)
        root = ET.fromstring(svg)
        edge = next(element for element in root.iter() if element.get("id") == "edge-activate")
        self.assertFalse(any(child.get("data-endpoint") for child in edge))

    def test_text_fit_success_and_strict_failure(self):
        fitted = fit_text("Long synthetic protein name with several words", 120, 44, 17, 8)
        self.assertLessEqual(fitted["width"], 108)
        self.assertLessEqual(fitted["height"], 32)
        with self.assertRaisesRegex(Exception, "cannot fit|too small"):
            fit_text("unbreakable-synthetic-protein", 24, 20, 17, 12)
        with self.assertRaisesRegex(Exception, "cannot fit"):
            fit_text("several word label", 90, 24, 17, 8, allow_shrink=False)
        raw = fixture()
        raw["text_fit"] = "error"
        raw["nodes"][0]["label"] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        with self.assertRaisesRegex(build_pathway.PathwayError, "cannot fit"):
            build_pathway.parse(raw)

    def test_rounded_diagonal_boundary_uses_corner_arc(self):
        node = {"x": 0, "y": 0, "width": 100, "height": 60}
        point = shape_boundary(node, (100, 60), "rounded")
        self.assertLess(point[0], 100)
        self.assertLess(point[1], 60)
        self.assertGreater(point[0], 90)
        self.assertGreater(point[1], 50)

    def test_named_ports_via_and_obstacle_avoidance(self):
        raw = fixture()
        raw["edges"] = [{"id": "ac", "source": "a", "target": "c", "relation": "activation",
                         "source_port": "south", "target_port": "north", "via": [[400, 250]],
                         "evidence": ["S1:fig1A"]}]
        raw["nodes"].append({"id": "blocker", "label": "Block", "entity_type": "complex", "compartment": "cyto",
                             "x": 185, "y": 90, "width": 50, "height": 80, "evidence": ["S1:fig1A"]})
        edge = build_pathway.parse(raw)["edges"][0]
        self.assertEqual(edge["points"][0], (110, 160))
        self.assertEqual(edge["points"][-1], (550, 100))
        self.assertIn((400, 250), edge["points"])
        for start, end in zip(edge["points"], edge["points"][1:]):
            self.assertTrue(abs(start[0] - end[0]) < 1e-7 or abs(start[1] - end[1]) < 1e-7)
        raw["edges"] = [{"id": "ab", "source": "a", "target": "b", "relation": "activation", "evidence": ["S1:fig1A"]}]
        points = build_pathway.parse(raw)["edges"][0]["points"]
        self.assertGreater(len(points), 2)
        self.assertFalse(any(segment_hits_rectangle(a, b, (185, 90, 235, 170)) for a, b in zip(points, points[1:])))

    def test_auto_ports_follow_via_direction(self):
        raw = fixture()
        raw["edges"] = [{"id": "ac", "source": "a", "target": "c", "relation": "activation",
                         "via": [[400, 290]], "evidence": ["S1:fig1A"]}]
        points = build_pathway.parse(raw)["edges"][0]["points"]
        self.assertEqual(points[0], (170, 130))
        self.assertEqual(points[-1], (550, 160))
        self.assertIn((400, 290), points)

    def test_full_points_cannot_hide_in_node_centers(self):
        raw = fixture()
        raw["edges"][0]["points"] = [[110, 130], [330, 130]]
        with self.assertRaisesRegex(build_pathway.PathwayError, "shape boundaries"):
            build_pathway.parse(raw)

    def test_cross_compartment_transport_success_and_failure(self):
        raw = fixture()
        raw["compartments"].append({"id": "nuc", "label": "Nucleus", "kind": "nucleus", "x": 450, "y": 60,
                                    "width": 250, "height": 200, "evidence": ["S1:fig1A"]})
        raw["nodes"][2]["compartment"] = "nuc"
        raw["edges"][1].update({"relation": "transport", "crosses_compartment": True})
        parsed = build_pathway.parse(raw)
        self.assertTrue(parsed["edges"][1]["crosses_compartment"])
        raw["nodes"][2]["compartment"] = "cyto"
        with self.assertRaisesRegex(build_pathway.PathwayError, "different source/target compartments"):
            build_pathway.parse(raw)

    def test_uncertain_edge_has_matching_dashed_legend_semantics(self):
        raw = fixture()
        raw["edges"][0]["uncertain"] = True
        svg, warnings = build_pathway.build(build_pathway.parse(raw))
        root = ET.fromstring(svg)
        legend = next(element for element in root.iter() if element.get("id", "").startswith("legend-relation-")
                      and element.get("data-relation") == "activation")
        self.assertEqual(legend.get("data-uncertain"), "true")
        self.assertIn("stroke-dasharray", ET.tostring(legend, encoding="unicode"))
        self.assertTrue(check_svg(raw, svg).ok)

    def test_node_overlap_warning_touching_and_hexagon_midpoints(self):
        raw = fixture()
        raw["edges"] = []
        raw["nodes"][1]["x"] = 100
        svg, warnings = build_pathway.build(build_pathway.parse(raw))
        self.assertTrue(any("node bounding-box overlap" in warning for warning in warnings))
        raw["nodes"][1]["x"] = 170
        self.assertEqual(rectangle_overlap_count(build_pathway.parse(raw)["nodes"]), 0)
        node = {"x": 0, "y": 0, "width": 100, "height": 60}
        self.assertEqual(shape_boundary(node, (150, 30), "hexagon"), (100, 30))
        self.assertEqual(shape_boundary(node, (-50, 30), "hexagon"), (0, 30))

    def test_strict_cli_writes_partial_svg_and_returns_failure(self):
        raw = fixture()
        raw["footnotes"] = ["Synthetic uncertainty note " + str(index) for index in range(20)]
        with tempfile.TemporaryDirectory() as directory:
            spec_path, svg_path = Path(directory) / "spec.json", Path(directory) / "pathway.svg"
            spec_path.write_text(json.dumps(raw), encoding="utf-8")
            result = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_pathway.py"),
                                     "--spec", str(spec_path), "--output", str(svg_path), "--strict"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertTrue(svg_path.exists())
            self.assertIn("WARNING", result.stderr)


class SourceEditTests(unittest.TestCase):
    def test_sparse_edit_preserves_unrelated_pathway_bytes(self):
        source = '<svg xmlns="http://www.w3.org/2000/svg"><!--keep--><g id="edge-a" data-direction="source_to_target"><text id="label">Old</text><path id="line" d="M0 0 L1 1" fill="none"/></g></svg>'
        edited, changes = edit_svg.apply_edits(source, [
            {"id": "label", "text": "Transport & recruitment", "source_ids": ["S1"]},
            {"id": "line", "attribute": "stroke", "value": "#123456"},
        ])
        self.assertIn("<!--keep-->", edited)
        self.assertIn('data-direction="source_to_target"', edited)
        self.assertIn("Transport &amp; recruitment", edited)
        self.assertIn('stroke="#123456"', edited)
        self.assertEqual(changes[0]["after"], "Transport & recruitment")
        ET.fromstring(edited)

    def test_edit_cli_hashes_and_original_preservation(self):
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

    def test_unsafe_or_missing_edits_fail(self):
        with self.assertRaisesRegex(edit_svg.EditError, "non-tspan child markup"):
            edit_svg.apply_edits('<svg><text id="label"><a href="#x">A</a></text></svg>', [{"id": "label", "text": "B"}])
        with self.assertRaisesRegex(edit_svg.EditError, "child markup"):
            edit_svg.apply_edits('<svg><g id="label"><rect/></g></svg>', [{"id": "label", "text": "B"}])
        with self.assertRaisesRegex(edit_svg.EditError, "missing/invalid id"):
            edit_svg.apply_edits("<svg/>", [{"id": "absent", "text": "B"}])
        with self.assertRaisesRegex(edit_svg.EditError, "stable id"):
            edit_svg.apply_edits('<svg><g id="a"/></svg>', [{"id": "a", "attribute": "id", "value": "b"}])


class PathwayDeliveryTests(unittest.TestCase):
    def test_contract_type_success_and_failure(self):
        case = {"case_id": "synthetic", "output_contract": {"fields": [
            {"name": "status", "type": "string"}, {"name": "artifacts", "type": "array"},
            {"name": "complete_flag", "type": "boolean"}]}}
        good = {"case_id": "synthetic", "status": "partial", "artifacts": [], "complete_flag": False}
        bad = dict(good, artifacts={}, complete_flag=1)
        with tempfile.TemporaryDirectory() as directory:
            case_path, result_path = Path(directory) / "case.json", Path(directory) / "result.json"
            case_path.write_text(json.dumps(case), encoding="utf-8")
            for result, expected in ((good, True), (bad, False)):
                result_path.write_text(json.dumps(result), encoding="utf-8")
                checks = []
                validate_common.check_contract(case_path, result_path,
                                               lambda name, ok, detail: checks.append((name, ok, detail)))
                self.assertEqual(all(item[1] for item in checks), expected, checks)

    def test_real_png_and_pdf_structure_success_and_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            png, pdf = Path(directory) / "a.png", Path(directory) / "a.pdf"
            png.write_bytes(png_bytes())
            pdf.write_bytes(pdf_bytes())
            checks = []
            validate_common.check_png(png, lambda *args: checks.append(args))
            validate_common.check_pdf(pdf, lambda *args: checks.append(args))
            self.assertTrue(all(item[1] for item in checks), checks)
            png.write_bytes(png_bytes()[:-1])
            pdf.write_bytes(pdf_bytes(xref_offset=99999))
            checks = []
            validate_common.check_png(png, lambda *args: checks.append(args))
            validate_common.check_pdf(pdf, lambda *args: checks.append(args))
            self.assertFalse(any(item[1] for item in checks), checks)

    def test_source_preserving_svg_without_spec_gets_generic_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "edited.svg"
            path.write_text('<svg xmlns="http://www.w3.org/2000/svg"><g id="node-a" data-evidence="S1"><text>A</text></g></svg>', encoding="utf-8")
            report = validate_pathway.Report()
            ids = validate_pathway.check_svg(path, report)
            self.assertTrue(report.ok, report.checks)
            self.assertEqual(ids, {"node-a"})
            path.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text id="a">A</text><text id="a">B</text><image href="external.png"/></svg>', encoding="utf-8")
            report = validate_pathway.Report()
            validate_pathway.check_svg(path, report)
            self.assertFalse(report.ok)
            failed = {check["name"] for check in report.checks if check["status"] == "fail"}
            self.assertIn("svg_unique_ids", failed)
            self.assertIn("svg_self_contained", failed)

    def test_complete_delivery_and_stale_export_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            raw = fixture()
            svg, warnings = build_pathway.build(build_pathway.parse(raw))
            self.assertEqual(warnings, [])
            names = ("case.json", "result.json", "pathway-spec.json", "pathway.svg", "pathway.pdf",
                     "pathway.png", "provenance.json", "validation.json")
            paths = {name: work / name for name in names}
            paths["pathway-spec.json"].write_text(json.dumps(raw), encoding="utf-8")
            paths["pathway.svg"].write_text(svg, encoding="utf-8")
            paths["pathway.pdf"].write_bytes(pdf_bytes())
            paths["pathway.png"].write_bytes(png_bytes())
            case = {"case_id": "synthetic-pathway", "output_contract": {"properties": {
                "status": {"type": "string"}, "main_result": {"type": "string"},
                "sources": {"type": "array"}, "uncertainty": {"type": "array"}, "changes": {"type": "array"}}}}
            result = {"case_id": "synthetic-pathway", "status": "complete", "main_result": "pathway.svg",
                      "sources": ["S1"], "uncertainty": [], "changes": [{"field": "initial"}]}
            paths["case.json"].write_text(json.dumps(case), encoding="utf-8")
            paths["result.json"].write_text(json.dumps(result), encoding="utf-8")
            ids = ["compartment-cyto", "node-a", "node-b", "node-c", "edge-activate", "edge-inhibit"]
            elements = [{"svg_id": object_id, "source_ids": ["S1"], "locator": "synthetic:fig1A"} for object_id in ids]
            exports = [{"path": str(paths[name]), "renderer": "synthetic-fixture", "version": "test-only",
                        "command": "generated test fixture", "source_sha256": sha(paths["pathway.svg"]),
                        "sha256": sha(paths[name])} for name in ("pathway.pdf", "pathway.png")]
            provenance = {"sources": [{"id": "S1", "path": "synthetic-source", "sha256": "0" * 64}],
                          "elements": elements, "changes": [{"object_id": "pathway", "field": "created",
                          "before": None, "after": "pathway.svg", "reason": "synthetic"}], "exports": exports}
            paths["provenance.json"].write_text(json.dumps(provenance), encoding="utf-8")
            command = [sys.executable, str(ROOT / "scripts" / "validate_pathway.py"),
                       "--case", str(paths["case.json"]), "--result", str(paths["result.json"]),
                       "--spec", str(paths["pathway-spec.json"]), "--svg", str(paths["pathway.svg"]),
                       "--pdf", str(paths["pathway.pdf"]), "--png", str(paths["pathway.png"]),
                       "--provenance", str(paths["provenance.json"]), "--report", str(paths["validation.json"])]
            first = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            paths["pathway.svg"].write_text(svg + "<!-- changed after export -->\n", encoding="utf-8")
            second = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(second.returncode, 2, second.stdout + second.stderr)
            validation = json.loads(paths["validation.json"].read_text(encoding="utf-8"))
            failed = {check["name"] for check in validation["checks"] if check["status"] == "fail"}
            self.assertIn("provenance_exports", failed)
            self.assertIn("honest_complete_status", failed)


if __name__ == "__main__":
    unittest.main()
