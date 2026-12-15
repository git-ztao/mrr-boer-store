"""Synthetic runtime-tool tests for contract_guard, render_svg, and PyMuPDF render_chart."""
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import contract_guard
from chart_common import wrap_text


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def has_renderer():
    if importlib.util.find_spec("pymupdf") is not None or importlib.util.find_spec("cairosvg") is not None:
        return True
    return bool(shutil.which("inkscape") or shutil.which("rsvg-convert") or shutil.which("rsvg-convert.exe"))


HAS_RENDERER = has_renderer()
HAS_PYMUPDF = importlib.util.find_spec("pymupdf") is not None

SIMPLE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="260" height="150" viewBox="0 0 260 150">'
    '<rect width="260" height="150" fill="#ffffff"/>'
    '<text id="title-text" x="20" y="30" font-family="Arial" font-size="16">Synthetic chart</text>'
    '<rect id="bar" x="40" y="60" width="50" height="50" fill="#4878a8"/>'
    '<text id="note" x="20" y="130" font-family="Arial" font-size="11">not to scale</text></svg>\n'
)

CHART_SPEC = {
    "chart_type": "bar", "x_field": "group", "y_field": "value",
    "title": "Synthetic chart", "x_label": "Group", "y_label": "Response (unit)",
    "metadata": {"synthetic": True},
}
CHART_CSV = "group,value\nA,1.25\nB,2.5\n"


def make_case():
    return {
        "case_id": "synthetic-runtime-chart",
        "output_contract": {"properties": {
            "status": {"type": "string"}, "main_result": {"type": "string"},
            "artifacts": {"type": "array"}, "sources": {"type": "array"},
            "uncertainty": {"type": "array"}, "changes": {"type": "array"},
            "custom_note": {"type": "string"},
        }},
    }


def build_chart(work):
    spec, data = work / "spec.json", work / "data.csv"
    svg, mapping = work / "chart.svg", work / "data-mapping.json"
    write_json(spec, CHART_SPEC)
    data.write_text(CHART_CSV, encoding="utf-8", newline="")
    built = subprocess.run([
        sys.executable, str(SCRIPTS / "build_chart.py"), "--data", str(data), "--spec", str(spec),
        "--output", str(svg), "--mapping", str(mapping),
    ], capture_output=True, text=True)
    return spec, data, svg, mapping, built


def complete_result(work, case_path, result_path, names):
    write_json(case_path, make_case())
    scaffolded = subprocess.run([
        sys.executable, str(SCRIPTS / "contract_guard.py"), "scaffold",
        "--case", str(case_path), "--result", str(result_path),
    ], capture_output=True, text=True)
    result = json.loads(result_path.read_text(encoding="utf-8"))
    result.update({
        "status": "complete", "main_result": "chart.svg", "custom_note": "synthetic test",
        "sources": ["data-1"], "uncertainty": [], "changes": [{"field": "initial"}],
        "artifacts": [{"path": name, "sha256": sha(work / name)} for name in names],
    })
    write_json(result_path, result)
    return scaffolded


