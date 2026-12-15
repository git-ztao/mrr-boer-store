"""Synthetic success/failure regressions; no official case content or formal outputs."""
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import textwrap
import unittest
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_chart
import edit_svg
import render_chart
import validate_chart
import validate_common
from chart_common import fit_text, wrap_text


def fixture():
    return {"chart_type": "bar", "x_field": "group", "y_field": "value",
            "title": "Synthetic chart", "x_label": "Group", "y_label": "Response (unit)",
            "metadata": {"synthetic": True}}


def png_bytes():
    def chunk(kind, payload):
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xffffffff)
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00\x00")) + chunk(b"IEND", b"")


def pdf_bytes(xref_offset=None):
    prefix = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    offset = len(prefix) if xref_offset is None else xref_offset
    xref = b"xref\n0 2\n0000000000 65535 f \n0000000009 00000 n \ntrailer\n<< /Root 1 0 R >>\n"
    return prefix + xref + b"startxref\n" + str(offset).encode() + b"\n%%EOF\n"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def make_fake_renderer(directory, fail=False):
    path = Path(directory) / "fake_renderer.py"
    path.write_text(textwrap.dedent(f"""\
        import pathlib, sys
        if {fail!r}:
            raise SystemExit(9)
        output, kind = pathlib.Path(sys.argv[2]), sys.argv[3]
        output.write_bytes({png_bytes()!r} if kind == 'png' else {pdf_bytes()!r})
        """), encoding="utf-8")
    return path


def render_command(fake, svg, pdf, png, mapping, report):
    command = f"{sys.executable} {fake} {{input}} {{output}} {{format}}"
    return [sys.executable, str(ROOT / "scripts" / "render_chart.py"),
            "--svg", str(svg), "--pdf", str(pdf), "--png", str(png),
            "--provenance", str(mapping), "--report", str(report),
            "--renderer", "command", "--command", command,
            "--renderer-version", "synthetic-renderer-1"]


def build_files(directory, raw=None, csv_text="group,value\nA,1.25\nB,2.5\n"):
    work = Path(directory)
    spec, data = work / "spec.json", work / "data.csv"
    svg, mapping = work / "chart.svg", work / "data-mapping.json"
    spec.write_text(json.dumps(raw or fixture()), encoding="utf-8")
    data.write_text(csv_text, encoding="utf-8", newline="")
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_chart.py"),
                             "--data", str(data), "--spec", str(spec), "--output", str(svg),
                             "--mapping", str(mapping), "--strict"], capture_output=True, text=True)
    return spec, data, svg, mapping, result


