#!/usr/bin/env python3
"""Synthetic SVG edit/inventory/render tests; no official case content."""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import edit_svg
import render_svg
import svg_inspect
from build_svg import build


SOURCE_SVG = """<?xml version="1.0" encoding="UTF-8"?>
<!-- keep-this-comment byte-for-byte -->
<svg xmlns="http://www.w3.org/2000/svg" width="240" height="140" viewBox="0 0 240 140">
  <rect id="background" x="0" y="0" width="240" height="140" fill="#ffffff"/>
  <g id="pump" data-kind="component">
    <text id="label-pump" x="20" y="60" font-size="16" fill="#000000">Old pump</text>
    <text id="multi" x="20" y="90" font-size="12" fill="#000000"><tspan id="span-1" x="20" dy="0">Line one</tspan><tspan id="span-2" x="20" dy="14">Line two</tspan></text>
  </g>
</svg>
"""


def write_ops(path: Path, operations):
    path.write_text(json.dumps({"operations": operations}, ensure_ascii=False), encoding="utf-8")


class SvgEditTests(unittest.TestCase):
    def test_text_attribute_edits_preserve_unrelated_bytes_and_ids(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            source = root / "source.svg"
            source.write_bytes(SOURCE_SVG.encode("utf-8"))
            original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
            operations = root / "operations.json"
            write_ops(operations, [
                {"op": "replace_text", "target_id": "label-pump", "text": "P-101 新泵 & 阀门",
                 "reason": "synthetic source-bound label correction", "source_refs": ["L1"]},
                {"op": "set_attribute", "target_id": "label-pump", "attribute": "fill", "value": "#123456",
                 "reason": "synthetic contrast edit"},
                {"op": "set_attribute", "target": "root", "attribute": "viewBox", "value": "0 0 240 140",
                 "reason": "synthetic root attribute edit"},
                {"op": "replace_text", "target_id": "multi", "text": "Collapsed label",
                 "reason": "synthetic tspan edit", "source_refs": ["L1"]},
                {"op": "remove_attribute", "target_id": "pump", "attribute": "data-kind",
                 "reason": "synthetic layout metadata cleanup"},
            ])
            output = root / "edited.svg"
            report_path = root / "edit-report.json"
            with contextlib.redirect_stdout(io.StringIO()):
                code = edit_svg.main(["--source", str(source), "--operations", str(operations),
                                      "--output", str(output), "--report", str(report_path)])
            self.assertEqual(code, 0)
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), original_hash)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "pass")
            self.assertEqual(report["source"]["sha256"], original_hash)
            self.assertEqual(report["output"]["sha256"], hashlib.sha256(output.read_bytes()).hexdigest())
            self.assertEqual(report["source"]["bytes"], len(SOURCE_SVG.encode("utf-8")))
            self.assertEqual(report["output"]["bytes"], len(output.read_bytes()))
            self.assertTrue(report["preservation"]["all_source_ids_retained"])
            self.assertEqual(report["preservation"]["source_ids"],
                             ["background", "label-pump", "multi", "pump", "span-1", "span-2"])
            self.assertEqual(len(report["changes"]), 5)
            data = output.read_bytes()
            self.assertIn(b"<!-- keep-this-comment byte-for-byte -->", data)
            self.assertIn(b'  <rect id="background" x="0" y="0" width="240" height="140" fill="#ffffff"/>\n', data)
            xml = ET.fromstring(data)
            by_id = {node.get("id"): node for node in xml.iter() if node.get("id")}
            self.assertEqual(set(by_id), set(report["preservation"]["source_ids"]))
            self.assertEqual("".join(by_id["label-pump"].itertext()), "P-101 新泵 & 阀门")
            self.assertEqual(by_id["label-pump"].get("fill"), "#123456")
            self.assertEqual(xml.get("viewBox"), "0 0 240 140")
            self.assertEqual(len(by_id["multi"].findall("{http://www.w3.org/2000/svg}tspan")), 2)
            self.assertEqual([node.text or "" for node in by_id["multi"].findall("{http://www.w3.org/2000/svg}tspan")],
                             ["Collapsed label", ""])
            self.assertIsNone(by_id["pump"].get("data-kind"))
            self.assertEqual(report["changes"][3]["tspans_retained"], 2)
            self.assertEqual(report["changes"][3]["tspans_collapsed"], 1)

    def test_refuses_duplicate_ids_duplicate_operations_and_overlapping_edits(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            duplicate = root / "duplicate.svg"
            duplicate.write_text('<svg xmlns="http://www.w3.org/2000/svg"><rect id="same"/><rect id="same"/></svg>', encoding="utf-8")
            operations = root / "operations.json"
            write_ops(operations, [{"op": "set_attribute", "target_id": "same", "attribute": "fill", "value": "#000000", "reason": "synthetic"}])
            report_path = root / "failed.json"
            with contextlib.redirect_stderr(io.StringIO()):
                code = edit_svg.main(["--source", str(duplicate), "--operations", str(operations),
                                      "--output", str(root / "out.svg"), "--report", str(report_path)])
            self.assertEqual(code, 2)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            self.assertIn("duplicate SVG id", report["error"])
            self.assertFalse((root / "out.svg").exists())

            source = root / "source.svg"
            source.write_text(SOURCE_SVG, encoding="utf-8")
            write_ops(operations, [
                {"op": "set_attribute", "target_id": "label-pump", "attribute": "fill", "value": "#111111", "reason": "one"},
                {"op": "set_attribute", "target_id": "label-pump", "attribute": "fill", "value": "#222222", "reason": "two"},
            ])
            with self.assertRaisesRegex(edit_svg.EditError, "duplicate operation"):
                edit_svg.edit(source, operations, root / "dupe.svg")
            write_ops(operations, [
                {"op": "replace_text", "target_id": "multi", "text": "Whole", "reason": "parent edit", "source_refs": ["L1"]},
                {"op": "replace_text", "target_id": "span-1", "text": "Child", "reason": "child edit", "source_refs": ["L1"]},
            ])
            with self.assertRaisesRegex(edit_svg.EditError, "overlapping source edits"):
                edit_svg.edit(source, operations, root / "overlap.svg")
            self.assertFalse((root / "overlap.svg").exists())
            write_ops(operations, [
                {"op": "replace_text", "target": "root", "text": "not allowed", "reason": "synthetic", "source_refs": ["L1"]},
            ])
            with self.assertRaisesRegex(edit_svg.EditError, "root SVG cannot be replaced as text"):
                edit_svg.edit(source, operations, root / "root-text.svg")

    def test_refuses_output_equals_source_and_reports_missing_id(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            source = root / "source.svg"
            source.write_text(SOURCE_SVG, encoding="utf-8")
            operations = root / "operations.json"
            write_ops(operations, [{"op": "set_attribute", "target_id": "absent", "attribute": "fill", "value": "#000000", "reason": "synthetic"}])
            report_path = root / "failed.json"
            with contextlib.redirect_stderr(io.StringIO()):
                code = edit_svg.main(["--source", str(source), "--operations", str(operations),
                                      "--output", str(source), "--report", str(report_path)])
            self.assertEqual(code, 2)
            self.assertIn("source and output must differ", json.loads(report_path.read_text(encoding="utf-8"))["error"])
            with self.assertRaisesRegex(edit_svg.EditError, "SVG id not found"):
                edit_svg.edit(source, operations, root / "out.svg")

    def test_svg_inspect_derived_ids_preserve_text_and_whitespace(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            source = root / "source.svg"
            source.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="80">'
                '<rect width="200" height="80" fill="#fff"/>'
                '<text x="10" y="40" font-size="14">Alpha <tspan>Beta</tspan></text></svg>', encoding="utf-8")
            report_path = root / "inventory.json"
            derived = root / "derived.svg"
            with contextlib.redirect_stdout(io.StringIO()):
                code = svg_inspect.main(["--source", str(source), "--report", str(report_path),
                                         "--output-with-ids", str(derived)])
            self.assertEqual(code, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["counts"]["missing_ids"].get("text"), 1)
            self.assertEqual(report["counts"]["missing_ids"].get("tspan"), 1)
            self.assertEqual(report["derived_copy"]["assigned_count"], 3)
            self.assertEqual(report["derived_copy"]["sha256"], hashlib.sha256(derived.read_bytes()).hexdigest())
            source_root = ET.fromstring(source.read_bytes())
            derived_root = ET.fromstring(derived.read_bytes())
            source_text = next(node for node in source_root.iter() if node.tag.endswith("text"))
            derived_text = next(node for node in derived_root.iter() if node.tag.endswith("text"))
            self.assertTrue(derived_text.get("id"))
            self.assertEqual(derived_text.text, source_text.text)
            self.assertEqual([child.tail for child in derived_text], [child.tail for child in source_text])
            self.assertEqual("".join(derived_text.itertext()), "Alpha Beta")
            self.assertTrue(all(node.get("id") for node in derived_root.iter()
                                if node.tag.rsplit("}", 1)[-1] in {"rect", "text", "tspan"}))

    def test_source_inspect_edit_render_path(self):
        model = json.loads((ROOT / "examples" / "model.json").read_text(encoding="utf-8"))
        svg, _warnings = build(model)
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            source = root / "source.svg"
            source.write_text(svg, encoding="utf-8")
            inventory_path = root / "inventory.json"
            with_ids = root / "source-with-ids.svg"
            with contextlib.redirect_stdout(io.StringIO()):
                code = svg_inspect.main(["--source", str(source), "--report", str(inventory_path),
                                         "--output-with-ids", str(with_ids)])
            self.assertEqual(code, 0)
            inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
            self.assertGreater(inventory["derived_copy"]["assigned_count"], 0)
            label = next(item for item in inventory["derived_copy"]["assigned_ids"]
                         if item["tag"] == "text" and item.get("text") and "P-101" in item["text"])
            operations = root / "operations.json"
            write_ops(operations, [
                {"op": "replace_text", "target_id": label["id"], "text": "P-101 Synthetic feed pump (edited)",
                 "reason": "synthetic end-to-end edit", "source_refs": ["L1"]},
                {"op": "set_attribute", "target": "root", "attribute": "viewBox", "value": "0 0 900 600",
                 "reason": "synthetic root geometry confirmation"},
            ])
            edited = root / "edited.svg"
            edit_report = root / "edit-report.json"
            with contextlib.redirect_stdout(io.StringIO()):
                code = edit_svg.main(["--source", str(with_ids), "--operations", str(operations),
                                      "--output", str(edited), "--report", str(edit_report)])
            self.assertEqual(code, 0)
            report = json.loads(edit_report.read_text(encoding="utf-8"))
            self.assertEqual(report["output"]["sha256"], hashlib.sha256(edited.read_bytes()).hexdigest())
            self.assertIn("P-101 Synthetic feed pump (edited)", edited.read_text(encoding="utf-8"))
            self.assertEqual(set(report["preservation"]["source_ids"]),
                             {node.get("id") for node in ET.fromstring(edited.read_bytes()).iter() if node.get("id")})
            pdf, png = root / "edited.pdf", root / "edited.png"
            log, render_report = root / "render-log.json", root / "render-report.json"
            with patch.object(sys, "argv", ["render_svg.py", "--svg", str(edited), "--pdf", str(pdf),
                                            "--png", str(png), "--dpi", "72", "--render-log", str(log),
                                            "--report", str(render_report)]), contextlib.redirect_stdout(io.StringIO()):
                code = render_svg.main()
            if code != 0:
                failure = json.loads(render_report.read_text(encoding="utf-8"))
                if "renderer" in (failure.get("error") or "").lower() or "no local" in (failure.get("error") or "").lower():
                    self.skipTest("no local SVG renderer installed: " + failure.get("error", ""))
            self.assertEqual(code, 0)
            self.assertTrue(pdf.read_bytes().startswith(b"%PDF-"))
            self.assertTrue(png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
            render_data = json.loads(render_report.read_text(encoding="utf-8"))
            self.assertEqual(render_data["status"], "pass")
            log_data = json.loads(log.read_text(encoding="utf-8"))
            self.assertEqual(log_data["source"]["sha256"], hashlib.sha256(edited.read_bytes()).hexdigest())
            self.assertEqual(log_data["visual_inspection"]["status"], "unreviewed")


if __name__ == "__main__":
    unittest.main()
