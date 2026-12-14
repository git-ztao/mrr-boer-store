"""Synthetic interface tests only; no official case content or prepared answers."""
import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_chart


@contextmanager
def temporary_file(suffix, text):
    descriptor, raw_path = tempfile.mkstemp(prefix=".chart-test-", suffix=suffix, dir=Path.cwd())
    os.close(descriptor)
    path = Path(raw_path)
    try:
        path.write_text(text, encoding="utf-8")
        yield path
    finally:
        path.unlink(missing_ok=True)


class ChartTests(unittest.TestCase):
    def test_exact_row_mapping_and_editable_svg(self):
        raw = {"chart_type": "bar", "x_field": "group", "y_field": "value", "x_label": "Group", "y_label": "Value"}
        with temporary_file(".json", json.dumps(raw)) as spec_path, temporary_file(".csv", "group,value\nA,1.25\nB,2.5\n") as data_path:
            spec = build_chart.parse(spec_path)
            headers, rows, digest = build_chart.read_csv(data_path)
            series, categories, points = build_chart.prepare(spec, headers, rows)
            svg, warnings = build_chart.build(spec, series, categories, points, data_path, digest)
        root = ET.fromstring(svg)
        marks = [element for element in root.iter() if element.get("data-source-row")]
        self.assertEqual([mark.get("data-y") for mark in marks], ["1.25", "2.5"])
        self.assertEqual([mark.get("data-source-row") for mark in marks], ["2", "3"])
        self.assertEqual(warnings, [])

    def test_missing_source_column_is_rejected(self):
        raw = {"chart_type": "line", "x_field": "time", "y_field": "missing", "x_type": "number"}
        with temporary_file(".json", json.dumps(raw)) as spec_path, temporary_file(".csv", "time,value\n0,1\n") as data_path:
            spec = build_chart.parse(spec_path)
            headers, rows, _ = build_chart.read_csv(data_path)
            with self.assertRaisesRegex(build_chart.ChartError, "missing CSV columns"):
                build_chart.prepare(spec, headers, rows)

    def test_nonfinite_value_is_rejected(self):
        with self.assertRaisesRegex(build_chart.ChartError, "finite"):
            build_chart.number("NaN", "synthetic value")


if __name__ == "__main__":
    unittest.main()
