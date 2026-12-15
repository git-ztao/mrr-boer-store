"""Synthetic tests for the matplotlib_chart.py multi-panel plotting adapter.

No official case data or formal results are used. All tables and specifications are
invented for regression testing.
"""
import csv
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
EXAMPLES = ROOT / "examples"
sys.path.insert(0, str(SCRIPTS))
import matplotlib_chart as mc
from validate_common import check_pdf, check_png

HAS_MPL = (importlib.util.find_spec("matplotlib") is not None
           and importlib.util.find_spec("numpy") is not None)
HAS_PYMUPDF = importlib.util.find_spec("pymupdf") is not None
EXAMPLE_CSV = EXAMPLES / "synthetic-multipanel-data.csv"
EXAMPLE_SPEC = EXAMPLES / "synthetic-multipanel-spec.json"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_table(path, headers, rows, delimiter=","):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=delimiter, lineterminator="\n")
        writer.writerow(headers)
        writer.writerows(rows)


def write_text(path, text):
    Path(path).write_text(text, encoding="utf-8", newline="")


def svg_inventory(path):
    raw = Path(path).read_bytes()
    root = ET.fromstring(raw)

    def local(tag):
        return tag.rsplit("}", 1)[-1]

    elements = list(root.iter())
    ids = [element.get("id") for element in elements if element.get("id")]
    texts = ["".join(element.itertext()) for element in elements if local(element.tag) == "text"]
    images = [element for element in elements if local(element.tag) == "image"]
    return {
        "root": root, "raw": raw, "local_root": local(root.tag), "ids": ids,
        "id_set": set(ids), "texts": texts, "images": images,
    }


def output_paths(work, prefix="chart"):
    return {
        "svg": work / f"{prefix}.svg", "pdf": work / f"{prefix}.pdf",
        "png": work / f"{prefix}.png", "mapping": work / f"{prefix}-mapping.json",
    }


def build_in_process(data_path, spec_path, paths, dpi=None, style_profile=None):
    return mc.build_chart_files(data_path, spec_path, paths["svg"], paths["pdf"],
                                paths["png"], paths["mapping"], dpi_override=dpi,
                                style_profile_path=style_profile)


def run_cli(data_path, spec_path, paths, report=None, style_profile=None):
    command = [
        sys.executable, str(SCRIPTS / "matplotlib_chart.py"),
        "--data", str(data_path), "--spec", str(spec_path),
        "--svg", str(paths["svg"]), "--pdf", str(paths["pdf"]),
        "--png", str(paths["png"]), "--mapping", str(paths["mapping"]),
    ]
    if report is not None:
        command += ["--report", str(report)]
    if style_profile is not None:
        command += ["--style-profile", str(style_profile)]
    return subprocess.run(command, capture_output=True, text=True)


def assert_real_outputs(test, paths, expected_dims=None):
    svg = svg_inventory(paths["svg"])
    test.assertEqual(svg["local_root"], "svg")
    test.assertFalse(svg["images"], "SVG must not contain raster <image> elements")
    test.assertTrue(svg["texts"], "SVG must contain editable <text> elements")
    test.assertEqual(len(svg["ids"]), len(svg["id_set"]), "SVG ids must be unique")
    pdf_checks = []
    check_pdf(paths["pdf"], lambda name, ok, detail: pdf_checks.append((name, ok, detail)))
    test.assertTrue(pdf_checks and all(item[1] for item in pdf_checks), pdf_checks)
    test.assertTrue(paths["pdf"].read_bytes().startswith(b"%PDF-"))
    png_checks = []
    check_png(paths["png"], lambda name, ok, detail: png_checks.append((name, ok, detail)))
    test.assertTrue(png_checks and all(item[1] for item in png_checks), png_checks)
    if expected_dims is not None:
        test.assertEqual(mc.png_dimensions(paths["png"]), expected_dims)
    return svg


def assert_mapping_matches_outputs(test, paths, mapping):
    test.assertEqual(mapping["hashes"]["svg_sha256"], sha(paths["svg"]))
    test.assertEqual(mapping["hashes"]["pdf_sha256"], sha(paths["pdf"]))
    test.assertEqual(mapping["hashes"]["png_sha256"], sha(paths["png"]))
    formats = {item["format"]: item for item in mapping["outputs"]}
    test.assertEqual(set(formats), {"svg", "pdf", "png"})
    for fmt, path in (("svg", paths["svg"]), ("pdf", paths["pdf"]), ("png", paths["png"])):
        test.assertEqual(formats[fmt]["sha256"], sha(path))
        test.assertEqual(formats[fmt]["bytes"], path.stat().st_size)
        test.assertTrue(path.is_file())
    exports = {item["format"]: item for item in mapping["exports"]}
    test.assertEqual(set(exports), {"pdf", "png"})
    for fmt, path in (("pdf", paths["pdf"]), ("png", paths["png"])):
        test.assertEqual(exports[fmt]["sha256"], sha(path))
        test.assertEqual(exports[fmt]["source_sha256"], sha(paths["svg"]))
        test.assertEqual(exports[fmt]["renderer"], "matplotlib")


