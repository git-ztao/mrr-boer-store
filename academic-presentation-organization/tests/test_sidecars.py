#!/usr/bin/env python3
"""Synthetic tests for narrative-plan sidecar export; no official cases."""
import contextlib
import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import export_sidecars as exporter


class SidecarExportTests(unittest.TestCase):
    def test_export_matches_plan_timing_evidence_and_qa_links(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "output"
            result = exporter.export_sidecars(ROOT / "examples" / "narrative_plan.json", out)
            self.assertEqual(result["report"]["status"], "ok")
            evidence = json.loads((out / "evidence_map.json").read_text(encoding="utf-8"))
            timing = json.loads((out / "timing_summary.json").read_text(encoding="utf-8"))
            qa = json.loads((out / "qa_map.json").read_text(encoding="utf-8"))
            report = json.loads((out / "sidecar-report.json").read_text(encoding="utf-8"))
            self.assertEqual(evidence["case_id"], "synthetic-minimal-example")
            self.assertEqual(len(evidence["pages"]), 2)
            self.assertEqual(evidence["pages"][0]["claim"], "Synthetic opening claim")
            self.assertEqual(evidence["pages"][1]["question_ids"], ["Q1"])
            self.assertEqual(timing["actual"], {
                "slide_count": 2, "total_seconds": 120,
                "within_declared_slide_count": True, "within_declared_duration": True,
            })
            self.assertEqual(timing["pages"][0]["start_second"], 0)
            self.assertEqual(timing["pages"][0]["end_second"], 50)
            self.assertEqual(timing["pages"][1]["start_second"], 50)
            self.assertEqual(qa["questions"][0]["referenced_by_page_ids"], ["p02"])
            self.assertEqual(qa["derived"]["referenced_by_page_ids"], {"Q1": ["p02"]})
            self.assertEqual(qa["questions"][0]["question"],
                             "Does this synthetic example establish a general scientific conclusion?")
            self.assertEqual(report["counts"], {"pages": 2, "total_seconds": 120, "questions": 1,
                                                "referenced_questions": 1})
            for name, item in report["outputs"].items():
                path = Path(item["path"])
                self.assertEqual(item["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
                self.assertTrue(path.is_file())

    def test_invalid_timing_fails_without_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            plan = json.loads((ROOT / "examples" / "narrative_plan.json").read_text(encoding="utf-8"))
            plan["pages"][0]["seconds"] = 51
            plan["qa_path"] = str(ROOT / "examples" / "qa_map.json")
            plan_path = work / "narrative_plan.json"
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            out = work / "out"
            with self.assertRaisesRegex(ValueError, r"Time budget mismatch"):
                exporter.export_sidecars(plan_path, out)
            self.assertFalse(out.exists())

    def test_referenced_questions_require_qa_sidecar(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            plan = json.loads((ROOT / "examples" / "narrative_plan.json").read_text(encoding="utf-8"))
            plan.pop("qa_path", None)
            plan_path = work / "narrative_plan.json"
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"no Q&A sidecar exists"):
                exporter.export_sidecars(plan_path, work / "out")

    def test_supplied_qa_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            shutil.copy(ROOT / "examples" / "narrative_plan.json", work / "narrative_plan.json")
            shutil.copy(ROOT / "examples" / "qa_map.json", work / "qa_map.json")
            before = (work / "qa_map.json").read_bytes()
            with self.assertRaisesRegex(ValueError, r"would overwrite supplied input"):
                exporter.export_sidecars(work / "narrative_plan.json", work)
            self.assertEqual((work / "qa_map.json").read_bytes(), before)

    def test_cli_error_exit_and_report_status(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            plan = json.loads((ROOT / "examples" / "narrative_plan.json").read_text(encoding="utf-8"))
            plan["brief"]["slide_count"] = 3
            plan["qa_path"] = str(ROOT / "examples" / "qa_map.json")
            plan_path = work / "narrative_plan.json"
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                code = exporter.main(["--plan", str(plan_path), "--out-dir", str(work / "out")])
            self.assertEqual(code, 2)
            self.assertIn("Slide count mismatch", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
