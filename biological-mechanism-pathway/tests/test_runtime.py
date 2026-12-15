"""Synthetic runtime-tool tests for contract_guard and render_svg; no official biological content."""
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
from svg_common import wrap_text


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def has_renderer():
    if importlib.util.find_spec("pymupdf") is not None or importlib.util.find_spec("cairosvg") is not None:
        return True
    return bool(shutil.which("inkscape") or shutil.which("rsvg-convert") or shutil.which("rsvg-convert.exe"))


HAS_RENDERER = has_renderer()

SIMPLE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="260" height="150" viewBox="0 0 260 150">'
    '<rect width="260" height="150" fill="#ffffff"/>'
    '<g id="node-a" data-evidence="S1"><rect x="20" y="35" width="90" height="45" fill="#ffffff" stroke="#222222"/>'
    '<text id="label-a" x="65" y="62" text-anchor="middle" font-family="Arial" font-size="14">Synthetic A</text></g>'
    '<g id="node-b" data-evidence="S1"><rect x="150" y="35" width="90" height="45" fill="#ffffff" stroke="#222222"/>'
    '<text id="label-b" x="195" y="62" text-anchor="middle" font-family="Arial" font-size="14">Synthetic B</text></g>'
    '<text id="note" x="20" y="130" font-family="Arial" font-size="11">not to scale</text></svg>\n'
)


