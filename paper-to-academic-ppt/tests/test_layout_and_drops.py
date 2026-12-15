"""Synthetic tests for multi-master layout selection, inspect use, notes, and explicit slide drops."""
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
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import audit_pptx  # noqa: E402
import build_deck  # noqa: E402
import pptx_inspect  # noqa: E402
import validate_deck  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.chart.data import ChartData  # noqa: E402
from pptx.enum.chart import XL_CHART_TYPE  # noqa: E402
from pptx.util import Inches  # noqa: E402


LAYOUT = "Synthetic Evidence"


def png_bytes(color=(40, 120, 200, 255), width=4, height=3):
    def chunk(kind, data):
        checksum = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    row = b"\x00" + bytes(color) * width
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


def package_parts(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}


def rewrite_package(path: Path, replacements: dict[str, bytes]) -> None:
    parts = package_parts(path)
    parts.update(replacements)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(parts):
            archive.writestr(name, parts[name])


def make_multi_master_template(path: Path, second_layout_name: str = "Second Master Layout") -> Path:
    base = path.with_suffix(".base.pptx")
    prs = Presentation()
    prs.slide_width = Inches(13.333333)
    prs.slide_height = Inches(7.5)
    prs.save(base)
    parts = package_parts(base)
    master2 = parts["ppt/slideMasters/slideMaster1.xml"].decode("utf-8")
    start = master2.find("<p:sldLayoutIdLst>")
    end = master2.find("</p:sldLayoutIdLst>") + len("</p:sldLayoutIdLst>")
    master2 = (master2[:start]
               + '<p:sldLayoutIdLst><p:sldLayoutId id="2147484001" r:id="rIdM1"/></p:sldLayoutIdLst>'
               + master2[end:])
    layout2 = parts["ppt/slideLayouts/slideLayout1.xml"].decode("utf-8")
    layout2 = layout2.replace('name="Title Slide"', f'name="{second_layout_name}"', 1)
    layout2 = layout2.replace('name="Office Theme"', 'name="Second Master Theme"', 1)
    parts["ppt/slideMasters/slideMaster2.xml"] = master2.encode("utf-8")
    parts["ppt/slideMasters/_rels/slideMaster2.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rIdM1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout99.xml"/>'
        '<Relationship Id="rIdT" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
        '</Relationships>').encode("utf-8")
    parts["ppt/slideLayouts/slideLayout99.xml"] = layout2.encode("utf-8")
    parts["ppt/slideLayouts/_rels/slideLayout99.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster2.xml"/>'
        '</Relationships>').encode("utf-8")
    rels = parts["ppt/_rels/presentation.xml.rels"].decode("utf-8")
    rels = rels.replace(
        "</Relationships>",
        '<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster2.xml"/></Relationships>')
    parts["ppt/_rels/presentation.xml.rels"] = rels.encode("utf-8")
    presentation = parts["ppt/presentation.xml"].decode("utf-8")
    presentation = presentation.replace(
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>',
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/>'
        '<p:sldMasterId id="2147483901" r:id="rId99"/></p:sldMasterIdLst>', 1)
    parts["ppt/presentation.xml"] = presentation.encode("utf-8")
    content_types = parts["[Content_Types].xml"].decode("utf-8")
    content_types = content_types.replace(
        "</Types>",
        '<Override PartName="/ppt/slideMasters/slideMaster2.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
        '<Override PartName="/ppt/slideLayouts/slideLayout99.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
        "</Types>")
    parts["[Content_Types].xml"] = content_types.encode("utf-8")
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(parts):
            archive.writestr(name, parts[name])
    base.unlink()
    return path


