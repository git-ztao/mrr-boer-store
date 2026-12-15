#!/usr/bin/env python3
"""Synthetic interface fixtures only; no official case content or prepared output."""
import hashlib
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from validate_model import validate
from build_svg import build, wrap_text
from check_result import check, check_current_export


def valid_fixture():
    return {
        "case_id": "synthetic-interface",
        "sources": [{"id": "S1", "path": "synthetic.txt", "sha256": "a" * 64,
                     "locators": {"L1": {"page": 1, "excerpt": "synthetic evidence"}}}],
        "canvas": {"width": 800, "height": 500, "title": "Synthetic"},
        "components": [
            {"id": "a", "label": "A", "source_refs": ["L1"], "x": 50, "y": 80, "width": 160, "height": 80,
             "parameters": [{"name": "setting", "value": "1", "unit": "arb", "source_refs": ["L1"]}]},
            {"id": "b", "label": "B", "source_refs": ["L1"], "x": 350, "y": 80, "width": 160, "height": 80}
        ],
        "ports": [
            {"id": "ao", "component_id": "a", "label": "out", "role": "outlet", "source_refs": ["L1"]},
            {"id": "bi", "component_id": "b", "label": "in", "role": "inlet", "source_refs": ["L1"]}
        ],
        "connections": [{"id": "ab", "from": {"component_id": "a", "port_id": "ao"},
                         "to": {"component_id": "b", "port_id": "bi"}, "medium": "material", "source_refs": ["L1"]}],
        "steps": [{"id": "s1", "order": 1, "label": "Operate", "component_ids": ["a"], "source_refs": ["L1"]}],
        "controls": [{"id": "c1", "label": "Control", "kind": "sensor", "target_component_id": "a", "source_refs": ["L1"]}],
        "stages": [{"id": "r1", "order": 1, "objective": "Objective", "method_refs": ["s1"], "source_refs": ["L1"]},
                   {"id": "r2", "order": 2, "objective": "Next objective", "depends_on": ["r1"], "source_refs": ["L1"]}],
        "legend": [{"id": "mat", "label": "Material", "medium": "material"}],
        "uncertainties": [], "changes": []
    }


class ModelTests(unittest.TestCase):
    def test_success_fixture_and_svg(self):
        model = valid_fixture()
        errors, _ = validate(model)
        self.assertEqual(errors, [])
        svg, _ = build(model)
        self.assertIn('id="connection-ab"', svg)
        self.assertIn('id="dependency-', svg)
        self.assertIn('marker-end="url(#arrow-material)"', svg)
        root = ET.fromstring(svg)
        badge = next(node for node in root.iter() if node.get("id") == "s1")
        self.assertEqual((badge[0].get("cx"), badge[0].get("cy")), ("62", "64"))

    def test_failure_bad_port_and_cycle(self):
        model = valid_fixture()
        model["connections"][0]["to"]["port_id"] = "ao"
        model["steps"].append({"id": "s2", "order": 2, "label": "Second", "source_refs": ["L1"], "depends_on": ["s3"]})
        model["steps"].append({"id": "s3", "order": 3, "label": "Third", "source_refs": ["L1"], "depends_on": ["s2"]})
        errors, _ = validate(model)
        self.assertTrue(any("belongs to another component" in e for e in errors))
        self.assertTrue(any("cycle" in e for e in errors))

    def test_failure_uncertain_without_record_and_missing_source(self):
        model = valid_fixture()
        model["connections"][0]["status"] = "uncertain"
        model["components"][0]["source_refs"] = []
        errors, _ = validate(model)
        self.assertTrue(any("uncertainty_id" in e for e in errors))
        self.assertTrue(any("source_refs" in e for e in errors))
    def test_cjk_text_fit_visible_parameters_and_deterministic_xml(self):
        model = valid_fixture()
        model["components"][0]["label"] = "合成反应器与精密温度控制单元"
        model["components"][0]["height"] = 140
        model["components"][0]["parameters"][0]["qualifier"] = "<"
        model["controls"][0].update({"setpoint": "5", "unit": "°C"})
        first, _ = build(model)
        second, _ = build(model)
        self.assertEqual(first, second)
        ET.fromstring(first)
        self.assertIn("&lt; setting 1 arb", first)
        self.assertIn("5 °C", first)
        self.assertIn("1. Operate", first)
        self.assertIn('data-font-size=', first)
        self.assertGreater(len(wrap_text("无空格中文标签需要确定性换行", 45, 12)), 1)

    def test_obstacle_routing_uses_multiple_segments(self):
        model = valid_fixture()
        model["canvas"] = {"width": 700, "height": 450}
        model["ports"] = []
        model["connections"][0]["from"].pop("port_id")
        model["connections"][0]["to"].pop("port_id")
        model["steps"] = []
        model["controls"] = []
        model["stages"] = []
        model["components"] = [
            {"id": "a", "label": "A", "source_refs": ["L1"], "x": 50, "y": 200, "width": 100, "height": 80},
            {"id": "block", "label": "Block", "source_refs": ["L1"], "x": 300, "y": 160, "width": 100, "height": 160},
            {"id": "b", "label": "B", "source_refs": ["L1"], "x": 550, "y": 200, "width": 100, "height": 80},
        ]
        svg, _ = build(model)
        root = ET.fromstring(svg)
        path = next(element for element in root.iter() if element.get("id") == "connection-ab")[0]
        self.assertGreaterEqual(path.get("d").count("L"), 2, path.get("d"))
        self.assertNotEqual(path.get("d"), "M 150 240 L 550 240")
        model["connections"][0]["waypoints"] = [{"x": 350, "y": 240}]
        with self.assertRaisesRegex(ValueError, "intersects an unrelated node"):
            build(model)

    def test_explicit_overlap_and_canvas_overflow_are_rejected(self):
        model = valid_fixture()
        model["components"][1]["x"] = 60
        errors, _ = validate(model)
        self.assertTrue(any("layout:" in error and "overlaps" in error for error in errors))
        model = valid_fixture()
        model["components"][1]["x"] = 750
        errors, _ = validate(model)
        self.assertTrue(any("inside canvas" in error for error in errors))

    def test_unknown_port_and_cross_owner_control_are_checked(self):
        model = valid_fixture()
        model["ports"][0]["role"] = "unknown"
        model["controls"][0].update({"target_port_id": "bi"})
        errors, _ = validate(model)
        self.assertTrue(any("unknown role must be linked" in error for error in errors))
        self.assertTrue(any("target_port_id: port belongs" in error for error in errors))
        model["uncertainties"] = [{"id": "U1", "kind": "ambiguous_source", "description": "Synthetic unknown port",
                                    "impact": "Direction unresolved", "affected_ids": ["ao"]}]
        errors, _ = validate(model)
        self.assertFalse(any("unknown role must be linked" in error for error in errors))

    def test_malformed_dependencies_and_nonfinite_geometry_return_errors(self):
        model = valid_fixture()
        model["steps"][0]["depends_on"] = None
        model["stages"][0]["depends_on"] = None
        model["components"][0]["x"] = float("nan")
        errors, _ = validate(model)
        self.assertTrue(any("steps[0].depends_on: expected list" in error for error in errors))
        self.assertTrue(any("stages[0].depends_on: expected list" in error for error in errors))
        self.assertTrue(any("finite" in error for error in errors))


