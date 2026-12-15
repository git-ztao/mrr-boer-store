#!/usr/bin/env python3
"""Synthetic success/failure tests for reusable assets, rendering records, and timing."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


render = load("synthetic_render_workflow", ROOT / "scripts" / "render_workflow.py")
observer = load("synthetic_run_observer", ROOT / "scripts" / "run_observer.py")
assets = load("synthetic_asset_generator", ROOT / "examples" / "make_synthetic.py")


def put_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="synthetic-ppt-workflow-")
        self.dir = Path(self.temporary.name)
        self.assets = self.dir / "assets"
        assets.generate(self.assets)

    def tearDown(self):
        self.temporary.cleanup()

    def synthetic_pdf_and_previews(self, count=2):
        """Schema fixtures only: these are not claimed as native PPTX exports."""
        pdf = self.dir / f"synthetic-{count}.pdf"
        previews = self.dir / f"previews-{count}"
        previews.mkdir()
        images = []
        for number in range(1, count + 1):
            image = Image.new("RGB", (320, 180), (20 * number % 255, 90, 150))
            images.append(image)
            image.save(previews / f"slide-{number:02d}.png")
        images[0].save(pdf, "PDF", save_all=True, append_images=images[1:])
        return pdf, previews

    def inspection(self, pptx, previews, count=2):
        records = []
        for number in range(1, count + 1):
            png = previews / f"slide-{number:02d}.png"
            records.append({"slide_number": number, "status": "pass",
                "findings": [],
                "observer": "synthetic schema fixture",
                "observation": "Exercise hash-bound inspection fields, not rendered scientific quality",
                "inspected_at": "2000-01-01T00:00:00+00:00",
                "pptx_sha256": hashlib.sha256(pptx.read_bytes()).hexdigest(),
                "png_sha256": hashlib.sha256(png.read_bytes()).hexdigest()})
        path = self.dir / "inspection.json"
        put_json(path, {"slides": records})
        return path

    def test_reusable_synthetic_assets_build_real_editable_pptx(self):
        if ROOT.name == "paper-to-academic-ppt":
            contract = load("synthetic_paper_contract", ROOT / "scripts" / "contract_guard.py")
            case = json.loads((self.assets / "case.json").read_text(encoding="utf-8"))
            partial = contract.scaffold_result(case)
            self.assertEqual(partial["status"], "partial")
            self.assertTrue(contract.validate_result(case, partial, self.dir)["ok"])
            sys.path.insert(0, str(ROOT / "scripts"))
            import build_deck
            code = build_deck.main([str(self.assets / "deck.json"), "--template",
                str(self.assets / "synthetic-template.pptx"), "--output", str(self.dir / "paper.pptx"),
                "--evidence", str(self.dir / "evidence.csv"), "--build-report", str(self.dir / "build.json")])
            output = self.dir / "paper.pptx"
        else:
            engine = load("synthetic_example_engine", ROOT / "scripts" / "pptx_engine.py")
            if ROOT.name == "academic-ppt-template-adaptation":
                command = "adapt"
                plan = self.assets / "adapt-plan.json"
                extra = ["--source", str(self.assets / "synthetic-start.pptx"), "--template",
                         str(self.assets / "synthetic-template.pptx"), "--template-map", str(self.dir / "map.json"),
                         "--deviations", str(self.dir / "deviations.json")]
            else:
                command, plan, extra = "build", self.assets / "build-plan.json", []
            output = self.dir / "engine.pptx"
            code = engine.main([command, "--plan", str(plan), "--output", str(output),
                "--change-log", str(self.dir / "changes.json"), "--audit", str(self.dir / "audit.json"),
                "--require-notes"] + extra)
        self.assertEqual(code, 0)
        prs = Presentation(output)
        self.assertEqual(len(prs.slides), 2)
        self.assertTrue(all(slide.slide_layout.name == "Synthetic Academic Content" for slide in prs.slides))
        self.assertTrue(all(slide.notes_slide.notes_text_frame.text.strip() for slide in prs.slides))
        self.assertTrue(any(shape.shape_type == 13 for shape in prs.slides[1].shapes))

    def test_verify_existing_pdf_png_and_hash_bound_inspection_success(self):
        pptx = self.assets / "synthetic-start.pptx"
        pdf, previews = self.synthetic_pdf_and_previews()
        report = self.dir / "verify.json"
        code = render.main(["verify", "--pptx", str(pptx), "--pdf", str(pdf),
            "--png-dir", str(previews), "--inspection", str(self.inspection(pptx, previews)),
            "--require-inspection", "--report", str(report)])
        self.assertEqual(code, 0)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertTrue(data["ok"])
        self.assertEqual(data["metrics"]["inspected_pages"], 2)
        self.assertEqual(data["metrics"]["visual_issue_pages"], 0)

    def test_verify_png_only_requires_explicit_allow_flag(self):
        pptx = self.assets / "synthetic-start.pptx"
        _, previews = self.synthetic_pdf_and_previews()
        missing_pdf = self.dir / "missing.pdf"
        inspection = self.inspection(pptx, previews)
        strict_report = self.dir / "strict-png-only.json"
        code = render.main(["verify", "--pptx", str(pptx), "--pdf", str(missing_pdf),
            "--png-dir", str(previews), "--inspection", str(inspection),
            "--require-inspection", "--report", str(strict_report)])
        self.assertEqual(code, 1)
        self.assertIn("PDF is missing", json.loads(strict_report.read_text(encoding="utf-8"))["errors"][0])
        allowed_report = self.dir / "allowed-png-only.json"
        code = render.main(["verify", "--pptx", str(pptx), "--pdf", str(missing_pdf),
            "--png-dir", str(previews), "--inspection", str(inspection),
            "--require-inspection", "--allow-missing-pdf", "--report", str(allowed_report)])
        self.assertEqual(code, 0)
        data = json.loads(allowed_report.read_text(encoding="utf-8"))
        self.assertTrue(data["ok"])
        self.assertEqual(data["pdf_status"], "missing_allowed")
        self.assertEqual(data["metrics"]["png_pages"], 2)
        self.assertEqual(data["metrics"]["inspected_pages"], 2)
        self.assertTrue(data["warnings"])

    @unittest.skipUnless(importlib.util.find_spec("fitz") is not None, "PyMuPDF not installed")
    def test_pymupdf_rasterization_fallback_produces_real_pngs(self):
        pdf, _ = self.synthetic_pdf_and_previews()
        previews = self.dir / "pymupdf-previews"
        record = render.rasterize_with_pymupdf(pdf, previews, dpi=72)
        self.assertEqual(record["method"], "pymupdf")
        self.assertEqual(record["png_count"], 2)
        self.assertEqual(sorted(p.name for p in previews.glob("*.png")),
                         ["slide-01.png", "slide-02.png"])
        self.assertEqual(render.png_record(previews / "slide-01.png")["slide_number"], 1)

    def test_verify_natural_sorts_double_digit_png_pages(self):
        prs = Presentation(self.assets / "synthetic-template.pptx")
        for number in range(10):
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = f"Synthetic page {number + 1}"
            slide.notes_slide.notes_text_frame.text = "Synthetic note"
        pptx = self.dir / "ten-slides.pptx"
        prs.save(pptx)
        pdf, previews = self.synthetic_pdf_and_previews(count=10)
        report = self.dir / "ten-verify.json"
        code = render.main(["verify", "--pptx", str(pptx), "--pdf", str(pdf),
            "--png-dir", str(previews), "--inspection", str(self.inspection(pptx, previews, count=10)),
            "--require-inspection", "--report", str(report)])
        self.assertEqual(code, 0)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(data["metrics"]["png_pages"], 10)
        self.assertEqual(data["metrics"]["inspected_pages"], 10)

    def test_verify_rejects_stale_inspection_and_missing_page(self):
        pptx = self.assets / "synthetic-start.pptx"
        pdf, previews = self.synthetic_pdf_and_previews()
        inspection = self.inspection(pptx, previews)
        data = json.loads(inspection.read_text(encoding="utf-8"))
        data["slides"][0]["png_sha256"] = "0" * 64
        data["slides"][0]["observer"] = ""
        data["slides"][0]["inspected_at"] = "not-a-time"
        data["slides"][1]["status"] = "issues"
        data["slides"][1]["findings"] = ["Synthetic unresolved issue"]
        put_json(inspection, data)
        (previews / "slide-02.png").unlink()
        report = self.dir / "bad-verify.json"
        code = render.main(["verify", "--pptx", str(pptx), "--pdf", str(pdf),
            "--png-dir", str(previews), "--inspection", str(inspection),
            "--require-inspection", "--report", str(report)])
        self.assertEqual(code, 1)
        errors = json.loads(report.read_text(encoding="utf-8"))["errors"]
        self.assertTrue(any("PNG count" in error for error in errors))
        self.assertTrue(any("PNG hash" in error for error in errors))
        self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["metrics"]["inspected_pages"], 0)

    def test_verify_rejects_png_crc_corruption(self):
        pptx = self.assets / "synthetic-start.pptx"
        pdf, previews = self.synthetic_pdf_and_previews()
        inspection = self.inspection(pptx, previews)
        corrupted = bytearray((previews / "slide-01.png").read_bytes())
        corrupted[30] ^= 1
        (previews / "slide-01.png").write_bytes(corrupted)
        report = self.dir / "crc-failure.json"
        code = render.main(["verify", "--pptx", str(pptx), "--pdf", str(pdf),
            "--png-dir", str(previews), "--inspection", str(inspection),
            "--require-inspection", "--report", str(report)])
        self.assertEqual(code, 1)
        self.assertTrue(any("CRC mismatch" in error for error in
                            json.loads(report.read_text(encoding="utf-8"))["errors"]))

    def test_export_missing_renderer_is_honest_failure(self):
        output = self.dir / "missing-renderer"
        report = output / "render.json"
        code = render.main(["export", "--pptx", str(self.assets / "synthetic-start.pptx"),
            "--output-dir", str(output), "--renderer", str(self.dir / "not-a-renderer"),
            "--report", str(report)])
        self.assertEqual(code, 2)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertFalse(data["ok"])
        self.assertEqual(data["status"], "failed")
        self.assertFalse((output / "synthetic-start.pdf").exists())

    def test_observer_records_real_success_failure_and_artifacts(self):
        log = self.dir / "run-log.json"
        artifact = self.dir / "observed.txt"
        code = f"from pathlib import Path; Path({str(artifact)!r}).write_text('observed', encoding='utf-8')"
        context = self.assets / "observation-context.json"
        result = observer.main(["run", "--log", str(log), "--stage", "synthetic-success",
            "--context", str(context), "--request-count", "1", "--artifact", str(artifact),
            "--", sys.executable, "-c", code])
        self.assertEqual(result, 0)
        failed = observer.main(["run", "--log", str(log), "--stage", "synthetic-failure",
            "--context", str(context), "--", sys.executable, "-c", "raise SystemExit(7)"])
        self.assertEqual(failed, 7)
        data = json.loads(log.read_text(encoding="utf-8"))
        self.assertEqual(len(data["events"]), 2)
        self.assertEqual(data["events"][0]["artifacts"][0]["sha256"], hashlib.sha256(artifact.read_bytes()).hexdigest())
        self.assertFalse(data["events"][1]["ok"])
        self.assertGreaterEqual(data["events"][0]["elapsed_seconds"], 0)

    def test_observer_matched_comparison_and_context_mismatch_failure(self):
        context = self.assets / "observation-context.json"
        logs = []
        for name in ("baseline", "current"):
            log = self.dir / f"{name}.json"
            self.assertEqual(observer.main(["run", "--log", str(log), "--stage", name,
                "--context", str(context), "--", sys.executable, "-c", "pass"]), 0)
            logs.append(log)
        pptx = self.assets / "synthetic-start.pptx"
        pdf, previews = self.synthetic_pdf_and_previews()
        quality = self.dir / "quality.json"
        self.assertEqual(render.main(["verify", "--pptx", str(pptx), "--pdf", str(pdf),
            "--png-dir", str(previews), "--report", str(quality)]), 0)
        output = self.dir / "summary.json"
        self.assertEqual(observer.main(["summarize", "--log", str(logs[1]),
            "--baseline-log", str(logs[0]), "--quality", str(quality),
            "--baseline-quality", str(quality), "--output", str(output)]), 0)
        summary = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(summary["quality_delta_current_minus_baseline"]["png_pages"], 0)
        other = self.dir / "other-context.json"
        put_json(other, {"case_id": "different-synthetic-context"})
        bad_log = self.dir / "bad-log.json"
        self.assertEqual(observer.main(["run", "--log", str(bad_log), "--stage", "bad",
            "--context", str(other), "--", sys.executable, "-c", "pass"]), 0)
        self.assertEqual(observer.main(["summarize", "--log", str(logs[1]),
            "--baseline-log", str(bad_log), "--output", str(self.dir / "bad-summary.json")]), 2)
        nonfinite = self.dir / "nonfinite-budget.json"
        self.assertEqual(observer.main(["run", "--log", str(nonfinite), "--stage", "bad-budget",
            "--budget-seconds", "nan", "--", sys.executable, "-c", "pass"]), 2)
        self.assertFalse(nonfinite.exists())
        excessive = self.dir / "excessive-requests.json"
        self.assertEqual(observer.main(["run", "--log", str(excessive), "--stage", "bad-requests",
            "--request-count", "65", "--", sys.executable, "-c", "pass"]), 2)
        self.assertFalse(excessive.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