class LayoutAndDropTests(unittest.TestCase):
    def setUp(self):
        workdir = os.environ.get("PAPER_PPT_TEST_WORKDIR")
        test_name = self.id().rsplit(".", 1)[-1]
        if workdir:
            self.root = Path(workdir) / "layout-drops" / test_name
            self.root.mkdir(parents=True, exist_ok=True)
            self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))
        else:
            temporary = tempfile.TemporaryDirectory()
            self.addCleanup(temporary.cleanup)
            self.root = Path(temporary.name)
        self.paper = self.root / "synthetic-paper.txt"
        self.paper.write_text(
            "Synthetic Paper\nSection 1: A bounded synthetic claim.\n"
            "Section 2: A synthetic supporting detail.\n", encoding="utf-8")
        self.image = self.root / "synthetic.png"
        self.image.write_bytes(png_bytes())
        self.template = self.root / "synthetic-template.pptx"
        presentation = Presentation()
        presentation.slide_width = Inches(13.333333)
        presentation.slide_height = Inches(7.5)
        presentation.slide_layouts[1].name = LAYOUT
        presentation.save(self.template)
        self.spec_path = self.root / "deck.json"
        self.output = self.root / "synthetic-deck.pptx"
        self.evidence = self.root / "synthetic-evidence.csv"
        self.build_report = self.root / "build-report.json"

    def slide(self, number, source_slide=None):
        value = {
            "id": f"s{number}", "number": number,
            "title": f"Synthetic slide {number}",
            "purpose": f"Exercise synthetic narrative step {number}",
            "claim": {"text": f"Synthetic bounded claim {number}", "source_refs": ["P1"]},
            "layout": LAYOUT, "source_refs": ["P1"],
            "bullets": [{"id": f"s{number}-b1", "text": f"Synthetic supporting detail {number}",
                         "source_refs": ["P2"]}],
            "figures": [],
            "citations": [{"text": "Synthetic Paper, Section 1", "source_refs": ["P1"]}],
            "notes": {"text": f"Transition and qualification for synthetic slide {number}.",
                      "source_refs": ["P2"]},
            "limitations": [{"text": "Synthetic fixture; not scientific evidence.", "source_refs": ["P1"]}],
            "seconds": 30,
        }
        if source_slide is not None:
            value["source_slide"] = source_slide
        return value

    def spec(self, slides=None, slide_count=2):
        return {
            "case_id": "synthetic-layout-drops-001",
            "sources": [{
                "id": "S1", "path": self.paper.name,
                "sha256": hashlib.sha256(self.paper.read_bytes()).hexdigest(),
                "locators": {
                    "P1": {"page": 1, "section": "Section 1", "excerpt": "A bounded synthetic claim."},
                    "P2": {"page": 1, "section": "Section 2", "excerpt": "A synthetic supporting detail."},
                },
            }],
            "paper": {"title": "Synthetic Paper", "citation": "Synthetic Paper. Synthetic fixture only.",
                      "source_refs": ["S1"]},
            "audience": {"background": "Synthetic test readers", "needs": "Exercise the deck interfaces"},
            "duration_minutes": 5, "slide_count": slide_count,
            "slides": slides if slides is not None else [self.slide(1), self.slide(2)],
            "references": [{"id": "R1", "full_citation": "Synthetic Paper. Synthetic fixture only.",
                            "source_refs": ["S1"]}],
            "uncertainties": [], "changes": [],
        }

    def write_spec(self, spec):
        self.spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        return spec

    def build_cli(self, spec, template=None, starting_deck=None, extra=()):
        self.write_spec(spec)
        args = [str(self.spec_path), "--output", str(self.output),
                "--evidence", str(self.evidence), "--build-report", str(self.build_report)]
        if template is not None:
            args += ["--template", str(template)]
        if starting_deck is not None:
            args += ["--starting-deck", str(starting_deck)]
        args += list(extra)
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            code = build_deck.main(args)
        return code, stdout.getvalue()

    def test_multi_master_inspect_global_index_and_build_by_name_or_index(self):
        template = make_multi_master_template(self.root / "multi-master.pptx")
        report = pptx_inspect.inspect_presentation(template)
        self.assertEqual(2, len(report["layout_catalog"]))
        masters = report["layout_catalog"]
        self.assertEqual(11, masters[0]["layout_count"])
        self.assertEqual(1, masters[1]["layout_count"])
        second = masters[1]["layouts"][0]
        self.assertEqual("Second Master Layout", second["name"])
        self.assertEqual(0, second["index"])
        self.assertEqual(11, second["global_index"])
        self.assertTrue(second["placeholders"])
        self.assertTrue(all("width_in" in item and "type" in item for item in second["placeholders"]))

        spec = self.spec(slides=[self.slide(1)], slide_count=1)
        spec["slides"][0]["layout"] = "Second Master Layout"
        code, stdout = self.build_cli(spec, template=template)
        self.assertEqual(0, code, stdout)
        built = Presentation(self.output)
        self.assertEqual("Second Master Layout", built.slides[0].slide_layout.name)
        self.assertTrue(built.slides[0].slide_layout.part.partname.endswith("slideLayout99.xml"))
        errors, _, _ = audit_pptx.audit(self.output, spec, self.root)
        self.assertEqual([], errors)

        index_spec = self.spec(slides=[self.slide(1)], slide_count=1)
        index_spec["slides"][0]["layout"] = second["global_index"]
        second_output = self.root / "by-index.pptx"
        self.output = second_output
        self.evidence = self.root / "by-index.csv"
        self.build_report = self.root / "by-index.json"
        code, stdout = self.build_cli(index_spec, template=template)
        self.assertEqual(0, code, stdout)
        self.assertEqual("Second Master Layout", Presentation(second_output).slides[0].slide_layout.name)
        errors, _, _ = audit_pptx.audit(second_output, index_spec, self.root)
        self.assertEqual([], errors)

        duplicate = make_multi_master_template(self.root / "duplicate-layout.pptx",
                                               second_layout_name="Title and Content")
        name_spec = self.spec(slides=[self.slide(1)], slide_count=1)
        name_spec["slides"][0]["layout"] = "Title and Content"
        self.write_spec(name_spec)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            build_deck.build(type("Args", (), {
                "spec": self.spec_path, "output": self.root / "dup.pptx", "template": duplicate,
                "starting_deck": None, "evidence": self.root / "dup.csv",
                "build_report": self.root / "dup.json"})())

    def test_explicit_dropped_source_slides_prune_orphans_and_keep_mapping(self):
        starting = self.root / "three-slide-start.pptx"
        source = Presentation(self.template)
        for number in (1, 2, 3):
            slide = source.slides.add_slide(source.slide_layouts[1])
            slide.shapes.title.text = f"Old synthetic title {number}"
            slide.notes_slide.notes_text_frame.text = f"Old synthetic note {number}."
            if number == 2:
                chart_data = ChartData()
                chart_data.categories = ["A", "B"]
                chart_data.add_series("Synthetic", (1, 2))
                slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2),
                                       Inches(4), Inches(3), chart_data)
                slide.shapes.add_picture(str(self.image), Inches(8), Inches(3), width=Inches(3))
        source.save(starting)
        source_hash = hashlib.sha256(starting.read_bytes()).hexdigest()
        spec = self.spec(slides=[self.slide(1, 1), self.slide(2, 3)], slide_count=2)
        spec["dropped_source_slides"] = [{
            "source_slide": 2, "reason": "Synthetic duplicate page dropped for the fixed two-slide limit"}]
        errors, _ = validate_deck.validate(spec, self.root, self.root)
        self.assertEqual([], errors)
        code, stdout = self.build_cli(spec, starting_deck=starting)
        self.assertEqual(0, code, stdout)
        self.assertEqual(source_hash, hashlib.sha256(starting.read_bytes()).hexdigest())
        report = json.loads(stdout)
        self.assertEqual("starting_deck", report["source_mode"])
        self.assertEqual([2], [item["source_slide"] for item in report["dropped_source_slides"]])
        self.assertEqual([1, 2], [item["output_slide"] for item in report["slides"]])
        self.assertEqual([1, 3], [item["slide"] for item in report["slides"]])
        built = Presentation(self.output)
        self.assertEqual(2, len(built.slides))
        self.assertEqual(["Synthetic slide 1", "Synthetic slide 2"],
                         [slide.shapes.title.text for slide in built.slides])
        self.assertEqual(["Transition and qualification for synthetic slide 1.",
                          "Transition and qualification for synthetic slide 2."],
                         [slide.notes_slide.notes_text_frame.text for slide in built.slides])
        parts = package_parts(self.output)
        self.assertFalse(any(name.startswith("ppt/charts/") for name in parts))
        self.assertFalse(any(name.startswith("ppt/embeddings/") for name in parts))
        self.assertFalse(any(name.startswith("ppt/media/") for name in parts))
        notes_parts = [name for name in parts if name.startswith("ppt/notesSlides/") and name.endswith(".xml")]
        self.assertEqual(2, len(notes_parts))
        self.assertFalse(any(b"Old synthetic note 2." in parts[name] for name in notes_parts))
        errors, warnings, metadata = audit_pptx.audit(self.output, spec, self.root)
        self.assertEqual([], errors)
        self.assertEqual([], warnings)
        self.assertEqual(2, metadata["slide_count"])
        with self.evidence.open(encoding="utf-8", newline="") as handle:
            claim_rows = {row["slide_id"]: row["slide_number"] for row in csv.DictReader(handle)
                          if row["element_type"] == "claim"}
        self.assertEqual({"s1": "1", "s2": "2"}, claim_rows)

        # Rebuilding the output again (source slides now 2) without drops is deterministic.
        second = self.root / "rebuilt.pptx"
        args = type("Args", (), {
            "spec": self.spec_path, "output": second, "template": None, "starting_deck": self.output,
            "evidence": self.root / "rebuilt.csv", "build_report": self.root / "rebuilt.json"})()
        rebuild_spec = copy.deepcopy(spec)
        rebuild_spec["dropped_source_slides"] = []
        # Two remaining source slides map directly to the two kept slides.
        rebuild_spec["slides"][0]["source_slide"] = 1
        rebuild_spec["slides"][1]["source_slide"] = 2
        self.write_spec(rebuild_spec)
        rebuild_report = build_deck.build(args)
        self.assertEqual(2, len(Presentation(second).slides))
        self.assertEqual([], rebuild_report["dropped_source_slides"])

    def test_dropped_source_slides_validation_and_builder_failures(self):
        base = self.spec(slides=[self.slide(1, 1), self.slide(2, 3)], slide_count=2)
        missing_reason = copy.deepcopy(base)
        missing_reason["dropped_source_slides"] = [{"source_slide": 2}]
        errors, _ = validate_deck.validate(missing_reason)
        self.assertTrue(any("reason" in error for error in errors), errors)
        overlap = copy.deepcopy(base)
        overlap["dropped_source_slides"] = [{"source_slide": 1, "reason": "Invalid overlap"}]
        errors, _ = validate_deck.validate(overlap)
        self.assertTrue(any("cannot also be adapted" in error for error in errors), errors)
        template_only = copy.deepcopy(self.spec())
        template_only["dropped_source_slides"] = [{"source_slide": 1, "reason": "Not an adaptation"}]
        errors, _ = validate_deck.validate(template_only)
        self.assertTrue(any("only valid when" in error for error in errors), errors)

        starting = self.root / "three-slide-start.pptx"
        deck = Presentation(self.template)
        for _ in range(3):
            deck.slides.add_slide(deck.slide_layouts[1])
        deck.save(starting)
        gap = copy.deepcopy(base)
        gap["dropped_source_slides"] = [{"source_slide": 2, "reason": "Drops middle slide"}]
        # Mapped sources 1 and 3 + dropped 2 covers all; remove one mapped source to create a gap.
        gap["slides"] = [self.slide(1, 1)]
        gap["slide_count"] = 1
        code, _ = self.build_cli(gap, starting_deck=starting)
        self.assertEqual(2, code)
        self.assertFalse(self.output.exists())

        no_drop = self.spec(slides=[self.slide(1, 1), self.slide(2, 2)], slide_count=2)
        code, _ = self.build_cli(no_drop, starting_deck=starting)
        self.assertEqual(2, code)
        self.assertFalse(self.output.exists())

        template_with_drop = copy.deepcopy(base)
        template_with_drop["slides"] = [self.slide(1, 1), self.slide(2, 2)]
        template_with_drop["dropped_source_slides"] = [{"source_slide": 3, "reason": "Invalid for template"}]
        errors, _ = validate_deck.validate(template_with_drop, self.root, self.root)
        self.assertEqual([], errors)
        self.write_spec(template_with_drop)
        with self.assertRaisesRegex(ValueError, "only valid with --starting-deck"):
            build_deck.build(type("Args", (), {
                "spec": self.spec_path, "output": self.output, "template": self.template,
                "starting_deck": None, "evidence": self.evidence, "build_report": self.build_report})())

    def test_starting_deck_without_notes_gets_native_notes_and_preserves_other_shapes(self):
        starting = self.root / "no-notes-start.pptx"
        source = Presentation(self.template)
        slide = source.slides.add_slide(source.slide_layouts[1])
        slide.shapes.title.text = "Old title without notes"
        sentinel = slide.shapes.add_textbox(Inches(1), Inches(5.5), Inches(4), Inches(0.5))
        sentinel.name = "Preserved synthetic shape"
        sentinel.text_frame.text = "Preserved synthetic object"
        source.save(starting)
        spec = self.spec(slides=[self.slide(1, 1)], slide_count=1)
        code, stdout = self.build_cli(spec, starting_deck=starting)
        self.assertEqual(0, code, stdout)
        built = Presentation(self.output)
        self.assertTrue(built.slides[0].has_notes_slide)
        self.assertEqual("Transition and qualification for synthetic slide 1.",
                         built.slides[0].notes_slide.notes_text_frame.text)
        self.assertIn("Preserved synthetic shape", {shape.name for shape in built.slides[0].shapes})
        errors, _, _ = audit_pptx.audit(self.output, spec, self.root)
        self.assertEqual([], errors)


if __name__ == "__main__":
    unittest.main(verbosity=2)