@unittest.skipUnless(HAS_MPL, "matplotlib/numpy not available in this test runtime")
class MatplotlibChartSuccessTests(unittest.TestCase):
    def test_packaged_multipanel_example_cli_outputs_mapping_and_determinism(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            paths = output_paths(work)
            report = work / "report.json"
            completed = run_cli(EXAMPLE_CSV, EXAMPLE_SPEC, paths, report=report)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            summary = json.loads(completed.stdout)
            self.assertEqual(summary["status"], "ok")
            self.assertEqual(summary["source_rows"], 29)
            self.assertEqual(summary["panels"], 4)
            self.assertEqual(summary["marks"], 12)
            self.assertEqual(summary["lines"], 2)
            self.assertEqual(summary["cells"], 9)
            self.assertEqual(summary["boxes"], 4)
            self.assertEqual(summary["annotations"], 1)
            self.assertEqual(summary["pixel_dimensions"], [2000, 1600])

            svg = assert_real_outputs(self, paths, expected_dims=[2000, 1600])
            for gid in ("figure-title", "panel-a-axes", "panel-a-title", "panel-a-xlabel",
                        "panel-a-ylabel", "panel-a-mark-r2-bar", "panel-a-mark-r2-errorbar",
                        "panel-b-line-0", "panel-b-mark-r6-point", "panel-b-ann-0",
                        "panel-c-box-0", "panel-c-box-0-median", "panel-c-box-0-fliers",
                        "panel-d-cell-0-0", "panel-d-celltext-0-0", "panel-d-colorbar-axes",
                        "panel-d-colorbar-label", "panel-a-error-label", "footnote-0"):
                self.assertIn(gid, svg["id_set"], gid)
            for text in ("SYNTHETIC multi-panel chart illustration (not real data)",
                         "A  Synthetic grouped bars", "B  Synthetic kinetics (log y)",
                         "C  Synthetic boxplots", "D  Synthetic heatmap",
                         "Response (arbitrary unit)", "Time (h)", "Signal (a.u.)",
                         "synthetic annotation", "Control", "Treatment", "Low", "High",
                         "Synthetic score"):
                self.assertIn(text, svg["texts"], text)

            if HAS_PYMUPDF:
                import pymupdf
                document = pymupdf.open(str(paths["pdf"]))
                try:
                    self.assertEqual(document.page_count, 1)
                    pdf_text = document[0].get_text()
                finally:
                    document.close()
                self.assertIn("SYNTHETIC multi-panel chart illustration", pdf_text)
                self.assertIn("Response (arbitrary unit)", pdf_text)
                self.assertIn("synthetic annotation", pdf_text)

            mapping = json.loads(paths["mapping"].read_text(encoding="utf-8"))
            for key in ("sources", "panels", "marks", "lines", "cells", "boxes",
                        "annotations", "notes", "outputs", "hashes", "limitations", "changes"):
                self.assertIn(key, mapping)
            assert_mapping_matches_outputs(self, paths, mapping)
            self.assertEqual(mapping["hashes"]["data_sha256"], sha(EXAMPLE_CSV))
            self.assertEqual(mapping["hashes"]["spec_sha256"], sha(EXAMPLE_SPEC))
            self.assertEqual(mapping["hashes"]["svg_hash_salt"], "scientific-data-chart-editing")
            self.assertEqual(mapping["sources"][0]["sha256"], sha(EXAMPLE_CSV))
            self.assertEqual(mapping["sources"][0]["data_records"], 29)
            self.assertEqual(mapping["sources"][0]["delimiter"], "csv")
            self.assertEqual(mapping["counters"]["source_rows"], 29)
            self.assertEqual(mapping["used_source_rows"], list(range(2, 31)))

            panels = {panel["panel_id"]: panel for panel in mapping["panels"]}
            self.assertEqual([panels[pid]["chart_type"] for pid in ("a", "b", "c", "d")],
                             ["bar", "line", "box", "heatmap"])
            self.assertEqual(panels["a"]["grid_position"], {"row": 0, "col": 0})
            self.assertEqual(panels["b"]["grid_position"], {"row": 0, "col": 1})
            self.assertEqual(panels["c"]["grid_position"], {"row": 1, "col": 0})
            self.assertEqual(panels["d"]["grid_position"], {"row": 1, "col": 1})
            self.assertEqual(panels["a"]["admitted_rows"], [2, 3, 4, 5])
            self.assertEqual(panels["b"]["admitted_rows"], list(range(6, 14)))
            self.assertEqual(panels["c"]["admitted_rows"], list(range(14, 22)))
            self.assertEqual(panels["d"]["admitted_rows"], list(range(22, 31)))
            self.assertEqual(panels["a"]["row_filter"], {"field": "panel", "value": "bar"})
            self.assertEqual(panels["a"]["labels"]["y"]["rendered"], "Response (arbitrary unit)")
            self.assertEqual(panels["b"]["labels"]["x"]["rendered"], "Time (h)")
            self.assertEqual(panels["b"]["scales"], {"x": "linear", "y": "log"})
            self.assertEqual(panels["b"]["limits"]["specified"]["y_min"], 1.0)
            self.assertEqual(panels["b"]["limits"]["specified"]["y_max"], 200.0)

            marks = {mark["mark_id"]: mark for mark in mapping["marks"]}
            first_bar = marks["panel-a-mark-r2"]
            self.assertEqual(first_bar["kind"], "bar")
            self.assertEqual(first_bar["source_row"], 2)
            self.assertEqual(first_bar["x"], {"field": "group", "value": "Control", "parsed": None, "category_index": 0})
            self.assertEqual(first_bar["y"]["value"], "12.5")
            self.assertEqual(first_bar["y"]["parsed"], 12.5)
            self.assertEqual(first_bar["series"]["value"], "A")
            self.assertEqual(first_bar["error"]["mode"], "symmetric")
            self.assertEqual(first_bar["error"]["value"], "1.2")
            self.assertEqual(first_bar["error"]["parsed"], 1.2)
            self.assertEqual(first_bar["error"]["meaning"], "synthetic supplied SE (illustrative only; no statistic calculated)")
            self.assertEqual(first_bar["source_sha256"], sha(EXAMPLE_CSV))
            for mark in mapping["marks"]:
                self.assertTrue(mark["artist_ids"], mark["mark_id"])
                for artist_id in mark["artist_ids"]:
                    self.assertIn(artist_id, svg["id_set"])
            self.assertEqual(marks["panel-b-mark-r6"]["x"]["parsed"], 0.5)
            self.assertEqual(marks["panel-b-mark-r6"]["y"]["value"], "3.2")
            self.assertIn("panel-b-line-0", marks["panel-b-mark-r6"]["artist_ids"] + [marks["panel-b-mark-r6"]["line_artist_id"]])

            lines = {line["line_id"]: line for line in mapping["lines"]}
            self.assertEqual(set(lines), {"panel-b-line-0", "panel-b-line-1"})
            self.assertEqual(lines["panel-b-line-0"]["series"], "Low")
            self.assertEqual(lines["panel-b-line-0"]["source_rows"], [6, 7, 8, 9])
            self.assertEqual(lines["panel-b-line-0"]["points"][0]["x_verbatim"], "0.5")
            self.assertEqual(lines["panel-b-line-0"]["points"][0]["y_verbatim"], "3.2")
            self.assertEqual(lines["panel-b-line-1"]["series"], "High")
            self.assertEqual(lines["panel-b-line-1"]["source_rows"], [10, 11, 12, 13])
            for line in mapping["lines"]:
                self.assertIn(line["artist_id"], svg["id_set"])

            boxes = mapping["boxes"]
            self.assertEqual(len(boxes), 4)
            box = next(item for item in boxes if item["category"] == "Control" and item["series"] == "A")
            self.assertEqual([item["source_row"] for item in box["values"]], [14, 15])
            self.assertEqual([item["value"] for item in box["values"]], ["10.2", "11.5"])
            self.assertEqual(box["summary"]["n"], 2)
            self.assertAlmostEqual(box["summary"]["median"], 10.85)
            self.assertAlmostEqual(box["summary"]["q1"], 10.525)
            self.assertAlmostEqual(box["summary"]["q3"], 11.175)
            self.assertIn("boxplot_stats", box["summary"]["method"])
            for item in boxes:
                for artist_id in item["artist_ids"]:
                    self.assertIn(artist_id, svg["id_set"])

            cells = mapping["cells"]
            self.assertEqual(len(cells), 9)
            first_cell = cells[0]
            self.assertEqual(first_cell["x_category"], "Gene1")
            self.assertEqual(first_cell["y_category"], "Sample1")
            self.assertEqual(first_cell["x"], {"field": "heat_x", "value": "Gene1"})
            self.assertEqual(first_cell["y"], {"field": "heat_y", "value": "Sample1"})
            self.assertEqual(first_cell["value"], {"field": "heat_value", "value": "2.1", "parsed": 2.1})
            self.assertEqual(first_cell["source_row"], 22)
            self.assertEqual(first_cell["source_end_row"], 22)
            self.assertEqual(first_cell["artist_id"], "panel-d-cell-0-0")
            self.assertEqual(first_cell["value_text_artist_id"], "panel-d-celltext-0-0")
            self.assertIn(first_cell["artist_id"], svg["id_set"])
            self.assertIn(first_cell["value_text_artist_id"], svg["id_set"])
            last_cell = cells[-1]
            self.assertEqual(last_cell["value"]["value"], "6.3")
            self.assertEqual(last_cell["source_row"], 30)
            self.assertEqual(panels["d"]["heatmap"]["matrix"], [[2.1, 5.4, 1.2], [3.8, 4.6, 2.9], [0.9, 1.7, 6.3]])
            self.assertEqual(panels["d"]["heatmap"]["norm_limits"], [0.9, 6.3])
            self.assertTrue(panels["d"]["heatmap"]["colorbar"]["present"])

            annotation = mapping["annotations"][0]
            self.assertEqual(annotation["text"], "synthetic annotation")
            self.assertEqual(annotation["annotation_id"], "panel-b-ann-0")
            self.assertEqual(annotation["x"], 2.0)
            self.assertEqual(annotation["y"], 30.0)
            self.assertEqual(annotation["coordinate_system"], "data")
            self.assertIn(annotation["artist_id"], svg["id_set"])
            self.assertIn("not independently verified", annotation["note"])

            notes = {note["note_id"]: note for note in mapping["notes"]}
            self.assertIn("footnote-0", notes)
            self.assertEqual(notes["panel-a-error-label"]["kind"], "error_label")
            self.assertIn("synthetic supplied SE", notes["panel-a-error-label"]["text"])
            for note in mapping["notes"]:
                self.assertIn(note["artist_id"], svg["id_set"])

            joined_limitations = " ".join(mapping["limitations"])
            self.assertIn("does not select or certify a statistical method", joined_limitations)
            self.assertIn("not journal-specific or publisher certification", joined_limitations)
            self.assertIn("inspect the actual rendered PNG/PDF preview", joined_limitations)
            self.assertIn("svg.fonttype='none'", joined_limitations)
            self.assertIn("linear Normalize", joined_limitations)
            self.assertIn("row_filter", joined_limitations)
            self.assertIn("no statistical test", joined_limitations)

            report_data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(report_data["status"], "ok")
            self.assertEqual(report_data["mapping_summary"]["hashes"], mapping["hashes"])

            # deterministic bytes across an independent rerun into different output paths
            paths2 = output_paths(work, prefix="second")
            completed2 = run_cli(EXAMPLE_CSV, EXAMPLE_SPEC, paths2)
            self.assertEqual(completed2.returncode, 0, completed2.stdout + completed2.stderr)
            for fmt in ("svg", "pdf", "png"):
                self.assertEqual(sha(paths[fmt]), sha(paths2[fmt]), f"{fmt} serialization is not deterministic")
            mapping2 = json.loads(paths2["mapping"].read_text(encoding="utf-8"))
            self.assertEqual(mapping["hashes"], mapping2["hashes"])

    def test_scatter_log_axes_limits_units_and_annotations(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            data = work / "data.csv"
            write_table(data, ["group", "value", "err", "series", "xnum", "low", "high"], [
                ["A", "10.0", "1.0", "S1", "0.5", "1.5", "0.8"],
                ["B", "20.0", "2.0", "S1", "1.0", "2.0", "1.0"],
                ["A", "15.0", "1.5", "S2", "2.0", "2.5", "1.2"],
                ["B", "25.0", "2.5", "S2", "4.0", "3.0", "1.5"],
            ])
            spec = {
                "title": "Synthetic log scatter",
                "panels": [{
                    "id": "s", "chart_type": "scatter", "title": "Scatter log",
                    "x_field": "xnum", "y_field": "value", "x_type": "number",
                    "series_field": "series", "error_field": "err",
                    "error_label": "synthetic supplied SE",
                    "x_scale": "log", "y_scale": "log",
                    "x_min": 0.4, "x_max": 5, "y_min": 8, "y_max": 30,
                    "x_label": "Dose", "x_unit": "µg/mL", "y_label": "Response",
                    "annotations": [
                        {"text": "Arrow annotation", "x": 1.0, "y": 20.0,
                         "xytext": [0.55, 15.0], "arrow": True, "source": "synthetic spec"},
                        {"text": "Axes note", "coordinate_system": "axes",
                         "x": 0.02, "y": 0.98, "ha": "left", "va": "top"},
                    ],
                }],
            }
            spec_path = work / "spec.json"
            write_json(spec_path, spec)
            paths = output_paths(work)
            result = build_in_process(data, spec_path, paths)
            self.assertEqual(result["panels"], 1)
            svg = assert_real_outputs(self, paths)
            mapping = json.loads(paths["mapping"].read_text(encoding="utf-8"))
            assert_mapping_matches_outputs(self, paths, mapping)
            panel = mapping["panels"][0]
            self.assertEqual(panel["scales"], {"x": "log", "y": "log"})
            self.assertEqual(panel["labels"]["x"]["rendered"], "Dose (µg/mL)")
            self.assertEqual(panel["limits"]["specified"],
                             {"x_min": 0.4, "x_max": 5.0, "y_min": 8.0, "y_max": 30.0})
            self.assertEqual(panel["limits"]["rendered"]["x"], [0.4, 5.0])
            self.assertEqual(panel["limits"]["rendered"]["y"], [8.0, 30.0])
            self.assertIn("Dose (µg/mL)", svg["texts"])
            self.assertIn("Arrow annotation", svg["texts"])
            self.assertIn("Axes note", svg["texts"])
            self.assertEqual(len(mapping["marks"]), 4)
            self.assertEqual(mapping["marks"][0]["x"]["value"], "0.5")
            self.assertEqual(mapping["marks"][0]["x"]["parsed"], 0.5)
            self.assertEqual(mapping["marks"][0]["y"]["parsed"], 10.0)
            styles = [item["series"]["style"] for item in mapping["marks"]]
            self.assertNotEqual(styles[0]["color"], styles[2]["color"])
            self.assertNotEqual(styles[0]["marker"], styles[2]["marker"])
            self.assertEqual(mapping["marks"][0]["error"]["mode"], "symmetric")
            ann0, ann1 = mapping["annotations"]
            self.assertEqual(ann0["arrow_artist_id"], "panel-s-ann-0-arrow")
            self.assertEqual(ann0["source"], "synthetic spec")
            self.assertIsNone(ann1["arrow_artist_id"])
            for ann in mapping["annotations"]:
                self.assertIn(ann["artist_id"], svg["id_set"])
                if ann["arrow_artist_id"]:
                    self.assertIn(ann["arrow_artist_id"], svg["id_set"])
            self.assertEqual(panel["legend"]["type"], "panel")
            self.assertTrue(panel["legend"]["present"])
            self.assertEqual(panel["legend"]["labels"], ["S1", "S2"])
            self.assertIn(panel["legend"]["artist_id"], svg["id_set"])

    def test_errorbar_asymmetric_connected_line_order_and_symmetric(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            data = work / "data.csv"
            write_table(data, ["x", "y", "lo", "hi", "s"], [
                ["2", "4.0", "0.5", "1.0", "A"],
                ["1", "2.0", "0.2", "0.4", "A"],
                ["1", "3.0", "0.3", "0.5", "B"],
                ["2", "5.0", "0.4", "0.6", "B"],
            ])
            spec = {
                "panels": [{
                    "id": "e", "chart_type": "errorbar", "title": "Connected errorbars",
                    "x_field": "x", "y_field": "y", "x_type": "number",
                    "series_field": "s", "yerr_low_field": "lo", "yerr_high_field": "hi",
                    "error_label": "synthetic asymmetric interval",
                    "connect": True, "line_order": "x", "x_label": "X", "y_label": "Y",
                }],
            }
            spec_path = work / "spec.json"
            write_json(spec_path, spec)
            paths = output_paths(work)
            build_in_process(data, spec_path, paths)
            svg = assert_real_outputs(self, paths)
            mapping = json.loads(paths["mapping"].read_text(encoding="utf-8"))
            assert_mapping_matches_outputs(self, paths, mapping)
            self.assertEqual(len(mapping["lines"]), 2)
            by_series = {line["series"]: line for line in mapping["lines"]}
            self.assertEqual(by_series["A"]["source_rows"], [3, 2])
            self.assertEqual(by_series["B"]["source_rows"], [4, 5])
            self.assertEqual(by_series["A"]["points"][0]["x"], 1.0)
            self.assertEqual(by_series["A"]["points"][0]["y"], 2.0)
            mark = next(item for item in mapping["marks"] if item["source_row"] == 2)
            self.assertEqual(mark["kind"], "point")
            error = mark["error"]
            self.assertEqual(error["mode"], "asymmetric")
            self.assertEqual(error["low_field"], "lo")
            self.assertEqual(error["low_value"], "0.5")
            self.assertEqual(error["low_parsed"], 0.5)
            self.assertEqual(error["high_field"], "hi")
            self.assertEqual(error["high_value"], "1.0")
            self.assertEqual(error["high_parsed"], 1.0)
            self.assertEqual(error["meaning"], "synthetic asymmetric interval")
            self.assertEqual(error["extent"], [3.5, 5.0])
            for artist_id in mark["artist_ids"] + error["artist_ids"]:
                self.assertIn(artist_id, svg["id_set"])
            self.assertTrue(any("synthetic asymmetric interval" in note["text"] for note in mapping["notes"]))
            self.assertIn("Error bars:", mapping["notes"][0]["text"])

            # separate symmetric errorbar without connecting line -> no line records
            data2 = work / "data2.csv"
            write_table(data2, ["x", "y", "err", "s"], [
                ["0.5", "1.0", "0.1", "A"], ["1.0", "2.0", "0.2", "A"],
            ])
            spec2 = {
                "panels": [{
                    "id": "e2", "chart_type": "errorbar", "x_field": "x", "y_field": "y",
                    "x_type": "number", "series_field": "s", "error_field": "err",
                    "error_label": "synthetic supplied SD",
                }],
            }
            spec2_path = work / "spec2.json"
            write_json(spec2_path, spec2)
            paths2 = output_paths(work, prefix="second")
            build_in_process(data2, spec2_path, paths2)
            mapping2 = json.loads(paths2["mapping"].read_text(encoding="utf-8"))
            self.assertEqual(mapping2["lines"], [])
            self.assertEqual(mapping2["marks"][0]["error"]["mode"], "symmetric")
            self.assertEqual(mapping2["marks"][0]["error"]["extent"], [0.9, 1.1])

    def test_box_fliers_summary_rows_and_limitations(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            data = work / "data.csv"
            write_table(data, ["g", "v", "s"], [
                ["A", "1", "S1"], ["A", "2", "S1"], ["A", "3", "S1"],
                ["A", "4", "S1"], ["A", "20", "S1"], ["B", "2", "S1"], ["B", "3", "S1"],
            ])
            spec = {
                "panels": [{
                    "id": "b", "chart_type": "box", "title": "Synthetic boxplots",
                    "x_field": "g", "y_field": "v", "series_field": "s",
                    "categories": ["A", "B"], "x_label": "Group", "y_label": "Measured",
                    "y_unit": "a.u.",
                }],
            }
            spec_path = work / "spec.json"
            write_json(spec_path, spec)
            paths = output_paths(work)
            build_in_process(data, spec_path, paths)
            svg = assert_real_outputs(self, paths)
            mapping = json.loads(paths["mapping"].read_text(encoding="utf-8"))
            assert_mapping_matches_outputs(self, paths, mapping)
            self.assertEqual(mapping["marks"], [])
            self.assertEqual(len(mapping["boxes"]), 2)
            boxes = {box["category"]: box for box in mapping["boxes"]}
            box_a = boxes["A"]
            self.assertEqual([item["source_row"] for item in box_a["values"]], [2, 3, 4, 5, 6])
            self.assertEqual([item["value"] for item in box_a["values"]], ["1", "2", "3", "4", "20"])
            summary = box_a["summary"]
            self.assertEqual(summary["n"], 5)
            self.assertEqual(summary["q1"], 2.0)
            self.assertEqual(summary["median"], 3.0)
            self.assertEqual(summary["q3"], 4.0)
            self.assertEqual(summary["whislo"], 1.0)
            self.assertEqual(summary["whishi"], 4.0)
            self.assertEqual(summary["fliers"], [20.0])
            self.assertEqual(summary["flier_source_rows"], [6])
            self.assertIn("boxplot_stats", summary["method"])
            self.assertEqual(boxes["B"]["summary"]["fliers"], [])
            self.assertEqual(boxes["B"]["summary"]["flier_source_rows"], [])
            self.assertIn("panel-b-box-0-fliers", svg["id_set"])
            for box in mapping["boxes"]:
                for artist_id in box["artist_ids"]:
                    self.assertIn(artist_id, svg["id_set"])
            joined = " ".join(mapping["limitations"])
            self.assertIn("Boxplot summaries are derived from source values", joined)
            self.assertIn("does not select or certify a statistical method", joined)
            self.assertIn("Measured (a.u.)", svg["texts"])

    def test_heatmap_matrix_mode_constant_expansion_and_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            data = work / "matrix.csv"
            write_table(data, ["gene", "ctrl", "trt"], [
                ["G1", "1.0", "2.0"], ["G2", "3.0", "4.0"], ["G3", "5.0", "6.0"],
            ])
            spec = {
                "panels": [{
                    "id": "h", "chart_type": "heatmap", "title": "Matrix heatmap",
                    "row_field": "gene", "value_fields": ["ctrl", "trt"],
                    "y_categories": ["G3", "G1", "G2"],
                    "x_label": "Condition", "y_label": "Gene",
                    "colorbar_label": "Score", "value_min": 0, "value_max": 8,
                }],
            }
            spec_path = work / "spec.json"
            write_json(spec_path, spec)
            paths = output_paths(work)
            build_in_process(data, spec_path, paths)
            svg = assert_real_outputs(self, paths)
            mapping = json.loads(paths["mapping"].read_text(encoding="utf-8"))
            assert_mapping_matches_outputs(self, paths, mapping)
            panel = mapping["panels"][0]
            heat = panel["heatmap"]
            self.assertEqual(heat["mode"], "matrix")
            self.assertEqual(heat["x_categories"], ["ctrl", "trt"])
            self.assertEqual(heat["y_categories"], ["G3", "G1", "G2"])
            self.assertEqual(heat["matrix"], [[5.0, 6.0], [1.0, 2.0], [3.0, 4.0]])
            self.assertEqual(heat["norm_limits"], [0.0, 8.0])
            self.assertEqual(panel["fields"]["row"], "gene")
            self.assertEqual(panel["fields"]["value_fields"], ["ctrl", "trt"])
            self.assertEqual(len(mapping["cells"]), 6)
            first = mapping["cells"][0]
            self.assertEqual(first["x"], {"field": "ctrl", "value": "ctrl"})
            self.assertEqual(first["y"], {"field": "gene", "value": "G3"})
            self.assertEqual(first["value"], {"field": "ctrl", "value": "5.0", "parsed": 5.0})
            self.assertEqual(first["source_row"], 4)
            self.assertEqual(first["source_end_row"], 4)
            last = mapping["cells"][-1]
            self.assertEqual(last["y_category"], "G2")
            self.assertEqual(last["x_category"], "trt")
            self.assertEqual(last["value"]["value"], "4.0")
            self.assertEqual(last["source_row"], 3)
            self.assertIn("panel-h-cell-0-0", svg["id_set"])
            self.assertIn("panel-h-colorbar-label", svg["id_set"])
            self.assertIn("Score", svg["texts"])

            # constant matrix: norm range expanded, cell values unchanged, show_values gids present
            data2 = work / "constant.csv"
            write_table(data2, ["gene", "ctrl", "trt"], [
                ["G1", "7", "7"], ["G2", "7", "7"],
            ])
            spec2 = {
                "panels": [{
                    "id": "c", "chart_type": "heatmap", "row_field": "gene",
                    "value_fields": ["ctrl", "trt"], "show_values": True,
                    "value_format": ".2f", "colormap": "magma",
                }],
            }
            spec2_path = work / "spec2.json"
            write_json(spec2_path, spec2)
            paths2 = output_paths(work, prefix="constant")
            build_in_process(data2, spec2_path, paths2)
            svg2 = assert_real_outputs(self, paths2)
            mapping2 = json.loads(paths2["mapping"].read_text(encoding="utf-8"))
            heat2 = mapping2["panels"][0]["heatmap"]
            self.assertTrue(heat2["constant_range_expanded"])
            self.assertEqual(heat2["matrix"], [[7.0, 7.0], [7.0, 7.0]])
            self.assertEqual(heat2["norm_limits"], [6.5, 7.5])
            self.assertTrue(heat2["show_values"])
            self.assertEqual(mapping2["cells"][0]["value_text_artist_id"], "panel-c-celltext-0-0")
            self.assertIn("panel-c-celltext-0-0", svg2["id_set"])
            self.assertIn("7.00", svg2["texts"])
            self.assertIn("All heatmap cell values are equal", " ".join(mapping2["limitations"]))
            self.assertIn("value_format '.2f'", " ".join(mapping2["limitations"]))

    def test_shared_legend_shared_labels_tsv_and_default_proportional_size(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            data = work / "data.tsv"
            write_table(data, ["x", "y", "s", "p"], [
                ["1", "2", "A", "1"], ["2", "3", "A", "1"],
                ["1", "4", "B", "1"], ["2", "5", "B", "1"],
                ["1", "3", "A", "2"], ["2", "4", "A", "2"],
                ["1", "5", "B", "2"], ["2", "6", "B", "2"],
            ], delimiter="\t")
            spec = {
                "title": "Shared figure", "shared_x_label": "Shared X",
                "shared_y_label": "Shared Y", "shared_legend": True,
                "layout": {"rows": 1, "cols": 2},
                "panels": [
                    {"id": "p1", "chart_type": "line", "x_field": "x", "y_field": "y",
                     "x_type": "number", "series_field": "s",
                     "row_filter": {"field": "p", "value": "1"}},
                    {"id": "p2", "chart_type": "scatter", "x_field": "x", "y_field": "y",
                     "x_type": "number", "series_field": "s",
                     "row_filter": {"field": "p", "value": "2"}},
                ],
            }
            spec_path = work / "spec.json"
            write_json(spec_path, spec)
            paths = output_paths(work)
            build_in_process(data, spec_path, paths)
            svg = assert_real_outputs(self, paths)
            mapping = json.loads(paths["mapping"].read_text(encoding="utf-8"))
            assert_mapping_matches_outputs(self, paths, mapping)
            self.assertEqual(mapping["sources"][0]["delimiter"], "tsv")
            self.assertEqual(mapping["sources"][0]["delimiter_char"], "\t")
            figure = mapping["figure"]
            self.assertEqual(figure["width_in"], 10.0)
            self.assertEqual(figure["height_in"], 4.4)
            self.assertTrue(figure["width_in_defaulted"])
            self.assertTrue(figure["height_in_defaulted"])
            legend = figure["figure_legend"]
            self.assertTrue(legend["present"])
            self.assertEqual(legend["labels"], ["A", "B"])
            self.assertIn("figure-legend", svg["id_set"])
            self.assertIn(legend["artist_id"], svg["id_set"])
            for artist_id in legend["label_artist_ids"] + legend["handle_artist_ids"]:
                self.assertIn(artist_id, svg["id_set"])
            for gid in ("figure-title", "figure-x-label", "figure-y-label"):
                self.assertIn(gid, svg["id_set"])
            for text in ("Shared figure", "Shared X", "Shared Y", "A", "B"):
                self.assertIn(text, svg["texts"])
            for panel in mapping["panels"]:
                self.assertEqual(panel["legend"]["type"], "shared")
                self.assertEqual(panel["legend"]["artist_id"], "figure-legend")
            self.assertEqual([p["grid_position"] for p in mapping["panels"]],
                             [{"row": 0, "col": 0}, {"row": 0, "col": 1}])
            self.assertEqual(mapping["panels"][0]["admitted_rows"], [2, 3, 4, 5])
            self.assertEqual(mapping["panels"][1]["admitted_rows"], [6, 7, 8, 9])
            self.assertIn("shared figure legend", " ".join(mapping["limitations"]).lower())

    def test_category_annotation_limits_rendered_and_label_preservation(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            data = work / "data.csv"
            write_text(data, "group,value\nControl,1.0\nTreatment,2.0\n")
            spec = {
                "panels": [{
                    "id": "a", "chart_type": "bar", "title": "Bar annotation",
                    "x_field": "group", "y_field": "value",
                    "categories": ["Control", "Treatment"],
                    "x_label": "Condition", "y_label": "Value", "y_unit": "AU",
                    "y_min": 0, "y_max": 3, "grid": True,
                    "annotations": [
                        {"text": "above treatment", "x": "Treatment", "y": 2.5,
                         "ha": "center", "va": "bottom", "source": "synthetic spec"}
                    ],
                }],
            }
            spec_path = work / "spec.json"
            write_json(spec_path, spec)
            paths = output_paths(work)
            build_in_process(data, spec_path, paths)
            svg = assert_real_outputs(self, paths)
            mapping = json.loads(paths["mapping"].read_text(encoding="utf-8"))
            assert_mapping_matches_outputs(self, paths, mapping)
            panel = mapping["panels"][0]
            self.assertEqual(panel["limits"]["specified"], {"x_min": None, "x_max": None, "y_min": 0.0, "y_max": 3.0})
            self.assertEqual(panel["limits"]["rendered"]["y"], [0.0, 3.0])
            self.assertEqual(panel["labels"]["y"]["rendered"], "Value (AU)")
            self.assertIn("Value (AU)", svg["texts"])
            self.assertIn("above treatment", svg["texts"])
            ann = mapping["annotations"][0]
            self.assertEqual(ann["x"], 1.0)
            self.assertEqual(ann["y"], 2.5)
            self.assertEqual(ann["spec_x"], "Treatment")
            self.assertEqual(ann["source"], "synthetic spec")
            self.assertIn(ann["artist_id"], svg["id_set"])
            self.assertEqual(len(mapping["marks"]), 2)
            self.assertEqual(mapping["marks"][0]["x"], {"field": "group", "value": "Control", "parsed": None, "category_index": 0})
            self.assertEqual(mapping["marks"][1]["x"]["category_index"], 1)

    def test_rerun_updates_data_hashes_verbatim_values_and_hash_salt(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            data = work / "data.csv"
            write_text(data, "group,value\nA,1.25\nB,2.5\n")
            spec = {
                "title": "Synthetic hash check",
                "panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value"}],
            }
            spec_path = work / "spec.json"
            write_json(spec_path, spec)
            paths = output_paths(work)
            build_in_process(data, spec_path, paths)
            first = json.loads(paths["mapping"].read_text(encoding="utf-8"))
            self.assertEqual(first["marks"][1]["y"], {"field": "value", "value": "2.5", "parsed": 2.5})
            first_svg_hash = sha(paths["svg"])
            first_spec_hash = sha(spec_path)

            write_text(data, "group,value\nA,1.25\nB,3.75\n")
            build_in_process(data, spec_path, paths)
            second = json.loads(paths["mapping"].read_text(encoding="utf-8"))
            self.assertNotEqual(first["hashes"]["data_sha256"], second["hashes"]["data_sha256"])
            self.assertEqual(second["hashes"]["data_sha256"], sha(data))
            self.assertEqual(second["hashes"]["spec_sha256"], first_spec_hash)
            self.assertEqual(second["marks"][1]["y"], {"field": "value", "value": "3.75", "parsed": 3.75})
            self.assertNotEqual(first_svg_hash, sha(paths["svg"]))
            assert_mapping_matches_outputs(self, paths, second)

            # deterministic SVG hash salt changes SVG serialization, not data mappings
            spec_a = dict(spec, hash_salt="salt-alpha")
            spec_b = dict(spec, hash_salt="salt-beta")
            spec_a_path, spec_b_path = work / "salt-a.json", work / "salt-b.json"
            write_json(spec_a_path, spec_a)
            write_json(spec_b_path, spec_b)
            paths_a, paths_b = output_paths(work, prefix="salta"), output_paths(work, prefix="saltb")
            build_in_process(data, spec_a_path, paths_a)
            build_in_process(data, spec_b_path, paths_b)
            map_a = json.loads(paths_a["mapping"].read_text(encoding="utf-8"))
            map_b = json.loads(paths_b["mapping"].read_text(encoding="utf-8"))
            self.assertEqual(map_a["hashes"]["svg_hash_salt"], "salt-alpha")
            self.assertEqual(map_b["hashes"]["svg_hash_salt"], "salt-beta")
            self.assertEqual(map_a["hashes"]["data_sha256"], map_b["hashes"]["data_sha256"])
            self.assertNotEqual(map_a["hashes"]["svg_sha256"], map_b["hashes"]["svg_sha256"])
            build_in_process(data, spec_a_path, paths_a)
            regenerated = json.loads(paths_a["mapping"].read_text(encoding="utf-8"))
            self.assertEqual(map_a["hashes"]["svg_sha256"], regenerated["hashes"]["svg_sha256"])
            self.assertEqual(map_a["hashes"]["pdf_sha256"], regenerated["hashes"]["pdf_sha256"])
            self.assertEqual(map_a["hashes"]["png_sha256"], regenerated["hashes"]["png_sha256"])

            # quoted multiline records keep physical start/end line numbers in the adapter reader
            multiline = work / "multiline.csv"
            write_text(multiline, 'group,value,note\nA,1.5,"first\nsecond"\nB,2.5,plain\n')
            table = mc.read_table(multiline, "auto")
            self.assertEqual([(row["__source_row"], row["__source_end_row"]) for row in table["rows"]],
                             [(2, 3), (4, 4)])
            self.assertEqual(table["sha256"], sha(multiline))
            self.assertEqual([row["group"] for row in table["rows"]], ["A", "B"])


@unittest.skipUnless(HAS_MPL, "matplotlib/numpy not available in this test runtime")
class MatplotlibChartFailureTests(unittest.TestCase):
    def expect_failure(self, spec, pattern=None, csv_text=None, headers=None, rows=None,
                       delimiter=","):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            if csv_text is not None:
                data = work / "data.csv"
                write_text(data, csv_text)
            elif headers is not None and rows is not None:
                data = work / "data.csv"
                write_table(data, headers, rows, delimiter=delimiter)
            else:
                data = work / "data.csv"
                write_text(data, "group,value\nA,1.0\nB,2.0\n")
            spec_path = work / "spec.json"
            if isinstance(spec, str):
                write_text(spec_path, spec)
            else:
                write_json(spec_path, spec)
            paths = output_paths(work)
            with self.assertRaises(mc.ChartError) as context:
                build_in_process(data, spec_path, paths)
            if pattern is not None:
                self.assertRegex(str(context.exception), pattern)
            for path in paths.values():
                self.assertFalse(path.exists(), f"unexpected output after failure: {path}")
            return str(context.exception)

    def test_missing_columns_nonfinite_negative_error_and_malformed_input(self):
        base_spec = {"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value"}]}
        self.expect_failure(
            {"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "absent"}]},
            r"missing columns in data: absent",
        )
        for raw, pattern in (("NaN", r"not finite"), ("inf", r"not finite"), ("abc", r"not numeric"), ("", r"is empty")):
            with self.subTest(raw=raw):
                self.expect_failure(base_spec, pattern, csv_text=f"group,value\nA,1.0\nB,{raw}\n")
        self.expect_failure(
            {"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value",
                         "error_field": "err", "error_label": "supplied SD"}]},
            r"must be nonnegative",
            csv_text="group,value,err\nA,1.0,-0.5\nB,2.0,0.2\n",
        )
        self.expect_failure(base_spec, r"has 3 cells; expected 2", csv_text="group,value\nA,1.0\nB,2.0,extra\n")
        self.expect_failure(base_spec, r"blank record at physical line 3", csv_text="group,value\nA,1.0\n\nB,2.0\n")
        self.expect_failure(base_spec, r"duplicate headers", csv_text="group,group\nA,1.0\n")
        self.expect_failure(base_spec, r"no data rows", csv_text="group,value\n")
        self.expect_failure(spec="{not json", pattern=r"not valid UTF-8 JSON", csv_text="group,value\nA,1.0\n")
        # missing files are reported clearly
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            paths = output_paths(work)
            with self.assertRaises(mc.ChartError) as context:
                mc.build_chart_files(work / "absent.csv", work / "spec.json", paths["svg"],
                                     paths["pdf"], paths["png"], paths["mapping"])
            self.assertRegex(str(context.exception), r"data file not found|specification file not found")

    def test_unsupported_configuration_and_schema_keys(self):
        base_data = "group,value,err,x,s\nA,1.0,0.2,1.0,S1\nB,2.0,0.3,2.0,S2\n"
        self.expect_failure({"panels": [{"id": "a", "chart_type": "pie", "x_field": "group", "y_field": "value"}]},
                            r"chart_type must be one of", csv_text=base_data)
        self.expect_failure({"extra": True, "panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value"}]},
                            r"unsupported key\(s\): extra", csv_text=base_data)
        self.expect_failure({"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value", "y_scal": "log"}]},
                            r"unsupported key\(s\): y_scal", csv_text=base_data)
        self.expect_failure({"panels": [{"id": "a", "chart_type": "scatter", "x_field": "x", "y_field": "value",
                                         "x_type": "number", "x_scale": "symlog"}]},
                            r"x_scale must be 'linear' or 'log'", csv_text=base_data)
        self.expect_failure({"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value", "y_scale": "log"}]},
                            r"bar charts do not support y_scale='log'", csv_text=base_data)
        self.expect_failure({"panels": [{"id": "a", "chart_type": "line", "x_field": "group", "y_field": "value", "x_scale": "log"}]},
                            r"requires x_type='number'", csv_text=base_data)
        self.expect_failure({"panels": [{"id": "a", "chart_type": "errorbar", "x_field": "x", "y_field": "value",
                                         "x_type": "number"}]},
                            r"require error_field", csv_text=base_data)
        self.expect_failure({"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value",
                                         "error_field": "err"}]},
                            r"error_label must state", csv_text=base_data)
        self.expect_failure({"panels": [{"id": "a", "chart_type": "errorbar", "x_field": "x", "y_field": "value",
                                         "x_type": "number", "error_field": "err", "error_label": "SD", "line_order": "x"}]},
                            r"line_order requires connect=true", csv_text=base_data)
        self.expect_failure({"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value",
                                         "series": [{"name": "S1", "color": "notacolor"}]}]},
                            r"not a valid color", csv_text="group,value,s\nA,1.0,S1\nB,2.0,S1\n")
        self.expect_failure({"panels": [{"id": "a", "chart_type": "heatmap", "x_field": "group", "y_field": "s",
                                         "value_field": "value", "colormap": "not-a-colormap"}]},
                            r"not a registered matplotlib colormap", csv_text="group,s,value\nA,X,1\nB,Y,2\n")
        self.expect_failure({"font_family": "NoSuchFontXYZ123", "panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value"}]},
                            r"is not available in this runtime", csv_text=base_data)

    def test_heatmap_matrix_log_and_limit_failures(self):
        long_spec = {"panels": [{"id": "h", "chart_type": "heatmap", "x_field": "x", "y_field": "y", "value_field": "v"}]}
        self.expect_failure(long_spec, r"duplicates heatmap cell",
                            csv_text="x,y,v\nA,P,1.0\nA,P,2.0\n")
        self.expect_failure(long_spec, r"heatmap matrix is incomplete",
                            csv_text="x,y,v\nA,P,1.0\nB,P,2.0\nA,Q,3.0\n")
        self.expect_failure(long_spec, r"not numeric", csv_text="x,y,v\nA,P,abc\n")
        self.expect_failure(long_spec, r"not finite", csv_text="x,y,v\nA,P,nan\n")
        self.expect_failure({"panels": [{"id": "h", "chart_type": "heatmap", "x_field": "x", "y_field": "y",
                                         "value_field": "v", "value_min": 2.0}]},
                            r"value_min=2.0 clips smallest cell value 1.0",
                            csv_text="x,y,v\nA,P,1.0\nB,P,2.0\n")
        self.expect_failure({"panels": [{"id": "h", "chart_type": "heatmap", "x_field": "x", "y_field": "y",
                                         "value_field": "v", "value_max": 1.5}]},
                            r"value_max=1.5 clips largest cell value 2.0",
                            csv_text="x,y,v\nA,P,1.0\nB,P,2.0\n")
        self.expect_failure({"panels": [{"id": "h", "chart_type": "heatmap", "row_field": "y",
                                         "value_fields": ["A", "B"], "x_field": "x", "y_field": "y",
                                         "value_field": "v"}]},
                            r"must use either", csv_text="y,A,B\nP,1,2\n")
        self.expect_failure({"panels": [{"id": "h", "chart_type": "heatmap", "row_field": "y",
                                         "value_fields": ["A", "B"]}]},
                            r"duplicates heatmap matrix row", csv_text="y,A,B\nP,1,2\nP,3,4\n")
        self.expect_failure({"panels": [{"id": "h", "chart_type": "heatmap", "row_field": "y",
                                         "value_fields": ["A", "B"]}]},
                            r"not numeric", csv_text="y,A,B\nP,1,abc\n")
        self.expect_failure({"panels": [{"id": "h", "chart_type": "heatmap", "row_field": "y",
                                         "value_fields": ["A", "B"], "annotations": [{"text": "x", "x": 0.5, "y": 0.5}]}]},
                            r"require coordinate_system='axes'", csv_text="y,A,B\nP,1,2\n")
        self.expect_failure({"panels": [{"id": "h", "chart_type": "heatmap", "row_field": "y",
                                         "value_fields": ["A"], "colorbar_label": "X", "colorbar": False}]},
                            r"colorbar_label requires colorbar=true", csv_text="y,A\nP,1\n")

        self.expect_failure({"panels": [{"id": "l", "chart_type": "line", "x_field": "x", "y_field": "y",
                                         "x_type": "number", "y_scale": "log"}]},
                            r"must be > 0 on a log y axis", csv_text="x,y\n1,0\n2,3\n")
        self.expect_failure({"panels": [{"id": "l", "chart_type": "line", "x_field": "x", "y_field": "y",
                                         "x_type": "number", "x_scale": "log"}]},
                            r"must be > 0 on a log x axis", csv_text="x,y\n-1,2\n2,3\n")
        self.expect_failure({"panels": [{"id": "l", "chart_type": "line", "x_field": "x", "y_field": "y",
                                         "x_type": "number", "y_scale": "log", "error_field": "e",
                                         "error_label": "supplied SD"}]},
                            r"error bar lower extent", csv_text="x,y,e\n1,1,1\n2,3,0.5\n")
        self.expect_failure({"panels": [{"id": "l", "chart_type": "line", "x_field": "x", "y_field": "y",
                                         "x_type": "number", "y_min": 2.5}]},
                            r"y_min=2.5 clips smallest source value 1.0", csv_text="x,y\n1,1.0\n2,3.0\n")
        self.expect_failure({"panels": [{"id": "l", "chart_type": "line", "x_field": "x", "y_field": "y",
                                         "x_type": "number", "y_max": 2.0}]},
                            r"y_max=2.0 clips largest source value 3.0", csv_text="x,y\n1,1.0\n2,3.0\n")
        self.expect_failure({"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value", "y_min": 1}]},
                            r"clips smallest source value 0.0", csv_text="group,value\nA,1.0\nB,2.0\n")
        self.expect_failure({"panels": [{"id": "l", "chart_type": "line", "x_field": "x", "y_field": "y",
                                         "x_type": "number", "y_scale": "log",
                                         "annotations": [{"text": "bad", "x": 1, "y": 0}]}]},
                            r"must be > 0 on a log y axis", csv_text="x,y\n1,2\n2,3\n")
        self.expect_failure({"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value",
                                         "annotations": [{"text": "bad", "coordinate_system": "axes", "x": 1.5, "y": 0.5}]}]},
                            r"must be <=", csv_text="group,value\nA,1.0\nB,2.0\n")

    def test_data_semantics_series_bar_and_shared_legend_failures(self):
        bar = {"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value",
                           "series_field": "s"}]}
        self.expect_failure(bar, r"duplicates bar category/series",
                            csv_text="group,value,s\nA,1,S1\nA,2,S1\n")
        self.expect_failure({"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value",
                                         "series_field": "s", "series": [{"name": "S1"}]}]},
                            r"series missing from specification: S2", csv_text="group,value,s\nA,1,S1\nB,2,S2\n")
        self.expect_failure({"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value",
                                         "series_field": "s", "series": [{"name": "S1"}, {"name": "S3"}]}]},
                            r"series not present in source data: S3", csv_text="group,value,s\nA,1,S1\nB,2,S1\n")
        self.expect_failure({"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value",
                                         "categories": ["A", "C"]}]},
                            r"categories missing from specification|not present in source data",
                            csv_text="group,value\nA,1\nB,2\n")
        self.expect_failure({"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value",
                                         "annotations": [{"text": "bad", "x": "Missing", "y": 0.5}]}]},
                            r"is not in the panel categories", csv_text="group,value\nA,1\nB,2\n")
        conflict_spec = {
            "shared_legend": True,
            "panels": [
                {"id": "p1", "chart_type": "line", "x_field": "x", "y_field": "y", "x_type": "number",
                 "series_field": "s", "series": [{"name": "A", "color": "#0072B2"}]},
                {"id": "p2", "chart_type": "line", "x_field": "x", "y_field": "y", "x_type": "number",
                 "series_field": "s", "series": [{"name": "A", "color": "#D55E00"}]},
            ],
        }
        conflict_data = "x,y,s,p\n1,1,A,1\n2,2,A,1\n1,3,A,2\n2,4,A,2\n"
        # both panels see all rows unless filtered; duplicate series data is valid for line charts
        self.expect_failure(conflict_spec, r"conflicting color style across panels", csv_text=conflict_data)
        self.expect_failure({"shared_legend": True, "panels": [
            {"id": "a", "chart_type": "line", "x_field": "group", "y_field": "value", "series_field": "s", "legend": True}]},
            r"conflicts with top-level shared_legend", csv_text="group,value,s\nA,1,S1\nB,2,S1\n")

    def test_cli_failure_exit_code_report_and_preserves_existing_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            data = work / "data.csv"
            write_text(data, "group,value\nA,1.0\nB,2.0\n")
            spec = {"panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "absent"}]}
            spec_path = work / "spec.json"
            write_json(spec_path, spec)
            paths = output_paths(work)
            paths["svg"].write_text("PRE-EXISTING-SENTINEL", encoding="utf-8")
            report = work / "report.json"
            completed = run_cli(data, spec_path, paths, report=report)
            self.assertEqual(completed.returncode, 2, completed.stdout + completed.stderr)
            self.assertIn("ERROR:", completed.stderr)
            self.assertIn("missing columns in data: absent", completed.stderr)
            self.assertEqual(paths["svg"].read_text(encoding="utf-8"), "PRE-EXISTING-SENTINEL")
            self.assertFalse(paths["pdf"].exists())
            self.assertFalse(paths["png"].exists())
            self.assertFalse(paths["mapping"].exists())
            report_data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(report_data["status"], "failed")
            self.assertIn("missing columns in data: absent", report_data["error"])


class StyleProfileTests(unittest.TestCase):
    @unittest.skipUnless(HAS_MPL, "matplotlib and numpy are required")
    def test_cli_style_profile_applies_defaults_and_records_precedence(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            data = work / "data.csv"
            write_text(data, "group,value\nA,1.0\nB,2.0\n")
            profile = work / "profile.json"
            write_json(profile, {
                "schema_version": 1, "name": "Synthetic profile",
                "font_size": 11.5, "palette": ["#111111", "#222222"],
                "background": "#fefefe", "dpi": 240,
            })
            spec = {
                "panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value"}],
                "palette": ["#0072B2", "#D55E00"],
            }
            spec_path = work / "spec.json"
            write_json(spec_path, spec)
            paths = output_paths(work)
            completed = run_cli(data, spec_path, paths, style_profile=profile)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            mapping = json.loads(paths["mapping"].read_text(encoding="utf-8"))
            record = mapping["style_profile"]
            self.assertTrue(record["used"])
            self.assertEqual(record["requested_by"], "cli")
            self.assertEqual(record["name"], "Synthetic profile")
            self.assertEqual(record["sha256"], sha(profile))
            self.assertIn("font_size", record["inherited_keys"])
            self.assertIn("dpi", record["inherited_keys"])
            self.assertIn("palette", record["overridden_by_spec"])
            self.assertNotIn("palette", record["inherited_keys"])
            # Explicit spec palette wins; inherited background/dpi are applied.
            self.assertEqual(mapping["figure"]["font_size"], 11.5)
            self.assertEqual(mapping["figure"]["background"], "#fefefe")
            self.assertEqual(mapping["figure"]["dpi"], 240)
            used_palette = {mark["series"]["style"]["color"] for mark in mapping["marks"]}
            self.assertTrue(used_palette.issubset({"#0072B2", "#D55E00"}))
            assert_real_outputs(self, paths)
            assert_mapping_matches_outputs(self, paths, mapping)

    @unittest.skipUnless(HAS_MPL, "matplotlib and numpy are required")
    def test_spec_relative_style_profile_and_explicit_override(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            data = work / "data.csv"
            write_text(data, "group,value\nA,1.0\nB,2.0\n")
            profile = work / "profile.json"
            write_json(profile, {
                "font_size": 12.0, "background": "#fafafa", "palette": ["#123456", "#654321"],
            })
            spec = {
                "style_profile": "profile.json",
                "background": "#ffffff",
                "panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value"}],
            }
            spec_path = work / "spec.json"
            write_json(spec_path, spec)
            paths = output_paths(work)
            result = build_in_process(data, spec_path, paths)
            self.assertEqual(result["status"], "ok")
            mapping = json.loads(paths["mapping"].read_text(encoding="utf-8"))
            record = mapping["style_profile"]
            self.assertEqual(record["requested_by"], "spec")
            self.assertEqual(record["spec_reference"], "profile.json")
            self.assertIn("font_size", record["inherited_keys"])
            self.assertIn("background", record["overridden_by_spec"])
            self.assertEqual(mapping["figure"]["background"], "#ffffff")
            self.assertEqual(mapping["figure"]["font_size"], 12.0)
            self.assertNotIn("style_profile", mapping["figure"])

    @unittest.skipUnless(HAS_MPL, "matplotlib and numpy are required")
    def test_style_profile_failures_are_clear_and_atomic(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            data = work / "data.csv"
            write_text(data, "group,value\nA,1.0\nB,2.0\n")
            spec = {
                "style_profile": "profile.json",
                "panels": [{"id": "a", "chart_type": "bar", "x_field": "group", "y_field": "value"}],
            }
            spec_path = work / "spec.json"
            write_json(spec_path, spec)
            paths = output_paths(work)
            paths["svg"].write_text("PRE-EXISTING-SENTINEL", encoding="utf-8")
            profile = work / "profile.json"
            write_json(profile, {"not_a_style_key": 1})
            with self.assertRaisesRegex(mc.ChartError, r"unsupported key"):
                build_in_process(data, spec_path, paths)
            self.assertEqual(paths["svg"].read_text(encoding="utf-8"), "PRE-EXISTING-SENTINEL")
            self.assertFalse(paths["mapping"].exists())
            profile.write_text("{not json", encoding="utf-8")
            with self.assertRaisesRegex(mc.ChartError, r"style profile is not valid UTF-8 JSON"):
                build_in_process(data, spec_path, paths)
            profile.unlink()
            with self.assertRaisesRegex(mc.ChartError, r"style profile not found"):
                build_in_process(data, spec_path, paths)
            spec["style_profile"] = "spec.json"
            write_json(spec_path, spec)
            with self.assertRaisesRegex(mc.ChartError, r"must not point to the chart specification itself"):
                build_in_process(data, spec_path, paths)


if __name__ == "__main__":
    unittest.main()