class ChartBuilderTests(unittest.TestCase):
    def test_exact_mapping_editable_svg_and_determinism(self):
        with tempfile.TemporaryDirectory() as directory:
            spec, data, svg_path, mapping, result = build_files(directory)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            first = svg_path.read_bytes()
            again = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_chart.py"),
                                    "--data", str(data), "--spec", str(spec), "--output", str(svg_path),
                                    "--mapping", str(mapping), "--strict"], capture_output=True, text=True)
            self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
            self.assertEqual(first, svg_path.read_bytes())
            root = ET.fromstring(first)
            marks = [element for element in root.iter() if element.get("data-source-row")]
            self.assertEqual([mark.get("data-y-raw") for mark in marks], ["1.25", "2.5"])
            self.assertEqual([mark.get("data-source-row") for mark in marks], ["2", "3"])
            self.assertEqual(json.loads(result.stdout)["marks"], 2)
            self.assertIsNotNone(next(element for element in root.iter() if element.get("id") == "title-text"))

    def test_packaged_synthetic_example_rebuilds_exactly(self):
        spec_path = ROOT / "examples" / "synthetic-spec.json"
        data_path = ROOT / "examples" / "synthetic-data.csv"
        raw = build_chart.parse(spec_path)
        headers, rows, digest = build_chart.read_csv(data_path)
        series, categories, points = build_chart.prepare(raw, headers, rows)
        svg, warnings = build_chart.build(raw, series, categories, points, data_path, digest)
        self.assertEqual(warnings, [])
        self.assertEqual(svg, (ROOT / "examples" / "synthetic.svg").read_text(encoding="utf-8"))
        mapping = build_chart.make_mapping(raw, headers, rows, points, data_path, digest)
        packaged = json.loads((ROOT / "examples" / "synthetic-mapping.json").read_text(encoding="utf-8"))
        self.assertEqual(mapping["marks"], packaged["marks"])
        self.assertEqual(mapping["counters"], packaged["counters"])

    def test_multiline_csv_uses_physical_start_and_end_lines(self):
        content = 'group,value,note\nA,1.25,"first\nsecond"\nB,2.5,plain\n'
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / "multiline.csv"
            data.write_text(content, encoding="utf-8", newline="")
            headers, rows, _ = build_chart.read_csv(data)
            self.assertEqual([(row["__source_row"], row["__source_end_row"]) for row in rows], [(2, 3), (4, 4)])
            spec = build_chart.parse(self._spec(directory, fixture()))
            series, categories, points = build_chart.prepare(spec, headers, rows)
            svg, warnings = build_chart.build(spec, series, categories, points, data, sha(data))
            self.assertEqual(warnings, [])
            self.assertIn('data-source-end-row="3"', svg)
            self.assertIn('id="mark-r4"', svg)

    def _spec(self, directory, raw):
        path = Path(directory) / "spec.json"
        path.write_text(json.dumps(raw), encoding="utf-8")
        return path

    def test_multiline_mapped_value_roundtrips_through_xml_attributes(self):
        with tempfile.TemporaryDirectory() as directory:
            spec, data, svg, mapping, result = build_files(directory, csv_text='group,value\n"A\ncontrol",1.25\n')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            root = ET.parse(svg).getroot()
            mark = next(element for element in root.iter() if element.get("id") == "mark-r2")
            self.assertEqual(mark.get("data-x"), "A\ncontrol")
            self.assertEqual(mark.get("data-source-end-row"), "3")
            report = validate_chart.Report()
            validate_chart.check_svg(SimpleNamespace(svg=svg, spec=spec, data=data), report)
            self.assertTrue(report.ok, report.checks)

    def test_blank_record_and_ragged_csv_fail_with_line(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / "bad.csv"
            data.write_text("a,b\n\n1,2\n", encoding="utf-8")
            with self.assertRaisesRegex(build_chart.ChartError, "blank CSV record.*2"):
                build_chart.read_csv(data)
            data.write_text("a,b\n1,2,3\n", encoding="utf-8")
            with self.assertRaisesRegex(build_chart.ChartError, "lines 2-2.*expected 2"):
                build_chart.read_csv(data)

    def test_missing_empty_nonfinite_and_negative_values_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            raw = {"chart_type": "line", "x_field": "time", "y_field": "value", "x_type": "number"}
            spec = build_chart.parse(self._spec(directory, raw))
            headers, rows, _ = build_chart.read_csv(self._csv(directory, "time,value\n0,1\n"))
            raw["y_field"] = "missing"
            with self.assertRaisesRegex(build_chart.ChartError, "missing CSV columns"):
                build_chart.prepare(raw, headers, rows)
            with self.assertRaisesRegex(build_chart.ChartError, "finite"):
                build_chart.number("NaN", "synthetic")
            with self.assertRaisesRegex(build_chart.ChartError, "numeric"):
                build_chart.number("", "synthetic")
            raw.update({"y_field": "value", "error_field": "err", "error_label": "supplied SD"})
            headers, rows, _ = build_chart.read_csv(self._csv(directory, "time,value,err\n0,1,-0.1\n"))
            with self.assertRaisesRegex(build_chart.ChartError, "nonnegative"):
                build_chart.prepare(raw, headers, rows)

    def _csv(self, directory, content):
        path = Path(directory) / "data.csv"
        path.write_text(content, encoding="utf-8")
        return path

    def test_duplicate_bar_and_unused_legend_or_category_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            raw = fixture()
            raw["series_field"] = "series"
            raw["series"] = [{"name": "S"}, {"name": "unused"}]
            spec = build_chart.parse(self._spec(directory, raw))
            headers, rows, _ = build_chart.read_csv(self._csv(directory, "group,value,series\nA,1,S\nA,2,S\n"))
            with self.assertRaisesRegex(build_chart.ChartError, "not present in source"):
                build_chart.prepare(spec, headers, rows)
            raw["series"] = [{"name": "S"}]
            with self.assertRaisesRegex(build_chart.ChartError, "duplicates bar"):
                build_chart.prepare(raw, headers, rows)
            raw.pop("series_field")
            raw.pop("series")
            raw["categories"] = ["A", "unused"]
            headers, rows, _ = build_chart.read_csv(self._csv(directory, "group,value\nA,1\n"))
            with self.assertRaisesRegex(build_chart.ChartError, "categories not present"):
                build_chart.prepare(raw, headers, rows)

    def test_deterministic_wrapping_success_and_impossible_layout_failure(self):
        raw = fixture()
        raw.update({"width": 900, "height": 650, "title": "科研数据 synthetic title with several source-supported words and an additional clause to exercise deterministic wrapping",
                    "footnotes": ["A synthetic note that wraps deterministically without clipping its text."]})
        with tempfile.TemporaryDirectory() as directory:
            spec, data, svg, mapping, result = build_files(directory, raw)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            root = ET.parse(svg).getroot()
            title = next(element for element in root.iter() if element.get("id") == "title-text")
            self.assertGreater(len(list(title)), 1)
            raw["width"] = 320
            raw["height"] = 280
            raw["y_label"] = "An extremely long source-supported y axis label that cannot fit a tiny plot"
            spec.write_text(json.dumps(raw), encoding="utf-8")
            failure = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_chart.py"),
                                      "--data", str(data), "--spec", str(spec), "--output", str(svg)],
                                     capture_output=True, text=True)
            self.assertEqual(failure.returncode, 2)
            self.assertIn("ERROR", failure.stderr)

    def test_numeric_line_order_is_explicit_and_reconciled(self):
        raw = {"chart_type": "line", "x_field": "time", "y_field": "value", "x_type": "number",
               "line_order": "x", "title": "Synthetic line"}
        with tempfile.TemporaryDirectory() as directory:
            spec, data, svg, mapping, result = build_files(directory, raw, "time,value\n2,4\n1,2\n3,6\n")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            root = ET.parse(svg).getroot()
            line = next(element for element in root.iter() if element.get("id") == "line-series-0")
            self.assertEqual(json.loads(line.get("data-source-rows")), [3, 2, 4])
            report = validate_chart.Report()
            args = SimpleNamespace(svg=svg, spec=spec, data=data)
            context = validate_chart.check_svg(args, report)
            self.assertTrue(report.ok, report.checks)
            self.assertEqual(set(context["rows"]), {"2", "3", "4"})

    def test_mapping_ledger_contains_verbatim_values_hash_and_counters(self):
        with tempfile.TemporaryDirectory() as directory:
            _, data, _, mapping_path, result = build_files(directory)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
            self.assertEqual(mapping["sources"][0]["sha256"], sha(data))
            self.assertEqual(mapping["marks"][0]["y"]["value"], "1.25")
            self.assertEqual(mapping["counters"], {"source_rows": 2, "marks": 2, "series": 1})
            self.assertEqual(mapping["exports"], [])


