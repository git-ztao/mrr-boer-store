#!/usr/bin/env python3
"""Validate exact physical-row/value/geometry mappings, contract, provenance, and current exports."""
import argparse
import json
import math
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import build_chart
from validate_common import (SHA256, check_contract, check_export_records, check_pdf,
                             check_png, read_json)


class Report:
    def __init__(self):
        self.checks = []

    def add(self, name, ok, detail):
        self.checks.append({"name": name, "status": "pass" if ok else "fail", "detail": detail})

    @property
    def ok(self):
        return all(item["status"] == "pass" for item in self.checks)


def local(element):
    return element.tag.rsplit("}", 1)[-1]


def read_csv(path):
    """Compatibility helper returning row dictionaries keyed by physical start line."""
    _, rows, _ = build_chart.read_csv(Path(path))
    return {str(row["__source_row"]): row for row in rows}


def text_lines(element):
    if element is None:
        return None
    tspans = [child for child in element if local(child) == "tspan"]
    if tspans:
        return ["".join(child.itertext()) for child in tspans]
    value = "".join(element.itertext())
    return [value] if value else []


def close(actual, expected, tolerance=.002):
    try:
        return math.isfinite(float(actual)) and abs(float(actual) - expected) <= tolerance
    except (TypeError, ValueError):
        return False


