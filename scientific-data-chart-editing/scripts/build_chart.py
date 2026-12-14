#!/usr/bin/env python3
"""Build an editable linear bar/line/scatter SVG with exact CSV row mappings."""
import argparse
import csv
import hashlib
import html
import json
import math
import re
import sys
from pathlib import Path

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
    return html.escape(str(value), quote=True)


def read_csv(path):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ChartError(f"CSV must be UTF-8: {exc}") from None
    reader = csv.DictReader(content.splitlines())
    headers = reader.fieldnames
    if not headers or any(not h for h in headers):
        raise ChartError("CSV requires non-empty headers")
    if len(headers) != len(set(headers)):
        raise ChartError("CSV contains duplicate headers")
    rows = []
    for row_number, row in enumerate(reader, start=2):
        if None in row or any(value is None for value in row.values()):
            raise ChartError(f"CSV row {row_number} has missing/extra cells")
        row["__source_row"] = row_number
        rows.append(row)
    if not rows:
        raise ChartError("CSV has no data rows")
    return headers, rows, digest


def parse(path):
    raw = json.loads(path.read_text(encoding="utf-8"))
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
    font_size = positive(raw.get("font_size", 16), "font_size")
    font_family = raw.get("font_family", "Arial, Helvetica, sans-serif")
    if not isinstance(font_family, str) or not font_family:
        raise ChartError("font_family must be non-empty")
    for key in ("title", "x_label", "y_label", "error_label"):
        if not isinstance(raw.get(key, ""), str):
            raise ChartError(f"{key} must be a string")
    if raw.get("error_field") and not raw.get("error_label", "").strip():
        raise ChartError("error_label must state the supplied error meaning")
    metadata = raw.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ChartError("metadata must be an object")
    footnotes = raw.get("footnotes", [])
    if not isinstance(footnotes, list) or any(not isinstance(v, str) for v in footnotes):
        raise ChartError("footnotes must be an array of strings")
    return raw


def prepare(raw, headers, rows):
    required = [raw["x_field"], raw["y_field"]]
    required += [raw[k] for k in ("series_field", "error_field") if raw.get(k)]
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
        series = [{"name": name, "color": PALETTE[i % len(PALETTE)]} for i, name in enumerate(observed_series)]
    else:
        if not isinstance(series_spec, list) or not series_spec:
            raise ChartError("series must be a non-empty array")
        series = []
        for i, item in enumerate(series_spec):
            if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"]:
                raise ChartError(f"series[{i}] needs a non-empty name")
            color = item.get("color", PALETTE[i % len(PALETTE)])
            if not isinstance(color, str) or not COLOR_RE.fullmatch(color):
                raise ChartError(f"series[{i}].color is invalid")
            series.append({"name": item["name"], "color": color})
        names = [s["name"] for s in series]
        if len(names) != len(set(names)):
            raise ChartError("duplicate series names")
        unknown = sorted(set(observed_series) - set(names))
        if unknown:
            raise ChartError("series missing from specification: " + ", ".join(unknown))
    colors = {s["name"]: s["color"] for s in series}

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
        if not isinstance(categories, list) or not categories or any(not isinstance(v, str) or not v for v in categories):
            raise ChartError("categories must be a non-empty string array")
        if len(categories) != len(set(categories)):
            raise ChartError("duplicate categories")
        unknown = sorted(set(observed) - set(categories))
        if unknown:
            raise ChartError("categories missing from specification: " + ", ".join(unknown))
    else:
        categories = []
    parsed = []
    for row in rows:
        source_row = row["__source_row"]
        x_raw = row[raw["x_field"]]
        x = number(x_raw, f"row {source_row} x") if x_type == "number" else x_raw
        y = number(row[raw["y_field"]], f"row {source_row} y")
        error = None
        if raw.get("error_field"):
            error = number(row[raw["error_field"]], f"row {source_row} error")
            if error < 0:
                raise ChartError(f"row {source_row} error must be nonnegative")
        parsed.append({"row": source_row, "x_raw": x_raw, "x": x, "y": y, "error": error,
                       "series": row[series_field] if series_field else "value",
                       "color": colors[row[series_field] if series_field else "value"]})
    return series, categories, parsed


def domain(values, low, high, include_zero=False):
    if include_zero:
        values = values + [0.0]
    actual_low, actual_high = min(values), max(values)
    low = actual_low if low is None else number(low, "axis minimum")
    high = actual_high if high is None else number(high, "axis maximum")
    if not math.isfinite(low) or not math.isfinite(high) or high <= low:
        if low == high and low is not None and high is not None:
            low, high = low - 0.5, high + 0.5
        else:
            raise ChartError("axis maximum must exceed minimum")
    if low > actual_low or high < actual_high:
        raise ChartError("axis range clips a value or error extent")
    return low, high