class ContractScaffoldTests(unittest.TestCase):
    def test_scaffold_cli_fills_declared_fields_and_validates_partial(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            case_path, result_path = work / "case.json", work / "result.json"
            write_json(case_path, make_case())
            first = subprocess.run([sys.executable, str(SCRIPTS / "contract_guard.py"), "scaffold",
                                    "--case", str(case_path), "--result", str(result_path)],
                                   capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            result = json.loads(result_path.read_text(encoding="utf-8"))
            self.assertEqual(result["case_id"], "synthetic-runtime-chart")
            self.assertEqual(result["status"], "partial")
            self.assertIsNone(result["main_result"])
            self.assertIsNone(result["custom_note"])
            self.assertEqual(result["sources"], [])
            self.assertEqual(result["artifacts"], [])
            self.assertEqual(result["changes"], [])
            self.assertIsInstance(result["uncertainty"], list)
            self.assertIsInstance(result["limitations"], list)
            before = result_path.read_bytes()
            second = subprocess.run([sys.executable, str(SCRIPTS / "contract_guard.py"), "scaffold",
                                     "--case", str(case_path), "--result", str(result_path)],
                                    capture_output=True, text=True)
            self.assertEqual(second.returncode, 2)
            self.assertEqual(result_path.read_bytes(), before)
            checked = subprocess.run([sys.executable, str(SCRIPTS / "contract_guard.py"), "validate",
                                      "--case", str(case_path), "--result", str(result_path),
                                      "--output-root", str(work)], capture_output=True, text=True)
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
            self.assertTrue(json.loads(checked.stdout)["ok"])

    def test_validate_result_catches_contract_artifact_and_complete_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            case = make_case()
            result = contract_guard.scaffold_result(case)
            self.assertTrue(contract_guard.validate_result(case, result, work)["ok"])
            artifact = work / "out.svg"
            artifact.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
            complete = dict(result, status="complete", main_result="out.svg", custom_note="synthetic note",
                            sources=["S1"], uncertainty=[], changes=[{"field": "initial"}],
                            artifacts=[{"path": "out.svg", "sha256": sha(artifact)}])
            self.assertTrue(contract_guard.validate_result(case, complete, work)["ok"])

            wrong_type = dict(contract_guard.scaffold_result(case), sources="S1")
            errors = contract_guard.validate_result(case, wrong_type, work)["errors"]
            self.assertTrue(any("sources must be an array" in error for error in errors))

            missing_field = dict(complete)
            missing_field.pop("main_result")
            errors = contract_guard.validate_result(case, missing_field, work)["errors"]
            self.assertTrue(any("Missing original output_contract field: main_result" in error for error in errors))

            bad_hash = json.loads(json.dumps(complete))
            bad_hash["artifacts"][0]["sha256"] = "0" * 64
            errors = contract_guard.validate_result(case, bad_hash, work)["errors"]
            self.assertTrue(any("sha256 mismatch" in error for error in errors))

            missing_artifact = json.loads(json.dumps(complete))
            missing_artifact["artifacts"][0]["path"] = "absent.svg"
            errors = contract_guard.validate_result(case, missing_artifact, work)["errors"]
            self.assertTrue(any("does not exist as a file" in error for error in errors))

            no_sources = dict(complete, sources=[])
            errors = contract_guard.validate_result(case, no_sources, work)["errors"]
            self.assertTrue(any("Complete result must identify actual sources" in error for error in errors))

    def test_scaffold_supports_embedded_json_list_contract_and_object_status(self):
        contract = {"fields": [
            {"name": "status", "type": "object"},
            {"name": "sources", "type": "array"},
            {"name": "main_result", "type": "string"},
        ]}
        case = {"case_id": 42, "output_contract": json.dumps(contract)}
        result = contract_guard.scaffold_result(case)
        self.assertEqual(result["case_id"], 42)
        self.assertEqual(result["status"], {"status": "partial"})
        self.assertEqual(result["sources"], [])
        self.assertIsNone(result["main_result"])
        with tempfile.TemporaryDirectory() as directory:
            self.assertTrue(contract_guard.validate_result(case, result, directory)["ok"])


class TextWrapRegressionTests(unittest.TestCase):
    def test_wrap_text_preserves_spaces_between_words(self):
        self.assertEqual(wrap_text("Synthetic process label", 400, 16), ["Synthetic process label"])
        label = "Synthetic process label for wrapping"
        for width in (110, 160, 200):
            lines = wrap_text(label, width, 16)
            self.assertGreater(len(lines), 1)
            self.assertEqual(" ".join(lines), label)
        self.assertEqual(wrap_text("科研 process", 400, 16), ["科研 process"])


class RenderSvgTests(unittest.TestCase):
    @unittest.skipUnless(HAS_RENDERER, "No SVG renderer available in this test runtime")
    def test_render_svg_updates_chart_mapping_and_validates(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            spec, data, svg, mapping, built = build_chart(work)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            pdf, png = work / "chart.pdf", work / "chart.png"
            report, log = work / "render-report.json", work / "render-log.json"
            rendered = subprocess.run([
                sys.executable, str(SCRIPTS / "render_svg.py"), "--svg", str(svg),
                "--pdf", str(pdf), "--png", str(png), "--provenance", str(mapping),
                "--report", str(report), "--render-log", str(log), "--dpi", "150",
            ], capture_output=True, text=True)
            self.assertEqual(rendered.returncode, 0, rendered.stdout + rendered.stderr)
            report_data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(report_data["status"], "pass")
            self.assertEqual(report_data["counters"]["exports_succeeded"], 2)
            updated = json.loads(mapping.read_text(encoding="utf-8"))
            self.assertEqual(len(updated["marks"]), 2)
            self.assertTrue(updated["sources"])
            self.assertEqual(updated["annotations"], [])
            self.assertEqual(len(updated["exports"]), 2)
            for record in updated["exports"]:
                target = pdf if record["format"] == "pdf" else png
                self.assertEqual(record["source_sha256"], sha(svg))
                self.assertEqual(record["sha256"], sha(target))
            case_path, result_path, validation = work / "case.json", work / "result.json", work / "validation.json"
            scaffolded = complete_result(work, case_path, result_path,
                                         ("chart.svg", "chart.pdf", "chart.png"))
            self.assertEqual(scaffolded.returncode, 0, scaffolded.stdout + scaffolded.stderr)
            self.assertEqual(contract_guard.validate_result(
                json.loads(case_path.read_text(encoding="utf-8")),
                json.loads(result_path.read_text(encoding="utf-8")), work)["ok"], True)
            checked = subprocess.run([
                sys.executable, str(SCRIPTS / "validate_chart.py"),
                "--case", str(case_path), "--result", str(result_path), "--data", str(data),
                "--spec", str(spec), "--svg", str(svg), "--pdf", str(pdf), "--png", str(png),
                "--provenance", str(mapping), "--report", str(validation),
            ], capture_output=True, text=True)
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

    def test_missing_svg_writes_failed_report_without_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            report_path = work / "render-report.json"
            completed = subprocess.run([
                sys.executable, str(SCRIPTS / "render_svg.py"), "--svg", str(work / "absent.svg"),
                "--pdf", str(work / "x.pdf"), "--png", str(work / "x.png"),
                "--report", str(report_path),
            ], capture_output=True, text=True)
            self.assertEqual(completed.returncode, 2)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            self.assertIn("SVG not found", report["error"])
            self.assertFalse((work / "x.pdf").exists())
            self.assertFalse((work / "x.png").exists())

    @unittest.skipUnless(HAS_RENDERER, "No SVG renderer available in this test runtime")
    def test_missing_provenance_keeps_real_exports_and_reports_error(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            svg_path, pdf_path, png_path = work / "chart.svg", work / "chart.pdf", work / "chart.png"
            report_path = work / "render-report.json"
            svg_path.write_text(SIMPLE_SVG, encoding="utf-8")
            completed = subprocess.run([
                sys.executable, str(SCRIPTS / "render_svg.py"), "--svg", str(svg_path),
                "--pdf", str(pdf_path), "--png", str(png_path),
                "--provenance", str(work / "absent-mapping.json"), "--report", str(report_path),
                "--dpi", "120",
            ], capture_output=True, text=True)
            self.assertEqual(completed.returncode, 2)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            self.assertIn("provenance file not found", report["error"])
            self.assertTrue(pdf_path.is_file() and png_path.is_file())


class RenderChartPyMuPDFTests(unittest.TestCase):
    @unittest.skipUnless(HAS_PYMUPDF, "PyMuPDF not installed in this test runtime")
    def test_auto_selects_pymupdf_updates_mapping_and_validates(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            spec, data, svg, mapping, built = build_chart(work)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            pdf, png = work / "chart.pdf", work / "chart.png"
            report, validation = work / "export-report.json", work / "validation.json"
            rendered = subprocess.run([
                sys.executable, str(SCRIPTS / "render_chart.py"), "--svg", str(svg),
                "--pdf", str(pdf), "--png", str(png), "--provenance", str(mapping),
                "--report", str(report), "--renderer", "auto", "--dpi", "150",
                "--png-width", "400", "--png-height", "300",
            ], capture_output=True, text=True)
            self.assertEqual(rendered.returncode, 0, rendered.stdout + rendered.stderr)
            report_data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(report_data["renderer"], "pymupdf")
            self.assertEqual(report_data["status"], "pass")
            self.assertEqual(report_data["counters"], {"exports_succeeded": 2, "exports_failed": 0})
            updated = json.loads(mapping.read_text(encoding="utf-8"))
            self.assertEqual(len(updated["marks"]), 2)
            self.assertEqual(len(updated["exports"]), 2)
            self.assertTrue(all(record["renderer"] == "pymupdf" for record in updated["exports"]))
            png_record = next(record for record in updated["exports"] if record["format"] == "png")
            self.assertEqual(png_record["pixel_dimensions"], [400, 300])
            case_path, result_path = work / "case.json", work / "result.json"
            scaffolded = complete_result(work, case_path, result_path,
                                         ("chart.svg", "chart.pdf", "chart.png"))
            self.assertEqual(scaffolded.returncode, 0, scaffolded.stdout + scaffolded.stderr)
            checked = subprocess.run([
                sys.executable, str(SCRIPTS / "validate_chart.py"),
                "--case", str(case_path), "--result", str(result_path), "--data", str(data),
                "--spec", str(spec), "--svg", str(svg), "--pdf", str(pdf), "--png", str(png),
                "--provenance", str(mapping), "--report", str(validation),
            ], capture_output=True, text=True)
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)


if __name__ == "__main__":
    unittest.main()
