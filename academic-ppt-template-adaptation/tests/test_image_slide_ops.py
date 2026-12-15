#!/usr/bin/env python3
"""Synthetic real-PPTX tests for replace_image, delete_slide, and adapt drop_slides."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import tempfile
import unittest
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


engine = load("synthetic_image_ops_engine", ROOT / "scripts" / "pptx_engine.py")
audit = load("synthetic_image_ops_audit", ROOT / "scripts" / "pptx_audit.py")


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


class ImageAndSlideOperationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="synthetic-image-ops-")
        self.dir = Path(self.temp.name)
        self.wide = self.dir / "wide.png"
        self.tall = self.dir / "tall.png"
        self.small_jpg = self.dir / "small.jpg"
        Image.new("RGB", (400, 200), (30, 90, 160)).save(self.wide)
        Image.new("RGB", (200, 400), (190, 80, 40)).save(self.tall)
        Image.new("RGB", (320, 160), (60, 160, 90)).save(self.small_jpg, format="JPEG")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def paths(self, stem: str) -> dict[str, str]:
        return {"--output": str(self.dir / f"{stem}.pptx"),
                "--change-log": str(self.dir / f"{stem}-changes.json"),
                "--audit": str(self.dir / f"{stem}-audit.json")}

    def make_deck(self, name: str = "source.pptx", shared_media: bool = False) -> Path:
        path = self.dir / name
        prs = Presentation()
        prs.slide_width = Inches(13.333333)
        prs.slide_height = Inches(7.5)
        slide1 = prs.slides.add_slide(prs.slide_layouts[1])
        slide1.shapes.title.text = "Synthetic slide one"
        slide1.placeholders[1].text = "Synthetic body one"
        picture = slide1.shapes.add_picture(str(self.wide), Inches(8), Inches(3), width=Inches(4))
        picture.name = "Figure One"
        picture._element.nvPicPr.cNvPr.set("descr", "Original synthetic figure one alt text")
        slide1.notes_slide.notes_text_frame.text = "Synthetic note one."
        slide2 = prs.slides.add_slide(prs.slide_layouts[1])
        slide2.shapes.title.text = "Synthetic slide two"
        slide2.placeholders[1].text = "Synthetic body two"
        chart_data = ChartData()
        chart_data.categories = ["A", "B"]
        chart_data.add_series("Synthetic", (1, 2))
        slide2.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2),
                                Inches(5), Inches(3), chart_data)
        if shared_media:
            unique = slide2.shapes.add_picture(str(self.small_jpg), Inches(8), Inches(3), width=Inches(3))
            unique.name = "Figure Two"
            unique._element.nvPicPr.cNvPr.set("descr", "Unique synthetic figure two")
        slide2.notes_slide.notes_text_frame.text = "Synthetic note two."
        slide3 = prs.slides.add_slide(prs.slide_layouts[1])
        slide3.shapes.title.text = "Synthetic slide three"
        slide3.placeholders[1].text = "Synthetic body three"
        third = slide3.shapes.add_picture(str(self.wide if shared_media else self.small_jpg),
                                          Inches(8), Inches(3), width=Inches(4))
        third.name = "Figure Three"
        third._element.nvPicPr.cNvPr.set("descr", "Original synthetic figure three")
        slide3.notes_slide.notes_text_frame.text = "Synthetic note three."
        prs.save(path)
        return path

    def make_target(self) -> Path:
        path = self.dir / "target.pptx"
        prs = Presentation()
        prs.slide_width = Inches(13.333333)
        prs.slide_height = Inches(7.5)
        prs.slide_layouts[1].name = "Synthetic Target Content"
        prs.save(path)
        return path

    def test_replace_image_contain_preserves_identity_notes_and_package(self) -> None:
        source = self.make_deck()
        source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        before_parts = package_parts(source)
        before_prs = Presentation(source)
        original = next(shape for shape in before_prs.slides[0].shapes if shape.name == "Figure One")
        original_id = original.shape_id
        original_box = [int(original.left), int(original.top), int(original.width), int(original.height)]
        self.assertAlmostEqual(2.0, original.width / original.height, places=3)

        operations = self.dir / "replace.json"
        put_json(operations, {"operations": [{
            "op": "replace_image", "slide": 1, "shape": "Figure One", "path": str(self.tall),
            "reason": "Synthetic taller replacement", "source_ids": ["F1"]}]})
        output = self.paths("replaced")
        self.assertEqual(engine.main(["edit", "--source", str(source),
                                      "--operations", str(operations)] +
                                     [x for pair in output.items() for x in pair] + ["--require-notes"]), 0)
        self.assertEqual(source_hash, hashlib.sha256(source.read_bytes()).hexdigest())
        after_parts = package_parts(output["--output"])
        self.assertEqual(before_parts["ppt/slides/slide2.xml"], after_parts["ppt/slides/slide2.xml"])
        self.assertEqual(before_parts["ppt/slides/slide3.xml"], after_parts["ppt/slides/slide3.xml"])
        for name in before_parts:
            if name.startswith(("ppt/slideLayouts/", "ppt/slideMasters/", "ppt/theme/", "ppt/charts/")):
                self.assertEqual(before_parts[name], after_parts[name], name)

        prs = Presentation(output["--output"])
        self.assertEqual(3, len(prs.slides))
        shape = next(item for item in prs.slides[0].shapes if item.name == "Figure One")
        self.assertEqual(original_id, shape.shape_id)
        self.assertEqual("Original synthetic figure one alt text",
                         shape._element.nvPicPr.cNvPr.get("descr"))
        self.assertEqual("Synthetic slide one", prs.slides[0].shapes.title.text)
        self.assertEqual("Synthetic body one", prs.slides[0].placeholders[1].text)
        self.assertEqual("Synthetic note one.", prs.slides[0].notes_slide.notes_text_frame.text)
        self.assertEqual("Synthetic note two.", prs.slides[1].notes_slide.notes_text_frame.text)
        self.assertEqual("Synthetic note three.", prs.slides[2].notes_slide.notes_text_frame.text)
        self.assertAlmostEqual(0.5, shape.width / shape.height, places=3)
        self.assertGreaterEqual(int(shape.left), original_box[0])
        self.assertGreaterEqual(int(shape.top), original_box[1])
        self.assertLessEqual(int(shape.left) + int(shape.width), original_box[0] + original_box[2])
        self.assertLessEqual(int(shape.top) + int(shape.height), original_box[1] + original_box[3])
        # Tall image fills the 2-inch container height and is horizontally centered.
        self.assertAlmostEqual(2.0, shape.height / 914400, places=2)
        self.assertAlmostEqual(1.0, shape.width / 914400, places=2)
        self.assertAlmostEqual(9.5, shape.left / 914400, places=2)

        new_hash = hashlib.sha256(self.tall.read_bytes()).hexdigest()
        old_hash = hashlib.sha256(self.wide.read_bytes()).hexdigest()
        media_parts = {name: data for name, data in after_parts.items() if name.startswith("ppt/media/")}
        self.assertIn(new_hash, {hashlib.sha256(data).hexdigest() for data in media_parts.values()})
        self.assertNotIn(old_hash, {hashlib.sha256(data).hexdigest() for data in media_parts.values()})
        report = audit.audit_pptx(output["--output"], require_notes=True)
        self.assertTrue(report["ok"], report["errors"])
        record = json.loads(Path(output["--change-log"]).read_text(encoding="utf-8"))
        change = record["changes"][0]
        self.assertEqual("replace_image", change["op"])
        self.assertEqual("Figure One", change["shape_name"])
        self.assertEqual(original_id, change["shape_id"])
        self.assertEqual(old_hash, change["old_media_sha256"])
        self.assertEqual(new_hash, change["image_sha256"])
        self.assertEqual(original_box, change["old_box_emu"])
        self.assertEqual("original_shape", change["container_source"])
        self.assertEqual("contain", change["fit"])
        self.assertEqual("none", change["crop"])
        self.assertEqual("Original synthetic figure one alt text", change["alt_text"])
        self.assertTrue(change["alt_text_preserved"])
        self.assertEqual(200 * 400, change["new_pixel_size"][0] * change["new_pixel_size"][1])
        self.assertTrue(change["old_media_removed"])
        self.assertFalse(change["old_media_shared"])
        self.assertTrue(change["old_relationship_removed"])
        self.assertIn(change["media_part"], record["preservation"]["added_parts"])
        self.assertIn(change["old_media_part"], record["preservation"]["removed_parts"])

    def test_replace_image_jpeg_content_type_and_explicit_box(self) -> None:
        source = self.make_deck()
        operations = self.dir / "replace-jpeg.json"
        put_json(operations, {"operations": [{
            "op": "replace_image", "slide": 1, "shape": "Figure One", "path": str(self.small_jpg),
            "box_inches": [1, 1, 3, 1]}]})
        output = self.paths("replaced-jpeg")
        self.assertEqual(engine.main(["edit", "--source", str(source),
                                      "--operations", str(operations)] +
                                     [x for pair in output.items() for x in pair]), 0)
        parts = package_parts(output["--output"])
        content_types = parts["[Content_Types].xml"].decode("utf-8")
        self.assertIn('Extension="jpg"', content_types)
        self.assertIn("image/jpeg", content_types)
        prs = Presentation(output["--output"])
        shape = next(item for item in prs.slides[0].shapes if item.name == "Figure One")
        self.assertAlmostEqual(2.0, shape.width / shape.height, places=3)
        self.assertAlmostEqual(1.5, shape.left / 914400, places=2)
        self.assertAlmostEqual(1.0, shape.top / 914400, places=2)
        self.assertAlmostEqual(2.0, shape.width / 914400, places=2)
        self.assertAlmostEqual(1.0, shape.height / 914400, places=2)
        record = json.loads(Path(output["--change-log"]).read_text(encoding="utf-8"))
        change = record["changes"][0]
        self.assertEqual("box_inches", change["container_source"])
        self.assertEqual([914400, 914400, 2743200, 914400], change["container_emu"])
        self.assertTrue(change["media_part"].endswith(".jpg"))
        self.assertTrue(audit.audit_pptx(output["--output"])["ok"])

    def test_replace_image_shared_media_retains_other_picture(self) -> None:
        source = self.make_deck("shared.pptx", shared_media=True)
        source_parts = package_parts(source)
        old_media = [name for name, data in source_parts.items()
                     if name.startswith("ppt/media/") and data == self.wide.read_bytes()]
        self.assertTrue(old_media)
        operations = self.dir / "replace-shared.json"
        put_json(operations, {"operations": [{
            "op": "replace_image", "slide": 1, "shape": "Figure One", "path": str(self.tall)}]})
        output = self.paths("replaced-shared")
        self.assertEqual(engine.main(["edit", "--source", str(source),
                                      "--operations", str(operations)] +
                                     [x for pair in output.items() for x in pair]), 0)
        parts = package_parts(output["--output"])
        for part in old_media:
            self.assertIn(part, parts)
            self.assertEqual(self.wide.read_bytes(), parts[part])
        self.assertEqual(source_parts["ppt/slides/slide2.xml"], parts["ppt/slides/slide2.xml"])
        prs = Presentation(output["--output"])
        slide1_pic = next(shape for shape in prs.slides[0].shapes if shape.name == "Figure One")
        slide2_pic = next(shape for shape in prs.slides[1].shapes if shape.name == "Figure Two")
        self.assertAlmostEqual(0.5, slide1_pic.width / slide1_pic.height, places=3)
        self.assertAlmostEqual(2.0, slide2_pic.width / slide2_pic.height, places=3)
        record = json.loads(Path(output["--change-log"]).read_text(encoding="utf-8"))
        change = record["changes"][0]
        self.assertTrue(change["old_media_shared"])
        self.assertFalse(change["old_media_removed"])
        self.assertTrue(audit.audit_pptx(output["--output"], require_notes=True)["ok"])

    def test_replace_image_failure_paths_are_transactional(self) -> None:
        source = self.make_deck()
        source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        cases = [
            ("missing-file", [{"op": "replace_image", "slide": 1, "shape": "Figure One",
                               "path": str(self.dir / "absent.png")}], "Image does not exist"),
            ("non-picture", [{"op": "replace_image", "slide": 1, "shape": "Title 1",
                              "path": str(self.tall)}], "not a p:pic picture"),
            ("unsupported-fit", [{"op": "replace_image", "slide": 1, "shape": "Figure One",
                                  "path": str(self.tall), "fit": "fill"}], "fit='contain'"),
            ("non-finite-box", [{"op": "replace_image", "slide": 1, "shape": "Figure One",
                                 "path": str(self.tall), "box_inches": [1, 1, "NaN", 2]}], "finite"),
            ("missing-selector", [{"op": "replace_image", "slide": 1,
                                   "path": str(self.tall)}], "shape"),
        ]
        for stem, operations, message in cases:
            with self.subTest(stem=stem):
                op_path = self.dir / f"{stem}.json"
                put_json(op_path, {"operations": operations})
                output = self.paths(stem)
                self.assertEqual(engine.main(["edit", "--source", str(source),
                                              "--operations", str(op_path)] +
                                             [x for pair in output.items() for x in pair]), 2)
                self.assertFalse(Path(output["--output"]).exists())
                failure = json.loads(Path(output["--change-log"]).read_text(encoding="utf-8"))
                self.assertEqual("failed", failure["status"])
                self.assertIn(message, failure["error"])
                self.assertEqual(source_hash, hashlib.sha256(source.read_bytes()).hexdigest())

        # Stable numeric ID works even when two pictures share an ambiguous name.
        ambiguous = self.make_deck("ambiguous.pptx")
        prs = Presentation(ambiguous)
        pictures = [shape for shape in prs.slides[0].shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE]
        first = pictures[0]
        second = prs.slides[0].shapes.add_picture(str(self.wide), Inches(1), Inches(1), width=Inches(2))
        first.name = "Duplicate Figure"
        second.name = "Duplicate Figure"
        first_id = first.shape_id
        prs.save(ambiguous)
        dup_ops = self.dir / "ambiguous-ops.json"
        put_json(dup_ops, {"operations": [{"op": "replace_image", "slide": 1,
                                           "shape": "Duplicate Figure", "path": str(self.tall)}]})
        dup_output = self.paths("ambiguous-fail")
        self.assertEqual(engine.main(["edit", "--source", str(ambiguous),
                                      "--operations", str(dup_ops)] +
                                     [x for pair in dup_output.items() for x in pair]), 2)
        self.assertFalse(Path(dup_output["--output"]).exists())
        failure = json.loads(Path(dup_output["--change-log"]).read_text(encoding="utf-8"))
        self.assertIn("matched 2", failure["error"])
        put_json(dup_ops, {"operations": [{"op": "replace_image", "slide": 1,
                                           "shape": str(first_id), "path": str(self.tall)}]})
        id_output = self.paths("id-selector")
        self.assertEqual(engine.main(["edit", "--source", str(ambiguous),
                                      "--operations", str(dup_ops)] +
                                     [x for pair in id_output.items() for x in pair]), 0)
        edited = Presentation(id_output["--output"])
        shape = next(item for item in edited.slides[0].shapes if item.shape_id == first_id)
        self.assertAlmostEqual(0.5, shape.width / shape.height, places=3)

        # Malformed XML geometry (non-finite EMU) is rejected rather than guessed.
        broken = self.dir / "broken-source.pptx"
        parts = package_parts(source)
        slide_xml = parts["ppt/slides/slide1.xml"]
        self.assertIn(b'cx="3657600" cy="1828800"', slide_xml)
        parts["ppt/slides/slide1.xml"] = slide_xml.replace(
            b'cx="3657600" cy="1828800"', b'cx="NaN" cy="1828800"', 1)
        broken.write_bytes(b"")
        with zipfile.ZipFile(broken, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in sorted(parts):
                archive.writestr(name, parts[name])
        geometry_ops = self.dir / "broken-geometry.json"
        put_json(geometry_ops, {"operations": [{"op": "replace_image", "slide": 1,
                                                "shape": "Figure One", "path": str(self.tall)}]})
        geometry_output = self.paths("broken-geometry")
        self.assertEqual(engine.main(["edit", "--source", str(broken),
                                      "--operations", str(geometry_ops)] +
                                     [x for pair in geometry_output.items() for x in pair]), 2)
        self.assertFalse(Path(geometry_output["--output"]).exists())
        failure = json.loads(Path(geometry_output["--change-log"]).read_text(encoding="utf-8"))
        self.assertIn("geometry", failure["error"].lower())

    def test_delete_slide_prunes_only_exclusive_parts_and_preserves_remaining(self) -> None:
        source = self.make_deck("delete-source.pptx", shared_media=True)
        source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        before_parts = package_parts(source)
        operations = self.dir / "delete-slide.json"
        put_json(operations, {"operations": [{
            "op": "delete_slide", "slide": 2, "reason": "Synthetic fixed slide count requires removing page two"}]})
        output = self.paths("deleted")
        self.assertEqual(engine.main(["edit", "--source", str(source),
                                      "--operations", str(operations)] +
                                     [x for pair in output.items() for x in pair] + ["--require-notes"]), 0)
        self.assertEqual(source_hash, hashlib.sha256(source.read_bytes()).hexdigest())
        parts = package_parts(output["--output"])
        prs = Presentation(output["--output"])
        self.assertEqual(2, len(prs.slides))
        self.assertEqual(["Synthetic slide one", "Synthetic slide three"],
                         [slide.shapes.title.text for slide in prs.slides])
        self.assertEqual(["Synthetic note one.", "Synthetic note three."],
                         [slide.notes_slide.notes_text_frame.text for slide in prs.slides])
        self.assertAlmostEqual(2.0, next(s for s in prs.slides[0].shapes if s.name == "Figure One").width /
                               next(s for s in prs.slides[0].shapes if s.name == "Figure One").height, places=3)
        self.assertIn("Figure Three", {shape.name for shape in prs.slides[1].shapes})
        self.assertFalse(any(name.startswith("ppt/charts/") for name in parts))
        self.assertFalse(any(name.startswith("ppt/embeddings/") for name in parts))
        self.assertFalse(any(name.startswith("ppt/notesSlides/") and "notesSlide2" in name for name in parts))
        for name, data in before_parts.items():
            if name.startswith(("ppt/slideLayouts/", "ppt/slideMasters/", "ppt/theme/")):
                self.assertEqual(data, parts[name], name)
        report = audit.audit_pptx(output["--output"], require_notes=True)
        self.assertTrue(report["ok"], report["errors"])
        self.assertFalse(any("not in presentation order" in warning for warning in report["warnings"]))
        changed = json.loads(Path(output["--change-log"]).read_text(encoding="utf-8"))
        change = changed["changes"][0]
        self.assertEqual("delete_slide", change["op"])
        self.assertEqual(2, change["remaining_slide_count"])
        self.assertEqual(1, len(change["deleted_slides"]))
        self.assertTrue(change["removed_chart_parts"])
        self.assertTrue(change["removed_notes_parts"])
        self.assertTrue(change["removed_media_parts"])
        self.assertIn("ppt/slides/slide2.xml", change["removed_parts"])
        # Shared image used by slides 1 and 3 is retained.
        shared_media = [name for name, data in parts.items()
                        if name.startswith("ppt/media/") and data == self.wide.read_bytes()]
        self.assertTrue(shared_media)

        # Sequential delete operations use renumbered current slides.
        put_json(operations, {"operations": [
            {"op": "delete_slide", "slide": 2, "reason": "Drop original second slide"},
            {"op": "delete_slide", "slide": 1, "reason": "Drop original first slide after renumbering"}]})
        sequential = self.paths("deleted-sequential")
        self.assertEqual(engine.main(["edit", "--source", str(source),
                                      "--operations", str(operations)] +
                                     [x for pair in sequential.items() for x in pair] + ["--require-notes"]), 0)
        remaining = Presentation(sequential["--output"])
        self.assertEqual(1, len(remaining.slides))
        self.assertEqual("Synthetic slide three", remaining.slides[0].shapes.title.text)
        self.assertEqual("Synthetic note three.", remaining.slides[0].notes_slide.notes_text_frame.text)
        self.assertTrue(audit.audit_pptx(sequential["--output"], require_notes=True)["ok"])

        # Cannot delete the only remaining slide or out-of-range slides.
        put_json(operations, {"operations": [{"op": "delete_slide", "slide": 1, "reason": "Invalid single delete"}]})
        bad = self.paths("delete-last")
        self.assertEqual(engine.main(["edit", "--source", str(sequential["--output"]),
                                      "--operations", str(operations)] +
                                     [x for pair in bad.items() for x in pair]), 2)
        self.assertFalse(Path(bad["--output"]).exists())
        put_json(operations, {"operations": [{"op": "delete_slide", "slide": 9, "reason": "Out of range"}]})
        bad_range = self.paths("delete-range")
        self.assertEqual(engine.main(["edit", "--source", str(source),
                                      "--operations", str(operations)] +
                                     [x for pair in bad_range.items() for x in pair]), 2)
        self.assertFalse(Path(bad_range["--output"]).exists())

    def test_adapt_drop_slides_preserves_remaining_and_prunes_orphans(self) -> None:
        source, target = self.make_deck("adapt-source.pptx", shared_media=True), self.make_target()
        before_parts = package_parts(source)
        plan = self.dir / "adapt-drop.json"
        put_json(plan, {
            "default_layout": "Synthetic Target Content", "resize_geometry": False,
            "drop_slides": [{"slide": 2, "reason": "Synthetic duplicate middle page; fixed two-slide count"}],
            "slides": [{"slide": 1, "evidence_ids": ["c01"]}, {"slide": 3, "evidence_ids": ["c03"]}],
        })
        output = self.paths("adapt-dropped")
        template_map, deviations = self.dir / "template-map.json", self.dir / "deviations.json"
        self.assertEqual(engine.main(["adapt", "--source", str(source), "--template", str(target),
                                      "--plan", str(plan), "--template-map", str(template_map),
                                      "--deviations", str(deviations)] +
                                     [x for pair in output.items() for x in pair] + ["--require-notes"]), 0)
        prs = Presentation(output["--output"])
        self.assertEqual(2, len(prs.slides))
        self.assertTrue(all(slide.slide_layout.name == "Synthetic Target Content" for slide in prs.slides))
        self.assertEqual(["Synthetic slide one", "Synthetic slide three"],
                         [slide.shapes.title.text for slide in prs.slides])
        self.assertEqual(["Synthetic note one.", "Synthetic note three."],
                         [slide.notes_slide.notes_text_frame.text for slide in prs.slides])
        parts = package_parts(output["--output"])
        self.assertFalse(any(name.startswith("ppt/charts/") for name in parts))
        self.assertFalse(any(name.startswith("ppt/embeddings/") for name in parts))
        mapping = json.loads(template_map.read_text(encoding="utf-8"))
        self.assertEqual([1, 2], [item["slide_number"] for item in mapping["slides"]])
        self.assertEqual([1, 3], [item["source_slide_number"] for item in mapping["slides"]])
        self.assertEqual([{"source_slide": 2, "reason": "Synthetic duplicate middle page; fixed two-slide count"}],
                         mapping["dropped_slides"])
        deviation_data = json.loads(deviations.read_text(encoding="utf-8"))
        self.assertEqual([1, 2], [item["slide_number"] for item in deviation_data["slides"]])
        self.assertTrue(all(item["status"] == "uninspected" for item in deviation_data["slides"]))
        report = audit.audit_pptx(output["--output"], require_notes=True)
        self.assertTrue(report["ok"], report["errors"])
        self.assertFalse(any("not in presentation order" in warning for warning in report["warnings"]))
        record = json.loads(Path(output["--change-log"]).read_text(encoding="utf-8"))
        self.assertEqual("adapt", record["operation"])
        self.assertEqual([{"source_slide": 2, "reason": "Synthetic duplicate middle page; fixed two-slide count"}],
                         record["dropped_slides"])
        self.assertEqual(2, record["deletion"]["remaining_slide_count"])

        # Failure paths: missing reason, all slides dropped, or dropped slide also adapted.
        bad_plans = [
            ("drop-no-reason", {"default_layout": "Synthetic Target Content",
                                "drop_slides": [{"slide": 2}]}),
            ("drop-all", {"default_layout": "Synthetic Target Content",
                          "drop_slides": [{"slide": n, "reason": "x"} for n in (1, 2, 3)]}),
            ("drop-conflict", {"default_layout": "Synthetic Target Content",
                               "drop_slides": [{"slide": 2, "reason": "x"}],
                               "slides": [{"slide": 2}]}),
        ]
        for stem, bad_plan in bad_plans:
            with self.subTest(stem=stem):
                plan_path = self.dir / f"{stem}.json"
                put_json(plan_path, bad_plan)
                bad = self.paths(stem)
                self.assertEqual(engine.main(["adapt", "--source", str(source), "--template", str(target),
                                              "--plan", str(plan_path)] +
                                             [x for pair in bad.items() for x in pair]), 2)
                self.assertFalse(Path(bad["--output"]).exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
