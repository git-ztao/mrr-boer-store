"""Synthetic tests for SVG inspection, derived-ID copies, and sparse edit upgrades."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import edit_svg
import svg_inspect

SOURCE_SVG = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="420" viewBox="0 0 640 420" id="root-svg" role="img">\n'
    '  <!-- keep comment -->\n'
    '  <g id="keep-group" aria-label="Synthetic group">\n'
    '    <rect id="keep-rect" x="10" y="20" width="100" height="40" fill="#ffffff" stroke="#222222"/>\n'
    '    <circle cx="300" cy="80" r="12" fill="#eeeeee"/>\n'
    '    <text id="keep-text" x="30" y="45" font-family="Arial" font-size="14" fill="#111111">'
    '<tspan id="keep-span" x="30" dy="0">Line one</tspan>'
    '<tspan x="30" dy="16">Line two</tspan></text>\n'
    '    <text x="30" y="120" font-family="Arial" font-size="12">Unlabelled leaf</text>\n'
    '  </g>\n'
    '</svg>\n'
)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def local(tag):
    return tag.rsplit("}", 1)[-1]


class SvgInspectTests(unittest.TestCase):
    def test_inventory_reports_root_ids_texts_spans_and_missing_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source, report_path = work / "source.svg", work / "inventory.json"
            source.write_text(SOURCE_SVG, encoding="utf-8")
            before = source.read_bytes()
            completed = subprocess.run([
                sys.executable, str(SCRIPTS / "svg_inspect.py"),
                "--source", str(source), "--report", str(report_path),
            ], capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertEqual(source.read_bytes(), before)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["schema_version"], "1.1")
            self.assertEqual(report["source"], {"path": str(source), "sha256": sha(source), "bytes": len(before)})
            self.assertEqual(report["root"], {"width": "640", "height": "420",
                                             "viewBox": "0 0 640 420", "id": "root-svg"})
            self.assertEqual(report["counts"]["ids"], 5)
            self.assertEqual(report["counts"]["missing_ids"], {"circle": 1, "text": 1, "tspan": 1})
            self.assertEqual(report["counts"]["texts"], 2)
            self.assertEqual(report["counts"]["text_spans"], 2)
            text_by_id = {item["id"]: item for item in report["texts"]}
            self.assertEqual(text_by_id["keep-text"]["text"], "Line oneLine two")
            self.assertEqual(text_by_id["keep-text"]["child_tags"], ["tspan", "tspan"])
            self.assertTrue(text_by_id["keep-text"]["has_tspan_children"])
            self.assertIsNone(text_by_id[None]["id"])
            self.assertEqual(text_by_id[None]["text"], "Unlabelled leaf")
            self.assertEqual(text_by_id[None]["child_tags"], [])
            span_records = report["spans"]
            self.assertEqual(len(span_records), 2)
            self.assertEqual(span_records[0]["id"], "keep-span")
            self.assertEqual(span_records[0]["parent_id"], "keep-text")
            self.assertEqual(span_records[0]["text"], "Line one")
            self.assertIsNone(span_records[1]["id"])
            self.assertEqual(span_records[1]["text"], "Line two")
            self.assertNotIn("derived_copy", report)
            guidance = " ".join(report["guidance"])
            self.assertIn("--output-with-ids", guidance)
            self.assertIn("__root__", guidance)

    def test_derived_copy_adds_ids_preserving_existing_ids_text_and_geometry(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source, derived = work / "source.svg", work / "derived.svg"
            report_path, second_copy = work / "inventory.json", work / "derived-2.svg"
            source.write_text(SOURCE_SVG, encoding="utf-8")
            before = source.read_bytes()
            completed = subprocess.run([
                sys.executable, str(SCRIPTS / "svg_inspect.py"),
                "--source", str(source), "--output-with-ids", str(derived),
                "--report", str(report_path),
            ], capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertEqual(source.read_bytes(), before)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            derived_report = report["derived_copy"]
            self.assertEqual(derived_report["sha256"], sha(derived))
            self.assertEqual(derived_report["source_sha256"], sha(source))
            self.assertTrue(derived_report["source_unchanged"])
            self.assertEqual(derived_report["assigned_count"], 3)
            assigned = {item["tag"]: item for item in derived_report["assigned_ids"]}
            self.assertEqual(set(assigned), {"circle", "tspan", "text"})
            self.assertEqual(assigned["circle"]["id"], "sci-circle-0001")
            self.assertEqual(assigned["tspan"]["id"], "sci-tspan-0001")
            self.assertEqual(assigned["tspan"]["text"], "Line two")
            self.assertEqual(assigned["text"]["text"], "Unlabelled leaf")
            self.assertTrue(all(item["id"].startswith("sci-") for item in derived_report["assigned_ids"]))

            original_root = ET.fromstring(before)
            derived_root = ET.parse(derived).getroot()
            original_elements, derived_elements = list(original_root.iter()), list(derived_root.iter())
            self.assertEqual(len(original_elements), len(derived_elements))
            original_ids = {element.get("id") for element in original_elements if element.get("id")}
            derived_ids = [element.get("id") for element in derived_elements if element.get("id")]
            self.assertEqual(len(derived_ids), len(set(derived_ids)))
            self.assertTrue(original_ids.issubset(set(derived_ids)))
            for original, copy in zip(original_elements, derived_elements):
                self.assertEqual(local(original.tag), local(copy.tag))
                expected_attrs = dict(original.attrib)
                actual_attrs = dict(copy.attrib)
                actual_attrs.pop("id", None) if "id" not in expected_attrs else None
                for key, value in expected_attrs.items():
                    self.assertEqual(actual_attrs.get(key), value, (local(original.tag), key))
                if local(original.tag) != "text":
                    self.assertLessEqual(set(actual_attrs), set(expected_attrs) | {"id"})
            original_texts = ["".join(element.itertext()) for element in original_elements if local(element.tag) == "text"]
            derived_texts = ["".join(element.itertext()) for element in derived_elements if local(element.tag) == "text"]
            self.assertEqual(derived_texts, original_texts)
            self.assertEqual(derived_texts[0], "Line oneLine two")
            for key in ("width", "height", "viewBox", "id"):
                self.assertEqual(derived_root.get(key), original_root.get(key))

            again = subprocess.run([
                sys.executable, str(SCRIPTS / "svg_inspect.py"),
                "--source", str(source), "--output-with-ids", str(second_copy),
            ], capture_output=True, text=True)
            self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
            self.assertEqual(second_copy.read_bytes(), derived.read_bytes())


class SourcePreservingEditTests(unittest.TestCase):
    def test_edit_derived_copy_leaf_tspan_and_root_attributes(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source, derived = work / "source.svg", work / "derived.svg"
            inventory_path, ops_path = work / "inventory.json", work / "ops.json"
            output, report_path = work / "edited.svg", work / "edit-report.json"
            source.write_text(SOURCE_SVG, encoding="utf-8")
            inspected = subprocess.run([
                sys.executable, str(SCRIPTS / "svg_inspect.py"),
                "--source", str(source), "--output-with-ids", str(derived),
                "--report", str(inventory_path),
            ], capture_output=True, text=True)
            self.assertEqual(inspected.returncode, 0, inspected.stdout + inspected.stderr)
            report = json.loads(inventory_path.read_text(encoding="utf-8"))
            assigned = {item["tag"]: item["id"] for item in report["derived_copy"]["assigned_ids"]}
            derived_before = derived.read_bytes()
            operations = [
                {"id": assigned["text"], "text": "Edited leaf", "reason": "label correction", "source_ids": ["S1"]},
                {"id": "keep-span", "text": "Line one changed", "reason": "label correction", "source_ids": ["S1"]},
                {"id": assigned["circle"], "attribute": "fill", "value": "#abcdef"},
                {"id": "__root__", "attribute": "width", "value": 1200},
                {"id": "__root__", "attribute": "viewBox", "value": "0 0 1200 700"},
                {"id": "__root__", "attribute": "height", "remove": True},
            ]
            write_json(ops_path, operations)
            edited = subprocess.run([
                sys.executable, str(SCRIPTS / "edit_svg.py"),
                "--source", str(derived), "--operations", str(ops_path),
                "--output", str(output), "--report", str(report_path),
            ], capture_output=True, text=True)
            self.assertEqual(edited.returncode, 0, edited.stdout + edited.stderr)
            self.assertEqual(derived.read_bytes(), derived_before)
            edit_report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(edit_report["schema_version"], "1.1")
            self.assertEqual(edit_report["status"], "pass")
            self.assertEqual(edit_report["source_sha256"], sha(derived))
            self.assertEqual(edit_report["output_sha256"], sha(output))
            self.assertEqual(edit_report["warnings"], [])
            self.assertEqual(len(edit_report["changes"]), len(operations))
            changes = {change["object_id"] + "|" + change["field"]: change for change in edit_report["changes"]}
            self.assertEqual(changes[assigned["text"] + "|text"]["before"], "Unlabelled leaf")
            self.assertEqual(changes[assigned["text"] + "|text"]["after"], "Edited leaf")
            self.assertEqual(changes["keep-span|text"]["before"], "Line one")
            self.assertEqual(changes["keep-span|text"]["after"], "Line one changed")
            self.assertEqual(changes[assigned["circle"] + "|attribute:fill"]["before"], "#eeeeee")
            self.assertEqual(changes[assigned["circle"] + "|attribute:fill"]["after"], "#abcdef")
            self.assertEqual(changes["__root__|attribute:width"]["before"], "640")
            self.assertEqual(changes["__root__|attribute:width"]["after"], "1200")
            self.assertEqual(changes["__root__|attribute:height"]["before"], "420")
            self.assertIsNone(changes["__root__|attribute:height"]["after"])

            root = ET.parse(output).getroot()
            self.assertEqual(root.get("width"), "1200")
            self.assertEqual(root.get("viewBox"), "0 0 1200 700")
            self.assertIsNone(root.get("height"))
            self.assertEqual(root.get("id"), "root-svg")
            text = next(element for element in root.iter() if element.get("id") == "keep-text")
            self.assertEqual(text.get("x"), "30")
            self.assertEqual(text.get("font-size"), "14")
            tspans = [child for child in list(text) if local(child.tag) == "tspan"]
            self.assertEqual(["".join(child.itertext()) for child in tspans], ["Line one changed", "Line two"])
            edited_text = next(element for element in root.iter() if element.get("id") == assigned["text"])
            self.assertEqual("".join(edited_text.itertext()), "Edited leaf")
            output_text = output.read_text(encoding="utf-8")
            self.assertIn('<rect id="keep-rect" x="10" y="20" width="100" height="40" fill="#ffffff" stroke="#222222" />', output_text)
            self.assertNotIn('height=""', output_text)

    def test_parent_text_tspan_replacement_preserves_text_id_and_attributes(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source, output = work / "source.svg", work / "edited.svg"
            ops_path, report_path = work / "ops.json", work / "edit-report.json"
            source.write_text(SOURCE_SVG, encoding="utf-8")
            before = source.read_bytes()
            write_json(ops_path, [
                {"id": "keep-text", "text": "Combined & <safe>", "reason": "merge lines",
                 "source_ids": ["S1"], "actor": "agent"},
            ])
            completed = subprocess.run([
                sys.executable, str(SCRIPTS / "edit_svg.py"),
                "--source", str(source), "--operations", str(ops_path),
                "--output", str(output), "--report", str(report_path),
            ], capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertEqual(source.read_bytes(), before)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(len(report["changes"]), 1)
            change = report["changes"][0]
            self.assertEqual(change["object_id"], "keep-text")
            self.assertEqual(change["field"], "text")
            self.assertEqual(change["before"], "Line oneLine two")
            self.assertEqual(change["after"], "Combined & <safe>")
            self.assertTrue(change["child_markup_replaced"])
            self.assertEqual(change["replaced_child_elements"], 2)
            self.assertEqual(change["removed_child_ids"], ["keep-span"])
            self.assertEqual(len(report["warnings"]), 1)
            self.assertIn("tspan", report["warnings"][0])
            output_text = output.read_text(encoding="utf-8")
            self.assertIn(
                '<text id="keep-text" x="30" y="45" font-family="Arial" font-size="14" fill="#111111">'
                'Combined &amp; &lt;safe&gt;</text>', output_text)
            root = ET.fromstring(output_text)
            text = next(element for element in root.iter() if element.get("id") == "keep-text")
            self.assertEqual(list(text), [])
            self.assertEqual(text.text, "Combined & <safe>")
            self.assertEqual(text.get("x"), "30")
            self.assertEqual(text.get("y"), "45")
            self.assertEqual(text.get("fill"), "#111111")

    def test_edit_derived_copy_parent_replacement_reports_all_removed_child_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source, derived = work / "source.svg", work / "derived.svg"
            output, ops_path, report_path = work / "out.svg", work / "ops.json", work / "edit.json"
            source.write_text(SOURCE_SVG, encoding="utf-8")
            inspected = subprocess.run([
                sys.executable, str(SCRIPTS / "svg_inspect.py"),
                "--source", str(source), "--output-with-ids", str(derived),
            ], capture_output=True, text=True)
            self.assertEqual(inspected.returncode, 0, inspected.stdout + inspected.stderr)
            derived_before = derived.read_bytes()
            write_json(ops_path, [{"id": "keep-text", "text": "Merged from derived"}])
            edited = subprocess.run([
                sys.executable, str(SCRIPTS / "edit_svg.py"),
                "--source", str(derived), "--operations", str(ops_path),
                "--output", str(output), "--report", str(report_path),
            ], capture_output=True, text=True)
            self.assertEqual(edited.returncode, 0, edited.stdout + edited.stderr)
            self.assertEqual(derived.read_bytes(), derived_before)
            change = json.loads(report_path.read_text(encoding="utf-8"))["changes"][0]
            self.assertEqual(sorted(change["removed_child_ids"]), ["keep-span", "sci-tspan-0001"])
            root = ET.parse(output).getroot()
            text = next(element for element in root.iter() if element.get("id") == "keep-text")
            self.assertEqual(list(text), [])
            self.assertEqual(text.text, "Merged from derived")
            self.assertEqual(text.get("font-size"), "14")

    def test_edit_failure_paths_are_honest(self):
        with self.assertRaisesRegex(edit_svg.EditError, "non-tspan child markup"):
            edit_svg.apply_edits('<svg><text id="t"><a href="#x">A</a></text></svg>', [{"id": "t", "text": "B"}])
        with self.assertRaisesRegex(edit_svg.EditError, "child markup"):
            edit_svg.apply_edits('<svg><g id="g"><rect/></g></svg>', [{"id": "g", "text": "B"}])
        with self.assertRaisesRegex(edit_svg.EditError, "self-closing"):
            edit_svg.apply_edits('<svg><text id="t"/></svg>', [{"id": "t", "text": "B"}])
        with self.assertRaisesRegex(edit_svg.EditError, "stable id"):
            edit_svg.apply_edits('<svg id="r"/>', [{"id": "__root__", "attribute": "id", "value": "new"}])
        with self.assertRaisesRegex(edit_svg.EditError, "only supports attribute"):
            edit_svg.apply_edits('<svg></svg>', [{"id": "__root__", "text": "B"}])
        with self.assertRaisesRegex(edit_svg.EditError, "missing/invalid id"):
            edit_svg.apply_edits("<svg/>", [{"id": "absent", "text": "B"}])
        with self.assertRaisesRegex(edit_svg.EditError, "duplicate SVG id"):
            edit_svg.apply_edits('<svg><text id="a">1</text><text id="a">2</text></svg>', [{"id": "a", "text": "B"}])
        with self.assertRaisesRegex(edit_svg.EditError, "reserved"):
            edit_svg.apply_edits('<svg><text id="__root__">1</text></svg>', [{"id": "x", "text": "B"}])
        with self.assertRaisesRegex(edit_svg.EditError, "duplicate operation"):
            edit_svg.apply_edits('<svg><text id="a">1</text></svg>', [
                {"id": "a", "text": "X"}, {"id": "a", "text": "Y"}])
        with self.assertRaisesRegex(edit_svg.EditError, "duplicate operation"):
            edit_svg.apply_edits('<svg id="r" width="1"/>', [
                {"id": "__root__", "attribute": "width", "value": "2"},
                {"id": "r", "attribute": "width", "value": "3"}])
        with self.assertRaisesRegex(edit_svg.EditError, "overlapping source edits"):
            edit_svg.apply_edits('<svg><text id="a"><tspan id="b">Old</tspan></text></svg>', [
                {"id": "a", "text": "New"}, {"id": "b", "attribute": "dy", "value": "4"}])
        with self.assertRaisesRegex(edit_svg.EditError, "no attribute"):
            edit_svg.apply_edits('<svg id="r"/>', [{"id": "__root__", "attribute": "height", "remove": True}])
        with self.assertRaisesRegex(edit_svg.EditError, "finite"):
            edit_svg.apply_edits('<svg id="r"/>', [{"id": "__root__", "attribute": "width", "value": float("nan")}])

    def test_cli_collision_and_failure_paths_do_not_rewrite_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source, derived, ops = work / "source.svg", work / "derived.svg", work / "ops.json"
            source.write_text(SOURCE_SVG, encoding="utf-8")
            write_json(ops, [{"id": "absent", "text": "X"}])
            source_before = source.read_bytes()
            sentinel_output, report = work / "output.svg", work / "report.json"
            sentinel_output.write_bytes(b"sentinel")

            same_output = subprocess.run([
                sys.executable, str(SCRIPTS / "edit_svg.py"), "--source", str(source),
                "--operations", str(ops), "--output", str(source), "--report", str(report),
            ], capture_output=True, text=True)
            self.assertEqual(same_output.returncode, 2)
            self.assertEqual(source.read_bytes(), source_before)

            report_source = subprocess.run([
                sys.executable, str(SCRIPTS / "edit_svg.py"), "--source", str(source),
                "--operations", str(ops), "--output", str(work / "new.svg"), "--report", str(source),
            ], capture_output=True, text=True)
            self.assertEqual(report_source.returncode, 2)
            self.assertEqual(source.read_bytes(), source_before)

            report_output = subprocess.run([
                sys.executable, str(SCRIPTS / "edit_svg.py"), "--source", str(source),
                "--operations", str(ops), "--output", str(work / "same.svg"),
                "--report", str(work / "same.svg"),
            ], capture_output=True, text=True)
            self.assertEqual(report_output.returncode, 2)

            failed_edit = subprocess.run([
                sys.executable, str(SCRIPTS / "edit_svg.py"), "--source", str(source),
                "--operations", str(ops), "--output", str(sentinel_output), "--report", str(report),
            ], capture_output=True, text=True)
            self.assertEqual(failed_edit.returncode, 2)
            self.assertEqual(sentinel_output.read_bytes(), b"sentinel")
            self.assertEqual(source.read_bytes(), source_before)

            inspect_report_source = subprocess.run([
                sys.executable, str(SCRIPTS / "svg_inspect.py"), "--source", str(source),
                "--report", str(source),
            ], capture_output=True, text=True)
            self.assertEqual(inspect_report_source.returncode, 2)
            self.assertEqual(source.read_bytes(), source_before)

            inspect_output_source = subprocess.run([
                sys.executable, str(SCRIPTS / "svg_inspect.py"), "--source", str(source),
                "--output-with-ids", str(source), "--report", str(report),
            ], capture_output=True, text=True)
            self.assertEqual(inspect_output_source.returncode, 2)
            self.assertEqual(source.read_bytes(), source_before)

            inspect_report_output = subprocess.run([
                sys.executable, str(SCRIPTS / "svg_inspect.py"), "--source", str(source),
                "--output-with-ids", str(derived), "--report", str(derived),
            ], capture_output=True, text=True)
            self.assertEqual(inspect_report_output.returncode, 2)
            self.assertFalse(derived.exists())
            self.assertEqual(source.read_bytes(), source_before)

            invalid = work / "invalid.svg"
            invalid.write_text("<svg><text id='a'>x</text></svg", encoding="utf-8")
            invalid_before = invalid.read_bytes()
            failed_report = work / "invalid-report.json"
            bad_inspect = subprocess.run([
                sys.executable, str(SCRIPTS / "svg_inspect.py"), "--source", str(invalid),
                "--output-with-ids", str(work / "invalid-derived.svg"), "--report", str(failed_report),
            ], capture_output=True, text=True)
            self.assertEqual(bad_inspect.returncode, 2)
            self.assertEqual(invalid.read_bytes(), invalid_before)
            self.assertFalse((work / "invalid-derived.svg").exists())
            report_payload = json.loads(failed_report.read_text(encoding="utf-8"))
            self.assertEqual(report_payload["status"], "failed")
            self.assertIn("invalid SVG XML", report_payload["error"])

            duplicate = work / "duplicate.svg"
            duplicate.write_text('<svg><text id="a">1</text><text id="a">2</text></svg>', encoding="utf-8")
            duplicate_before = duplicate.read_bytes()
            duplicate_report = work / "duplicate-report.json"
            bad_duplicate = subprocess.run([
                sys.executable, str(SCRIPTS / "svg_inspect.py"), "--source", str(duplicate),
                "--output-with-ids", str(work / "duplicate-derived.svg"), "--report", str(duplicate_report),
            ], capture_output=True, text=True)
            self.assertEqual(bad_duplicate.returncode, 2)
            self.assertEqual(duplicate.read_bytes(), duplicate_before)
            self.assertIn("duplicate SVG ids", json.loads(duplicate_report.read_text(encoding="utf-8"))["error"])


if __name__ == "__main__":
    unittest.main()