def make_case():
    return {
        "case_id": "synthetic-runtime-case",
        "output_contract": {"properties": {
            "status": {"type": "string"}, "main_result": {"type": "string"},
            "artifacts": {"type": "array"}, "sources": {"type": "array"},
            "uncertainty": {"type": "array"}, "changes": {"type": "array"},
            "custom_note": {"type": "string"},
        }},
    }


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
            self.assertEqual(result["case_id"], "synthetic-runtime-case")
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
    def test_auto_render_produces_real_exports_and_updates_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            svg_path = work / "pathway.svg"
            pdf_path, png_path = work / "pathway.pdf", work / "pathway.png"
            provenance_path, report_path, log_path = (work / "provenance.json",
                                                      work / "render-report.json", work / "render-log.json")
            svg_path.write_text(SIMPLE_SVG, encoding="utf-8")
            provenance = {
                "sources": [{"id": "S1", "path": "synthetic-source", "sha256": "a" * 64}],
                "elements": [{"svg_id": "node-a", "source_ids": ["S1"], "locator": "synthetic:p1"}],
                "changes": [{"object_id": "node-a", "field": "created", "before": None,
                             "after": "synthetic", "reason": "test fixture"}],
                "exports": [{"path": "old/pathway.pdf", "renderer": "stale", "version": "0",
                             "command": "old", "source_sha256": "0" * 64, "sha256": "0" * 64}],
            }
            write_json(provenance_path, provenance)
            completed = subprocess.run([
                sys.executable, str(SCRIPTS / "render_svg.py"), "--svg", str(svg_path),
                "--pdf", str(pdf_path), "--png", str(png_path), "--provenance", str(provenance_path),
                "--report", str(report_path), "--render-log", str(log_path), "--dpi", "150",
            ], capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertTrue(pdf_path.read_bytes().startswith(b"%PDF-"))
            self.assertTrue(png_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "pass")
            self.assertEqual(report["counters"], {"exports_succeeded": 2, "exports_failed": 0})
            self.assertEqual(report["source_sha256"], sha(svg_path))
            if importlib.util.find_spec("pymupdf") is not None:
                import pymupdf
                self.assertEqual(report["renderer"], "pymupdf")
                self.assertEqual(report["version"], getattr(pymupdf, "__version__", report["version"]))
            updated = json.loads(provenance_path.read_text(encoding="utf-8"))
            self.assertEqual(updated["sources"], provenance["sources"])
            self.assertEqual(updated["elements"], provenance["elements"])
            self.assertEqual(updated["changes"], provenance["changes"])
            self.assertEqual(len(updated["exports"]), 2)
            self.assertEqual({record["format"] for record in updated["exports"]}, {"pdf", "png"})
            for record in updated["exports"]:
                target = pdf_path if record["format"] == "pdf" else png_path
                self.assertEqual(record["source_sha256"], sha(svg_path))
                self.assertEqual(record["sha256"], sha(target))
                self.assertTrue(record["renderer"])
                self.assertTrue(record["version"])
                self.assertTrue(record["command"])
            png_record = next(record for record in updated["exports"] if record["format"] == "png")
            self.assertEqual(len(png_record["pixel_dimensions"]), 2)
            self.assertTrue(all(value > 0 for value in png_record["pixel_dimensions"]))
            log = json.loads(log_path.read_text(encoding="utf-8"))
            self.assertEqual(log["source"]["sha256"], sha(svg_path))
            self.assertEqual(log["visual_inspection"]["status"], "unreviewed")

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
            svg_path, pdf_path, png_path = work / "pathway.svg", work / "pathway.pdf", work / "pathway.png"
            report_path = work / "render-report.json"
            svg_path.write_text(SIMPLE_SVG, encoding="utf-8")
            completed = subprocess.run([
                sys.executable, str(SCRIPTS / "render_svg.py"), "--svg", str(svg_path),
                "--pdf", str(pdf_path), "--png", str(png_path),
                "--provenance", str(work / "absent-provenance.json"), "--report", str(report_path),
                "--dpi", "120",
            ], capture_output=True, text=True)
            self.assertEqual(completed.returncode, 2)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            self.assertIn("provenance file not found", report["error"])
            self.assertTrue(pdf_path.is_file() and png_path.is_file())


@unittest.skipUnless(HAS_RENDERER, "No SVG renderer available in this test runtime")
class EndToEndRuntimeTests(unittest.TestCase):
    def test_scaffold_render_and_pathway_validator_accept_real_exports(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            evidence = ["S1:fig1A"]
            spec = {
                "width": 700, "height": 420, "title": "Synthetic pathway",
                "metadata": {"synthetic": True},
                "compartments": [{"id": "cyto", "label": "Cytoplasm", "kind": "cytoplasm",
                                  "x": 20, "y": 50, "width": 660, "height": 240,
                                  "evidence": evidence}],
                "nodes": [
                    {"id": "a", "label": "A", "entity_type": "protein", "compartment": "cyto",
                     "x": 50, "y": 110, "width": 120, "height": 60, "evidence": evidence},
                    {"id": "b", "label": "B", "entity_type": "protein", "compartment": "cyto",
                     "x": 330, "y": 110, "width": 120, "height": 60, "evidence": evidence},
                ],
                "edges": [{"id": "activate", "source": "a", "target": "b",
                           "relation": "activation", "evidence": evidence}],
            }
            paths = {name: work / name for name in (
                "case.json", "result.json", "spec.json", "pathway.svg", "pathway.pdf",
                "pathway.png", "provenance.json", "render-report.json", "validation.json")}
            write_json(paths["spec.json"], spec)
            built = subprocess.run([
                sys.executable, str(SCRIPTS / "build_pathway.py"), "--spec", str(paths["spec.json"]),
                "--output", str(paths["pathway.svg"]),
            ], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            write_json(paths["case.json"], make_case())
            scaffolded = subprocess.run([
                sys.executable, str(SCRIPTS / "contract_guard.py"), "scaffold",
                "--case", str(paths["case.json"]), "--result", str(paths["result.json"]),
            ], capture_output=True, text=True)
            self.assertEqual(scaffolded.returncode, 0, scaffolded.stdout + scaffolded.stderr)
            provenance = {
                "sources": [{"id": "S1", "path": "synthetic-source", "sha256": "a" * 64}],
                "elements": [{"svg_id": object_id, "source_ids": ["S1"], "locator": "synthetic:fig1A"}
                             for object_id in ("compartment-cyto", "node-a", "node-b", "edge-activate")],
                "changes": [{"object_id": "pathway", "field": "created", "before": None,
                             "after": "synthetic", "reason": "test fixture"}],
                "exports": [],
            }
            write_json(paths["provenance.json"], provenance)
            rendered = subprocess.run([
                sys.executable, str(SCRIPTS / "render_svg.py"), "--svg", str(paths["pathway.svg"]),
                "--pdf", str(paths["pathway.pdf"]), "--png", str(paths["pathway.png"]),
                "--provenance", str(paths["provenance.json"]), "--report", str(paths["render-report.json"]),
                "--dpi", "150",
            ], capture_output=True, text=True)
            self.assertEqual(rendered.returncode, 0, rendered.stdout + rendered.stderr)
            result = json.loads(paths["result.json"].read_text(encoding="utf-8"))
            result.update({
                "status": "complete", "main_result": "pathway.svg", "custom_note": "synthetic test",
                "sources": ["S1"], "uncertainty": [], "changes": [{"field": "initial"}],
                "artifacts": [{"path": name, "sha256": sha(paths[name])}
                              for name in ("pathway.svg", "pathway.pdf", "pathway.png")],
            })
            write_json(paths["result.json"], result)
            contract = subprocess.run([
                sys.executable, str(SCRIPTS / "contract_guard.py"), "validate",
                "--case", str(paths["case.json"]), "--result", str(paths["result.json"]),
                "--output-root", str(work),
            ], capture_output=True, text=True)
            self.assertEqual(contract.returncode, 0, contract.stdout + contract.stderr)
            validated = subprocess.run([
                sys.executable, str(SCRIPTS / "validate_pathway.py"),
                "--case", str(paths["case.json"]), "--result", str(paths["result.json"]),
                "--spec", str(paths["spec.json"]), "--svg", str(paths["pathway.svg"]),
                "--pdf", str(paths["pathway.pdf"]), "--png", str(paths["pathway.png"]),
                "--provenance", str(paths["provenance.json"]), "--report", str(paths["validation.json"]),
            ], capture_output=True, text=True)
            self.assertEqual(validated.returncode, 0, validated.stdout + validated.stderr)


if __name__ == "__main__":
    unittest.main()
