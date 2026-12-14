#!/usr/bin/env python3
"""Synthetic interface fixtures only; no official case content or prepared output."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from validate_model import validate
from build_svg import build
from check_result import check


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


if __name__ == "__main__":
    unittest.main()
