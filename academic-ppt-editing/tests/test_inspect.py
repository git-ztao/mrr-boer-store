#!/usr/bin/env python3
"""Synthetic tests for pptx_inspect.py (not official cases or answers)."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.chart.data import ChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches

ROOT = Path(__file__).resolve().parents[1]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


inspect_pptx = load("synthetic_pptx_inspect", ROOT / "scripts" / "pptx_inspect.py")


class InspectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="synthetic-pptx-inspect-")
        self.dir = Path(self.temp.name)
        self.image = self.dir / "wide.png"
        Image.new("RGB", (400, 200), (30, 90, 160)).save(self.image)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def make_deck(self) -> Path:
        path = self.dir / "synthetic-deck.pptx"
        prs = Presentation()
        prs.slide_width = Inches(13.333333)
        prs.slide_height = Inches(7.5)
        slide1 = prs.slides.add_slide(prs.slide_layouts[1])
        slide1.shapes.title.text = "Synthetic inspect title"
        slide1.placeholders[1].text = "Synthetic inspect body"
        table = slide1.shapes.add_table(2, 2, Inches(1), Inches(4.2), Inches(4), Inches(1.4))
        table.table.cell(0, 0).text = "Synthetic cell"
        picture = slide1.shapes.add_picture(str(self.image), Inches(8), Inches(3), width=Inches(4))
        picture.name = "Inspect Picture 5"
        picture._element.nvPicPr.cNvPr.set("descr", "Synthetic picture alt text")
        slide1.notes_slide.notes_text_frame.text = "Synthetic speaker notes for inspection."
        slide2 = prs.slides.add_slide(prs.slide_layouts[6])
        chart_data = ChartData()
        chart_data.categories = ["A", "B"]
        chart_data.add_series("Synthetic", (1, 2))
        chart = slide2.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2),
                                        Inches(5), Inches(3), chart_data)
        chart.name = "Inspect Chart 7"
        slide2.notes_slide.notes_text_frame.text = "Second synthetic note."
        slide3 = prs.slides.add_slide(prs.slide_layouts[1])
        slide3.shapes.title.text = "No notes here"
        prs.save(path)
        return path

    def make_zero_slide_template(self) -> Path:
        path = self.dir / "synthetic-template.pptx"
        prs = Presentation()
        prs.slide_width = Inches(13.333333)
        prs.slide_height = Inches(7.5)
        prs.slide_layouts[1].name = "Synthetic Inspect Layout"
        prs.save(path)
        return path

    def test_zero_slide_template_reports_real_layouts_placeholders_and_geometry(self) -> None:
        template = self.make_zero_slide_template()
        report = inspect_pptx.inspect_presentation(template)
        self.assertEqual("ok", report["status"])
        self.assertEqual(0, report["slide_count"])
        self.assertEqual([], report["slides"])
        self.assertEqual("synthetic-template.pptx", Path(report["source"]["path"]).name)
        layouts = {layout["name"]: layout for master in report["layout_catalog"]
                   for layout in master["layouts"]}
        self.assertIn("Synthetic Inspect Layout", layouts)
        layout = layouts["Synthetic Inspect Layout"]
        self.assertEqual(1, layout["index"])
        self.assertEqual(1, layout["global_index"])
        placeholders = {p["idx"]: p for p in layout["placeholders"]}
        self.assertEqual("TITLE", placeholders[0]["type"])
        self.assertEqual("OBJECT", placeholders[1]["type"])
        for item in placeholders.values():
            self.assertGreater(item["width_in"], 0)
            self.assertGreater(item["height_in"], 0)
            self.assertTrue(item["name"])
        self.assertEqual(len(report["layout_catalog"][0]["layouts"]),
                         report["layout_catalog"][0]["layout_count"])

    def test_cli_json_summary_for_zero_slide_template(self) -> None:
        template = self.make_zero_slide_template()
        report_path = self.dir / "template-inspect.json"
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = inspect_pptx.main([str(template), "--json", str(report_path), "--full"])
        self.assertEqual(0, code, stderr.getvalue())
        summary = json.loads(stdout.getvalue())
        self.assertEqual(0, summary["slide_count"])
        layout_item = next(item for item in summary["layouts"] if item["name"] == "Synthetic Inspect Layout")
        self.assertEqual(1, layout_item["global_index"])
        self.assertEqual(0, layout_item["master_index"])
        self.assertIn({"idx": 0, "type": "TITLE", "name": "Title 1"}, layout_item["placeholders"])
        saved = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual("ok", saved["status"])
        self.assertEqual(summary["source"]["sha256"], saved["source"]["sha256"])
        self.assertTrue(any("global_index" in line for line in saved["guidance"]))

    def test_deck_reports_notes_tables_charts_images_and_stable_ids(self) -> None:
        deck = self.make_deck()
        report = inspect_pptx.inspect_presentation(deck)
        self.assertEqual(3, report["slide_count"])
        self.assertAlmostEqual(16 / 9, report["slide_size"]["aspect_ratio"], places=3)
        slide1, slide2, slide3 = report["slides"]
        self.assertEqual("Title and Content", slide1["layout_name"])
        self.assertEqual(0, slide1["master_index"])
        self.assertEqual(1, slide1["layout_index"])
        self.assertEqual(1, slide1["global_index"])
        self.assertEqual("Blank", slide2["layout_name"])
        self.assertTrue(slide1["has_notes"])
        self.assertIn("Synthetic speaker notes", slide1["notes_preview"])
        self.assertTrue(slide2["has_notes"])
        self.assertFalse(slide3["has_notes"])
        self.assertIsNone(slide3["notes_preview"])

        by_name = {shape["name"]: shape for shape in slide1["shapes"]}
        title = by_name["Title 1"]
        self.assertEqual("PLACEHOLDER", title["type"])
        self.assertEqual(0, title["placeholder"]["idx"])
        self.assertEqual("TITLE", title["placeholder"]["type"])
        self.assertEqual("Synthetic inspect title", title["text"])
        body = by_name["Content Placeholder 2"]
        self.assertEqual(1, body["placeholder"]["idx"])
        table = by_name["Table 3"]
        self.assertEqual("TABLE", table["type"])
        self.assertEqual(2, table["table"]["rows"])
        self.assertEqual(2, table["table"]["columns"])
        self.assertEqual("Synthetic cell", table["table"]["cells_preview"][0][0])
        picture = by_name["Inspect Picture 5"]
        self.assertEqual("PICTURE", picture["type"])
        self.assertEqual("png", picture["picture"]["ext"])
        self.assertEqual([400, 200], picture["picture"]["pixel_size"])
        self.assertEqual("Synthetic picture alt text", picture["alt_text"])
        self.assertIsInstance(picture["id"], int)
        self.assertAlmostEqual(4.0, picture["box"]["width_in"], places=3)

        chart = slide2["shapes"][0]
        self.assertEqual("Inspect Chart 7", chart["name"])
        self.assertEqual("CHART", chart["type"])
        self.assertEqual("COLUMN_CLUSTERED", chart["chart"]["type"])
        self.assertIn("has_legend", chart["chart"])
        self.assertIsInstance(chart["id"], int)

    def test_cli_slide_filter_and_malformed_file_failure(self) -> None:
        deck = self.make_deck()
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = inspect_pptx.main([str(deck), "--json", str(self.dir / "deck.json"), "--slides", "1,3"])
        self.assertEqual(0, code, stderr.getvalue())
        saved = json.loads((self.dir / "deck.json").read_text(encoding="utf-8"))
        self.assertEqual([1, 3], saved["selected_slides"])
        self.assertEqual([1, 3], [slide["index"] for slide in saved["slides"]])
        summary = json.loads(stdout.getvalue())
        self.assertEqual([1, 3], [slide["index"] for slide in summary["slides"]])

        malformed = self.dir / "malformed.pptx"
        malformed.write_bytes(b"not a real pptx package")
        failure_path = self.dir / "failure.json"
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = inspect_pptx.main([str(malformed), "--json", str(failure_path)])
        self.assertEqual(2, code)
        self.assertEqual("", stdout.getvalue())
        failure = json.loads(failure_path.read_text(encoding="utf-8"))
        self.assertEqual("failed", failure["status"])
        self.assertTrue(failure["error"])
        self.assertFalse(json.loads(stderr.getvalue())["ok"])

        missing_path = self.dir / "missing.json"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = inspect_pptx.main([str(self.dir / "absent.pptx"), "--json", str(missing_path)])
        self.assertEqual(2, code)
        self.assertEqual("failed", json.loads(missing_path.read_text(encoding="utf-8"))["status"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
