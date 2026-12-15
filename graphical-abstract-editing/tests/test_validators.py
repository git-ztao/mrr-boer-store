#!/usr/bin/env python3
"""Synthetic validator fixtures only; not official cases or prepared answers."""
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from validate_abstract import validate
from build_svg import build, embed_assets
from check_result import check, check_current_export
from edit_svg import edit
import contract_guard
import matplotlib_chart as chart_engine
import render_svg
import svg_inspect


SYNTHETIC_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="140" viewBox="0 0 240 140">'
    '<rect width="240" height="140" fill="#ffffff"/>'
    '<text x="20" y="70" font-size="16" fill="#000000">Synthetic render</text></svg>'
)


def real_svg_renderer_available():
    if importlib.util.find_spec("pymupdf") or importlib.util.find_spec("cairosvg"):
        return True
    return bool(shutil.which("inkscape") or shutil.which("rsvg-convert") or shutil.which("rsvg-convert.exe"))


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
        "legends": [{"id": "leg", "label": "Synthetic scale", "unit": "arb", "entries": [{"value": "low", "label": "low", "color": "#dbeafe"}]}],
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

    def test_cjk_fit_and_deterministic_xml(self):
        model = valid_fixture()
        model["entities"][0]["label"] = "无空格中文科学实体标签需要确定性自动换行"
        first, _ = build(model)
        second, _ = build(model)
        self.assertEqual(first, second)
        root = ET.fromstring(first)
        label = next(node for node in root.iter() if node.get("id") == "label-e1")
        self.assertGreater(len(list(label)), 1)
        self.assertIn("data-font-size", label.attrib)

    def test_unreadable_text_fails_instead_of_clipping(self):
        model = valid_fixture()
        model["panels"][0]["width"] = 45
        model["panels"][0]["claim"] = "This synthetic claim cannot fit the deliberately tiny panel"
        with self.assertRaisesRegex(ValueError, "cannot fit|invalid model"):
            build(model)

    def test_obstacle_routing_and_explicit_collision_failure(self):
        model = valid_fixture()
        model["entities"] = [
            {"id": "e1", "label": "A", "kind": "sample", "panel_id": "m", "source_refs": ["L1"], "x": 330, "y": 300, "width": 100, "height": 70},
            {"id": "e2", "label": "B", "kind": "sample", "panel_id": "r", "source_refs": ["L1"], "x": 730, "y": 300, "width": 100, "height": 70},
            {"id": "block", "label": "Block", "kind": "sample", "panel_id": "r", "source_refs": ["L1"], "x": 600, "y": 280, "width": 80, "height": 110},
        ]
        svg, _ = build(model)
        root = ET.fromstring(svg)
        relation = next(node for node in root.iter() if node.get("id") == "rel")
        path = next(node for node in relation if node.tag.endswith("path"))
        self.assertGreaterEqual(path.get("d").count("L"), 2)
        model["relations"][0]["waypoints"] = [{"x": 640, "y": 335}]
        with self.assertRaisesRegex(ValueError, "intersects an unrelated entity"):
            build(model)

    def test_entity_and_legend_share_encoding_entry(self):
        model = valid_fixture()
        model["encodings"][0]["channel"] = "color"
        model["entities"][0]["encoding"] = {"encoding_id": "enc", "value": "low"}
        errors, _ = validate(model)
        self.assertEqual(errors, [])
        svg, _ = build(model)
        self.assertIn('data-encoding-id="enc"', svg)
        self.assertGreaterEqual(svg.count('fill="#dbeafe"'), 2)

    def test_geometry_and_quantitative_data_source_failures(self):
        model = valid_fixture()
        model["entities"][0].update({"x": 1, "y": 1, "width": 50, "height": 50})
        model["encodings"][0]["data_ref"] = "L1"
        model["encodings"][0]["source_refs"] = ["L1"]
        errors, _ = validate(model)
        self.assertTrue(any("assigned panel" in error for error in errors))
        self.assertTrue(any("locator with a data field" in error for error in errors))

    def test_targeted_svg_edit_success_and_failure(self):
        model = valid_fixture()
        svg, _ = build(model)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.svg"
            output = root / "edited.svg"
            operations = root / "operations.json"
            source.write_text(svg, encoding="utf-8")
            before = hashlib.sha256(source.read_bytes()).hexdigest()
            operations.write_text(json.dumps({"operations": [{"op": "replace_text", "target_id": "label-e1", "text": "合成实体", "max_width": 100, "max_height": 60, "source_refs": ["L1"], "reason": "synthetic source-bound label correction"}]}), encoding="utf-8")
            report = edit(source, operations, output)
            self.assertEqual(report["status"], "ok")
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), before)
            self.assertIn("合成实体", output.read_text(encoding="utf-8"))
            missing = root / "missing.json"
            failed = root / "failed.svg"
            operations.write_text(json.dumps({"operations": [{"op": "set_attributes", "target_id": "not-there", "attributes": {"x": 2}, "reason": "synthetic failure"}]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not found"):
                edit(source, operations, failed)
            self.assertFalse(failed.exists())

    def test_svg_inspect_derived_ids_then_edit_that_copy(self):
        source_svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="140" viewBox="0 0 240 140">'
            '<rect width="240" height="140" fill="#ffffff"/>'
            '<text x="20" y="70" font-size="16" fill="#000000">Old label <tspan>line two</tspan></text>'
            '</svg>'
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "missing-ids.svg"
            derived = root / "derived-with-ids.svg"
            inventory_path = root / "inventory.json"
            source.write_text(source_svg, encoding="utf-8")
            source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
            with contextlib.redirect_stdout(io.StringIO()):
                code = svg_inspect.main(["--source", str(source), "--report", str(inventory_path),
                                         "--output-with-ids", str(derived)])
            self.assertEqual(code, 0)
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), source_hash)
            inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
            self.assertEqual(inventory["counts"]["missing_ids"].get("text"), 1)
            self.assertGreaterEqual(inventory["derived_copy"]["assigned_count"], 2)
            self.assertEqual(inventory["derived_copy"]["sha256"], hashlib.sha256(derived.read_bytes()).hexdigest())
            text_record = next(item for item in inventory["derived_copy"]["assigned_ids"] if item["tag"] == "text")
            source_root = ET.fromstring(source.read_bytes())
            derived_root = ET.fromstring(derived.read_bytes())
            self.assertEqual("".join(derived_root.itertext()), "".join(source_root.itertext()))
            operations = root / "operations.json"
            operations.write_text(json.dumps({"operations": [{
                "op": "replace_text", "target_id": text_record["id"], "text": "合成校正标签",
                "max_width": 120, "max_height": 60, "source_refs": ["L1"],
                "reason": "synthetic derived-copy label edit",
            }]}, ensure_ascii=False), encoding="utf-8")
            output = root / "edited.svg"
            report = edit(derived, operations, output)
            self.assertEqual(report["status"], "ok")
            self.assertEqual(report["source"]["sha256"], inventory["derived_copy"]["sha256"])
            self.assertEqual(report["output"]["sha256"], hashlib.sha256(output.read_bytes()).hexdigest())
            self.assertIn("合成校正标签", output.read_text(encoding="utf-8"))
            self.assertEqual(set(report["preservation"]["scientific_ids_retained"]),
                             {node.get("id") for node in ET.fromstring(output.read_bytes()).iter() if node.get("id")})
            self.assertTrue(report["changes"][0]["preserved_tspan_ids"])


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


class ContractGuardTests(unittest.TestCase):
    def case(self):
        return {"case_id": "synthetic-contract",
                "output_contract": {"fields": {"answer": {"type": "string"}, "evidence": {"type": "array"}}}}

    def test_scaffold_keeps_all_contract_fields_and_partial_status(self):
        result = contract_guard.scaffold_result(self.case())
        self.assertEqual(result["case_id"], "synthetic-contract")
        self.assertEqual(result["status"], "partial")
        self.assertIn("answer", result)
        self.assertIn("evidence", result)
        self.assertIsNone(result["answer"])

    def test_validate_complete_type_and_hash_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifact = root / "artifact.txt"
            artifact.write_text("synthetic", encoding="utf-8")
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            result = contract_guard.scaffold_result(self.case())
            result.update({"status": "complete", "answer": "synthetic", "evidence": ["synthetic"],
                           "main_result": "synthetic", "sources": [{"id": "S1"}],
                           "artifacts": [{"path": "artifact.txt", "sha256": digest}]})
            self.assertTrue(contract_guard.validate_result(self.case(), result, root)["ok"])
            aliased = dict(result)
            aliased["uncertainties"] = aliased.pop("uncertainty")
            aliased["changes"] = aliased.pop("change_records")
            self.assertTrue(contract_guard.validate_result(self.case(), aliased, root)["ok"])
            wrong_type = dict(result, answer=["not", "a", "string"])
            report = contract_guard.validate_result(self.case(), wrong_type, root)
            self.assertTrue(any("does not match declared type" in error for error in report["errors"]))
            stale = dict(result, artifacts=[{"path": "artifact.txt", "sha256": "0" * 64}])
            report = contract_guard.validate_result(self.case(), stale, root)
            self.assertTrue(any("sha256 mismatch" in error for error in report["errors"]))

    def test_cli_scaffold_refuses_overwrite_and_validate_reports_missing_field(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            case_path = root / "case.json"
            case_path.write_text(json.dumps(self.case()), encoding="utf-8")
            result_path = root / "result.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(contract_guard.main(["scaffold", "--case", str(case_path), "--result", str(result_path)]), 0)
                self.assertEqual(contract_guard.main(["scaffold", "--case", str(case_path), "--result", str(result_path)]), 2)
            data = json.loads(result_path.read_text(encoding="utf-8"))
            del data["answer"]
            result_path.write_text(json.dumps(data), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(contract_guard.main(["validate", "--case", str(case_path), "--result", str(result_path),
                                                      "--output-root", str(root)]), 1)


class RendererTests(unittest.TestCase):
    def test_invalid_pdf_and_png_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake_pdf = root / "fake.pdf"
            fake_pdf.write_bytes(b"not a pdf")
            with self.assertRaises(ValueError):
                render_svg.check_pdf(fake_pdf)
            fake_png = root / "fake.png"
            fake_png.write_bytes(b"\x89PNG\r\n\x1a\n")
            with self.assertRaises(ValueError):
                render_svg.check_png(fake_png)

    @unittest.skipUnless(real_svg_renderer_available(), "no local SVG renderer installed")
    def test_real_render_writes_pdf_png_log_report_and_unreviewed_inspection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            svg = root / "abstract.svg"
            svg.write_text(SYNTHETIC_SVG, encoding="utf-8")
            pdf, png = root / "abstract.pdf", root / "abstract.png"
            log_path, report_path = root / "render-log.json", root / "render-report.json"
            with patch.object(sys, "argv", ["render_svg.py", "--svg", str(svg), "--pdf", str(pdf), "--png", str(png),
                                            "--dpi", "72", "--render-log", str(log_path), "--report", str(report_path)]), \
                    contextlib.redirect_stdout(io.StringIO()):
                code = render_svg.main()
            self.assertEqual(code, 0)
            self.assertTrue(pdf.read_bytes().startswith(b"%PDF-"))
            self.assertTrue(png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "pass")
            self.assertEqual(report["counters"]["exports_succeeded"], 2)
            log = json.loads(log_path.read_text(encoding="utf-8"))
            self.assertEqual(log["visual_inspection"]["status"], "unreviewed")
            self.assertEqual(log["source"]["sha256"], hashlib.sha256(svg.read_bytes()).hexdigest())
            for item in log["artifacts"]:
                self.assertEqual(item["sha256"], hashlib.sha256((root / item["path"]).read_bytes()).hexdigest())
            self.assertTrue(any("reviewed" in error for error in check_current_export(root)))
            log["visual_inspection"] = {"status": "reviewed", "reviewer": "synthetic-test",
                                        "defects": [], "findings": ["synthetic preview inspected"]}
            log_path.write_text(json.dumps(log), encoding="utf-8")
            self.assertEqual(check_current_export(root), [])

    def test_missing_svg_fails_honestly_with_failed_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = root / "render-report.json"
            with patch.object(sys, "argv", ["render_svg.py", "--svg", str(root / "missing.svg"),
                                            "--pdf", str(root / "x.pdf"), "--png", str(root / "x.png"),
                                            "--report", str(report_path)]), \
                    contextlib.redirect_stderr(io.StringIO()):
                code = render_svg.main()
            self.assertEqual(code, 2)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            self.assertIn("SVG not found", report["error"])
            self.assertFalse((root / "x.pdf").exists())
            self.assertFalse((root / "x.png").exists())


class GraphicalDataChartTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("matplotlib") is not None
                         and importlib.util.find_spec("numpy") is not None,
                         "matplotlib and numpy are required")
    def test_source_data_chart_is_generated_embedded_and_traceable(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            data = work / "data.csv"
            data.write_text("group,value\nControl,1.0\nTreated,2.0\n", encoding="utf-8")
            spec = work / "chart-spec.json"
            spec.write_text(json.dumps({
                "source_id": "S2", "width_in": 4.0, "height_in": 3.0,
                "panels": [{"id": "result-chart", "chart_type": "bar", "x_field": "group",
                            "y_field": "value", "x_label": "Group", "y_label": "Value"}],
            }), encoding="utf-8")
            chart_svg, chart_pdf, chart_png, mapping = (work / "chart.svg", work / "chart.pdf",
                                                        work / "chart.png", work / "chart-mapping.json")
            chart_engine.build_chart_files(data, spec, chart_svg, chart_pdf, chart_png, mapping)
            mapping_data = json.loads(mapping.read_text(encoding="utf-8"))
            self.assertIn(b"<svg", chart_svg.read_bytes()[:1000])
            self.assertEqual(mapping_data["data_sha256"], hashlib.sha256(data.read_bytes()).hexdigest())
            self.assertEqual(mapping_data["counters"]["marks"], 2)
            model = valid_fixture()
            model["assets"] = [{
                "id": "result-chart", "path": str(chart_svg), "kind": "vector",
                "source_refs": ["D1"], "sha256": hashlib.sha256(chart_svg.read_bytes()).hexdigest(),
                "x": 620, "y": 250, "width": 220, "height": 160,
                "data_mapping": {
                    "data_path": str(data), "data_sha256": mapping_data["data_sha256"],
                    "spec_path": str(spec), "mapping_path": str(mapping), "chart_type": "bar",
                    "used_source_rows": mapping_data["used_source_rows"],
                },
            }]
            errors, _ = validate(model)
            self.assertEqual(errors, [])
            embed_assets(model, work)
            svg, _ = build(model)
            self.assertIn('id="result-chart"', svg)
            self.assertIn('data-source-data-sha256="' + mapping_data["data_sha256"] + '"', svg)
            self.assertIn('data-chart-mapping="' + str(mapping) + '"', svg)
            self.assertIn('id="result-chart-panel-result-chart-', svg)

    def test_data_chart_asset_rejects_bad_provenance(self):
        model = valid_fixture()
        base = {"id": "chart", "path": "chart.svg", "kind": "vector", "source_refs": ["D1"],
                "x": 620, "y": 250, "width": 220, "height": 160}
        cases = [
            dict(base, data_mapping={"data_path": "d.csv", "mapping_path": "m.json", "data_sha256": "short"}),
            dict(base, kind="raster", data_mapping={"data_path": "d.csv", "mapping_path": "m.json", "data_sha256": "a" * 64}),
            dict(base, source_refs=[], data_mapping={"data_path": "d.csv", "mapping_path": "m.json", "data_sha256": "a" * 64}),
            dict(base, data_mapping={"data_path": "d.csv", "mapping_path": "m.json", "data_sha256": "a" * 64,
                                     "used_source_rows": [0]}),
        ]
        for asset in cases:
            model["assets"] = [asset]
            errors, _ = validate(model)
            self.assertTrue(any("data_mapping" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
