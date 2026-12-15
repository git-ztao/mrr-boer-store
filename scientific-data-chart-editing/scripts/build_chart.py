#!/usr/bin/env python3
"""Build deterministic editable linear bar/line/scatter SVGs with physical CSV-row mappings."""
import argparse
import csv
import hashlib
import html
import io
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path

from chart_common import LayoutError, fit_text, text_width, wrap_text

PALETTE = ["#4878a8", "#ee854a", "#6acc64", "#d65f5f", "#956cb4", "#8c613c", "#dc7ec0", "#797979"]
COLOR_RE = re.compile(r"^(#[0-9A-Fa-f]{3,8}|[A-Za-z]+|none)$")


class ChartError(ValueError):
    pass


def number(value, name):
    if isinstance(value, bool):
        raise ChartError(f"{name} must be numeric")
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ChartError(f"{name} must be numeric") from None
    if not math.isfinite(result):
        raise ChartError(f"{name} must be finite")
    return result


def positive(value, name):
    result = number(value, name)
    if result <= 0:
        raise ChartError(f"{name} must be > 0")
    return result


def fmt(value):
    return f"{value:.6f}".rstrip("0").rstrip(".") if value else "0"


def precise(value):
    return format(value, ".17g")


def esc(value):
    # Character references preserve verbatim whitespace in XML attributes on reparsing.
    return (html.escape(str(value), quote=True)
            .replace("\r", "&#13;").replace("\n", "&#10;").replace("\t", "&#9;"))


def read_csv(path):
    """Read UTF-8 CSV and retain physical start/end lines, including quoted newlines."""
    raw = Path(path).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ChartError(f"CSV must be UTF-8: {exc}") from None
    reader = csv.reader(io.StringIO(content, newline=""))
    rows = []
    try:
        try:
            headers = next(reader)
        except StopIteration:
            raise ChartError("CSV is empty") from None
        if not headers or any(not header for header in headers):
            raise ChartError("CSV requires non-empty headers")
        if len(headers) != len(set(headers)):
            raise ChartError("CSV contains duplicate headers")
        previous_end = reader.line_num
        for record in reader:
            start_row, end_row = previous_end + 1, reader.line_num
            previous_end = end_row
            if not record:
                raise ChartError(f"blank CSV record at physical line {start_row}; remove it or disclose a custom mapping")
            if len(record) != len(headers):
                raise ChartError(f"CSV record at physical lines {start_row}-{end_row} has {len(record)} cells; expected {len(headers)}")
            row = dict(zip(headers, record))
            row["__source_row"] = start_row
            row["__source_end_row"] = end_row
            rows.append(row)
    except csv.Error as exc:
        raise ChartError(f"CSV parse error near physical line {reader.line_num}: {exc}") from None
    if not rows:
        raise ChartError("CSV has no data rows")
    return headers, rows, digest


