#!/usr/bin/env python3
"""Validate source CSV-to-SVG mappings, contract fields, provenance, and exports."""
import argparse
import csv
import json
import math
import re
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")


class Report:
    def __init__(self):
        self.checks = []

    def add(self, name, ok, detail):
        self.checks.append({"name": name, "status": "pass" if ok else "fail", "detail": detail})

    @property
    def ok(self):
        return all(item["status"] == "pass" for item in self.checks)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fields(contract):
    if isinstance(contract, list):
        return [item if isinstance(item, str) else item.get("name", item.get("field"))
                for item in contract if isinstance(item, str) or isinstance(item, dict)]
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            return list(contract["properties"])
        if isinstance(contract.get("fields"), list):
            return fields(contract["fields"])
        return list(contract)
    return []


def check_contract(case_path, result_path, report):
    case, result = read_json(case_path), read_json(result_path)
    if not isinstance(case, dict) or not isinstance(result, dict):
        report.add("json_roots", False, "case/result must be objects")
        return
    report.add("case_id", result.get("case_id") == case.get("case_id"),
               f"expected {case.get('case_id')!r}, got {result.get('case_id')!r}")
    expected = [field for field in fields(case.get("output_contract")) if isinstance(field, str)]
    missing = [field for field in expected if field not in result]
    report.add("output_contract_fields", not missing, "all fields present" if not missing else "missing: " + ", ".join(missing))
    report.add("status_present", isinstance(result.get("status"), (str, dict)), "status must be honestly supplied by runtime")


def read_csv(path):
    content = Path(path).read_bytes().decode("utf-8-sig")
    reader = csv.DictReader(content.splitlines())
    headers = reader.fieldnames or []
    if not headers or len(headers) != len(set(headers)):
        raise ValueError("missing or duplicate CSV headers")
    rows = {}
    for number, row in enumerate(reader, start=2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"invalid cells at row {number}")
        rows[str(number)] = row
    return rows


def check_svg(args, report):
    root = ET.parse(args.svg).getroot()
    all_elements = list(root.iter())
    by_id = {element.get("id"): element for element in all_elements if element.get("id")}
    images = [element for element in all_elements if element.tag.rsplit("}", 1)[-1] == "image"]
    texts = [element for element in all_elements if element.tag.rsplit("}", 1)[-1] == "text"]
    report.add("svg_editable_vector", bool(texts) and not images,
               f"{len(texts)} text elements; {len(images)} raster image elements")
    raw = read_json(args.spec)
    rows = read_csv(args.data)
    marks = {}
    duplicates = []
    for element in all_elements:
        row = element.get("data-source-row")
        if row is not None:
            if row in marks:
                duplicates.append(row)
            marks[row] = element
    report.add("one_mark_per_source_row", set(marks) == set(rows) and not duplicates,
               f"CSV rows={len(rows)}, SVG marks={len(marks)}, duplicate rows={duplicates}")
    errors = []
    required_columns = {raw.get("x_field"), raw.get("y_field"), raw.get("series_field"), raw.get("error_field")} - {None}
    for header in required_columns:
        if rows and header not in next(iter(rows.values())):
            errors.append(f"missing source column {header}")
    for row_number, row in rows.items():
        mark = marks.get(row_number)
        if mark is None:
            continue
        try:
            if mark.get("data-x-field") != raw["x_field"] or mark.get("data-y-field") != raw["y_field"]:
                errors.append(f"row {row_number}: field names differ")
            if mark.get("data-x") != row[raw["x_field"]]:
                errors.append(f"row {row_number}: x value differs")
            if not math.isclose(float(mark.get("data-y", "nan")), float(row[raw["y_field"]]), rel_tol=0, abs_tol=0):
                errors.append(f"row {row_number}: y value differs")
            expected_series = row[raw["series_field"]] if raw.get("series_field") else "value"
            if mark.get("data-series") != expected_series:
                errors.append(f"row {row_number}: series differs")
            if raw.get("error_field"):
                if mark.get("data-error-field") != raw["error_field"]:
                    errors.append(f"row {row_number}: error field differs")
                if not math.isclose(float(mark.get("data-error", "nan")), float(row[raw["error_field"]]), rel_tol=0, abs_tol=0):
                    errors.append(f"row {row_number}: error value differs")
            elif mark.get("data-error") is not None:
                errors.append(f"row {row_number}: unexpected error")
        except (KeyError, TypeError, ValueError) as exc:
            errors.append(f"row {row_number}: {exc}")
    report.add("exact_row_field_values", not errors, errors or f"{len(rows)} marks exactly reconcile")
    for element_id, spec_key in (("axis-x-label", "x_label"), ("axis-y-label", "y_label")):
        element = by_id.get(element_id)
        actual = "".join(element.itertext()) if element is not None else None
        report.add(element_id, actual == raw.get(spec_key, ""), f"expected {raw.get(spec_key, '')!r}, got {actual!r}")
    legend = [element.get("data-series") for element in all_elements if element.get("id", "").startswith("legend-series-")]
    specified = [item.get("name") for item in raw.get("series", [])] if raw.get("series") else []
    if specified:
        report.add("legend_series_order", legend == specified, f"expected {specified}, got {legend}")
    return {element.get("id") for element in all_elements if element.get("id")}