def build(raw, series, categories, points, data_path, digest):
    width, height = float(raw.get("width", 1000)), float(raw.get("height", 650))
    fs = float(raw.get("font_size", 16))
    family = raw.get("font_family", "Arial, Helvetica, sans-serif")
    x0, x1 = max(100.0, fs * 6.5), width - 30
    y0, y1 = 90.0, height - 105
    if x1 <= x0 or y1 <= y0:
        raise ChartError("canvas leaves no plotting area")
    y_values = [p["y"] + sign * (p["error"] or 0) for p in points for sign in (-1, 1)]
    y_min, y_max = domain(y_values, raw.get("y_min"), raw.get("y_max"), raw["chart_type"] == "bar")
    if raw.get("x_type", "category") == "number":
        x_min, x_max = domain([p["x"] for p in points], raw.get("x_min"), raw.get("x_max"))
    else:
        x_min = x_max = None
        if raw.get("x_min") is not None or raw.get("x_max") is not None:
            raise ChartError("numeric x limits are invalid for categorical x")

    def sy(value):
        return y1 - (value - y_min) / (y_max - y_min) * (y1 - y0)

    def sx(value):
        if x_min is not None:
            return x0 + (value - x_min) / (x_max - x_min) * (x1 - x0)
        index = categories.index(value)
        return x0 + (index + 0.5) / len(categories) * (x1 - x0)

    metadata = dict(raw.get("metadata", {}))
    metadata.update({"data_file": data_path.name, "data_sha256": digest,
                     "chart_type": raw["chart_type"], "x_field": raw["x_field"], "y_field": raw["y_field"],
                     "series_field": raw.get("series_field"), "error_field": raw.get("error_field")})
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{fmt(width)}" height="{fmt(height)}" viewBox="0 0 {fmt(width)} {fmt(height)}">',
           f'<title id="chart-title">{esc(raw.get("title", ""))}</title>',
           f'<metadata id="chart-provenance">{esc(json.dumps(metadata, ensure_ascii=False, sort_keys=True, separators=(",", ":")))}</metadata>',
           '<rect id="background" x="0" y="0" width="100%" height="100%" fill="#ffffff"/>',
           '<g id="layer-axes" fill="none" stroke="#222222" stroke-width="1">',
           f'<line id="axis-x" x1="{fmt(x0)}" y1="{fmt(y1)}" x2="{fmt(x1)}" y2="{fmt(y1)}"/>',
           f'<line id="axis-y" x1="{fmt(x0)}" y1="{fmt(y0)}" x2="{fmt(x0)}" y2="{fmt(y1)}"/>',
           '</g>', '<g id="layer-ticks" font-family="' + esc(family) + f'" font-size="{fmt(fs * 0.78)}" fill="#222222">']
    for i in range(6):
        value = y_min + (y_max - y_min) * i / 5
        y = sy(value)
        out.append(f'<line x1="{fmt(x0 - 5)}" y1="{fmt(y)}" x2="{fmt(x0)}" y2="{fmt(y)}" stroke="#222222"/>')
        out.append(f'<text x="{fmt(x0 - 9)}" y="{fmt(y + fs * 0.27)}" text-anchor="end">{esc(format(value, ".6g"))}</text>')
    if categories:
        for category in categories:
            x = sx(category)
            out.append(f'<text x="{fmt(x)}" y="{fmt(y1 + fs * 1.45)}" text-anchor="middle">{esc(category)}</text>')
    else:
        for i in range(6):
            value = x_min + (x_max - x_min) * i / 5
            x = sx(value)
            out.append(f'<line x1="{fmt(x)}" y1="{fmt(y1)}" x2="{fmt(x)}" y2="{fmt(y1 + 5)}" stroke="#222222"/>')
            out.append(f'<text x="{fmt(x)}" y="{fmt(y1 + fs * 1.45)}" text-anchor="middle">{esc(format(value, ".6g"))}</text>')
    out.extend(['</g>', '<g id="layer-labels" font-family="' + esc(family) + f'" font-size="{fmt(fs)}" fill="#111111">',
                f'<text id="axis-x-label" x="{fmt((x0 + x1) / 2)}" y="{fmt(height - 45)}" text-anchor="middle">{esc(raw.get("x_label", ""))}</text>',
                f'<text id="axis-y-label" x="{fmt(x0 - fs * 4.8)}" y="{fmt((y0 + y1) / 2)}" text-anchor="middle" transform="rotate(-90 {fmt(x0 - fs * 4.8)} {fmt((y0 + y1) / 2)})">{esc(raw.get("y_label", ""))}</text>',
                '</g>', '<g id="layer-lines" fill="none" stroke-width="2">'])
    if raw["chart_type"] == "line":
        for sidx, series_item in enumerate(series):
            subset = [p for p in points if p["series"] == series_item["name"]]
            coords = " ".join(f"{fmt(sx(p['x']))},{fmt(sy(p['y']))}" for p in subset)
            out.append(f'<polyline id="line-series-{sidx}" data-series="{esc(series_item["name"])}" points="{coords}" stroke="{series_item["color"]}"/>')
    out.extend(['</g>', '<g id="layer-marks">'])
    series_names = [s["name"] for s in series]
    for p in points:
        common = (f'id="mark-r{p["row"]}" data-source-row="{p["row"]}" data-x-field="{esc(raw["x_field"])}" '
                  f'data-y-field="{esc(raw["y_field"])}" data-x="{esc(p["x_raw"])}" data-y="{precise(p["y"])}" '
                  f'data-series="{esc(p["series"])}"')
        if raw.get("series_field"):
            common += f' data-series-field="{esc(raw["series_field"])}"'
        if p["error"] is not None:
            common += f' data-error-field="{esc(raw["error_field"])}" data-error="{precise(p["error"])}"'
        out.append(f'<g {common}>')
        x, y = sx(p["x"]), sy(p["y"])
        if raw["chart_type"] == "bar":
            sidx = series_names.index(p["series"])
            cidx = categories.index(p["x"])
            slot = (x1 - x0) / len(categories)
            bar_width = slot * 0.72 / len(series)
            bx = x0 + cidx * slot + slot * 0.14 + sidx * bar_width
            base = sy(0)
            out.append(f'<rect x="{fmt(bx)}" y="{fmt(min(y, base))}" width="{fmt(bar_width)}" height="{fmt(abs(base - y))}" fill="{p["color"]}" stroke="#333333" stroke-width="0.5"/>')
        else:
            out.append(f'<circle cx="{fmt(x)}" cy="{fmt(y)}" r="4.5" fill="{p["color"]}" stroke="#333333" stroke-width="0.5"/>')
        if p["error"] is not None:
            top, bottom = sy(p["y"] + p["error"]), sy(p["y"] - p["error"])
            ex = x if raw["chart_type"] != "bar" else bx + bar_width / 2
            out.append(f'<path d="M {fmt(ex)} {fmt(top)} L {fmt(ex)} {fmt(bottom)} M {fmt(ex - 4)} {fmt(top)} L {fmt(ex + 4)} {fmt(top)} M {fmt(ex - 4)} {fmt(bottom)} L {fmt(ex + 4)} {fmt(bottom)}" fill="none" stroke="#222222" stroke-width="1"/>')
        out.append('</g>')
    out.extend(['</g>', '<g id="layer-legend" font-family="' + esc(family) + f'" font-size="{fmt(fs * 0.8)}">'])
    lx = x0
    for sidx, item in enumerate(series):
        out.append(f'<g id="legend-series-{sidx}" data-series="{esc(item["name"])}"><rect x="{fmt(lx)}" y="50" width="14" height="14" fill="{item["color"]}"/><text x="{fmt(lx + 20)}" y="62">{esc(item["name"])}</text></g>')
        lx += max(95, 30 + len(item["name"]) * fs * 0.55)
    if raw.get("error_label"):
        out.append(f'<text id="error-label" x="{fmt(x0)}" y="82" font-size="{fmt(fs * 0.72)}">Error bars: {esc(raw["error_label"])}</text>')
    out.extend(['</g>', '<g id="layer-footnotes" font-family="' + esc(family) + f'" font-size="{fmt(fs * 0.7)}" fill="#444444">'])
    for i, note in enumerate(raw.get("footnotes", [])):
        out.append(f'<text x="20" y="{fmt(height - 10 - (len(raw.get("footnotes", [])) - 1 - i) * 18)}">{esc(note)}</text>')
    out.extend(['</g>', '</svg>', ''])
    warnings = []
    if lx > width:
        warnings.append("legend may overflow canvas")
    if categories and len(categories) * fs * 2 > x1 - x0:
        warnings.append("category labels may overlap")
    if raw.get("footnotes"):
        warnings.append("footnotes share bottom margin with x label; inspect preview")
    return "\n".join(out), warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        raw = parse(args.spec)
        headers, rows, digest = read_csv(args.data)
        series, categories, points = prepare(raw, headers, rows)
        svg, warnings = build(raw, series, categories, points, args.data, digest)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(svg, encoding="utf-8", newline="\n")
        for warning in warnings:
            print("WARNING:", warning, file=sys.stderr)
        print(json.dumps({"status": "ok", "output": str(args.output), "source_rows": len(rows),
                          "data_sha256": digest, "warnings": warnings}, ensure_ascii=False))
    except (OSError, json.JSONDecodeError, ChartError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
