#!/usr/bin/env python3
"""Synthetic real-PPTX success/failure tests for the executable engine.

These tests generate their own decks and bitmap. They are not official cases,
prepared answers, render checks, or evidence of presentation/scientific quality.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.chart.data import ChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Inches

ROOT = Path(__file__).resolve().parents[1]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


engine = load("synthetic_pptx_engine", ROOT / "scripts" / "pptx_engine.py")
audit = load("synthetic_engine_audit", ROOT / "scripts" / "pptx_audit.py")
specialized = load("synthetic_engine_specialized", ROOT / "scripts" / "specialized_check.py")


def put_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def package_parts(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}


def rewrite_package(path: Path, replacements: dict[str, bytes]) -> None:
    parts = package_parts(path)
    parts.update(replacements)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(parts):
            archive.writestr(name, parts[name])


class EngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="synthetic-pptx-engine-")
        self.dir = Path(self.temp.name)
        self.image = self.dir / "wide.png"
        Image.new("RGB", (400, 200), (30, 90, 160)).save(self.image)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def paths(self, stem: str) -> dict[str, str]:
        return {"--output": str(self.dir / f"{stem}.pptx"),
                "--change-log": str(self.dir / f"{stem}-changes.json"),
                "--audit": str(self.dir / f"{stem}-audit.json")}

    def make_source(self, name: str = "source.pptx", notes: bool = True) -> Path:
        path = self.dir / name
        prs = Presentation()
        prs.slide_width = Inches(13.333333)
        prs.slide_height = Inches(7.5)
        slide1 = prs.slides.add_slide(prs.slide_layouts[1])
        slide1.shapes.title.text = "Original synthetic title"
        slide1.placeholders[1].text = "Original synthetic body"
        slide1.shapes.add_picture(str(self.image), Inches(8), Inches(3), width=Inches(4))
        slide2 = prs.slides.add_slide(prs.slide_layouts[1])
        slide2.shapes.title.text = "Unaffected chart slide"
        slide2.placeholders[1].text = "Preserve this slide"
        chart_data = ChartData()
        chart_data.categories = ["A", "B"]
        chart_data.add_series("Synthetic", (1, 2))
        slide2.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2),
                                Inches(5), Inches(3), chart_data)
        for index, slide in enumerate(prs.slides, 1):
            if notes:
                slide.notes_slide.notes_text_frame.text = f"Original note {index}"
        prs.save(path)
        return path

    def make_target(self) -> Path:
        path = self.dir / "target.pptx"
        prs = Presentation()
        prs.slide_width = Inches(13.333333)
        prs.slide_height = Inches(7.5)
        prs.slide_layouts[1].name = "Synthetic Target Content"
        sample = prs.slides.add_slide(prs.slide_layouts[1])
        sample.shapes.title.text = "Template sample is not copied"
        prs.save(path)
        parts = package_parts(path)
        theme = parts["ppt/theme/theme1.xml"]
        theme = theme.replace(b'name="Office Theme"', b'name="Synthetic Target Theme"', 1)
        rewrite_package(path, {"ppt/theme/theme1.xml": theme})
        return path

    def test_build_real_editable_deck_notes_and_proportional_image(self) -> None:
        plan = self.dir / "build.json"
        put_json(plan, {"slides": [
            {"layout": 1, "title": "Synthetic supported claim", "body": ["Evidence one", "Evidence two"],
             "body_box_inches": [0.7, 1.5, 5.8, 4.5],
             "images": [{"path": str(self.image), "box_inches": [7, 2, 5, 4],
                         "alt_text": "Synthetic wide bitmap; no scientific data"}],
             "notes": "Synthetic speaker note", "evidence_ids": ["synthetic-c01"]},
            {"layout": 1, "title": "Second page", "body": ["Second body"], "notes": "Second note"}
        ]})
        first = self.paths("built-one")
        args = ["build", "--plan", str(plan)] + [item for pair in first.items() for item in pair] + ["--require-notes"]
        self.assertEqual(engine.main(args), 0)
        prs = Presentation(first["--output"])
        self.assertEqual(len(prs.slides), 2)
        self.assertEqual(prs.slides[0].slide_layout.name, "Title and Content")
        self.assertEqual(prs.slides[0].notes_slide.notes_text_frame.text, "Synthetic speaker note")
        picture = next(s for s in prs.slides[0].shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE)
        self.assertAlmostEqual(picture.width / picture.height, 2.0, places=3)
        self.assertEqual(picture._element.nvPicPr.cNvPr.get("descr"),
                         "Synthetic wide bitmap; no scientific data")
        self.assertTrue(audit.audit_pptx(first["--output"], require_notes=True)["ok"])
        second = self.paths("built-two")
        args2 = ["build", "--plan", str(plan)] + [item for pair in second.items() for item in pair] + ["--require-notes"]
        self.assertEqual(engine.main(args2), 0)
        self.assertEqual(Path(first["--output"]).read_bytes(), Path(second["--output"]).read_bytes())

    def test_build_overflow_failure_is_transactional(self) -> None:
        plan = self.dir / "overflow-build.json"
        put_json(plan, {"slides": [{"layout": 1, "title": "Overflow test",
            "body": ["A very long synthetic evidence statement " * 120],
            "body_fit": {"max_pt": 28, "min_pt": 28, "on_overflow": "fail"}, "notes": "note"}]})
        output = self.paths("overflow-build")
        code = engine.main(["build", "--plan", str(plan)] + [x for pair in output.items() for x in pair])
        self.assertEqual(code, 2)
        self.assertFalse(Path(output["--output"]).exists())
        self.assertEqual(json.loads(Path(output["--change-log"]).read_text(encoding="utf-8"))["status"], "failed")

    def test_local_edit_preserves_unaffected_real_ooxml_parts(self) -> None:
        source = self.make_source()
        source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        operations = self.dir / "edit.json"
        put_json(operations, {"operations": [
            {"op": "replace_text", "slide": 1, "shape": "Title 1", "text": "Locally revised title"},
            {"op": "set_notes", "slide": 1, "text": "Revised embedded note"},
            {"op": "add_image", "slide": 1, "path": str(self.image), "box_inches": [1, 4, 3, 2], "name": "Added synthetic figure"}
        ]})
        output = self.paths("edited")
        self.assertEqual(engine.main(["edit", "--source", str(source), "--operations", str(operations)] +
                                     [x for pair in output.items() for x in pair] + ["--require-notes"]), 0)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), source_hash)
        before, after = package_parts(source), package_parts(output["--output"])
        self.assertEqual(before["ppt/slides/slide2.xml"], after["ppt/slides/slide2.xml"])
        self.assertEqual(before["ppt/charts/chart1.xml"], after["ppt/charts/chart1.xml"])
        for name in before:
            if name.startswith(("ppt/slideLayouts/", "ppt/slideMasters/", "ppt/theme/")):
                self.assertEqual(before[name], after[name], name)
        prs = Presentation(output["--output"])
        self.assertEqual(prs.slides[0].shapes.title.text, "Locally revised title")
        self.assertEqual(prs.slides[0].notes_slide.notes_text_frame.text, "Revised embedded note")
        self.assertEqual(prs.slides[1].shapes.title.text, "Unaffected chart slide")
        record = json.loads(Path(output["--change-log"]).read_text(encoding="utf-8"))
        self.assertGreater(record["preservation"]["unchanged_common_part_count"], 10)

    def test_edit_creates_missing_notes_and_rejects_missing_shape(self) -> None:
        source = self.make_source("without-notes.pptx", notes=False)
        operations = self.dir / "notes-edit.json"
        put_json(operations, {"operations": [{"op": "set_notes", "slide": 1, "text": "Newly embedded note"}]})
        output = self.paths("notes-added")
        self.assertEqual(engine.main(["edit", "--source", str(source), "--operations", str(operations)] +
                                     [x for pair in output.items() for x in pair]), 0)
        self.assertEqual(Presentation(output["--output"]).slides[0].notes_slide.notes_text_frame.text, "Newly embedded note")
        bad_ops = self.dir / "bad-edit.json"
        put_json(bad_ops, {"operations": [{"op": "replace_text", "slide": 1, "shape": "Not present", "text": "x"}]})
        bad = self.paths("bad-edit")
        self.assertEqual(engine.main(["edit", "--source", str(source), "--operations", str(bad_ops)] +
                                     [x for pair in bad.items() for x in pair]), 2)
        self.assertFalse(Path(bad["--output"]).exists())

    def test_adaptation_uses_actual_target_layout_and_preserves_chart(self) -> None:
        source, target = self.make_source(), self.make_target()
        plan = self.dir / "adapt.json"
        put_json(plan, {"default_layout": "Synthetic Target Content", "resize_geometry": False,
            "slides": [{"slide": 1, "placeholders": [
                {"shape": "Title 1", "placeholder": "title"},
                {"shape": "Content Placeholder 2", "placeholder": "body:1", "clear_formatting": True}],
                "images": [{"shape": "Picture 3", "box_inches": [7, 2, 5, 4]}],
                "fit_text": [{"shape": "Content Placeholder 2", "max_pt": 20, "min_pt": 16}],
                "notes": "Adapted note"}]})
        output = self.paths("adapted")
        template_map = self.dir / "template-map.json"
        deviations = self.dir / "deviations.json"
        code = engine.main(["adapt", "--source", str(source), "--template", str(target), "--plan", str(plan),
            "--template-map", str(template_map), "--deviations", str(deviations)] +
            [x for pair in output.items() for x in pair] + ["--require-notes"])
        self.assertEqual(code, 0)
        prs = Presentation(output["--output"])
        self.assertEqual(len(prs.slides), 2)
        self.assertTrue(all(s.slide_layout.name == "Synthetic Target Content" for s in prs.slides))
        self.assertEqual(prs.slides[0].notes_slide.notes_text_frame.text, "Adapted note")
        before, after = package_parts(source), package_parts(output["--output"])
        self.assertEqual(before["ppt/charts/chart1.xml"], after["ppt/charts/chart1.xml"])
        self.assertEqual(before["ppt/slides/slide2.xml"], after["ppt/slides/slide2.xml"])
        target_theme = package_parts(target)["ppt/theme/theme1.xml"]
        self.assertTrue(any(data == target_theme for name, data in after.items()
                            if name.startswith("ppt/theme/") and name.endswith(".xml")))
        mapping = json.loads(template_map.read_text(encoding="utf-8"))
        self.assertEqual(len(mapping["slides"]), 2)
        self.assertTrue(all(x["target_layout"] and x["target_master"] for x in mapping["slides"]))
        deviation_data = json.loads(deviations.read_text(encoding="utf-8"))
        deviation_report = specialized.validate_specialized(deviations, slide_count=2)
        self.assertTrue(deviation_report["ok"], deviation_report)
        self.assertTrue(all(x["status"] == "uninspected" for x in deviation_data["slides"]))

    def test_adaptation_deterministic_and_unknown_layout_failure(self) -> None:
        source, target = self.make_source(), self.make_target()
        plan = self.dir / "repeat-adapt.json"
        put_json(plan, {"default_layout": "Synthetic Target Content", "resize_geometry": False})
        one, two = self.paths("adapt-repeat-one"), self.paths("adapt-repeat-two")
        for output in (one, two):
            self.assertEqual(engine.main(["adapt", "--source", str(source), "--template", str(target),
                "--plan", str(plan)] + [x for pair in output.items() for x in pair]), 0)
        self.assertEqual(Path(one["--output"]).read_bytes(), Path(two["--output"]).read_bytes())
        put_json(plan, {"default_layout": "No Such Layout"})
        bad = self.paths("adapt-bad")
        self.assertEqual(engine.main(["adapt", "--source", str(source), "--template", str(target),
            "--plan", str(plan)] + [x for pair in bad.items() for x in pair]), 2)
        self.assertFalse(Path(bad["--output"]).exists())
    def test_template_sample_slides_require_explicit_logged_removal(self) -> None:
        target = self.make_target()
        plan = self.dir / "template-with-samples.json"
        put_json(plan, {"template": str(target), "slides": [
            {"layout": "Synthetic Target Content", "title": "New synthetic page", "notes": "note"}]})
        blocked = self.paths("template-blocked")
        self.assertEqual(engine.main(["build", "--plan", str(plan)] +
                                     [x for pair in blocked.items() for x in pair]), 2)
        self.assertFalse(Path(blocked["--output"]).exists())
        put_json(plan, {"template": str(target), "remove_template_slides": "yes",
            "template_slide_reason": "Invalid non-boolean synthetic flag",
            "slides": [{"layout": "Synthetic Target Content", "title": "Blocked", "notes": "note"}]})
        invalid_flag = self.paths("invalid-template-flag")
        self.assertEqual(engine.main(["build", "--plan", str(plan)] +
                                     [x for pair in invalid_flag.items() for x in pair]), 2)
        self.assertFalse(Path(invalid_flag["--output"]).exists())
        put_json(plan, {"template": str(target), "remove_template_slides": True,
            "template_slide_reason": "Synthetic sample slide was inspected and is not source content",
            "slides": [{"layout": "Synthetic Target Content", "title": "New synthetic page", "notes": "note"}]})
        allowed = self.paths("template-allowed")
        self.assertEqual(engine.main(["build", "--plan", str(plan)] +
                                     [x for pair in allowed.items() for x in pair]), 0)
        record = json.loads(Path(allowed["--change-log"]).read_text(encoding="utf-8"))
        self.assertEqual(record["changes"][0]["operation"], "remove_template_slides")
        self.assertEqual(record["changes"][0]["count"], 1)

    def test_cross_aspect_adaptation_preserves_unlisted_picture_ratio(self) -> None:
        source, target = self.make_source(), self.make_target()
        source_prs = Presentation(source)
        group = source_prs.slides[0].shapes.add_group_shape()
        grouped_picture = group.shapes.add_picture(str(self.image), Inches(1), Inches(5), width=Inches(4))
        grouped_picture.name = "Unlisted grouped synthetic picture"
        source_prs.save(source)
        target_prs = Presentation(target)
        target_prs.slide_height = Inches(10)  # Synthetic 4:3 target, unlike 16:9 source.
        target_prs.save(target)
        plan = self.dir / "cross-aspect.json"
        put_json(plan, {"default_layout": "Synthetic Target Content", "resize_geometry": True})
        output = self.paths("cross-aspect")
        self.assertEqual(engine.main(["adapt", "--source", str(source), "--template", str(target),
            "--plan", str(plan)] + [x for pair in output.items() for x in pair]), 0)
        prs = Presentation(output["--output"])
        picture = next(s for s in prs.slides[0].shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE)
        self.assertAlmostEqual(picture.width / picture.height, 2.0, places=3)
        group = next(s for s in prs.slides[0].shapes if s.shape_type == MSO_SHAPE_TYPE.GROUP)
        self.assertAlmostEqual(group.width / group.height, 2.0, places=3)
        nested = next(s for s in group.shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE)
        self.assertAlmostEqual(nested.width / nested.height, 2.0, places=3)
        self.assertAlmostEqual(prs.slide_width / prs.slide_height, 4 / 3, places=3)

    def test_direct_image_duplicate_name_failure_and_alt_text_success(self) -> None:
        source = self.make_source()
        operations = self.dir / "duplicate-image.json"
        put_json(operations, {"operations": [{"op": "add_image", "slide": 1,
            "path": str(self.image), "box_inches": [1, 4, 3, 2], "name": "Title 1"}]})
        bad = self.paths("duplicate-image")
        self.assertEqual(engine.main(["edit", "--source", str(source), "--operations", str(operations)] +
                                     [x for pair in bad.items() for x in pair]), 2)
        self.assertFalse(Path(bad["--output"]).exists())
        put_json(operations, {"operations": [{"op": "add_image", "slide": 1,
            "path": str(self.image), "box_inches": [1, 4, 3, 2], "name": "Accessible synthetic figure",
            "alt_text": "Synthetic blue rectangle; no scientific data"}]})
        good = self.paths("accessible-image")
        self.assertEqual(engine.main(["edit", "--source", str(source), "--operations", str(operations)] +
                                     [x for pair in good.items() for x in pair]), 0)
        prs = Presentation(good["--output"])
        picture = next(s for s in prs.slides[0].shapes if s.name == "Accessible synthetic figure")
        self.assertEqual(picture._element.nvPicPr.cNvPr.get("descr"),
                         "Synthetic blue rectangle; no scientific data")
        operations_data = json.loads(operations.read_text(encoding="utf-8"))
        operations_data["operations"][0]["alt_text"] = None
        put_json(operations, operations_data)
        invalid_alt = self.paths("invalid-alt")
        self.assertEqual(engine.main(["edit", "--source", str(source), "--operations", str(operations)] +
                                     [x for pair in invalid_alt.items() for x in pair]), 2)
        self.assertFalse(Path(invalid_alt["--output"]).exists())

    def test_add_textbox_over_image_only_slide_is_editable_and_preserved(self) -> None:
        source = self.dir / "image-only.pptx"
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        slide.shapes.add_picture(str(self.image), 0, 0, width=prs.slide_width, height=prs.slide_height)
        prs.save(source)
        operations = self.dir / "add-textbox.json"
        put_json(operations, {"operations": [
            {"op": "add_textbox", "slide": 1, "box_inches": [1, 1, 5, 1.5],
             "text": "Editable synthetic overlay", "font_pt": 20, "bold": True,
             "name": "Editable overlay", "alt_text": "Synthetic overlay over image-only slide"},
            {"op": "set_notes", "slide": 1, "text": "Synthetic note for an image-only slide"},
        ]})
        good = self.paths("image-only-edited")
        self.assertEqual(engine.main(["edit", "--source", str(source), "--operations", str(operations)] +
                                     [x for pair in good.items() for x in pair] + ["--require-notes"]), 0)
        edited = Presentation(good["--output"])
        overlay = next(shape for shape in edited.slides[0].shapes if shape.name == "Editable overlay")
        self.assertEqual(overlay.text_frame.text, "Editable synthetic overlay")
        self.assertEqual(overlay._element.nvSpPr.cNvPr.get("descr"),
                         "Synthetic overlay over image-only slide")
        self.assertTrue(any(shape.shape_type == MSO_SHAPE_TYPE.PICTURE for shape in edited.slides[0].shapes))
        self.assertEqual(edited.slides[0].notes_slide.notes_text_frame.text,
                         "Synthetic note for an image-only slide")
        self.assertTrue(audit.audit_pptx(good["--output"], require_notes=True)["ok"])
        put_json(operations, {"operations": [
            {"op": "add_textbox", "slide": 1, "box_inches": [1, 1, 5, 1.5],
             "text": "Duplicate name", "name": "Editable overlay"}]})
        bad = self.paths("image-only-duplicate")
        self.assertEqual(engine.main(["edit", "--source", str(good["--output"]),
                                     "--operations", str(operations)] +
                                     [x for pair in bad.items() for x in pair]), 2)
        self.assertFalse(Path(bad["--output"]).exists())

    def test_engine_rejects_duplicate_json_and_negative_layout(self) -> None:
        plan = self.dir / "duplicate-json.json"
        plan.write_text('{"slides": [], "slides": []}', encoding="utf-8")
        bad_json = self.paths("duplicate-json")
        self.assertEqual(engine.main(["build", "--plan", str(plan)] +
                                     [x for pair in bad_json.items() for x in pair]), 2)
        put_json(plan, {"slides": [{"layout": -1, "title": "bad synthetic index"}]})
        negative = self.paths("negative-layout")
        self.assertEqual(engine.main(["build", "--plan", str(plan)] +
                                     [x for pair in negative.items() for x in pair]), 2)
        self.assertFalse(Path(negative["--output"]).exists())
        duplicate_package = self.make_source(name="duplicate-package.pptx")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(duplicate_package, "a") as archive:
                archive.writestr("ppt/presentation.xml", archive.read("ppt/presentation.xml"))
        with self.assertRaisesRegex(engine.EngineError, "Duplicate ZIP member"):
            engine.Package.load(duplicate_package)


if __name__ == "__main__":
    unittest.main(verbosity=2)