def check_svg(args, report):
    root = ET.parse(args.svg).getroot()
    all_elements = list(root.iter())
    all_ids = [element.get("id") for element in all_elements if element.get("id")]
    by_id = {element.get("id"): element for element in all_elements if element.get("id")}
    images = [element for element in all_elements if local(element) == "image"]
    texts = [element for element in all_elements if local(element) == "text"]
    external = [value for element in all_elements for key, value in element.attrib.items()
                if key.rsplit("}", 1)[-1] == "href" and not value.startswith("#")]
    report.add("svg_root", local(root) == "svg", f"root={local(root)}")
    report.add("svg_editable_vector", bool(texts) and not images,
               f"{len(texts)} text elements; {len(images)} raster image elements")
    report.add("svg_unique_ids", len(all_ids) == len(by_id),
               "all IDs unique" if len(all_ids) == len(by_id) else "duplicate SVG IDs")
    report.add("svg_self_contained", not external, "no external hrefs" if not external else str(external))

    raw = build_chart.parse(args.spec)
    headers, source_rows, digest = build_chart.read_csv(args.data)
    series, categories, points = build_chart.prepare(raw, headers, source_rows)
    layout = build_chart.compute_layout(raw, series, categories, points)
    expected_geometry = build_chart.mark_geometry(raw, series, categories, points, layout)
    rows = {str(row["__source_row"]): row for row in source_rows}
    point_by_row = {str(point["row"]): point for point in points}

    metadata_element = by_id.get("chart-provenance")
    metadata_errors = []
    try:
        metadata = json.loads(metadata_element.text if metadata_element is not None else "")
        for key, expected in (("data_sha256", digest), ("chart_type", raw["chart_type"]),
                              ("x_field", raw["x_field"]), ("y_field", raw["y_field"]),
                              ("series_field", raw.get("series_field")), ("error_field", raw.get("error_field"))):
            if metadata.get(key) != expected:
                metadata_errors.append(f"metadata {key} differs")
        if metadata.get("mapping_version") != 2:
            metadata_errors.append("mapping_version is not 2")
    except (TypeError, json.JSONDecodeError) as exc:
        metadata_errors.append(str(exc))
    report.add("svg_current_source_metadata", not metadata_errors,
               metadata_errors or "SVG metadata matches current CSV hash and mapping fields")

    marks, duplicates = {}, []
    for element in all_elements:
        row = element.get("data-source-row")
        if row is not None:
            if row in marks:
                duplicates.append(row)
            marks[row] = element
    report.add("one_mark_per_physical_source_record", set(marks) == set(rows) and not duplicates,
               f"CSV records={len(rows)}, SVG marks={len(marks)}, duplicate rows={duplicates}")
    errors, geometry_errors = [], []
    for row_number, row in rows.items():
        mark = marks.get(row_number)
        point = point_by_row.get(row_number)
        if mark is None or point is None:
            continue
        try:
            if mark.get("id") != f"mark-r{row_number}" or mark.get("data-source-end-row") != str(row["__source_end_row"]):
                errors.append(f"row {row_number}: mark ID or physical end line differs")
            if mark.get("data-source-sha256") != digest:
                errors.append(f"row {row_number}: source hash differs")
            if mark.get("data-x-field") != raw["x_field"] or mark.get("data-y-field") != raw["y_field"]:
                errors.append(f"row {row_number}: field names differ")
            if mark.get("data-x") != row[raw["x_field"]] or mark.get("data-y-raw") != row[raw["y_field"]]:
                errors.append(f"row {row_number}: verbatim x/y values differ")
            if float(mark.get("data-y", "nan")) != float(row[raw["y_field"]]):
                errors.append(f"row {row_number}: parsed y value differs")
            expected_series = row[raw["series_field"]] if raw.get("series_field") else "value"
            if mark.get("data-series") != expected_series or mark.get("data-series-field") != raw.get("series_field"):
                errors.append(f"row {row_number}: series/field differs")
            if raw.get("error_field"):
                if mark.get("data-error-field") != raw["error_field"] or mark.get("data-error-raw") != row[raw["error_field"]]:
                    errors.append(f"row {row_number}: error field/verbatim value differs")
                if float(mark.get("data-error", "nan")) != float(row[raw["error_field"]]):
                    errors.append(f"row {row_number}: parsed error differs")
            elif mark.get("data-error") is not None or mark.get("data-error-raw") is not None:
                errors.append(f"row {row_number}: unexpected error")

            expected = expected_geometry[row_number]
            rectangles = [child for child in mark if local(child) == "rect"]
            circles = [child for child in mark if local(child) == "circle"]
            paths = [child for child in mark if local(child) == "path"]
            if expected["kind"] == "rect":
                if len(rectangles) != 1 or circles:
                    geometry_errors.append(f"row {row_number}: expected exactly one bar rectangle")
                else:
                    actual = rectangles[0]
                    for attribute, key in (("x", "rect_x"), ("y", "rect_y"), ("width", "width"), ("height", "height")):
                        if not close(actual.get(attribute), expected[key]):
                            geometry_errors.append(f"row {row_number}: bar {attribute} differs")
            else:
                if len(circles) != 1 or rectangles:
                    geometry_errors.append(f"row {row_number}: expected exactly one point circle")
                else:
                    actual = circles[0]
                    for attribute, key in (("cx", "x"), ("cy", "y"), ("r", "radius")):
                        if not close(actual.get(attribute), expected[key]):
                            geometry_errors.append(f"row {row_number}: point {attribute} differs")
            if "error_d" in expected:
                if len(paths) != 1 or paths[0].get("d") != expected["error_d"]:
                    geometry_errors.append(f"row {row_number}: error geometry differs")
            elif paths:
                geometry_errors.append(f"row {row_number}: unexpected error path")
        except (KeyError, TypeError, ValueError) as exc:
            errors.append(f"row {row_number}: {exc}")
    report.add("exact_row_field_values", not errors, errors or f"{len(rows)} verbatim and parsed mappings reconcile")
    report.add("source_value_geometry", not geometry_errors,
               geometry_errors or "every bar/point/error geometry reconciles to source values and linear scales")

    line_errors = []
    actual_lines = [element for element in all_elements if element.get("id", "").startswith("line-series-")]
    if raw["chart_type"] == "line":
        expected_lines = build_chart.line_geometry(raw, series, categories, points, layout)
        if len(actual_lines) != len(expected_lines):
            line_errors.append("line-series count differs")
        for expected in expected_lines:
            element = by_id.get(expected["id"])
            if element is None:
                line_errors.append(f"missing {expected['id']}")
                continue
            try:
                actual_points = [tuple(float(value) for value in pair.split(",")) for pair in element.get("points", "").split()]
                if len(actual_points) != len(expected["points"]) or any(math.dist(a, b) > .002 for a, b in zip(actual_points, expected["points"])):
                    line_errors.append(f"{expected['id']} geometry differs")
                if json.loads(element.get("data-source-rows", "")) != expected["source_rows"] or element.get("data-series") != expected["series"]:
                    line_errors.append(f"{expected['id']} row order/series differs")
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                line_errors.append(f"{expected['id']}: {exc}")
    elif actual_lines:
        line_errors.append("unexpected line-series for non-line chart")
    report.add("line_source_order_geometry", not line_errors, line_errors or "line connectivity and row order reconcile")

    label_errors = []
    expected_labels = {"title-text": layout["title"], "axis-x-label": layout["x_label"],
                       "axis-y-label": layout["y_label"], "error-label": layout["error_layout"]}
    for element_id, expected in expected_labels.items():
        if expected is None:
            if element_id in {"title-text", "error-label"} and element_id in by_id:
                label_errors.append(f"unexpected {element_id}")
            continue
        actual = text_lines(by_id.get(element_id))
        if actual != expected["lines"]:
            label_errors.append(f"{element_id}: expected {expected['lines']!r}, got {actual!r}")
    for index, item in enumerate(layout["category_layouts"]):
        if text_lines(by_id.get(f"tick-x-category-{index}")) != item["lines"]:
            label_errors.append(f"category tick {index} differs")
    for index, item in enumerate(layout["note_layouts"]):
        if text_lines(by_id.get(f"footnote-{index}")) != item["lines"]:
            label_errors.append(f"footnote {index} differs")
    report.add("deterministic_labels", not label_errors, label_errors or "visible title/axes/categories/notes match deterministic layout")

    legend = [element for element in all_elements if element.get("id", "").startswith("legend-series-")]
    expected_series = [item["name"] for item in series]
    legend_errors = []
    if [element.get("data-series") for element in legend] != expected_series:
        legend_errors.append("legend names/order differ")
    for index, item in enumerate(series):
        element = by_id.get(f"legend-series-{index}")
        rectangles = [] if element is None else [child for child in element if local(child) == "rect"]
        if len(rectangles) != 1 or rectangles[0].get("fill") != item["color"]:
            legend_errors.append(f"legend color differs for {item['name']}")
    report.add("legend_series_alignment", not legend_errors, legend_errors or "legend exactly matches observed series order/colors")
    return {"svg_ids": set(by_id), "rows": rows, "points": point_by_row, "digest": digest,
            "source_id": raw.get("source_id", "data-1"), "x_field": raw["x_field"],
            "y_field": raw["y_field"], "series_field": raw.get("series_field"),
            "error_field": raw.get("error_field"), "error_label": raw.get("error_label")}