def parse(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ChartError("specification must be an object")
    chart_type = raw.get("chart_type")
    if chart_type not in {"bar", "line", "scatter"}:
        raise ChartError("chart_type must be bar, line, or scatter")
    x_type = raw.get("x_type", "category")
    if x_type not in {"category", "number"} or (chart_type == "bar" and x_type != "category"):
        raise ChartError("bar requires categorical x; x_type must be category or number")
    for field in ("x_field", "y_field"):
        if not isinstance(raw.get(field), str) or not raw[field]:
            raise ChartError(f"{field} must be a non-empty header")
    for field in ("series_field", "error_field"):
        if field in raw and raw[field] is not None and (not isinstance(raw[field], str) or not raw[field]):
            raise ChartError(f"{field} must be null or a non-empty header")
    width, height = positive(raw.get("width", 1000), "width"), positive(raw.get("height", 650), "height")
    if width < 320 or height < 280 or width > 20000 or height > 20000:
        raise ChartError("canvas must be 320..20000 by 280..20000 units")
    positive(raw.get("font_size", 16), "font_size")
    font_family = raw.get("font_family", "Arial, Helvetica, sans-serif")
    if not isinstance(font_family, str) or not font_family:
        raise ChartError("font_family must be non-empty")
    for key in ("title", "x_label", "y_label", "error_label"):
        if not isinstance(raw.get(key, ""), str):
            raise ChartError(f"{key} must be a string")
    if raw.get("error_field") and not raw.get("error_label", "").strip():
        raise ChartError("error_label must state the supplied error meaning")
    source_id = raw.get("source_id", "data-1")
    if not isinstance(source_id, str) or not source_id.strip():
        raise ChartError("source_id must be a non-empty string")
    line_order = raw.get("line_order", "source")
    if line_order not in {"source", "x"}:
        raise ChartError("line_order must be source or x")
    max_category_lines = raw.get("max_category_lines", 3)
    if isinstance(max_category_lines, bool) or not isinstance(max_category_lines, int) or not 1 <= max_category_lines <= 6:
        raise ChartError("max_category_lines must be an integer from 1 to 6")
    marker_radius = positive(raw.get("marker_radius", 4.5), "marker_radius")
    if marker_radius > 30:
        raise ChartError("marker_radius must not exceed 30 units")
    positive(raw.get("line_width", 2), "line_width")
    for key in ("background", "axis_color"):
        value = raw.get(key, "#ffffff" if key == "background" else "#222222")
        if not isinstance(value, str) or not COLOR_RE.fullmatch(value):
            raise ChartError(f"{key} is invalid")
    metadata = raw.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ChartError("metadata must be an object")
    try:
        json.dumps(metadata, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError) as exc:
        raise ChartError(f"metadata must be JSON serializable: {exc}")
    footnotes = raw.get("footnotes", [])
    if not isinstance(footnotes, list) or any(not isinstance(value, str) for value in footnotes):
        raise ChartError("footnotes must be an array of strings")
    return raw


def prepare(raw, headers, rows):
    required = [raw["x_field"], raw["y_field"]]
    required += [raw[key] for key in ("series_field", "error_field") if raw.get(key)]
    missing = sorted(set(required) - set(headers))
    if missing:
        raise ChartError("missing CSV columns: " + ", ".join(missing))
    series_field = raw.get("series_field")
    observed_series = []
    for row in rows:
        name = row[series_field] if series_field else "value"
        if not name:
            raise ChartError(f"row {row['__source_row']} has an empty series")
        if name not in observed_series:
            observed_series.append(name)
    series_spec = raw.get("series")
    if series_spec is None:
        series = [{"name": name, "color": PALETTE[index % len(PALETTE)]} for index, name in enumerate(observed_series)]
    else:
        if not isinstance(series_spec, list) or not series_spec:
            raise ChartError("series must be a non-empty array")
        series = []
        for index, item in enumerate(series_spec):
            if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"]:
                raise ChartError(f"series[{index}] needs a non-empty name")
            color = item.get("color", PALETTE[index % len(PALETTE)])
            if not isinstance(color, str) or not COLOR_RE.fullmatch(color):
                raise ChartError(f"series[{index}].color is invalid")
            series.append({"name": item["name"], "color": color})
        names = [item["name"] for item in series]
        if len(names) != len(set(names)):
            raise ChartError("duplicate series names")
        unknown = sorted(set(observed_series) - set(names))
        unused = sorted(set(names) - set(observed_series))
        if unknown:
            raise ChartError("series missing from specification: " + ", ".join(unknown))
        if unused:
            raise ChartError("series not present in source data: " + ", ".join(unused))
    colors = {item["name"]: item["color"] for item in series}

    x_type = raw.get("x_type", "category")
    if x_type == "category":
        observed = []
        for row in rows:
            value = row[raw["x_field"]]
            if not value:
                raise ChartError(f"row {row['__source_row']} has an empty x category")
            if value not in observed:
                observed.append(value)
        categories = raw.get("categories", observed)
        if not isinstance(categories, list) or not categories or any(not isinstance(value, str) or not value for value in categories):
            raise ChartError("categories must be a non-empty string array")
        if len(categories) != len(set(categories)):
            raise ChartError("duplicate categories")
        unknown = sorted(set(observed) - set(categories))
        unused = sorted(set(categories) - set(observed))
        if unknown:
            raise ChartError("categories missing from specification: " + ", ".join(unknown))
        if unused:
            raise ChartError("categories not present in source data: " + ", ".join(unused))
    else:
        categories = []
    parsed = []
    seen_bar_slots = set()
    for row in rows:
        source_row = row["__source_row"]
        x_raw = row[raw["x_field"]]
        y_raw = row[raw["y_field"]]
        x = number(x_raw, f"row {source_row} x") if x_type == "number" else x_raw
        y = number(y_raw, f"row {source_row} y")
        error = None
        error_raw = None
        if raw.get("error_field"):
            error_raw = row[raw["error_field"]]
            error = number(error_raw, f"row {source_row} error")
            if error < 0:
                raise ChartError(f"row {source_row} error must be nonnegative")
        series_name = row[series_field] if series_field else "value"
        if raw["chart_type"] == "bar":
            slot = (x, series_name)
            if slot in seen_bar_slots:
                raise ChartError(f"row {source_row} duplicates bar category/series {slot!r}; aggregate only under an explicit external rule")
            seen_bar_slots.add(slot)
        parsed.append({"row": source_row, "end_row": row["__source_end_row"],
                       "x_raw": x_raw, "y_raw": y_raw, "x": x, "y": y,
                       "error": error, "error_raw": error_raw, "series": series_name,
                       "color": colors[series_name]})
    return series, categories, parsed


def domain(values, low, high, include_zero=False):
    if include_zero:
        values = values + [0.0]
    actual_low, actual_high = min(values), max(values)
    low = actual_low if low is None else number(low, "axis minimum")
    high = actual_high if high is None else number(high, "axis maximum")
    if high <= low:
        if low == high:
            low, high = low - 0.5, high + 0.5
        else:
            raise ChartError("axis maximum must exceed minimum")
    if low > actual_low or high < actual_high:
        raise ChartError("axis range clips a value, zero baseline, or error extent")
    return low, high


def _fitted(label, width, height, font_size, minimum, name):
    try:
        return fit_text(label, width, height, font_size, minimum)
    except LayoutError as exc:
        raise ChartError(f"{name}: {exc}; enlarge the canvas or adjust the source-supported label") from None


def compute_layout(raw, series, categories, points):
    """Compute all text and plot geometry once; builder and validator share it."""
    width, height = float(raw.get("width", 1000)), float(raw.get("height", 650))
    fs = float(raw.get("font_size", 16))
    margin = max(20.0, fs * 1.25)
    available = width - 2 * margin
    if available <= fs * 8:
        raise ChartError("canvas is too narrow for deterministic labels")
    y_values = [point["y"] + sign * (point["error"] or 0) for point in points for sign in (-1, 1)]
    y_min, y_max = domain(y_values, raw.get("y_min"), raw.get("y_max"), raw["chart_type"] == "bar")
    if raw.get("x_type", "category") == "number":
        x_min, x_max = domain([point["x"] for point in points], raw.get("x_min"), raw.get("x_max"))
    else:
        x_min = x_max = None
        if raw.get("x_min") is not None or raw.get("x_max") is not None:
            raise ChartError("numeric x limits are invalid for categorical x")

    title = None
    cursor = margin
    if raw.get("title", ""):
        title = _fitted(raw["title"], available, fs * 4.5, fs * 1.25, max(8, fs * .8), "title")
        cursor += title["height"] + fs * .55

    legend_fs = fs * .8
    legend_entries = []
    row_height, x = 0.0, margin
    for item in series:
        lines = wrap_text(item["name"], available - 38, legend_fs)
        natural = 38 + max(text_width(line, legend_fs) for line in lines)
        entry_width = min(available, max(95, natural))
        if x > margin and x + entry_width > width - margin + 1e-7:
            cursor += row_height + 5
            x, row_height = margin, 0.0
        entry_height = max(18, len(lines) * legend_fs * 1.2)
        legend_entries.append({"name": item["name"], "color": item["color"], "x": x, "y": cursor,
                               "width": entry_width, "height": entry_height, "lines": lines})
        x += entry_width + 12
        row_height = max(row_height, entry_height)
    cursor += row_height + (fs * .45 if legend_entries else 0)

    error_layout = None
    if raw.get("error_label"):
        error_layout = _fitted("Error bars: " + raw["error_label"], available, fs * 3.6,
                               fs * .72, max(7, fs * .58), "error meaning")
        cursor += error_layout["height"] + fs * .35
    y0 = cursor + fs * .45

    note_fs = fs * .7
    note_layouts = []
    for index, note in enumerate(raw.get("footnotes", [])):
        try:
            lines = wrap_text(note, available, note_fs)
        except LayoutError as exc:
            raise ChartError(f"footnotes[{index}]: {exc}") from None
        note_layouts.append({"lines": lines, "height": len(lines) * note_fs * 1.2 + 4})
    footnote_height = sum(item["height"] for item in note_layouts)

    x_label = None
    x_label_height = 0.0
    if raw.get("x_label", ""):
        x_label = _fitted(raw["x_label"], available, fs * 3.6, fs, max(8, fs * .65), "x axis label")
        x_label_height = x_label["height"] + fs * .55

    tick_fs = fs * .78
    y_tick_values = [y_min + (y_max - y_min) * index / 5 for index in range(6)]
    y_tick_labels = [format(value, ".6g") for value in y_tick_values]
    y_tick_width = max(text_width(label, tick_fs) for label in y_tick_labels)
    y_label_band = fs * 1.8 if raw.get("y_label", "") else 0.0
    x0 = margin + y_label_band + y_tick_width + 14
    x1 = width - margin
    if x1 - x0 < fs * 6:
        raise ChartError("y labels leave no plotting area; widen the canvas")

    category_layouts = []
    if categories:
        slot = (x1 - x0) / len(categories)
        for category in categories:
            lines = wrap_text(category, slot * .92, tick_fs)
            if len(lines) > raw.get("max_category_lines", 3):
                raise ChartError(f"category {category!r} needs more than {raw.get('max_category_lines', 3)} lines; widen the canvas or increase max_category_lines")
            category_layouts.append({"value": category, "lines": lines,
                                     "height": len(lines) * tick_fs * 1.2})
        category_height = max(item["height"] for item in category_layouts)
    else:
        category_height = tick_fs * 1.2
    y1 = height - margin - footnote_height - x_label_height - category_height - fs * .85
    if y1 - y0 < fs * 5:
        raise ChartError("canvas leaves insufficient plotting height after deterministic title/legend/label layout")

    y_label = None
    if raw.get("y_label", ""):
        y_label = _fitted(raw["y_label"], y1 - y0, fs * 1.8, fs, max(8, fs * .65), "y axis label")
    return {"width": width, "height": height, "font_size": fs, "margin": margin,
            "x0": x0, "x1": x1, "y0": y0, "y1": y1, "y_min": y_min, "y_max": y_max,
            "x_min": x_min, "x_max": x_max, "title": title, "title_y": margin,
            "legend_entries": legend_entries, "error_layout": error_layout,
            "error_y": y0 - fs * .45 - (error_layout["height"] if error_layout else 0),
            "note_layouts": note_layouts, "footnote_y": height - margin - footnote_height,
            "x_label": x_label, "x_label_y": y1 + category_height + fs * .55,
            "y_label": y_label, "y_tick_values": y_tick_values, "y_tick_labels": y_tick_labels,
            "category_layouts": category_layouts, "category_height": category_height,
            "tick_font_size": tick_fs, "legend_font_size": legend_fs, "note_font_size": note_fs}


def project_x(value, layout, categories):
    if layout["x_min"] is not None:
        return layout["x0"] + (value - layout["x_min"]) / (layout["x_max"] - layout["x_min"]) * (layout["x1"] - layout["x0"])
    index = categories.index(value)
    return layout["x0"] + (index + .5) / len(categories) * (layout["x1"] - layout["x0"])


def project_y(value, layout):
    return layout["y1"] - (value - layout["y_min"]) / (layout["y_max"] - layout["y_min"]) * (layout["y1"] - layout["y0"])


def error_path(ex, top, bottom):
    return (f"M {fmt(ex)} {fmt(top)} L {fmt(ex)} {fmt(bottom)} M {fmt(ex - 4)} {fmt(top)} "
            f"L {fmt(ex + 4)} {fmt(top)} M {fmt(ex - 4)} {fmt(bottom)} L {fmt(ex + 4)} {fmt(bottom)}")


def mark_geometry(raw, series, categories, points, layout):
    series_names = [item["name"] for item in series]
    result = {}
    for point in points:
        x, y = project_x(point["x"], layout, categories), project_y(point["y"], layout)
        geometry = {"x": x, "y": y, "kind": "circle", "radius": float(raw.get("marker_radius", 4.5))}
        if raw["chart_type"] == "bar":
            series_index = series_names.index(point["series"])
            category_index = categories.index(point["x"])
            slot = (layout["x1"] - layout["x0"]) / len(categories)
            bar_width = slot * .72 / len(series)
            bx = layout["x0"] + category_index * slot + slot * .14 + series_index * bar_width
            base = project_y(0, layout)
            geometry.update({"kind": "rect", "rect_x": bx, "rect_y": min(y, base),
                             "width": bar_width, "height": abs(base - y), "base": base})
        if point["error"] is not None:
            top, bottom = project_y(point["y"] + point["error"], layout), project_y(point["y"] - point["error"], layout)
            ex = x if raw["chart_type"] != "bar" else geometry["rect_x"] + geometry["width"] / 2
            geometry.update({"error_top": top, "error_bottom": bottom, "error_x": ex,
                             "error_d": error_path(ex, top, bottom)})
        result[str(point["row"])] = geometry
    return result


def line_geometry(raw, series, categories, points, layout):
    result = []
    for index, item in enumerate(series):
        subset = [point for point in points if point["series"] == item["name"]]
        if raw.get("line_order", "source") == "x":
            key = (lambda point: point["x"]) if layout["x_min"] is not None else (lambda point: categories.index(point["x"]))
            subset = sorted(subset, key=lambda point: (key(point), point["row"]))
        coords = [(project_x(point["x"], layout, categories), project_y(point["y"], layout)) for point in subset]
        result.append({"id": f"line-series-{index}", "series": item["name"], "points": coords,
                       "source_rows": [point["row"] for point in subset]})
    return result


def multiline_text(lines, x, y, font_size, extra="", element_id=None):
    id_attribute = f' id="{esc(element_id)}"' if element_id else ""
    out = [f'<text{id_attribute} x="{fmt(x)}" y="{fmt(y)}" font-size="{fmt(font_size)}" data-text-fit="estimated"{extra}>']
    for index, line in enumerate(lines):
        out.append(f'<tspan x="{fmt(x)}" dy="{fmt(0 if index == 0 else font_size * 1.2)}">{esc(line)}</tspan>')
    out.append("</text>")
    return out


def build(raw, series, categories, points, data_path, digest):
    layout = compute_layout(raw, series, categories, points)
    geometry = mark_geometry(raw, series, categories, points, layout)
    fs, family = layout["font_size"], raw.get("font_family", "Arial, Helvetica, sans-serif")
    axis_color = raw.get("axis_color", "#222222")
    metadata = dict(raw.get("metadata", {}))
    metadata.update({"mapping_version": 2, "data_file": Path(data_path).name, "data_sha256": digest,
                     "chart_type": raw["chart_type"], "x_field": raw["x_field"], "y_field": raw["y_field"],
                     "series_field": raw.get("series_field"), "error_field": raw.get("error_field"),
                     "source_row_semantics": "1-based physical CSV start line; quoted newlines retained",
                     "text_layout": "deterministic estimated character widths; rendered font inspection required"})
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{fmt(layout["width"])}" height="{fmt(layout["height"])}" viewBox="0 0 {fmt(layout["width"])} {fmt(layout["height"])}" role="img">',
           f'<title id="chart-title">{esc(raw.get("title", ""))}</title>',
           f'<metadata id="chart-provenance">{esc(json.dumps(metadata, ensure_ascii=False, sort_keys=True, separators=(",", ":")))}</metadata>',
           f'<rect id="background" x="0" y="0" width="100%" height="100%" fill="{raw.get("background", "#ffffff")}"/>',
           '<g id="layer-title" font-family="' + esc(family) + '" fill="#111111">']
    warnings = []
    if layout["title"]:
        item = layout["title"]
        out.extend(multiline_text(item["lines"], layout["width"] / 2, layout["title_y"] + item["font_size"],
                                  item["font_size"], ' text-anchor="middle" font-weight="bold"', "title-text"))
        if item["shrunk"]:
            warnings.append("title font reduced to %g" % item["font_size"])
    out.extend(['</g>', '<g id="layer-legend" font-family="' + esc(family) + '" fill="#111111">'])
    for index, item in enumerate(layout["legend_entries"]):
        out.append(f'<g id="legend-series-{index}" data-series="{esc(item["name"])}">')
        out.append(f'<rect x="{fmt(item["x"])}" y="{fmt(item["y"] + 2)}" width="14" height="14" fill="{item["color"]}"/>')
        out.extend(multiline_text(item["lines"], item["x"] + 20, item["y"] + layout["legend_font_size"],
                                  layout["legend_font_size"]))
        out.append('</g>')
    if layout["error_layout"]:
        item = layout["error_layout"]
        out.extend(multiline_text(item["lines"], layout["margin"], layout["error_y"] + item["font_size"],
                                  item["font_size"], element_id="error-label"))
        if item["shrunk"]:
            warnings.append("error-label font reduced to %g" % item["font_size"])
    out.extend(['</g>', '<g id="layer-axes" fill="none" stroke="' + esc(axis_color) + '" stroke-width="1">',
                f'<line id="axis-x" x1="{fmt(layout["x0"])}" y1="{fmt(layout["y1"])}" x2="{fmt(layout["x1"])}" y2="{fmt(layout["y1"])}"/>',
                f'<line id="axis-y" x1="{fmt(layout["x0"])}" y1="{fmt(layout["y0"])}" x2="{fmt(layout["x0"])}" y2="{fmt(layout["y1"])}"/>',
                '</g>', '<g id="layer-ticks" font-family="' + esc(family) + '" fill="#222222">'])
    tick_fs = layout["tick_font_size"]
    for index, (value, label) in enumerate(zip(layout["y_tick_values"], layout["y_tick_labels"])):
        y = project_y(value, layout)
        out.append(f'<g id="tick-y-{index}"><line x1="{fmt(layout["x0"] - 5)}" y1="{fmt(y)}" x2="{fmt(layout["x0"])}" y2="{fmt(y)}" stroke="{axis_color}"/>')
        out.append(f'<text x="{fmt(layout["x0"] - 9)}" y="{fmt(y + tick_fs * .35)}" text-anchor="end" font-size="{fmt(tick_fs)}">{esc(label)}</text></g>')
    if categories:
        for index, item in enumerate(layout["category_layouts"]):
            x = project_x(item["value"], layout, categories)
            out.extend(multiline_text(item["lines"], x, layout["y1"] + tick_fs, tick_fs,
                                      ' text-anchor="middle"', f"tick-x-category-{index}"))
    else:
        for index in range(6):
            value = layout["x_min"] + (layout["x_max"] - layout["x_min"]) * index / 5
            x = project_x(value, layout, categories)
            label = format(value, ".6g")
            out.append(f'<g id="tick-x-number-{index}"><line x1="{fmt(x)}" y1="{fmt(layout["y1"])}" x2="{fmt(x)}" y2="{fmt(layout["y1"] + 5)}" stroke="{axis_color}"/>')
            out.append(f'<text x="{fmt(x)}" y="{fmt(layout["y1"] + tick_fs)}" text-anchor="middle" font-size="{fmt(tick_fs)}">{esc(label)}</text></g>')
    out.extend(['</g>', '<g id="layer-labels" font-family="' + esc(family) + '" fill="#111111">'])
    if layout["x_label"]:
        item = layout["x_label"]
        out.extend(multiline_text(item["lines"], layout["width"] / 2, layout["x_label_y"] + item["font_size"],
                                  item["font_size"], ' text-anchor="middle"', "axis-x-label"))
        if item["shrunk"]:
            warnings.append("x axis label font reduced to %g" % item["font_size"])
    else:
        out.append('<text id="axis-x-label"></text>')
    if layout["y_label"]:
        item = layout["y_label"]
        transform = f'transform="translate({fmt(layout["margin"] + fs * .8)} {fmt((layout["y0"] + layout["y1"]) / 2)}) rotate(-90)"'
        out.extend(multiline_text(item["lines"], 0, 0, item["font_size"],
                                  ' text-anchor="middle" ' + transform, "axis-y-label"))
        if item["shrunk"]:
            warnings.append("y axis label font reduced to %g" % item["font_size"])
    else:
        out.append('<text id="axis-y-label"></text>')
    out.extend(['</g>', '<g id="layer-lines" fill="none" stroke-width="' + fmt(float(raw.get("line_width", 2))) + '">'])
    if raw["chart_type"] == "line":
        for index, item in enumerate(line_geometry(raw, series, categories, points, layout)):
            coords = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in item["points"])
            rows = esc(json.dumps(item["source_rows"], separators=(",", ":")))
            out.append(f'<polyline id="line-series-{index}" data-series="{esc(item["series"])}" data-source-rows="{rows}" points="{coords}" stroke="{series[index]["color"]}"/>')
    out.extend(['</g>', '<g id="layer-marks">'])
    for point in points:
        row = str(point["row"])
        common = (f'id="mark-r{row}" data-source-row="{row}" data-source-end-row="{point["end_row"]}" '
                  f'data-source-sha256="{digest}" data-x-field="{esc(raw["x_field"])}" '
                  f'data-y-field="{esc(raw["y_field"])}" data-x="{esc(point["x_raw"])}" '
                  f'data-y="{precise(point["y"])}" data-y-raw="{esc(point["y_raw"])}" data-series="{esc(point["series"])}"')
        if raw.get("series_field"):
            common += f' data-series-field="{esc(raw["series_field"])}"'
        if point["error"] is not None:
            common += (f' data-error-field="{esc(raw["error_field"])}" data-error="{precise(point["error"])}" '
                       f'data-error-raw="{esc(point["error_raw"])}"')
        out.append(f'<g {common}>')
        item = geometry[row]
        if item["kind"] == "rect":
            out.append(f'<rect x="{fmt(item["rect_x"])}" y="{fmt(item["rect_y"])}" width="{fmt(item["width"])}" height="{fmt(item["height"])}" fill="{point["color"]}" stroke="#333333" stroke-width="0.5"/>')
        else:
            out.append(f'<circle cx="{fmt(item["x"])}" cy="{fmt(item["y"])}" r="{fmt(item["radius"])}" fill="{point["color"]}" stroke="#333333" stroke-width="0.5"/>')
        if "error_d" in item:
            out.append(f'<path d="{item["error_d"]}" fill="none" stroke="#222222" stroke-width="1"/>')
        out.append('</g>')
    out.extend(['</g>', '<g id="layer-footnotes" font-family="' + esc(family) + '" fill="#444444">'])
    foot_y = layout["footnote_y"]
    for index, item in enumerate(layout["note_layouts"]):
        out.extend(multiline_text(item["lines"], layout["margin"], foot_y + layout["note_font_size"],
                                  layout["note_font_size"], element_id=f"footnote-{index}"))
        foot_y += item["height"]
    out.extend(['</g>', '</svg>', ''])
    return "\n".join(out), warnings


