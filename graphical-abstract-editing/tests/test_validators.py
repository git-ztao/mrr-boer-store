#!/usr/bin/env python3
"""Synthetic validator fixtures only; not official cases or prepared answers."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from validate_abstract import validate
from build_svg import build
from check_result import check


def valid_fixture():
    return {
        "case_id": "synthetic-interface",
        "sources": [{"id": "S1", "path": "synthetic.pdf", "sha256": "b" * 64,
                     "locators": {"L1": {"page": 1, "section": "Synthetic", "excerpt": "synthetic evidence"},
                                  "D1": {"data": "sheet1!A1:B2", "excerpt": "synthetic values"}}}],
        "message": {"text": "Synthetic bounded message.", "source_refs": ["L1"],
                    "qualifiers": [{"text": "synthetic condition", "source_refs": ["L1"]}]},
        "canvas": {"width": 1200, "height": 700},
        "panels": [
            {"id": "q", "role": "question", "order": 1, "title": "Question", "claim": "Question", "source_refs": ["L1"], "x": 20, "y": 150, "width": 270, "height": 400},
            {"id": "m", "role": "method", "order": 2, "title": "Method", "claim": "Method", "source_refs": ["L1"], "x": 310, "y": 150, "width": 270, "height": 400},
            {"id": "r", "role": "result", "order": 3, "title": "Result", "claim": "Result", "source_refs": ["L1"], "x": 600, "y": 150, "width": 270, "height": 400},
            {"id": "c", "role": "conclusion", "order": 4, "title": "Conclusion", "claim": "Bounded conclusion", "source_refs": ["L1"], "x": 890, "y": 150, "width": 270, "height": 400}
        ],
        "entities": [
            {"id": "e1", "label": "Entity A", "kind": "sample", "panel_id": "m", "source_refs": ["L1"]},
            {"id": "e2", "label": "Entity B", "kind": "sample", "panel_id": "r", "source_refs": ["L1"]}
        ],
        "relations": [{"id": "rel", "from": "e1", "to": "e2", "panel_id": "r", "relation_type": "comparison", "direction": "forward", "source_refs": ["L1"]}],
        "encodings": [{"id": "enc", "panel_id": "r", "channel": "length", "data_ref": "D1", "source_refs": ["D1"], "legend_id": "leg", "unit": "arb", "scale": "linear", "domain": [0, 1]}],
        "legends": [{"id": "leg", "label": "Synthetic scale", "unit": "arb", "entries": [{"label": "low"}]}],
        "assets": [], "uncertainties": [], "changes": []
    }


class AbstractTests(unittest.TestCase):
    def test_success_and_editable_svg(self):
        model = valid_fixture()
        errors, _ = validate(model)
        self.assertEqual(errors, [])
        svg, _ = build(model)
        self.assertIn('id="message"', svg)
        self.assertIn('id="rel"', svg)
        self.assertIn('data-source-refs="L1"', svg)

    def test_failure_missing_role_and_bad_data_ref(self):
        model = valid_fixture()
        model["panels"] = [p for p in model["panels"] if p["role"] != "question"]
        model["encodings"][0]["data_ref"] = "L1"
        errors, _ = validate(model)
        self.assertTrue(any("missing question" in e for e in errors))
        self.assertTrue(any("must also appear" in e for e in errors))

    def test_failure_unsupported_causality_and_uncertainty(self):
        model = valid_fixture()
        model["relations"][0]["relation_type"] = "causal"
        model["relations"][0]["direction"] = "none"
        model["relations"][0]["status"] = "uncertain"
        errors, _ = validate(model)
        self.assertTrue(any("cannot be undirected" in e for e in errors))
        self.assertTrue(any("uncertainty_id" in e for e in errors))


class ResultTests(unittest.TestCase):
    def result(self, status="complete"):
        return {"case_id": "synthetic-interface", "answer": "synthetic", "status": status,
                "sources": [{"id": "S1"}], "uncertainties": [], "changes": []}

    def run_check(self, result, missing=()):
        case = {"case_id": "synthetic-interface", "output_contract": {"properties": {"answer": {}, "case_id": {}}}}
        files = {".svg": [Path("synthetic.svg")], ".pdf": [Path("synthetic.pdf")], ".png": [Path("synthetic.png")], ".pptx": []}
        for ext in missing:
            files[ext] = []
        with patch("check_result.check_artifacts", return_value=([], files, (".svg", ".pdf", ".png"))):
            with patch.object(Path, "read_text", return_value=json.dumps(result)):
                return check(case, Path("unused"), "diagram")

    def test_result_success(self):
        errors, _ = self.run_check(self.result())
        self.assertEqual(errors, [])

    def test_result_failure_missing_original_field_and_png(self):
        result = self.result()
        del result["answer"]
        errors, _ = self.run_check(result, missing=(".png",))
        self.assertTrue(any("output_contract field 'answer'" in e for e in errors))
        self.assertTrue(any(".png artifact" in e for e in errors))

    def test_partial_requires_uncertainty(self):
        errors, _ = self.run_check(self.result("partial"))
        self.assertTrue(any("explain limits" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
