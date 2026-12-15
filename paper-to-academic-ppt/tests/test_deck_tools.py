"""Synthetic success/failure tests for deck validation, building, and PPTX audits."""
from __future__ import annotations

import contextlib
import copy
import csv
import hashlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import audit_pptx  # noqa: E402
import build_deck  # noqa: E402
import validate_deck  # noqa: E402
from pptx import Presentation  # noqa: E402


LAYOUT = "Synthetic Evidence"


def png_bytes(color=(40, 120, 200, 255), width=4, height=3):
    """Return a valid RGBA PNG without an image dependency."""
    def chunk(kind, data):
        checksum = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    row = b"\x00" + bytes(color) * width
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


class DeckToolTests(unittest.TestCase):
    def setUp(self):
        workdir = os.environ.get("PAPER_PPT_TEST_WORKDIR")
        test_name = self.id().rsplit(".", 1)[-1]
        if workdir:
            self.root = Path(workdir) / "deck-tools" / test_name
            self.root.mkdir(parents=True, exist_ok=True)
            self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))
        else:
            temporary = tempfile.TemporaryDirectory()
            self.addCleanup(temporary.cleanup)
            self.root = Path(temporary.name)
        self.paper = self.root / "synthetic-paper.txt"
        self.paper.write_text(
            "Synthetic Paper\n"
            "Section 1: A bounded synthetic claim.\n"
            "Section 2: A synthetic supporting detail.\n"
            "Figure S1: A synthetic image; no measured or official data.\n",
            encoding="utf-8",
        )
        self.image = self.root / "synthetic.png"
        self.image.write_bytes(png_bytes())
        self.template = self.root / "synthetic-template.pptx"
        presentation = Presentation()
        presentation.slide_layouts[1].name = LAYOUT
        presentation.save(self.template)
        self.spec_path = self.root / "deck.json"
        self.output = self.root / "synthetic-deck.pptx"
        self.evidence = self.root / "synthetic-evidence.csv"
        self.build_report = self.root / "build-report.json"

    def slide(self, number, with_figure=False):
        slide_id = f"s{number}"
        value = {
            "id": slide_id,
            "number": number,
            "title": f"Synthetic slide {number}",
            "purpose": f"Exercise synthetic narrative step {number}",
            "claim": {
                "text": f"Synthetic bounded claim {number}",
                "source_refs": ["P1"],
            },
            "layout": LAYOUT,
            "source_refs": ["P1"],
            "bullets": [{
                "id": f"{slide_id}-b1",
                "text": f"Synthetic supporting detail {number}",
                "source_refs": ["P2"],
            }],
            "figures": [],
            "citations": [{
                "text": "Synthetic Paper, Section 1",
                "source_refs": ["P1"],
            }],
            "notes": {
                "text": f"Transition and qualification for synthetic slide {number}.",
                "source_refs": ["P2"],
            },
            "limitations": [{
                "text": "Synthetic fixture; not scientific evidence.",
                "source_refs": ["P1"],
            }],
            "seconds": 30,
        }
        if with_figure:
            value["figures"] = [{
                "id": f"{slide_id}-f1",
                "asset_path": self.image.name,
                "kind": "schematic",
                "label": "Synthetic Figure S1",
                "caption": "A four-by-three synthetic test image",
                "attribution": "Generated synthetic fixture; no official data",
                "source_refs": ["S1", "F1"],
                "paper_locator": "F1",
                "x": 6.7,
                "y": 1.5,
                "width": 2.4,
                "height": 1.8,
                "crop": {"left": 0.1},
                "transformation": "Synthetic left crop of 10 percent",
            }]
        return value

    def spec(self):
        return {
            "case_id": "synthetic-deck-tools-001",
            "sources": [{
                "id": "S1",
                "path": self.paper.name,
                "sha256": hashlib.sha256(self.paper.read_bytes()).hexdigest(),
                "locators": {
                    "P1": {"page": 1, "section": "Section 1", "excerpt": "A bounded synthetic claim."},
                    "P2": {"page": 1, "section": "Section 2", "excerpt": "A synthetic supporting detail."},
                    "F1": {"page": 1, "figure": "S1", "excerpt": "A synthetic image."},
                },
            }],
            "paper": {
                "title": "Synthetic Paper",
                "citation": "Synthetic Paper. Synthetic fixture only.",
                "source_refs": ["S1"],
            },
            "audience": {
                "background": "Synthetic test readers",
                "needs": "Exercise the deck interfaces",
            },
            "duration_minutes": 5,
            "slide_count": 2,
            "slides": [self.slide(1, with_figure=True), self.slide(2)],
            "references": [{
                "id": "R1",
                "full_citation": "Synthetic Paper. Synthetic fixture only.",
                "source_refs": ["S1"],
            }],
            "uncertainties": [],
            "changes": [],
        }

    def write_spec(self, spec=None):
        value = self.spec() if spec is None else spec
        self.spec_path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return value

    def build_args(self, spec=None, template=None, starting_deck=None):
        if template is None and starting_deck is None:
            template = self.template
        return SimpleNamespace(
            spec=self.spec_path,
            output=self.output,
            template=template,
            starting_deck=starting_deck,
            evidence=self.evidence,
            build_report=self.build_report,
        )

    def build_success(self):
        self.write_spec()
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            code = build_deck.main([
                str(self.spec_path), "--output", str(self.output),
                "--template", str(self.template), "--evidence", str(self.evidence),
                "--build-report", str(self.build_report),
            ])
        self.assertEqual(0, code, stdout.getvalue())
        return json.loads(stdout.getvalue())

    def test_validate_success_and_cli_report(self):
        spec = self.write_spec()
        errors, warnings = validate_deck.validate(spec, self.root, self.root)
        self.assertEqual([], errors)
        self.assertEqual([], warnings)
        report_path = self.root / "validation.json"
        with contextlib.redirect_stdout(io.StringIO()):
            code = validate_deck.main([
                str(self.spec_path), "--assets-root", str(self.root),
                "--report", str(report_path),
            ])
        self.assertEqual(0, code)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertTrue(report["valid"])
        self.assertEqual([], report["errors"])

    def test_validate_rejects_unknown_unlinked_and_missing_evidence(self):
        original = self.spec()
        cases = []

        unknown = copy.deepcopy(original)
        unknown["slides"][0]["claim"]["source_refs"] = ["UNDECLARED"]
        cases.append((unknown, "slides[0].claim.source_refs: unknown 'UNDECLARED'"))

        unlinked = copy.deepcopy(original)
        unlinked["slides"][0]["figures"][0]["source_refs"] = ["S1"]
        cases.append((unlinked, "slides[0].figures[0].paper_locator: must also appear in source_refs"))

        missing = copy.deepcopy(original)
        missing["slides"][0]["figures"][0]["asset_path"] = "absent-synthetic.png"
        cases.append((missing, "slides[0].figures[0].asset_path: file not found"))

        for candidate, expected in cases:
            with self.subTest(expected=expected):
                errors, _ = validate_deck.validate(candidate, self.root, self.root)
                self.assertTrue(any(expected in error for error in errors), errors)

    def test_validate_malformed_figure_source_refs_returns_errors(self):
        spec = self.spec()
        spec["slides"][0]["figures"][0]["source_refs"] = None
        errors, _ = validate_deck.validate(spec, self.root, self.root)
        self.assertIn("slides[0].figures[0].source_refs: nonempty list required", errors)

    def test_validate_rejects_count_numbering_mapping_and_timing_failures(self):
        original = self.spec()
        cases = []

        count = copy.deepcopy(original)
        count["slide_count"] = 3
        cases.append((count, "slides: expected exactly 3, found 2"))

        numbering = copy.deepcopy(original)
        numbering["slides"][1]["number"] = 3
        cases.append((numbering, "slides.number: must be contiguous and ordered from 1"))

        mapping = copy.deepcopy(original)
        mapping["slides"][0]["source_slide"] = 1
        mapping["slides"][1]["source_slide"] = 1
        cases.append((mapping, "source_slide: one-to-one mapping required; duplicates found"))

        timing = copy.deepcopy(original)
        timing["slides"][0]["seconds"] = 301
        cases.append((timing, "slides.seconds: allocated time exceeds duration_minutes"))

        for candidate, expected in cases:
            with self.subTest(expected=expected):
                errors, _ = validate_deck.validate(candidate)
                self.assertIn(expected, errors)

    def test_real_template_build_evidence_notes_and_audit(self):
        report = self.build_success()
        self.assertEqual("template", report["source_mode"])
        self.assertEqual("1.0.2", report["python_pptx_version"])
        self.assertTrue(self.output.is_file())
        self.assertEqual(2, len(report["slides"]))
        self.assertTrue(all(item["layout"] == LAYOUT for item in report["slides"]))
        self.assertTrue(all(item["notes_mode"] == "notes_text_frame" for item in report["slides"]))
        self.assertEqual(
            hashlib.sha256(self.template.read_bytes()).hexdigest(), report["source_sha256"]
        )

        presentation = Presentation(self.output)
        self.assertEqual(2, len(presentation.slides))
        self.assertEqual(LAYOUT, presentation.slides[0].slide_layout.name)
        self.assertEqual(
            "Transition and qualification for synthetic slide 1.",
            presentation.slides[0].notes_slide.notes_text_frame.text,
        )
        self.assertEqual(1, sum(shape.shape_type == 13 for shape in presentation.slides[0].shapes))
        caption = next(shape for shape in presentation.slides[0].shapes if shape.name == "Caption s1-f1")
        self.assertIn("A four-by-three synthetic test image", caption.text)

        with self.evidence.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(11, len(rows))
        self.assertEqual(
            {"claim", "bullet", "figure", "citation", "limitation", "notes"},
            {row["element_type"] for row in rows},
        )
        figure = next(row for row in rows if row["element_type"] == "figure")
        self.assertEqual("S1;F1", figure["source_refs"])
        self.assertEqual("F1", figure["paper_locator"])
        self.assertEqual("Synthetic left crop of 10 percent", figure["transformation"])
        self.assertIn("Transition and qualification", next(
            row["text_or_asset"] for row in rows if row["element_type"] == "notes" and row["slide_number"] == "1"
        ))

        audit_report_path = self.root / "audit.json"
        with contextlib.redirect_stdout(io.StringIO()):
            code = audit_pptx.main([
                str(self.output), "--spec", str(self.spec_path),
                "--assets-root", str(self.root), "--report", str(audit_report_path),
            ])
        self.assertEqual(0, code)
        audit_report = json.loads(audit_report_path.read_text(encoding="utf-8"))
        self.assertTrue(audit_report["valid"], audit_report["errors"])
        self.assertEqual(2, audit_report["metadata"]["slide_count"])
        self.assertGreaterEqual(audit_report["metadata"]["master_count"], 1)
        self.assertTrue(all(item["notes_part"] for item in audit_report["metadata"]["slides"]))

    def test_build_rejects_invalid_crop_and_starting_deck_count(self):
        spec = self.write_spec()
        spec["slides"][0]["figures"][0]["crop"] = {"left": 1.0}
        self.write_spec(spec)
        with self.assertRaisesRegex(ValueError, "crop left must be in"):
            build_deck.build(self.build_args())
        self.assertFalse(self.output.exists())

        self.write_spec()
        starting = self.root / "wrong-count-start.pptx"
        source = Presentation(self.template)
        source.slides.add_slide(source.slide_layouts[1])
        source.save(starting)
        with self.assertRaisesRegex(ValueError, "starting deck has 1 slides"):
            build_deck.build(self.build_args(template=None, starting_deck=starting))

    def test_audit_detects_tampered_text_notes_image_and_slide_count(self):
        self.build_success()
        presentation = Presentation(self.output)
        body = next(
            shape for shape in presentation.slides[0].placeholders
            if shape != presentation.slides[0].shapes.title and shape.has_text_frame
        )
        body.text_frame.paragraphs[0].text = "Tampered synthetic claim"
        presentation.slides[0].notes_slide.notes_text_frame.text = "Tampered synthetic notes"
        presentation.save(self.output)

        wrong_assets = self.root / "wrong-assets"
        wrong_assets.mkdir()
        (wrong_assets / self.image.name).write_bytes(png_bytes((200, 30, 30, 255)))
        spec = json.loads(self.spec_path.read_text(encoding="utf-8"))
        errors, _, _ = audit_pptx.audit(self.output, spec, wrong_assets)
        self.assertTrue(any("expected editable claim text not found" in error for error in errors), errors)
        self.assertTrue(any("expected native speaker notes not found" in error for error in errors), errors)
        self.assertTrue(any("source image bytes not found" in error for error in errors), errors)

        one_slide = self.root / "one-slide.pptx"
        short = Presentation(self.template)
        short.slides.add_slide(short.slide_layouts[1])
        short.save(one_slide)
        errors, _, metadata = audit_pptx.audit(one_slide, spec, self.root)
        self.assertIn("pptx: expected 2 slides, found 1", errors)
        self.assertEqual(1, metadata["slide_count"])

    def test_audit_requires_complete_figure_caption(self):
        self.build_success()
        presentation = Presentation(self.output)
        caption = next(shape for shape in presentation.slides[0].shapes if shape.name == "Caption s1-f1")
        caption.text_frame.text = "Synthetic Figure S1 | Generated synthetic fixture; no official data"
        presentation.save(self.output)
        spec = json.loads(self.spec_path.read_text(encoding="utf-8"))
        errors, _, _ = audit_pptx.audit(self.output, spec, self.root)
        self.assertTrue(any("figure caption text s1-f1" in error for error in errors), errors)

    def test_starting_deck_adaptation_preserves_objects_and_mapped_order(self):
        starting = self.root / "synthetic-start.pptx"
        source = Presentation(self.template)
        for number in (1, 2):
            slide = source.slides.add_slide(source.slide_layouts[1])
            slide.shapes.title.text = f"Old synthetic title {number}"
            sentinel = slide.shapes.add_textbox(100000, 6000000, 2000000, 300000)
            sentinel.name = f"Preserve synthetic object {number}"
            sentinel.text_frame.text = f"Unaffected synthetic object {number}"
            slide.notes_slide.notes_text_frame.text = f"Old synthetic notes {number}"
        source.save(starting)
        before_hash = hashlib.sha256(starting.read_bytes()).hexdigest()

        spec = self.spec()
        spec["slides"][0]["source_slide"] = 2
        spec["slides"][1]["source_slide"] = 1
        self.write_spec(spec)
        report = build_deck.build(self.build_args(template=None, starting_deck=starting))
        self.assertEqual("starting_deck", report["source_mode"])
        self.assertEqual([(2, 1), (1, 2)],
                         [(item["slide"], item["plan_slide"]) for item in report["slides"]])
        self.assertEqual(before_hash, hashlib.sha256(starting.read_bytes()).hexdigest())

        adapted = Presentation(self.output)
        self.assertEqual("Synthetic slide 2", adapted.slides[0].shapes.title.text)
        self.assertEqual("Synthetic slide 1", adapted.slides[1].shapes.title.text)
        self.assertEqual(
            "Transition and qualification for synthetic slide 2.",
            adapted.slides[0].notes_slide.notes_text_frame.text,
        )
        for number, slide in enumerate(adapted.slides, 1):
            self.assertIn(f"Preserve synthetic object {number}", {shape.name for shape in slide.shapes})
            self.assertEqual(LAYOUT, slide.slide_layout.name)
        with self.evidence.open(encoding="utf-8", newline="") as handle:
            claim_rows = {row["slide_id"]: row["slide_number"] for row in csv.DictReader(handle)
                          if row["element_type"] == "claim"}
        self.assertEqual({"s1": "2", "s2": "1"}, claim_rows)

        errors, warnings, metadata = audit_pptx.audit(self.output, spec, self.root)
        self.assertEqual([], errors)
        self.assertEqual([], warnings)
        self.assertEqual(2, metadata["slide_count"])

    def test_cjk_text_is_explicitly_fitted_without_autofit(self):
        from pptx.enum.text import MSO_AUTO_SIZE
        spec = self.spec()
        spec["slides"][0]["claim"]["text"] = "合成研究主张需要保留条件并且不能依赖PowerPoint自动缩小字体" * 2
        spec["slides"][0]["body_box"] = {"x": 0.65, "y": 1.4, "width": 5.6, "height": 3.8}
        self.write_spec(spec)
        report = build_deck.build(self.build_args())
        sizes = report["slides"][0]["body_fonts_pt"]
        self.assertGreaterEqual(sizes[0], 16)
        self.assertTrue(all(size >= 14 for size in sizes[1:]))
        presentation = Presentation(self.output)
        body = next(shape for shape in presentation.slides[0].shapes if shape.name == "Evidence Body s1")
        self.assertEqual(MSO_AUTO_SIZE.NONE, body.text_frame.auto_size)
        errors, _, _ = audit_pptx.audit(self.output, spec, self.root)
        self.assertEqual([], errors)

    def test_impossible_body_text_fails_instead_of_shrinking_below_minimum(self):
        spec = self.spec()
        spec["slides"][0]["claim"]["text"] = "An intentionally impossible synthetic claim " * 12
        spec["slides"][0]["body_box"] = {"x": 0.65, "y": 1.4, "width": 2.1, "height": 0.5}
        self.write_spec(spec)
        with self.assertRaisesRegex(ValueError, "readable minimum sizes"):
            build_deck.build(self.build_args())
        self.assertFalse(self.output.exists())

    def test_figure_box_preserves_source_aspect_ratio_and_alt_text(self):
        self.image.write_bytes(png_bytes(width=8, height=2))
        spec = self.spec()
        self.write_spec(spec)
        report = build_deck.build(self.build_args())
        figure = report["slides"][0]["figures"][0]
        box = figure["picture_box"]
        self.assertAlmostEqual(4.0, box[2] / box[3], places=5)
        self.assertTrue(figure["aspect_ratio_preserved_before_crop"])
        presentation = Presentation(self.output)
        picture = next(shape for shape in presentation.slides[0].shapes if shape.shape_type == 13)
        self.assertAlmostEqual(4.0, picture.width / picture.height, places=4)
        self.assertIn("Synthetic Figure S1", picture._element.nvPicPr.cNvPr.get("descr"))
        errors, _, _ = audit_pptx.audit(self.output, spec, self.root)
        self.assertEqual([], errors)

    def test_audit_detects_real_text_overflow_and_wrong_layout_index(self):
        spec = self.spec()
        for slide in spec["slides"]:
            slide["layout"] = 1
        self.write_spec(spec)
        build_deck.build(self.build_args())
        presentation = Presentation(self.output)
        body = next(shape for shape in presentation.slides[0].shapes if shape.name == "Evidence Body s1")
        body.height = 200000
        presentation.save(self.output)
        errors, _, _ = audit_pptx.audit(self.output, spec, self.root)
        self.assertTrue(any("estimated text height" in error for error in errors), errors)
        wrong = copy.deepcopy(spec)
        wrong["slides"][0]["layout"] = 2
        errors, _, _ = audit_pptx.audit(self.output, wrong, self.root)
        self.assertTrue(any("template layout index 2" in error for error in errors), errors)

    def test_adaptation_rebuild_replaces_only_managed_evidence_shapes(self):
        starting = self.root / "repeatable-start.pptx"
        source = Presentation(self.template)
        for number in (1, 2):
            slide = source.slides.add_slide(source.slide_layouts[1])
            slide.notes_slide.notes_text_frame.text = f"Old notes {number}"
        source.save(starting)
        spec = self.spec()
        spec["slides"][0]["source_slide"] = 1
        spec["slides"][1]["source_slide"] = 2
        self.write_spec(spec)
        build_deck.build(self.build_args(template=None, starting_deck=starting))
        second = self.root / "second-adaptation.pptx"
        args = self.build_args(template=None, starting_deck=self.output)
        args.output = second
        args.evidence = self.root / "second.csv"
        args.build_report = self.root / "second.json"
        build_deck.build(args)
        presentation = Presentation(second)
        for index, slide in enumerate(presentation.slides, 1):
            names = [shape.name for shape in slide.shapes]
            self.assertEqual(1, sum(name.startswith("Citations ") for name in names))
            expected_captions = 1 if index == 1 else 0
            self.assertEqual(expected_captions, sum(name.startswith("Caption ") for name in names))
            self.assertEqual(expected_captions, sum(name.startswith("Evidence Figure ") for name in names))

    def test_validation_rejects_bad_boxes_crop_totals_and_duplicate_notes(self):
        original = self.spec()
        bad_box = copy.deepcopy(original)
        bad_box["slides"][0]["body_box"] = {"x": -1, "y": 1, "width": 2, "height": 2}
        errors, _ = validate_deck.validate(bad_box)
        self.assertTrue(any("body_box.x" in error for error in errors))
        bad_crop = copy.deepcopy(original)
        bad_crop["slides"][0]["figures"][0]["crop"] = {"left": 0.6, "right": 0.5}
        errors, _ = validate_deck.validate(bad_crop)
        self.assertTrue(any("left + right" in error for error in errors))
        duplicate_notes = copy.deepcopy(original)
        duplicate_notes["slides"][0]["notes"]["text"] = duplicate_notes["slides"][0]["claim"]["text"]
        _, warnings = validate_deck.validate(duplicate_notes)
        self.assertTrue(any("duplicates one visible element" in warning for warning in warnings))

    def test_cli_failure_exit_codes(self):
        spec = self.spec()
        spec["slide_count"] = 3
        self.write_spec(spec)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(1, validate_deck.main([str(self.spec_path)]))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(2, build_deck.main([
                str(self.spec_path), "--output", str(self.output), "--template", str(self.template)
            ]))
        self.spec_path.write_text("{", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(2, validate_deck.main([str(self.spec_path)]))
        bad_pptx = self.root / "bad.pptx"
        bad_pptx.write_bytes(b"not a synthetic zip")
        self.write_spec()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(1, audit_pptx.main([str(bad_pptx), "--spec", str(self.spec_path)]))
    def test_validate_rejects_source_hash_mismatch_and_nonstring_refs(self):
        bad_hash = self.spec()
        bad_hash["sources"][0]["sha256"] = "0" * 64
        errors, _ = validate_deck.validate(bad_hash, self.root, self.root)
        self.assertIn("sources[0].sha256: does not match actual source file", errors)
        bad_ref = self.spec()
        bad_ref["slides"][0]["claim"]["source_refs"] = [{"not": "a string"}]
        errors, _ = validate_deck.validate(bad_ref, self.root, self.root)
        self.assertIn("slides[0].claim.source_refs: entries must be nonempty strings", errors)

    def test_template_with_sample_slides_requires_explicit_removal_and_logs_reason(self):
        template = self.root / "sample-template.pptx"
        source = Presentation(self.template)
        sample = source.slides.add_slide(source.slide_layouts[1])
        sample.shapes.title.text = "Synthetic template sample"
        source.save(template)
        self.write_spec()
        args = self.build_args(template=template)
        with self.assertRaisesRegex(ValueError, "template contains slides"):
            build_deck.build(args)
        args.remove_template_slides = True
        with self.assertRaisesRegex(ValueError, "template-slide-reason"):
            build_deck.build(args)
        args.template_slide_reason = "Synthetic sample slide inspected and intentionally removed"
        report = build_deck.build(args)
        self.assertEqual(1, report["template_slides_removed"]["removed_template_slides"])
        self.assertIn("intentionally removed", report["template_slides_removed"]["reason"])
        self.assertEqual(2, len(Presentation(self.output).slides))

    def test_image_only_starting_deck_adaptation_layers_editable_text(self):
        starting = self.root / "image-only-start.pptx"
        source = Presentation(self.template)
        for number in (1, 2):
            slide = source.slides.add_slide(source.slide_layouts[6])
            slide.shapes.add_picture(str(self.image), 0, 0, width=source.slide_width,
                                     height=source.slide_height)
            slide.notes_slide.notes_text_frame.text = f"Old image-only note {number}"
        source.save(starting)
        spec = self.spec()
        spec["slides"][0]["source_slide"] = 1
        spec["slides"][1]["source_slide"] = 2
        self.write_spec(spec)
        report = build_deck.build(self.build_args(template=None, starting_deck=starting))
        self.assertEqual("starting_deck", report["source_mode"])
        adapted = Presentation(self.output)
        for slide in adapted.slides:
            names = {shape.name for shape in slide.shapes}
            self.assertTrue(any(name.startswith("Evidence Title ") for name in names))
            self.assertTrue(any(name.startswith("Evidence Body ") for name in names))
            self.assertTrue(any(name.startswith("Citations ") for name in names))
            self.assertTrue(any(shape.shape_type == 13 for shape in slide.shapes))

    def test_negative_layout_index_is_rejected(self):
        spec = self.spec()
        for slide in spec["slides"]:
            slide["layout"] = -1
        self.write_spec(spec)
        with self.assertRaisesRegex(ValueError, "nonnegative index required"):
            build_deck.build(self.build_args())
        self.assertFalse(self.output.exists())
        overlap = self.spec()
        overlap["slides"][0]["body_box"] = {"x": 0.65, "y": 1.4, "width": 5.6, "height": 5.7}
        self.write_spec(overlap)
        with self.assertRaisesRegex(ValueError, "overlaps the body"):
            build_deck.build(self.build_args())
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