class SourceEditTests(unittest.TestCase):
    def test_sparse_style_and_leaf_text_edit_preserve_unrelated_bytes(self):
        source = '<svg><!--keep--><g id="mark-r2" data-y="1.25"><rect id="bar" fill="red" x="1"/></g><text id="label">Old</text></svg>'
        edited, changes = edit_svg.apply_edits(source, [
            {"id": "bar", "attribute": "fill", "value": "#ffffff", "source_ids": ["style-1"]},
            {"id": "label", "text": "A&B", "reason": "synthetic label correction"}])
        self.assertEqual(edited, '<svg><!--keep--><g id="mark-r2" data-y="1.25"><rect id="bar" fill="#ffffff" x="1"/></g><text id="label">A&amp;B</text></svg>')
        self.assertEqual(changes[0]["after"], "#ffffff")

    def test_edit_cli_preserves_original_and_rejects_unsafe_edits(self):
        source_text = '<svg><text id="label">Old</text><g id="untouched"/></svg>'
        with tempfile.TemporaryDirectory() as directory:
            source, operations = Path(directory) / "source.svg", Path(directory) / "ops.json"
            output, report = Path(directory) / "edited.svg", Path(directory) / "edit.json"
            source.write_text(source_text, encoding="utf-8")
            operations.write_text(json.dumps([{"id": "label", "text": "New"}]), encoding="utf-8")
            command = [sys.executable, str(ROOT / "scripts" / "edit_svg.py"), "--source", str(source),
                       "--operations", str(operations), "--output", str(output), "--report", str(report)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(source.read_text(encoding="utf-8"), source_text)
            payload = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(payload["source_sha256"], sha(source))
            self.assertEqual(payload["output_sha256"], sha(output))
            same = subprocess.run(command[:-4] + ["--output", str(source), "--report", str(report)], capture_output=True, text=True)
            self.assertEqual(same.returncode, 2)
        with self.assertRaisesRegex(edit_svg.EditError, "child markup"):
            edit_svg.apply_edits('<svg><text id="label"><tspan>A</tspan></text></svg>', [{"id": "label", "text": "B"}])
        with self.assertRaisesRegex(edit_svg.EditError, "stable id"):
            edit_svg.apply_edits('<svg><g id="a"/></svg>', [{"id": "a", "attribute": "id", "value": "b"}])


class RenderAndValidationTests(unittest.TestCase):
    def test_custom_renderer_success_records_hashes_and_failure_removes_stale_records(self):
        with tempfile.TemporaryDirectory() as directory:
            _, _, svg, mapping, built = build_files(directory)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            work = Path(directory)
            pdf, png, report = work / "chart.pdf", work / "chart.png", work / "export-report.json"
            fake = make_fake_renderer(directory)
            rendered = subprocess.run(render_command(fake, svg, pdf, png, mapping, report), capture_output=True, text=True)
            self.assertEqual(rendered.returncode, 0, rendered.stdout + rendered.stderr)
            provenance = json.loads(mapping.read_text(encoding="utf-8"))
            self.assertEqual(len(provenance["exports"]), 2)
            self.assertTrue(all(record["source_sha256"] == sha(svg) for record in provenance["exports"]))
            self.assertEqual({record["sha256"] for record in provenance["exports"]}, {sha(pdf), sha(png)})
            self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["counters"]["exports_succeeded"], 2)
            failing_fake = make_fake_renderer(directory, fail=True)
            failed = subprocess.run(render_command(failing_fake, svg, pdf, png, mapping, report), capture_output=True, text=True)
            self.assertEqual(failed.returncode, 2)
            self.assertEqual(json.loads(mapping.read_text(encoding="utf-8"))["exports"], [])
            self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["counters"]["exports_failed"], 2)

    def test_missing_renderer_is_an_honest_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            _, _, svg, mapping, built = build_files(directory)
            work = Path(directory)
            report = work / "export.json"
            result = subprocess.run([sys.executable, str(ROOT / "scripts" / "render_chart.py"),
                                     "--svg", str(svg), "--pdf", str(work / "x.pdf"), "--png", str(work / "x.png"),
                                     "--provenance", str(mapping), "--report", str(report), "--renderer", "command"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("requires --command", result.stdout)

    def _complete_delivery(self, directory):
        spec, data, svg, mapping, built = build_files(directory)
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        work = Path(directory)
        pdf, png, export_report = work / "chart.pdf", work / "chart.png", work / "export-report.json"
        fake = make_fake_renderer(directory)
        rendered = subprocess.run(render_command(fake, svg, pdf, png, mapping, export_report), capture_output=True, text=True)
        self.assertEqual(rendered.returncode, 0, rendered.stdout + rendered.stderr)
        case = {"case_id": "synthetic-chart", "output_contract": {"properties": {
            "status": {"type": "string"}, "main_result": {"type": "string"},
            "sources": {"type": "array"}, "uncertainty": {"type": "array"}, "changes": {"type": "array"}}}}
        result = {"case_id": "synthetic-chart", "status": "complete", "main_result": "chart.svg",
                  "sources": ["data-1"], "uncertainty": [], "changes": [{"field": "initial"}]}
        case_path, result_path, validation = work / "case.json", work / "result.json", work / "validation.json"
        case_path.write_text(json.dumps(case), encoding="utf-8")
        result_path.write_text(json.dumps(result), encoding="utf-8")
        command = [sys.executable, str(ROOT / "scripts" / "validate_chart.py"),
                   "--case", str(case_path), "--result", str(result_path), "--data", str(data),
                   "--spec", str(spec), "--svg", str(svg), "--pdf", str(pdf), "--png", str(png),
                   "--provenance", str(mapping), "--report", str(validation)]
        return command, {"spec": spec, "data": data, "svg": svg, "mapping": mapping, "validation": validation}

    def test_complete_delivery_then_stale_export_and_complete_status_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            command, paths = self._complete_delivery(directory)
            first = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            paths["svg"].write_text(paths["svg"].read_text(encoding="utf-8") + "<!--stale-->\n", encoding="utf-8")
            second = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(second.returncode, 2, second.stdout + second.stderr)
            failed = {check["name"] for check in json.loads(paths["validation"].read_text(encoding="utf-8"))["checks"] if check["status"] == "fail"}
            self.assertIn("provenance_exports", failed)
            self.assertIn("honest_complete_status", failed)

    def test_geometry_and_verbatim_value_corruption_are_detected(self):
        with tempfile.TemporaryDirectory() as directory:
            spec, data, svg, mapping, built = build_files(directory)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            args = SimpleNamespace(svg=svg, spec=spec, data=data)
            text = svg.read_text(encoding="utf-8")
            root = ET.fromstring(text)
            mark = next(element for element in root.iter() if element.get("id") == "mark-r2")
            rectangle = next(child for child in mark if child.tag.rsplit("}", 1)[-1] == "rect")
            rectangle.set("height", "999")
            svg.write_text(ET.tostring(root, encoding="unicode"), encoding="utf-8")
            report = validate_chart.Report()
            validate_chart.check_svg(args, report)
            failed = {check["name"] for check in report.checks if check["status"] == "fail"}
            self.assertIn("source_value_geometry", failed)
            svg.write_text(text.replace('data-y-raw="1.25"', 'data-y-raw="9.99"'), encoding="utf-8")
            report = validate_chart.Report()
            validate_chart.check_svg(args, report)
            failed = {check["name"] for check in report.checks if check["status"] == "fail"}
            self.assertIn("exact_row_field_values", failed)

    def test_contract_types_and_real_png_pdf_structure(self):
        case = {"case_id": "synthetic", "output_contract": {"properties": {
            "status": {"type": "string"}, "count": {"type": "integer"}, "sources": {"type": "array"}}}}
        good = {"case_id": "synthetic", "status": "partial", "count": 1, "sources": []}
        bad = dict(good, count=True, sources="wrong")
        with tempfile.TemporaryDirectory() as directory:
            case_path, result_path = Path(directory) / "case.json", Path(directory) / "result.json"
            case_path.write_text(json.dumps(case), encoding="utf-8")
            for result, expected in ((good, True), (bad, False)):
                result_path.write_text(json.dumps(result), encoding="utf-8")
                checks = []
                validate_common.check_contract(case_path, result_path, lambda name, ok, detail: checks.append((name, ok, detail)))
                self.assertEqual(all(item[1] for item in checks), expected, checks)
            png, pdf = Path(directory) / "a.png", Path(directory) / "a.pdf"
            png.write_bytes(png_bytes())
            pdf.write_bytes(pdf_bytes())
            checks = []
            validate_common.check_png(png, lambda *args: checks.append(args))
            validate_common.check_pdf(pdf, lambda *args: checks.append(args))
            self.assertTrue(all(item[1] for item in checks), checks)
            png.write_bytes(png_bytes()[:-1])
            pdf.write_bytes(pdf_bytes(xref_offset=99999))
            checks = []
            validate_common.check_png(png, lambda *args: checks.append(args))
            validate_common.check_pdf(pdf, lambda *args: checks.append(args))
            self.assertFalse(any(item[1] for item in checks), checks)


if __name__ == "__main__":
    unittest.main()