def check_provenance(path, context, args, report):
    data = read_json(path)
    if not isinstance(data, dict):
        report.add("provenance_root", False, "must be an object")
        return
    sources, marks, changes = data.get("sources"), data.get("marks"), data.get("changes")
    errors, source_ids = [], set()
    current_source_found = False
    if not isinstance(sources, list) or not sources:
        errors.append("sources must be non-empty")
    else:
        for index, source in enumerate(sources):
            if not isinstance(source, dict) or not source.get("id") or not source.get("path") or not SHA256.fullmatch(source.get("sha256", "")):
                errors.append(f"sources[{index}] incomplete")
                continue
            if source["id"] in source_ids:
                errors.append(f"sources[{index}] duplicates {source['id']}")
            source_ids.add(source["id"])
            if source["id"] == context["source_id"] and source["sha256"].lower() == context["digest"]:
                current_source_found = True
        if not current_source_found:
            errors.append("current builder source_id/hash is absent")
    report.add("provenance_current_sources", not errors, errors or f"{len(source_ids)} sources; current CSV hash matched")

    mark_errors, mapped_rows, mapped_ids = [], set(), set()
    if not isinstance(marks, list) or not marks:
        mark_errors.append("marks must be non-empty")
    else:
        for index, mark in enumerate(marks):
            if not isinstance(mark, dict) or mark.get("mark_id") not in context["svg_ids"] or not isinstance(mark.get("source_row"), int):
                mark_errors.append(f"marks[{index}] needs valid mark_id/source_row")
                continue
            row_number = str(mark["source_row"])
            row, point = context["rows"].get(row_number), context["points"].get(row_number)
            if row is None or point is None or row_number in mapped_rows or mark["mark_id"] in mapped_ids:
                mark_errors.append(f"marks[{index}] duplicate/unknown source row or mark")
                continue
            mapped_rows.add(row_number)
            mapped_ids.add(mark["mark_id"])
            if mark.get("source_id") not in source_ids or mark.get("source_sha256", "").lower() != context["digest"]:
                mark_errors.append(f"marks[{index}] source/hash differs")
            if mark.get("source_end_row") != row["__source_end_row"]:
                mark_errors.append(f"marks[{index}] physical end row differs")
            for key, expected_field, expected_value in (("x", context["x_field"], point["x_raw"]),
                                                         ("y", context["y_field"], point["y_raw"])):
                field_value = mark.get(key)
                if not isinstance(field_value, dict) or field_value.get("field") != expected_field or field_value.get("value") != expected_value:
                    mark_errors.append(f"marks[{index}] {key} field/value differs")
            y_field_value = mark.get("y")
            if isinstance(y_field_value, dict) and y_field_value.get("parsed") != point["y"]:
                mark_errors.append(f"marks[{index}] parsed y differs")
            series = mark.get("series")
            if not isinstance(series, dict) or series.get("field") != context["series_field"] or series.get("value") != point["series"]:
                mark_errors.append(f"marks[{index}] series differs")
            expected_error = point["error_raw"]
            error = mark.get("error")
            if expected_error is None and error is not None:
                mark_errors.append(f"marks[{index}] unexpected error")
            if expected_error is not None and (not isinstance(error, dict) or error.get("field") != context["error_field"]
                                               or error.get("value") != expected_error or error.get("parsed") != point["error"]
                                               or error.get("meaning") != context["error_label"]):
                mark_errors.append(f"marks[{index}] error field/value/meaning differs")
        missing = set(context["rows"]) - mapped_rows
        if missing:
            mark_errors.append("source rows missing from provenance: " + ", ".join(sorted(missing)))
    report.add("provenance_bidirectional_marks", not mark_errors,
               mark_errors or f"{len(marks)} unique source-row/mark links reconcile")
    change_errors = []
    if not isinstance(changes, list) or not changes:
        change_errors.append("changes must include initial creation/edit")
    else:
        for index, change in enumerate(changes):
            if not isinstance(change, dict) or not all(key in change for key in ("object_id", "field", "before", "after", "reason")):
                change_errors.append(f"changes[{index}] incomplete")
    report.add("provenance_changes", not change_errors, change_errors or f"{len(changes)} changes")
    report.add("provenance_annotations", isinstance(data.get("annotations"), list),
               "annotations must be an array; enrich it with actual source locators for source-supported annotations")
    check_export_records(data, args.svg, args.pdf, args.png, report.add)