class ResultTests(unittest.TestCase):
    def case(self):
        return {"case_id": "synthetic-interface", "output_contract": {"fields": {"answer": {"type": "string"}, "artifacts": {"type": "array"}}}}

    def result(self, status="complete"):
        return {"case_id": "synthetic-interface", "answer": "synthetic", "artifacts": [], "status": status,
                "sources": [{"id": "S1"}], "uncertainties": [], "changes": []}

    def run_check(self, result, artifact_errors=None, missing=()):
        present = {".svg": [Path("synthetic.svg")], ".pdf": [Path("synthetic.pdf")], ".png": [Path("synthetic.png")], ".pptx": []}
        for ext in missing:
            present[ext] = []
        with patch("check_result.check_artifacts", return_value=(artifact_errors or [], present, (".svg", ".pdf", ".png"))):
            with patch.object(Path, "read_text", return_value=json.dumps(result)):
                return check(self.case(), Path("unused"), "diagram")

    def test_result_success(self):
        errors, _ = self.run_check(self.result())
        self.assertEqual(errors, [])

    def test_result_failure_missing_contract_field_and_preview(self):
        result = self.result()
        del result["answer"]
        errors, _ = self.run_check(result, missing=(".pdf",))
        self.assertTrue(any("output_contract field 'answer'" in e for e in errors))
        self.assertTrue(any(".pdf artifact" in e for e in errors))

    def test_partial_requires_explanation(self):
        result = self.result("partial")
        result["uncertainties"] = []
        errors, _ = self.run_check(result)
        self.assertTrue(any("explain limits" in e for e in errors))
    def test_declared_contract_type_is_enforced(self):
        case = self.case()
        case["output_contract"]["fields"]["answer"]["type"] = "array"
        result = self.result()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            (output / "result.json").write_text(json.dumps(result), encoding="utf-8")
            with patch("check_result.check_artifacts", return_value=([], {".svg": [], ".pdf": [], ".png": [], ".pptx": []}, (".svg", ".pdf", ".png"))):
                errors, _ = check(case, output, "diagram")
        self.assertTrue(any("does not match declared type array" in error for error in errors))

    def test_duplicate_json_and_nonfinite_numbers_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            result_path = output / "result.json"
            result_path.write_text('{"case_id": NaN, "case_id": "duplicate"}', encoding="utf-8")
            errors, _ = check(self.case(), output, "diagram")
            self.assertTrue(any("NaN" in error for error in errors))
            result_path.write_text('{"case_id": "a", "case_id": "b"}', encoding="utf-8")
            errors, _ = check(self.case(), output, "diagram")
            self.assertTrue(any("duplicate JSON key" in error for error in errors))

    def test_current_export_success_and_stale_hash_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("figure.svg", "figure.pdf", "figure.png"):
                (root / name).write_bytes(("synthetic-" + name).encode("utf-8"))
            def digest(name):
                return hashlib.sha256((root / name).read_bytes()).hexdigest()
            log = {"source": {"path": "figure.svg", "sha256": digest("figure.svg")},
                   "artifacts": [{"path": "figure.pdf", "kind": "pdf", "sha256": digest("figure.pdf")},
                                 {"path": "figure.png", "kind": "png", "sha256": digest("figure.png")}],
                   "visual_inspection": {"status": "reviewed", "reviewer": "synthetic-test"}}
            (root / "render-log.json").write_text(json.dumps(log), encoding="utf-8")
            self.assertEqual(check_current_export(root), [])
            (root / "figure.svg").write_text("changed after render", encoding="utf-8")
            errors = check_current_export(root)
            self.assertTrue(any("source hash is stale" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