def make_mapping(raw, headers, rows, points, data_path, digest):
    source_id = raw.get("source_id", "data-1")
    marks = []
    for point in points:
        marks.append({"mark_id": f"mark-r{point['row']}", "source_id": source_id,
                      "source_row": point["row"], "source_end_row": point["end_row"],
                      "x": {"field": raw["x_field"], "value": point["x_raw"]},
                      "y": {"field": raw["y_field"], "value": point["y_raw"], "parsed": point["y"]},
                      "series": {"field": raw.get("series_field"), "value": point["series"]},
                      "error": ({"field": raw.get("error_field"), "value": point["error_raw"],
                                 "parsed": point["error"], "meaning": raw.get("error_label")}
                                if point["error"] is not None else None),
                      "source_sha256": digest})
    return {"mapping_version": 2,
            "sources": [{"id": source_id, "path": str(data_path), "sha256": digest,
                         "bytes": Path(data_path).stat().st_size, "encoding": "UTF-8 with optional BOM",
                         "csv_dialect": "excel", "headers": headers, "data_records": len(rows),
                         "row_semantics": "1-based physical start/end lines; header may contain quoted newlines"}],
            "marks": marks, "annotations": [], 
            "changes": [{"object_id": "chart", "field": "created", "before": None,
                         "after": "chart.svg", "reason": "deterministic build from the recorded source hash"}],
            "exports": [],
            "counters": {"source_rows": len(rows), "marks": len(marks),
                         "series": len(set(point["series"] for point in points))}}


def atomic_write_text(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--mapping", type=Path, help="write an automatically reconciled source/mark ledger")
    parser.add_argument("--strict", action="store_true", help="return 2 after writing SVG if layout warnings remain")
    args = parser.parse_args()
    try:
        raw = parse(args.spec)
        headers, rows, digest = read_csv(args.data)
        series, categories, points = prepare(raw, headers, rows)
        svg, warnings = build(raw, series, categories, points, args.data, digest)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(args.output, svg)
        if args.mapping:
            mapping = make_mapping(raw, headers, rows, points, args.data, digest)
            atomic_write_text(args.mapping, json.dumps(mapping, ensure_ascii=False, indent=2) + "\n")
        for warning in warnings:
            print("WARNING:", warning, file=sys.stderr)
        print(json.dumps({"status": "warning" if warnings else "ok", "output": str(args.output),
                          "source_rows": len(rows), "marks": len(points), "series": len(series),
                          "data_sha256": digest, "warnings": warnings,
                          "mapping": str(args.mapping) if args.mapping else None}, ensure_ascii=False))
        return 2 if args.strict and warnings else 0
    except (OSError, json.JSONDecodeError, ChartError, LayoutError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