def check_png(path, report):
    data = Path(path).read_bytes()
    ok = len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    width = height = 0
    if ok:
        width, height = struct.unpack(">II", data[16:24])
        ok = width > 0 and height > 0
    report.add("png_integrity", ok, f"{width}x{height}; dimensions/signature only, not DPI/color compliance")


def check_pdf(path, report):
    data = Path(path).read_bytes()
    ok = len(data) > 100 and data.startswith(b"%PDF-") and b"%%EOF" in data[-2048:]
    report.add("pdf_integrity", ok, f"{len(data)} bytes; signature/EOF only, not fonts/page geometry")


def check_provenance(path, svg_ids, report):
    data = read_json(path)
    if not isinstance(data, dict):
        report.add("provenance_root", False, "must be an object")
        return
    sources, marks, changes = data.get("sources"), data.get("marks"), data.get("changes")
    errors = []
    source_ids = set()
    if not isinstance(sources, list) or not sources:
        errors.append("sources must be non-empty")
    else:
        for index, source in enumerate(sources):
            if not isinstance(source, dict) or not source.get("id") or not source.get("path") or not SHA256.fullmatch(source.get("sha256", "")):
                errors.append(f"sources[{index}] incomplete")
            else:
                source_ids.add(source["id"])
    report.add("provenance_sources", not errors, errors or f"{len(source_ids)} sources")
    mark_errors = []
    rows = set()
    if not isinstance(marks, list) or not marks:
        mark_errors.append("marks must be non-empty")
    else:
        for index, mark in enumerate(marks):
            if not isinstance(mark, dict) or mark.get("mark_id") not in svg_ids or not isinstance(mark.get("source_row"), int):
                mark_errors.append(f"marks[{index}] needs valid mark_id/source_row")
            elif mark.get("source_id") not in source_ids:
                mark_errors.append(f"marks[{index}] unknown source_id")
            else:
                rows.add(str(mark["source_row"]))
    report.add("provenance_marks", not mark_errors, mark_errors or f"{len(marks)} mapped marks")
    change_errors = []
    if not isinstance(changes, list) or not changes:
        change_errors.append("changes must include initial creation/edit")
    else:
        for index, change in enumerate(changes):
            if not isinstance(change, dict) or not all(key in change for key in ("object_id", "field", "before", "after", "reason")):
                change_errors.append(f"changes[{index}] incomplete")
    report.add("provenance_changes", not change_errors, change_errors or f"{len(changes)} changes")
    report.add("provenance_annotations_exports", isinstance(data.get("annotations"), list) and isinstance(data.get("exports"), list),
               "annotations and exports must be arrays (empty when none)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("case", "result", "data", "spec", "svg", "pdf", "png", "provenance", "report"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    report = Report()
    svg_ids = set()
    try:
        check_contract(args.case, args.result, report)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        report.add("contract_readable", False, str(exc))
    try:
        svg_ids = check_svg(args, report)
    except (OSError, UnicodeError, ValueError, ET.ParseError, json.JSONDecodeError) as exc:
        report.add("mapping_readable", False, str(exc))
    for function, path in ((check_pdf, args.pdf), (check_png, args.png)):
        try:
            function(path, report)
        except OSError as exc:
            report.add(path.suffix[1:] + "_readable", False, str(exc))
    try:
        check_provenance(args.provenance, svg_ids, report)
    except (OSError, json.JSONDecodeError) as exc:
        report.add("provenance_readable", False, str(exc))
    payload = {"status": "pass" if report.ok else "fail", "checks": report.checks,
               "scope": "mapping/structural/basic export checks; no statistical or visual correctness claim"}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if report.ok else 2


if __name__ == "__main__":
    sys.exit(main())