def result_status(path):
    result = read_json(path)
    status = result.get("status") if isinstance(result, dict) else None
    if isinstance(status, dict):
        status = status.get("status", status.get("state"))
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("case", "result", "data", "spec", "svg", "pdf", "png", "provenance", "report"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    report = Report()
    context = {"svg_ids": set(), "rows": {}, "points": {}, "digest": "", "source_id": "",
               "x_field": "", "y_field": "", "series_field": None, "error_field": None, "error_label": None}
    try:
        check_contract(args.case, args.result, report.add)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        report.add("contract_readable", False, str(exc))
    try:
        context = check_svg(args, report)
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, ET.ParseError, json.JSONDecodeError) as exc:
        report.add("mapping_readable", False, str(exc))
    for function, path in ((check_pdf, args.pdf), (check_png, args.png)):
        try:
            function(path, report.add)
        except (OSError, struct.error, IndexError) as exc:
            report.add(path.suffix[1:] + "_readable", False, str(exc))
    try:
        check_provenance(args.provenance, context, args, report)
    except (OSError, AttributeError, TypeError, ValueError, json.JSONDecodeError) as exc:
        report.add("provenance_readable", False, str(exc))
    try:
        complete = result_status(args.result) == "complete"
        report.add("honest_complete_status", not complete or report.ok,
                   "complete requires every automated check to pass" if complete else "status is not complete")
    except (OSError, json.JSONDecodeError) as exc:
        report.add("status_recheck", False, str(exc))
    payload = {"status": "pass" if report.ok else "fail", "checks": report.checks,
               "scope": "physical-row/value/geometry/contract/current-source export checks; no statistical, visual, font, DPI, color or journal-compliance claim"}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if report.ok else 2


if __name__ == "__main__":
    sys.exit(main())
