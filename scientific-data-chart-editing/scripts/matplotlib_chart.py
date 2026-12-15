#!/usr/bin/env python3
"""Build editable, source-mapped scientific charts with installed matplotlib/numpy.

Reads one delimited UTF-8 table (CSV/TSV) and one JSON specification, and writes one
real editable SVG (svg.fonttype='none'), PDF (TrueType text), PNG, and a
source-to-artist mapping JSON. Supports multi-panel layouts, bar, line, scatter,
errorbar, box, and heatmap charts, log axes, limits, legends, annotations, and
explicit error bars. Fails clearly instead of changing or hiding source values.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import struct
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from chart_common import wrap_text
from validate_common import check_pdf, check_png

# Okabe-Ito colorblind-safe qualitative palette.
PALETTE = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#F0E442", "#000000"]
DEFAULT_MARKERS = ["o", "s", "^", "D", "v", "P", "X", "*"]
DEFAULT_LINESTYLES = ["-", "--", "-.", ":"]
LINESTYLES = {"-", "--", "-.", ":", "solid", "dashed", "dashdot", "dotted", "none", "None", ""}
LOCS = {"best", "upper right", "upper left", "lower left", "lower right", "right",
        "center left", "center right", "lower center", "upper center", "center"}
CHART_TYPES = {"bar", "line", "scatter", "errorbar", "box", "heatmap"}
HALIGN = {"left", "center", "right"}
VALIGN = {"top", "center", "bottom", "baseline", "center_baseline"}
PANEL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")
CJK_RE = re.compile(r"[\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef]")

TOP_KEYS = {
    "schema_version", "source_id", "delimiter", "width_in", "height_in", "dpi",
    "font_family", "font_size", "palette", "markers", "linestyles", "hash_salt",
    "title", "shared_x_label", "shared_y_label", "shared_legend",
    "shared_legend_loc", "shared_legend_title", "layout", "panels", "footnotes",
    "metadata", "background", "axis_color", "style_profile",
}
STYLE_PROFILE_KEYS = {
    "schema_version", "name", "description", "font_family", "font_size", "palette",
    "markers", "linestyles", "width_in", "height_in", "dpi", "background", "axis_color",
}
STYLE_INHERITED_KEYS = {
    "font_family", "font_size", "palette", "markers", "linestyles", "width_in",
    "height_in", "dpi", "background", "axis_color",
}
PANEL_COMMON = {"id", "chart_type", "title", "x_label", "y_label", "x_unit", "y_unit",
                "annotations", "grid", "x_tick_rotation", "row_filter"}
LEGEND_KEYS = {"legend", "legend_loc", "legend_title"}
ERROR_KEYS = {"error_field", "error_label", "yerr_low_field", "yerr_high_field"}
FIELD_KEYS = {"x_field", "y_field", "series_field", "series_name"}
AXIS_KEYS = {"x_type", "categories", "series", "x_scale", "y_scale",
             "x_min", "x_max", "y_min", "y_max"}
PANEL_ALLOWED = {
    "bar": PANEL_COMMON | LEGEND_KEYS | ERROR_KEYS | FIELD_KEYS | AXIS_KEYS
    | {"bar_width", "line_width", "capsize"},
    "line": PANEL_COMMON | LEGEND_KEYS | ERROR_KEYS | FIELD_KEYS | AXIS_KEYS
    | {"line_order", "markers", "marker_size", "line_width", "capsize"},
    "scatter": PANEL_COMMON | LEGEND_KEYS | ERROR_KEYS | FIELD_KEYS | AXIS_KEYS
    | {"marker_size", "line_width", "capsize"},
    "errorbar": PANEL_COMMON | LEGEND_KEYS | ERROR_KEYS | FIELD_KEYS | AXIS_KEYS
    | {"connect", "line_order", "marker_size", "line_width", "capsize"},
    "box": PANEL_COMMON | LEGEND_KEYS | FIELD_KEYS
    | {"x_type", "categories", "series", "y_scale", "y_min", "y_max",
       "box_width", "line_width", "marker_size"},
    "heatmap": PANEL_COMMON | {"x_field", "y_field", "value_field", "row_field",
                               "value_fields", "x_categories", "y_categories",
                               "colormap", "colorbar", "colorbar_label",
                               "value_min", "value_max", "show_values", "value_format"},
}
SERIES_KEYS = {"name", "color", "marker", "linestyle", "linewidth", "markersize"}
ANNOTATION_KEYS = {"text", "x", "y", "coordinate_system", "xytext", "arrow", "ha", "va",
                   "font_size", "color", "arrow_color", "source"}
LAYOUT_KEYS = {"rows", "cols", "order"}
FILTER_KEYS = {"field", "value"}


class ChartError(ValueError):
    pass


# ---------- basic IO and validation helpers ----------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, payload) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    atomic_write_bytes(path, text.encode("utf-8"))


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def check_keys(obj, allowed, where):
    if not isinstance(obj, dict):
        raise ChartError(f"{where} must be a JSON object")
    unknown = sorted(set(obj) - set(allowed))
    if unknown:
        raise ChartError(f"{where} has unsupported key(s): " + ", ".join(unknown))


def nonempty_string(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ChartError(f"{name} must be a non-empty string")
    return value


def optional_string(value, name, allow_empty=True):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ChartError(f"{name} must be a string")
    if not allow_empty and not value.strip():
        raise ChartError(f"{name} must be a non-empty string")
    return value


def finite_number(value, name, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ChartError(f"{name} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise ChartError(f"{name} must be finite")
    if minimum is not None and result < minimum:
        raise ChartError(f"{name} must be >= {minimum}")
    if maximum is not None and result > maximum:
        raise ChartError(f"{name} must be <= {maximum}")
    return result


def bool_value(value, name):
    if not isinstance(value, bool):
        raise ChartError(f"{name} must be true or false")
    return value


def integer_value(value, name, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ChartError(f"{name} must be an integer")
    if minimum is not None and value < minimum:
        raise ChartError(f"{name} must be >= {minimum}")
    if maximum is not None and value > maximum:
        raise ChartError(f"{name} must be <= {maximum}")
    return value


def numeric_cell(raw, row, field):
    if raw is None or raw == "" or str(raw).strip() == "":
        raise ChartError(f"row {row} field {field!r} is empty; expected a finite number")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ChartError(f"row {row} field {field!r} value {raw!r} is not numeric") from None
    if not math.isfinite(value):
        raise ChartError(f"row {row} field {field!r} value {raw!r} is not finite (NaN/inf are not accepted)")
    return value


def make_color_checker(libs):
    mcolors = libs["mcolors"]

    def check_color(value, name):
        if not isinstance(value, str) or not mcolors.is_color_like(value):
            raise ChartError(f"{name} is not a valid color string: {value!r}")
        return value
    return check_color


def make_marker_checker(libs):
    MarkerStyle = libs["MarkerStyle"]

    def check_marker(value, name):
        if not isinstance(value, str) or not value:
            raise ChartError(f"{name} must be a non-empty matplotlib marker string")
        try:
            MarkerStyle(value)
        except Exception:
            raise ChartError(f"{name} is not a valid matplotlib marker: {value!r}") from None
        return value
    return check_marker


# ---------- source table ----------

def resolve_delimiter(delimiter, path, content):
    if delimiter in (None, "auto"):
        suffix = Path(path).suffix.lower()
        if suffix in (".tsv", ".tab"):
            return "\t", "tsv"
        if suffix == ".csv":
            return ",", "csv"
        lines = content.splitlines()
        first = lines[0] if lines else ""
        tabs, commas = first.count("\t"), first.count(",")
        if tabs and not commas:
            return "\t", "tsv"
        if commas and not tabs:
            return ",", "csv"
        raise ChartError(f"cannot infer csv/tsv delimiter for {path}; set spec 'delimiter' to ',' or '\\t'")
    if delimiter in (",", "comma", "csv"):
        return ",", "csv"
    if delimiter in ("\t", "tab", "tsv"):
        return "\t", "tsv"
    raise ChartError("delimiter must be 'auto', ',', 'csv', '\\t', 'tab', or 'tsv'")


def read_table(path: Path, delimiter_spec="auto"):
    path = Path(path)
    if not path.is_file():
        raise ChartError(f"data file not found: {path}")
    raw = path.read_bytes()
    digest = sha256_bytes(raw)
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ChartError(f"data file must be UTF-8: {exc}") from None
    delimiter, delimiter_name = resolve_delimiter(delimiter_spec, path, content)
    reader = csv.reader(io.StringIO(content, newline=""), delimiter=delimiter)
    rows = []
    try:
        try:
            headers = next(reader)
        except StopIteration:
            raise ChartError("data file is empty") from None
        if not headers or any(header == "" for header in headers):
            raise ChartError("data file requires non-empty headers; found an empty header cell")
        if len(headers) != len(set(headers)):
            duplicates = sorted({h for h in headers if headers.count(h) > 1})
            raise ChartError("data file contains duplicate headers: " + ", ".join(duplicates))
        if len(headers) == 1 and delimiter == "," and "\t" in headers[0]:
            raise ChartError("data appears tab-separated but delimiter is comma; set delimiter to '\\t' or 'tsv'")
        previous_end = reader.line_num
        for record in reader:
            start_row, end_row = previous_end + 1, reader.line_num
            previous_end = end_row
            if not record:
                raise ChartError(f"blank record at physical line {start_row}; remove it or disclose a custom mapping")
            if len(record) != len(headers):
                raise ChartError(f"record at physical lines {start_row}-{end_row} has {len(record)} cells; expected {len(headers)}")
            row = dict(zip(headers, record))
            row["__source_row"] = start_row
            row["__source_end_row"] = end_row
            rows.append(row)
    except csv.Error as exc:
        raise ChartError(f"table parse error near physical line {reader.line_num}: {exc}") from None
    if not rows:
        raise ChartError("data file has no data rows")
    return {
        "path": str(path), "sha256": digest, "bytes": len(raw),
        "encoding": "UTF-8 with optional BOM", "delimiter": delimiter_name,
        "delimiter_char": delimiter, "headers": headers, "rows": rows,
        "row_semantics": "1-based physical start/end lines; quoted newlines retained; header may contain quoted newlines",
    }


# ---------- libraries ----------

def require_libraries():
    try:
        import numpy as np
        import matplotlib
        matplotlib.use("Agg", force=True)
        import matplotlib.pyplot as plt
        from matplotlib import colors as mcolors, markers as mmarkers, font_manager
        from matplotlib.cbook import boxplot_stats
        from matplotlib.patches import Rectangle, Patch
        from matplotlib.lines import Line2D
        from matplotlib.cm import ScalarMappable
        from matplotlib.colors import Normalize
        from matplotlib.markers import MarkerStyle
        from matplotlib import rc_context
        import matplotlib as mpl
    except Exception as exc:  # pragma: no cover - depends on runtime
        raise ChartError(
            "matplotlib and numpy are required for matplotlib_chart.py (expected in the "
            "scientific-python runtime); import failed: " + str(exc)
        ) from None
    return {
        "np": np, "mpl": mpl, "plt": plt, "mcolors": mcolors, "mmarkers": mmarkers,
        "font_manager": font_manager, "boxplot_stats": boxplot_stats,
        "Rectangle": Rectangle, "Patch": Patch, "Line2D": Line2D,
        "ScalarMappable": ScalarMappable, "Normalize": Normalize,
        "MarkerStyle": MarkerStyle, "rc_context": rc_context,
    }


def resolve_font(family, libs):
    font_manager = libs["font_manager"]
    try:
        prop = font_manager.FontProperties(family=family)
        resolved = font_manager.findfont(prop, fallback_to_default=False)
    except Exception as exc:
        raise ChartError(f"font_family {family!r} is not available in this runtime: {exc}") from None
    return {"family": family, "resolved_file": Path(resolved).name, "resolved_path": str(resolved)}


# ---------- spec parsing ----------

def apply_style_profile(raw, spec_path, style_profile_override=None):
    reference = style_profile_override if style_profile_override is not None else raw.get("style_profile")
    if reference is None:
        return None
    if isinstance(reference, Path):
        reference = str(reference)
    if not isinstance(reference, str) or not reference.strip():
        raise ChartError("style_profile must be a non-empty file path")
    if style_profile_override is not None:
        profile_path = Path(reference)
        requested_by = "cli"
    else:
        profile_path = Path(reference)
        if not profile_path.is_absolute():
            profile_path = spec_path.parent / profile_path
        requested_by = "spec"
    profile_path = profile_path.resolve()
    if profile_path == spec_path.resolve():
        raise ChartError("style_profile must not point to the chart specification itself")
    if not profile_path.is_file():
        raise ChartError(f"style profile not found: {profile_path}")
    profile_bytes = profile_path.read_bytes()
    try:
        profile = json.loads(profile_bytes.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ChartError(f"style profile is not valid UTF-8 JSON: {exc}") from None
    if not isinstance(profile, dict):
        raise ChartError("style profile root must be a JSON object")
    check_keys(profile, STYLE_PROFILE_KEYS, "style profile")
    version = profile.get("schema_version", 1)
    if isinstance(version, bool) or version != 1:
        raise ChartError("style profile schema_version must be 1")
    name = optional_string(profile.get("name"), "style profile name")
    description = optional_string(profile.get("description"), "style profile description")
    inherited, overridden = [], []
    for key in sorted(STYLE_INHERITED_KEYS):
        if key not in profile:
            continue
        if key in raw:
            overridden.append(key)
        else:
            raw[key] = profile[key]
            inherited.append(key)
    if not inherited and not overridden:
        raise ChartError("style profile must define at least one supported style key: "
                         + ", ".join(sorted(STYLE_INHERITED_KEYS)))
    return {
        "used": True, "path": str(profile_path), "sha256": sha256_bytes(profile_bytes),
        "bytes": len(profile_bytes), "schema_version": 1, "name": name,
        "description": description, "requested_by": requested_by,
        "spec_reference": raw.get("style_profile"),
        "inherited_keys": inherited, "overridden_by_spec": overridden,
        "precedence": "explicit values in the chart specification override style-profile defaults",
    }


def parse_spec(path: Path, libs, style_profile_override=None):
    path = Path(path)
    if not path.is_file():
        raise ChartError(f"specification file not found: {path}")
    raw_bytes = path.read_bytes()
    try:
        raw = json.loads(raw_bytes.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ChartError(f"specification is not valid UTF-8 JSON: {exc}") from None
    if not isinstance(raw, dict):
        raise ChartError("specification root must be a JSON object")
    check_keys(raw, TOP_KEYS, "specification")
    style_profile = apply_style_profile(raw, path, style_profile_override)
    check_color = make_color_checker(libs)
    check_marker = make_marker_checker(libs)

    version = raw.get("schema_version", 1)
    if isinstance(version, bool) or version != 1:
        raise ChartError("schema_version must be 1")
    source_id = nonempty_string(raw.get("source_id", "data-1"), "source_id")
    delimiter = raw.get("delimiter", "auto")
    if not isinstance(delimiter, str):
        raise ChartError("delimiter must be a string")
    font_family = nonempty_string(raw.get("font_family", "DejaVu Sans"), "font_family")
    font_size = finite_number(raw.get("font_size", 10), "font_size", 7.0, 30.0)
    dpi = finite_number(raw.get("dpi", 300), "dpi", 72.0, 1200.0)
    width_in = None if raw.get("width_in") is None else finite_number(raw["width_in"], "width_in", 2.0, 40.0)
    height_in = None if raw.get("height_in") is None else finite_number(raw["height_in"], "height_in", 2.0, 40.0)
    if width_in is not None and height_in is not None:
        ratio = width_in / height_in
        if ratio < 0.2 or ratio > 5.0:
            raise ChartError("figure width_in/height_in aspect ratio must be between 0.2 and 5.0")

    palette_raw = raw.get("palette", PALETTE)
    if not isinstance(palette_raw, list) or not palette_raw:
        raise ChartError("palette must be a non-empty array of color strings")
    palette = [check_color(item, f"palette[{i}]") for i, item in enumerate(palette_raw)]

    markers_raw = raw.get("markers", DEFAULT_MARKERS)
    if not isinstance(markers_raw, list) or not markers_raw:
        raise ChartError("markers must be a non-empty array of matplotlib markers")
    markers = [check_marker(item, f"markers[{i}]") for i, item in enumerate(markers_raw)]

    linestyles_raw = raw.get("linestyles", DEFAULT_LINESTYLES)
    if not isinstance(linestyles_raw, list) or not linestyles_raw:
        raise ChartError("linestyles must be a non-empty array of matplotlib linestyles")
    linestyles = []
    for i, item in enumerate(linestyles_raw):
        if not isinstance(item, str) or item not in LINESTYLES:
            raise ChartError(f"linestyles[{i}] is not a supported matplotlib linestyle: {item!r}")
        linestyles.append(item)

    hash_salt = raw.get("hash_salt", "scientific-data-chart-editing")
    if not isinstance(hash_salt, str) or not hash_salt or len(hash_salt) > 256 or any(c in hash_salt for c in "\r\n\t"):
        raise ChartError("hash_salt must be a non-empty single-line string up to 256 characters")

    title = optional_string(raw.get("title"), "title")
    shared_x_label = optional_string(raw.get("shared_x_label"), "shared_x_label")
    shared_y_label = optional_string(raw.get("shared_y_label"), "shared_y_label")
    shared_legend = bool_value(raw.get("shared_legend", False), "shared_legend")
    shared_legend_loc = raw.get("shared_legend_loc", "upper center")
    if not isinstance(shared_legend_loc, str) or shared_legend_loc not in LOCS:
        raise ChartError("shared_legend_loc must be one of: " + ", ".join(sorted(LOCS)))
    shared_legend_title = optional_string(raw.get("shared_legend_title"), "shared_legend_title")
    background = check_color(raw.get("background", "#ffffff"), "background")
    axis_color = check_color(raw.get("axis_color", "#222222"), "axis_color")

    layout_raw = raw.get("layout")
    if layout_raw is not None:
        check_keys(layout_raw, LAYOUT_KEYS, "layout")
    footnotes = raw.get("footnotes", [])
    if not isinstance(footnotes, list) or any(not isinstance(item, str) or not item.strip() for item in footnotes):
        raise ChartError("footnotes must be an array of non-empty strings")
    metadata = raw.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ChartError("metadata must be a JSON object")
    try:
        json.dumps(metadata, ensure_ascii=True, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ChartError(f"metadata must be finite JSON: {exc}") from None

    panels_raw = raw.get("panels")
    if not isinstance(panels_raw, list) or not panels_raw:
        raise ChartError("panels must be a non-empty array")
    if len(panels_raw) > 36:
        raise ChartError("at most 36 panels are supported")
    panels = []
    seen_ids = set()
    for index, panel_raw in enumerate(panels_raw):
        panel = parse_panel(panel_raw, index, libs, font_size, check_color, check_marker)
        if panel["id"] in seen_ids:
            raise ChartError(f"duplicate panel id: {panel['id']!r}")
        seen_ids.add(panel["id"])
        panels.append(panel)
    if shared_legend:
        for panel in panels:
            if panel["legend"] is True:
                raise ChartError(f"panel {panel['id']}: legend=true conflicts with top-level shared_legend=true")
            if panel["chart_type"] == "heatmap":
                raise ChartError(f"panel {panel['id']}: shared_legend is not applicable to heatmap panels")
    return {
        "path": str(path), "sha256": sha256_bytes(raw_bytes), "raw": raw,
        "schema_version": 1, "source_id": source_id, "delimiter": delimiter,
        "width_in": width_in, "height_in": height_in, "dpi": dpi,
        "font_family": font_family, "font_size": font_size,
        "palette": palette, "markers": markers, "linestyles": linestyles,
        "hash_salt": hash_salt, "title": title, "shared_x_label": shared_x_label,
        "shared_y_label": shared_y_label, "shared_legend": shared_legend,
        "shared_legend_loc": shared_legend_loc, "shared_legend_title": shared_legend_title,
        "layout": layout_raw, "panels": panels, "footnotes": footnotes,
        "metadata": metadata, "background": background, "axis_color": axis_color,
        "style_profile": style_profile,
    }


def parse_annotations(raw_annotations, pid, chart_type, x_scale, y_scale, x_type, font_size, check_color):
    if raw_annotations is None:
        return []
    if not isinstance(raw_annotations, list):
        raise ChartError(f"panel {pid}: annotations must be an array")
    result = []
    for index, item in enumerate(raw_annotations):
        where = f"panel {pid}: annotations[{index}]"
        check_keys(item, ANNOTATION_KEYS, where)
        text = item.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ChartError(f"{where}.text must be a non-empty string")
        cs = item.get("coordinate_system", "data")
        if cs not in {"data", "axes"}:
            raise ChartError(f"{where}.coordinate_system must be 'data' or 'axes'")
        if chart_type == "heatmap" and cs == "data":
            raise ChartError(f"{where}: heatmap annotations require coordinate_system='axes' (integer cell axes are not category names)")
        if "x" not in item or "y" not in item:
            raise ChartError(f"{where} requires x and y coordinates")
        x_raw, y_raw = item["x"], item["y"]
        if cs == "axes":
            x_val = finite_number(x_raw, f"{where}.x", 0.0, 1.0)
            y_val = finite_number(y_raw, f"{where}.y", 0.0, 1.0)
        else:
            if isinstance(x_raw, str):
                if x_type != "category":
                    raise ChartError(f"{where}.x is a category string but panel x_type is not 'category'")
                x_val = nonempty_string(x_raw, f"{where}.x")
            else:
                x_val = finite_number(x_raw, f"{where}.x")
                if x_scale == "log" and x_val <= 0:
                    raise ChartError(f"{where}.x must be > 0 on a log x axis")
            y_val = finite_number(y_raw, f"{where}.y")
            if y_scale == "log" and y_val <= 0:
                raise ChartError(f"{where}.y must be > 0 on a log y axis")
        xytext = item.get("xytext")
        if xytext is not None:
            if not isinstance(xytext, (list, tuple)) or len(xytext) != 2:
                raise ChartError(f"{where}.xytext must be a two-number array")
            if cs == "axes":
                tx = finite_number(xytext[0], f"{where}.xytext[0]", 0.0, 1.0)
                ty = finite_number(xytext[1], f"{where}.xytext[1]", 0.0, 1.0)
            else:
                if isinstance(xytext[0], str):
                    if x_type != "category":
                        raise ChartError(f"{where}.xytext x is a category string but panel x_type is not 'category'")
                    tx = nonempty_string(xytext[0], f"{where}.xytext[0]")
                else:
                    tx = finite_number(xytext[0], f"{where}.xytext[0]")
                    if x_scale == "log" and tx <= 0:
                        raise ChartError(f"{where}.xytext x must be > 0 on a log x axis")
                ty = finite_number(xytext[1], f"{where}.xytext[1]")
                if y_scale == "log" and ty <= 0:
                    raise ChartError(f"{where}.xytext y must be > 0 on a log y axis")
            xytext = [tx, ty]
        arrow = bool_value(item.get("arrow", False), f"{where}.arrow")
        if arrow and xytext is None:
            raise ChartError(f"{where}.arrow=true requires xytext for the arrow tail")
        ha = item.get("ha", "center")
        va = item.get("va", "bottom")
        if ha not in HALIGN:
            raise ChartError(f"{where}.ha must be one of: {', '.join(sorted(HALIGN))}")
        if va not in VALIGN:
            raise ChartError(f"{where}.va must be one of: {', '.join(sorted(VALIGN))}")
        ann_font = finite_number(item.get("font_size", max(7.0, font_size * 0.85)), f"{where}.font_size", 5.0, 40.0)
        color = check_color(item.get("color", "#111111"), f"{where}.color")
        arrow_color = check_color(item.get("arrow_color", "#333333"), f"{where}.arrow_color")
        source = item.get("source")
        if source is not None:
            try:
                json.dumps(source, ensure_ascii=True, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise ChartError(f"{where}.source must be finite JSON: {exc}") from None
        result.append({
            "annotation_id": f"panel-{pid}-ann-{index}", "panel_id": pid,
            "text": text, "x_spec": x_raw, "y_spec": y_raw, "x": x_val, "y": y_val,
            "coordinate_system": cs, "xytext": xytext, "arrow": arrow,
            "ha": ha, "va": va, "font_size": ann_font, "color": color,
            "arrow_color": arrow_color, "source": source,
        })
    return result


def parse_series_spec(raw_series, where, check_color, check_marker):
    if raw_series is None:
        return None
    if not isinstance(raw_series, list) or not raw_series:
        raise ChartError(f"{where}.series must be a non-empty array")
    result = []
    names = set()
    for index, item in enumerate(raw_series):
        loc = f"{where}.series[{index}]"
        check_keys(item, SERIES_KEYS, loc)
        name = nonempty_string(item.get("name"), f"{loc}.name")
        if name in names:
            raise ChartError(f"{loc}.name duplicates series {name!r}")
        names.add(name)
        entry = {"name": name}
        if "color" in item:
            entry["color"] = check_color(item["color"], f"{loc}.color")
        if "marker" in item:
            entry["marker"] = check_marker(item["marker"], f"{loc}.marker")
        if "linestyle" in item:
            linestyle = item["linestyle"]
            if not isinstance(linestyle, str) or linestyle not in LINESTYLES:
                raise ChartError(f"{loc}.linestyle is not supported: {linestyle!r}")
            entry["linestyle"] = linestyle
        if "linewidth" in item:
            entry["linewidth"] = finite_number(item["linewidth"], f"{loc}.linewidth", 0.1, 20.0)
        if "markersize" in item:
            entry["markersize"] = finite_number(item["markersize"], f"{loc}.markersize", 0.5, 30.0)
        result.append(entry)
    return result


def parse_sequence_categories(value, name):
    if value is None:
        return None
    if not isinstance(value, list) or not value or any(not isinstance(item, str) or item == "" for item in value):
        raise ChartError(f"{name} must be a non-empty array of non-empty strings")
    if len(value) != len(set(value)):
        raise ChartError(f"{name} contains duplicate entries")
    return list(value)


def parse_panel(raw, index, libs, font_size, check_color, check_marker):
    if not isinstance(raw, dict):
        raise ChartError(f"panels[{index}] must be a JSON object")
    chart_type = raw.get("chart_type")
    if chart_type not in CHART_TYPES:
        raise ChartError(f"panels[{index}].chart_type must be one of {', '.join(sorted(CHART_TYPES))}; got {chart_type!r}")
    where = f"panel {raw.get('id', 'p' + str(index + 1))}"
    check_keys(raw, PANEL_ALLOWED[chart_type], where)
    pid = raw.get("id", f"p{index + 1}")
    if not isinstance(pid, str) or not PANEL_ID_RE.fullmatch(pid):
        raise ChartError(f"panels[{index}].id must match {PANEL_ID_RE.pattern!r}")
    where = f"panel {pid}"

    title = optional_string(raw.get("title"), f"{where}.title")
    x_label = optional_string(raw.get("x_label"), f"{where}.x_label")
    y_label = optional_string(raw.get("y_label"), f"{where}.y_label")
    x_unit = optional_string(raw.get("x_unit"), f"{where}.x_unit")
    y_unit = optional_string(raw.get("y_unit"), f"{where}.y_unit")
    x_scale = raw.get("x_scale", "linear")
    y_scale = raw.get("y_scale", "linear")
    if x_scale not in {"linear", "log"}:
        raise ChartError(f"{where}.x_scale must be 'linear' or 'log'")
    if y_scale not in {"linear", "log"}:
        raise ChartError(f"{where}.y_scale must be 'linear' or 'log'")

    def limit(key):
        if raw.get(key) is None:
            return None
        return finite_number(raw[key], f"{where}.{key}")

    x_min, x_max, y_min, y_max = limit("x_min"), limit("x_max"), limit("y_min"), limit("y_max")
    if x_min is not None and x_max is not None and x_min >= x_max:
        raise ChartError(f"{where}: x_max must exceed x_min")
    if y_min is not None and y_max is not None and y_min >= y_max:
        raise ChartError(f"{where}: y_max must exceed y_min")
    for axis, low, high in (("x", x_min, x_max), ("y", y_min, y_max)):
        if axis == "x" and x_scale == "log" and ((low is not None and low <= 0) or (high is not None and high <= 0)):
            raise ChartError(f"{where}: log x limits must be positive")
        if axis == "y" and y_scale == "log" and ((low is not None and low <= 0) or (high is not None and high <= 0)):
            raise ChartError(f"{where}: log y limits must be positive")

    grid = bool_value(raw.get("grid", False), f"{where}.grid")
    rotation = finite_number(raw.get("x_tick_rotation", 0), f"{where}.x_tick_rotation", 0.0, 90.0)

    row_filter = raw.get("row_filter")
    if row_filter is not None:
        check_keys(row_filter, FILTER_KEYS, f"{where}.row_filter")
        if "field" not in row_filter or "value" not in row_filter:
            raise ChartError(f"{where}.row_filter requires field and value")
        nonempty_string(row_filter["field"], f"{where}.row_filter.field")
        nonempty_string(row_filter["value"], f"{where}.row_filter.value")
        row_filter = {"field": row_filter["field"], "value": row_filter["value"]}

    annotations = parse_annotations(raw.get("annotations"), pid, chart_type, x_scale, y_scale,
                                    raw.get("x_type", "category"), font_size, check_color)

    if chart_type == "heatmap":
        return parse_heatmap_panel(raw, pid, where, chart_type, title, x_label, y_label, x_unit, y_unit,
                                   grid, rotation, row_filter, annotations, libs, check_color)

    # ----- non-heatmap panels -----
    x_field = nonempty_string(raw.get("x_field"), f"{where}.x_field")
    y_field = nonempty_string(raw.get("y_field"), f"{where}.y_field")
    series_field = raw.get("series_field")
    if series_field is not None:
        series_field = nonempty_string(series_field, f"{where}.series_field")
    series_name = raw.get("series_name")
    if series_name is not None:
        series_name = nonempty_string(series_name, f"{where}.series_name")
        if series_field is not None:
            raise ChartError(f"{where}: series_name is only valid when series_field is absent")
    x_type = raw.get("x_type", "category")
    if x_type not in {"category", "number"}:
        raise ChartError(f"{where}.x_type must be 'category' or 'number'")
    if chart_type in {"bar", "box"} and x_type != "category":
        raise ChartError(f"{where}: {chart_type} requires x_type='category'")
    if chart_type == "bar" and y_scale == "log":
        raise ChartError(f"{where}: bar charts do not support y_scale='log' because bars are measured from a zero baseline; use line/scatter/errorbar or box for log axes")
    if x_scale == "log" and x_type != "number":
        raise ChartError(f"{where}: x_scale='log' requires x_type='number'")
    if x_type == "category" and (x_min is not None or x_max is not None):
        raise ChartError(f"{where}: x_min/x_max are invalid for categorical x")
    if x_type == "number" and "categories" in raw:
        raise ChartError(f"{where}: categories are only valid for categorical x")
    if raw.get("categories") is not None:
        categories = parse_sequence_categories(raw["categories"], f"{where}.categories")
    else:
        categories = None

    # error fields
    error_field = raw.get("error_field")
    low_field = raw.get("yerr_low_field")
    high_field = raw.get("yerr_high_field")
    for key, value in (("error_field", error_field), ("yerr_low_field", low_field), ("yerr_high_field", high_field)):
        if value is not None:
            nonempty_string(value, f"{where}.{key}")
    if chart_type == "box" and any(v is not None for v in (error_field, low_field, high_field)):
        raise ChartError(f"{where}: box charts do not accept supplied error fields")
    if error_field is not None and (low_field is not None or high_field is not None):
        raise ChartError(f"{where}: use either error_field (symmetric) or yerr_low_field + yerr_high_field (asymmetric), not both")
    if (low_field is None) != (high_field is None):
        raise ChartError(f"{where}: yerr_low_field and yerr_high_field must be provided together")
    has_error = error_field is not None or low_field is not None
    error_label = raw.get("error_label")
    if has_error:
        if not isinstance(error_label, str) or not error_label.strip():
            raise ChartError(f"{where}: error_label must state the supplied error meaning when error fields are used")
    elif error_label is not None:
        raise ChartError(f"{where}: error_label is present without error_field or yerr_low_field/yerr_high_field")
    if chart_type == "errorbar" and not has_error:
        raise ChartError(f"{where}: errorbar charts require error_field or yerr_low_field + yerr_high_field")
    if low_field is not None and y_scale == "log":
        pass  # positivity of lower extents is checked per row after y is parsed

    line_order = raw.get("line_order", "source")
    if line_order not in {"source", "x"}:
        raise ChartError(f"{where}.line_order must be 'source' or 'x'")
    if chart_type == "scatter" and "line_order" in raw:
        raise ChartError(f"{where}: line_order is not applicable to scatter charts")
    connect = bool_value(raw.get("connect", False), f"{where}.connect") if chart_type == "errorbar" else False
    if chart_type == "errorbar" and "line_order" in raw and not connect:
        raise ChartError(f"{where}: line_order requires connect=true for errorbar charts")
    markers = bool_value(raw.get("markers", True), f"{where}.markers") if chart_type == "line" else True
    marker_size = finite_number(raw.get("marker_size", 5.0), f"{where}.marker_size", 0.5, 30.0)
    line_width = finite_number(raw.get("line_width", 1.8), f"{where}.line_width", 0.1, 20.0)
    bar_width = finite_number(raw.get("bar_width", 0.8), f"{where}.bar_width", 0.05, 1.0)
    box_width = finite_number(raw.get("box_width", 0.6), f"{where}.box_width", 0.05, 1.0)
    capsize = finite_number(raw.get("capsize", 3.5), f"{where}.capsize", 0.0, 20.0)

    legend = raw.get("legend")
    if legend is not None:
        legend = bool_value(legend, f"{where}.legend")
    legend_loc = raw.get("legend_loc", "best")
    if not isinstance(legend_loc, str) or legend_loc not in LOCS:
        raise ChartError(f"{where}.legend_loc must be one of: {', '.join(sorted(LOCS))}")
    legend_title = optional_string(raw.get("legend_title"), f"{where}.legend_title")
    series_spec = parse_series_spec(raw.get("series"), where, check_color, check_marker)

    return {
        "id": pid, "chart_type": chart_type, "title": title,
        "x_label": x_label, "y_label": y_label, "x_unit": x_unit, "y_unit": y_unit,
        "x_scale": x_scale, "y_scale": y_scale,
        "x_min": x_min, "x_max": x_max, "y_min": y_min, "y_max": y_max,
        "x_field": x_field, "y_field": y_field,
        "series_field": series_field, "series_name": series_name or "value",
        "x_type": x_type, "categories_spec": categories, "series_spec": series_spec,
        "error_field": error_field, "yerr_low_field": low_field, "yerr_high_field": high_field,
        "error_label": error_label, "has_error": has_error,
        "line_order": line_order if (chart_type == "line" or (chart_type == "errorbar" and connect)) else "source",
        "connect": connect, "markers": markers, "marker_size": marker_size,
        "line_width": line_width, "bar_width": bar_width, "box_width": box_width,
        "capsize": capsize, "legend": legend, "legend_loc": legend_loc,
        "legend_title": legend_title, "grid": grid, "x_tick_rotation": rotation,
        "row_filter": row_filter, "annotations": annotations,
    }


def parse_heatmap_panel(raw, pid, where, chart_type, title, x_label, y_label, x_unit, y_unit,
                        grid, rotation, row_filter, annotations, libs, check_color):
    has_long = "value_field" in raw
    has_matrix = "row_field" in raw or "value_fields" in raw
    if has_long and has_matrix:
        raise ChartError(f"{where}: heatmap must use either x_field/y_field/value_field (long form) or row_field/value_fields (matrix form), not both")
    if not has_long and not has_matrix:
        raise ChartError(f"{where}: heatmap requires x_field,y_field,value_field (long form) or row_field,value_fields (matrix form)")
    if has_long:
        if "row_field" in raw or "value_fields" in raw:
            raise ChartError(f"{where}: heatmap long form cannot mix row_field/value_fields")
        mode = "long"
        x_field = nonempty_string(raw.get("x_field"), f"{where}.x_field")
        y_field = nonempty_string(raw.get("y_field"), f"{where}.y_field")
        value_field = nonempty_string(raw.get("value_field"), f"{where}.value_field")
        row_field = None
        value_fields = None
    else:
        mode = "matrix"
        if "x_field" in raw or "y_field" in raw or "value_field" in raw:
            raise ChartError(f"{where}: heatmap matrix form cannot mix x_field/y_field/value_field")
        row_field = nonempty_string(raw.get("row_field"), f"{where}.row_field")
        value_fields = raw.get("value_fields")
        if not isinstance(value_fields, list) or not value_fields:
            raise ChartError(f"{where}.value_fields must be a non-empty array of column headers")
        if any(not isinstance(item, str) or not item for item in value_fields):
            raise ChartError(f"{where}.value_fields must contain non-empty header strings")
        if len(value_fields) != len(set(value_fields)):
            raise ChartError(f"{where}.value_fields contains duplicate column headers")
        if row_field in value_fields:
            raise ChartError(f"{where}.row_field must not also appear in value_fields")
        x_field = y_field = value_field = None
    x_categories_spec = parse_sequence_categories(raw.get("x_categories"), f"{where}.x_categories")
    y_categories_spec = parse_sequence_categories(raw.get("y_categories"), f"{where}.y_categories")
    colormap = raw.get("colormap", "viridis")
    if not isinstance(colormap, str) or colormap not in libs["mpl"].colormaps:
        raise ChartError(f"{where}.colormap is not a registered matplotlib colormap: {colormap!r}")
    colorbar = bool_value(raw.get("colorbar", True), f"{where}.colorbar")
    colorbar_label = optional_string(raw.get("colorbar_label"), f"{where}.colorbar_label")
    if colorbar_label and not colorbar:
        raise ChartError(f"{where}: colorbar_label requires colorbar=true")
    value_min = None if raw.get("value_min") is None else finite_number(raw["value_min"], f"{where}.value_min")
    value_max = None if raw.get("value_max") is None else finite_number(raw["value_max"], f"{where}.value_max")
    if value_min is not None and value_max is not None and value_min >= value_max:
        raise ChartError(f"{where}: value_max must exceed value_min")
    show_values = bool_value(raw.get("show_values", False), f"{where}.show_values")
    value_format = raw.get("value_format", ".4g")
    if not isinstance(value_format, str):
        raise ChartError(f"{where}.value_format must be a string format specification")
    try:
        format(1.2345, value_format)
    except (ValueError, TypeError):
        raise ChartError(f"{where}.value_format is not a valid Python format specification: {value_format!r}") from None
    return {
        "id": pid, "chart_type": chart_type, "title": title,
        "x_label": x_label, "y_label": y_label, "x_unit": x_unit, "y_unit": y_unit,
        "x_scale": "linear", "y_scale": "linear",
        "x_min": None, "x_max": None, "y_min": None, "y_max": None,
        "heatmap_mode": mode,
        "x_field": x_field, "y_field": y_field, "value_field": value_field,
        "row_field": row_field, "value_fields": value_fields,
        "x_categories_spec": x_categories_spec, "y_categories_spec": y_categories_spec,
        "colormap": colormap, "colorbar": colorbar, "colorbar_label": colorbar_label,
        "value_min": value_min, "value_max": value_max,
        "show_values": show_values, "value_format": value_format,
        "grid": grid, "x_tick_rotation": rotation, "row_filter": row_filter,
        "annotations": annotations,
    }


# ---------- layout and figure config ----------

def compute_grid(count, layout_raw):
    rows = cols = None
    order = "row"
    if layout_raw is not None:
        order = layout_raw.get("order", "row")
        if order not in {"row", "column"}:
            raise ChartError("layout.order must be 'row' or 'column'")
        if "rows" in layout_raw:
            rows = integer_value(layout_raw["rows"], "layout.rows", 1, 12)
        if "cols" in layout_raw:
            cols = integer_value(layout_raw["cols"], "layout.cols", 1, 12)
    if rows is None and cols is None:
        cols = math.ceil(math.sqrt(count))
        rows = math.ceil(count / cols)
    elif rows is None:
        rows = math.ceil(count / cols)
    elif cols is None:
        cols = math.ceil(count / rows)
    if rows > 12 or cols > 12:
        raise ChartError("layout rows and cols must each be <= 12")
    if rows * cols > 36:
        raise ChartError("layout grid exceeds 36 cells")
    if rows * cols < count:
        raise ChartError(f"layout {rows}x{cols} cannot hold {count} panels")
    positions = []
    for i in range(count):
        if order == "row":
            positions.append((i // cols, i % cols))
        else:
            positions.append((i % rows, i // rows))
    return {"rows": rows, "cols": cols, "order": order, "positions": positions}


def compose_label(label, unit):
    if unit:
        return f"{label} ({unit})" if label else unit
    return label


def finalize_config(spec, panel_count):
    grid = compute_grid(panel_count, spec["layout"])
    if spec["width_in"] is None:
        width_in = max(6.0, round(4.4 * grid["cols"] + 1.2, 2))
    else:
        width_in = spec["width_in"]
    if spec["height_in"] is None:
        height_in = max(4.2, round(3.4 * grid["rows"] + 1.0, 2))
    else:
        height_in = spec["height_in"]
    ratio = width_in / height_in
    if ratio < 0.2 or ratio > 5.0:
        raise ChartError("figure width_in/height_in aspect ratio must be between 0.2 and 5.0")
    fs = spec["font_size"]
    fonts = {
        "base": fs,
        "title": round(fs * 1.15, 2),
        "suptitle": round(fs * 1.4, 2),
        "tick": max(7.0, round(fs * 0.82, 2)),
        "legend": max(7.0, round(fs * 0.85, 2)),
        "note": max(6.5, round(fs * 0.72, 2)),
        "colorbar": max(7.0, round(fs * 0.8, 2)),
    }
    # Figure-level notes: explicit footnotes plus per-panel error meanings.
    notes = [{"note_id": f"footnote-{i}", "panel_id": None, "kind": "footnote",
              "text": text, "error_label": None} for i, text in enumerate(spec["footnotes"])]
    for panel in spec["panels"]:
        if panel.get("has_error"):
            prefix = "Error bars: " if panel_count == 1 else f"Panel {panel['id']} error bars: "
            notes.append({
                "note_id": f"panel-{panel['id']}-error-label", "panel_id": panel["id"],
                "kind": "error_label", "text": prefix + panel["error_label"],
                "error_label": panel["error_label"],
            })
    max_note_width_pt = max(40.0, (width_in - 1.2) * 72.0)
    total_note_lines = 0
    for note in notes:
        lines = wrap_text(note["text"], max_note_width_pt, fonts["note"])
        note["wrapped_lines"] = lines
        total_note_lines += len(lines)
    note_block_in = (total_note_lines * fonts["note"] * 1.28 / 72.0 + 0.12) if notes else 0.0
    if note_block_in > height_in * 0.35:
        raise ChartError("footnotes/error labels need too much of the canvas height; enlarge height_in or shorten notes")
    top_in = (fonts["suptitle"] * 1.6 / 72.0 + 0.12) if spec["title"] else 0.0
    if top_in > height_in * 0.2:
        raise ChartError("figure title needs too much canvas height; enlarge height_in")
    return {
        **spec, "grid": grid, "width_in": width_in, "height_in": height_in,
        "width_in_defaulted": spec["width_in"] is None, "height_in_defaulted": spec["height_in"] is None,
        "fonts": fonts, "notes": notes,
        "bottom_frac": note_block_in / height_in, "top_frac": top_in / height_in,
        "note_block_in": note_block_in, "top_in": top_in,
    }


# ---------- data preparation ----------

def match_ordered(observed, explicit, what, pid):
    if explicit is None:
        return observed
    unknown = sorted(set(observed) - set(explicit))
    unused = sorted(set(explicit) - set(observed))
    if unknown:
        raise ChartError(f"panel {pid}: {what} missing from specification: " + ", ".join(unknown))
    if unused:
        raise ChartError(f"panel {pid}: {what} not present in source data: " + ", ".join(unused))
    return list(explicit)


def make_series_styles(series_order, spec_series, config):
    spec_by_name = {item["name"]: item for item in spec_series} if spec_series else {}
    styles = []
    for index, name in enumerate(series_order):
        item = spec_by_name.get(name, {})
        styles.append({
            "name": name,
            "color": item.get("color", config["palette"][index % len(config["palette"])]),
            "marker": item.get("marker", config["markers"][index % len(config["markers"])]),
            "linestyle": item.get("linestyle", config["linestyles"][index % len(config["linestyles"])]),
            "linewidth": float(item.get("linewidth", 1.8)),
            "markersize": float(item.get("markersize", 5.0)),
        })
    return styles


def resolve_series(panel, admitted, config):
    observed = []
    series_field = panel["series_field"]
    for row in admitted:
        if series_field is not None:
            name = row[series_field]
            if name == "":
                raise ChartError(f"panel {panel['id']}: row {row['__source_row']} field {series_field!r} is empty; cannot assign series")
        else:
            name = panel["series_name"]
        if name not in observed:
            observed.append(name)
    spec_series = panel["series_spec"]
    if spec_series is not None:
        names = [item["name"] for item in spec_series]
        unknown = sorted(set(observed) - set(names))
        unused = sorted(set(names) - set(observed))
        if unknown:
            raise ChartError(f"panel {panel['id']}: series missing from specification: " + ", ".join(unknown))
        if unused:
            raise ChartError(f"panel {panel['id']}: series not present in source data: " + ", ".join(unused))
        order = names
    else:
        order = observed
    styles = make_series_styles(order, spec_series, config)
    return {style["name"]: style for style in styles}, styles


def resolve_categories(panel, admitted):
    if panel["x_type"] != "category":
        return []
    observed = []
    for row in admitted:
        value = row[panel["x_field"]]
        if value == "":
            raise ChartError(f"panel {panel['id']}: row {row['__source_row']} x field {panel['x_field']!r} is empty")
        if value not in observed:
            observed.append(value)
    return match_ordered(observed, panel["categories_spec"], "categories", panel["id"])


def parse_error(row, start, panel, pid, y_parsed, y_scale):
    if panel["error_field"] is not None:
        raw = row[panel["error_field"]]
        value = numeric_cell(raw, start, panel["error_field"])
        if value < 0:
            raise ChartError(f"panel {pid}: row {start} field {panel['error_field']!r} error value {raw!r} must be nonnegative")
        low = high = value
        error = {"mode": "symmetric", "field": panel["error_field"], "value": raw,
                 "parsed": value, "meaning": panel["error_label"]}
    elif panel["yerr_low_field"] is not None:
        low_raw, high_raw = row[panel["yerr_low_field"]], row[panel["yerr_high_field"]]
        low = numeric_cell(low_raw, start, panel["yerr_low_field"])
        high = numeric_cell(high_raw, start, panel["yerr_high_field"])
        if low < 0 or high < 0:
            raise ChartError(f"panel {pid}: row {start} asymmetric errors must be nonnegative")
        error = {"mode": "asymmetric",
                 "low_field": panel["yerr_low_field"], "low_value": low_raw, "low_parsed": low,
                 "high_field": panel["yerr_high_field"], "high_value": high_raw, "high_parsed": high,
                 "meaning": panel["error_label"]}
    else:
        return None
    error["lower_extent"] = y_parsed - low
    error["upper_extent"] = y_parsed + high
    if y_scale == "log" and error["lower_extent"] <= 0:
        raise ChartError(f"panel {pid}: row {start} error bar lower extent {error['lower_extent']!r} must be > 0 on a log y axis")
    return error


def validate_axis_limits(axis, lower, upper, data_min, data_max, log, pid):
    if lower is None and upper is None:
        return None
    if data_min is None or data_max is None:
        raise ChartError(f"panel {pid}: no data extent for {axis} limits")
    if lower is not None and lower > data_min:
        raise ChartError(f"panel {pid}: {axis}_min={lower!r} clips smallest source value {data_min!r}")
    if upper is not None and upper < data_max:
        raise ChartError(f"panel {pid}: {axis}_max={upper!r} clips largest source value {data_max!r}")
    lo = data_min if lower is None else lower
    hi = data_max if upper is None else upper
    if lo >= hi:
        raise ChartError(f"panel {pid}: {axis} axis limits do not span the source data range [{data_min!r}, {data_max!r}]")
    if log and (lo <= 0 or hi <= 0):
        raise ChartError(f"panel {pid}: log {axis} limits must be positive")
    return [lo, hi]


def resolve_annotations(panel, categories):
    resolved = []
    x_type = panel.get("x_type", "category")
    for ann in panel["annotations"]:
        item = dict(ann)
        if ann["coordinate_system"] == "data":
            def resolve_x(value, name):
                if isinstance(value, str):
                    if value not in categories:
                        raise ChartError(f"panel {panel['id']}: {name} category {value!r} is not in the panel categories")
                    return float(categories.index(value))
                return float(value)
            item["x"] = resolve_x(ann["x"], f"annotations {ann['annotation_id']} x")
            item["y"] = float(ann["y"])
            if ann["xytext"] is not None:
                item["xytext"] = [resolve_x(ann["xytext"][0], f"annotations {ann['annotation_id']} xytext x"),
                                  float(ann["xytext"][1])]
        resolved.append(item)
    return resolved


def prepare_panel(panel, table, config, libs):
    pid = panel["id"]
    chart_type = panel["chart_type"]
    headers = set(table["headers"])
    all_rows = table["rows"]
    if chart_type == "heatmap":
        if panel["heatmap_mode"] == "long":
            needed = [panel["x_field"], panel["y_field"], panel["value_field"]]
        else:
            needed = [panel["row_field"]] + list(panel["value_fields"])
    else:
        needed = [panel["x_field"], panel["y_field"]]
        for key in ("series_field", "error_field", "yerr_low_field", "yerr_high_field"):
            if panel.get(key):
                needed.append(panel[key])
    missing = sorted({field for field in needed if field not in headers})
    if missing:
        raise ChartError(f"panel {pid}: missing columns in data: " + ", ".join(missing))
    row_filter = panel["row_filter"]
    if row_filter is not None:
        if row_filter["field"] not in headers:
            raise ChartError(f"panel {pid}: row_filter field {row_filter['field']!r} is not a data column")
        admitted = [row for row in all_rows if row[row_filter["field"]] == row_filter["value"]]
        if not admitted:
            raise ChartError(f"panel {pid}: row_filter {row_filter!r} selected no source rows")
    else:
        admitted = list(all_rows)
    prepared = {
        "panel": panel, "pid": pid, "chart_type": chart_type,
        "admitted": admitted, "admitted_rows": [row["__source_row"] for row in admitted],
    }
    if chart_type == "heatmap":
        prepare_heatmap(prepared, panel, table, config, libs)
    elif chart_type == "box":
        prepare_box(prepared, panel, table, config, libs)
    else:
        prepare_xy(prepared, panel, table, config, libs)
    return prepared


def prepare_xy(prepared, panel, table, config, libs):
    pid = panel["id"]
    admitted = prepared["admitted"]
    style_by_name, styles = resolve_series(panel, admitted, config)
    categories = resolve_categories(panel, admitted)
    annotations = resolve_annotations(panel, categories)
    marks = []
    seen_bar = {}
    for row in admitted:
        start, end = row["__source_row"], row["__source_end_row"]
        x_raw = row[panel["x_field"]]
        if panel["x_type"] == "category":
            if x_raw == "":
                raise ChartError(f"panel {pid}: row {start} x field {panel['x_field']!r} is empty")
            x_parsed = None
            cat_index = categories.index(x_raw)
        else:
            x_parsed = numeric_cell(x_raw, start, panel["x_field"])
            cat_index = None
            if panel["x_scale"] == "log" and x_parsed <= 0:
                raise ChartError(f"panel {pid}: row {start} x value {x_raw!r} must be > 0 on a log x axis")
        y_raw = row[panel["y_field"]]
        y_parsed = numeric_cell(y_raw, start, panel["y_field"])
        if panel["y_scale"] == "log" and y_parsed <= 0:
            raise ChartError(f"panel {pid}: row {start} y value {y_raw!r} must be > 0 on a log y axis")
        if panel["series_field"]:
            series_name = row[panel["series_field"]]
            if series_name == "":
                raise ChartError(f"panel {pid}: row {start} series field is empty")
        else:
            series_name = panel["series_name"]
        style = style_by_name[series_name]
        error = parse_error(row, start, panel, pid, y_parsed, panel["y_scale"])
        if panel["chart_type"] == "bar":
            slot = (x_raw, series_name)
            if slot in seen_bar:
                raise ChartError(f"panel {pid}: row {start} duplicates bar category/series {slot!r} first present at row {seen_bar[slot]}; aggregate only under an explicit external rule")
            seen_bar[slot] = start
        marks.append({
            "row": start, "end_row": end, "x_raw": x_raw, "x_parsed": x_parsed,
            "cat_index": cat_index, "y_raw": y_raw, "y_parsed": y_parsed,
            "series": series_name, "style": style, "error": error,
            "artist_ids": [], "line_id": None, "line_artist_id": None,
        })
    # data extents for limit validation
    y_extents = []
    for mark in marks:
        y_extents.append(mark["y_parsed"])
        if mark["error"] is not None:
            y_extents.extend([mark["error"]["lower_extent"], mark["error"]["upper_extent"]])
    if panel["chart_type"] == "bar":
        y_extents.append(0.0)
    y_min_data, y_max_data = min(y_extents), max(y_extents)
    x_extents = [mark["x_parsed"] for mark in marks] if panel["x_type"] == "number" else []
    x_limits = validate_axis_limits("x", panel["x_min"], panel["x_max"], min(x_extents), max(x_extents),
                                    panel["x_scale"] == "log", pid) if x_extents else None
    y_limits = validate_axis_limits("y", panel["y_min"], panel["y_max"], y_min_data, y_max_data,
                                    panel["y_scale"] == "log", pid)
    prepared.update({
        "categories": categories, "series": styles, "marks": marks,
        "annotations": annotations, "lines": [], "boxes": [], "cells": [],
        "x_limits": x_limits, "y_limits": y_limits,
        "data_extents": {"x": [min(x_extents), max(x_extents)] if x_extents else None,
                         "y": [y_min_data, y_max_data]},
        "heatmap": None,
    })


def prepare_box(prepared, panel, table, config, libs):
    np = libs["np"]
    boxplot_stats = libs["boxplot_stats"]
    pid = panel["id"]
    admitted = prepared["admitted"]
    style_by_name, styles = resolve_series(panel, admitted, config)
    categories = resolve_categories(panel, admitted)
    annotations = resolve_annotations(panel, categories)
    groups = {}
    all_values = []
    for row in admitted:
        start, end = row["__source_row"], row["__source_end_row"]
        cat_raw = row[panel["x_field"]]
        if cat_raw == "":
            raise ChartError(f"panel {pid}: row {start} x field {panel['x_field']!r} is empty")
        y_raw = row[panel["y_field"]]
        y_val = numeric_cell(y_raw, start, panel["y_field"])
        if panel["y_scale"] == "log" and y_val <= 0:
            raise ChartError(f"panel {pid}: row {start} y value {y_raw!r} must be > 0 on a log y axis")
        if panel["series_field"]:
            series_name = row[panel["series_field"]]
            if series_name == "":
                raise ChartError(f"panel {pid}: row {start} series field is empty")
        else:
            series_name = panel["series_name"]
        groups.setdefault((cat_raw, series_name), []).append({
            "source_row": start, "source_end_row": end,
            "field": panel["y_field"], "value_raw": y_raw, "value": y_val,
        })
        all_values.append(y_val)
    boxes = []
    group_width = panel["box_width"]
    each_width = group_width / len(styles)
    for s_idx, style in enumerate(styles):
        for c_idx, cat in enumerate(categories):
            items = groups.get((cat, style["name"]))
            if not items:
                continue
            vals = [item["value"] for item in items]
            raw_stats = boxplot_stats(np.asarray(vals, dtype=float), whis=1.5)[0]
            q1, med, q3 = float(raw_stats["q1"]), float(raw_stats["med"]), float(raw_stats["q3"])
            whislo, whishi = float(raw_stats["whislo"]), float(raw_stats["whishi"])
            fliers = [float(v) for v in raw_stats["fliers"]]
            # map each flier occurrence back to a distinct contributing source row
            remaining = [{"source_row": item["source_row"], "value": item["value"]} for item in items]
            flier_rows = []
            for fv in fliers:
                found = None
                for i, cand in enumerate(remaining):
                    if cand["value"] == fv or math.isclose(cand["value"], fv, rel_tol=1e-12, abs_tol=0.0):
                        found = i
                        break
                if found is None:
                    raise ChartError(f"panel {pid}: internal boxplot flier mapping failed for {fv!r}")
                flier_rows.append(remaining.pop(found)["source_row"])
            offset = -group_width / 2.0 + (s_idx + 0.5) * each_width
            box_id = f"panel-{pid}-box-{len(boxes)}"
            boxes.append({
                "box_id": box_id, "panel_id": pid, "category": cat, "category_index": c_idx,
                "series": style["name"], "series_index": s_idx,
                "position_x": float(c_idx + offset), "width": float(each_width),
                "style": style,
                "values": [{"source_row": item["source_row"], "source_end_row": item["source_end_row"],
                            "field": item["field"], "value": item["value_raw"], "parsed": item["value"]}
                           for item in items],
                "summary": {
                    "method": "matplotlib.cbook.boxplot_stats defaults (whis=1.5): quartiles by linear interpolation; whiskers extend to the furthest datum within 1.5*IQR; values beyond are fliers. Derived from source values for display; no statistical method is selected.",
                    "n": len(vals), "q1": q1, "median": med, "q3": q3,
                    "iqr": q3 - q1, "whislo": whislo, "whishi": whishi,
                    "fliers": fliers, "flier_source_rows": flier_rows,
                },
                "artist_ids": [],
            })
    y_limits = validate_axis_limits("y", panel["y_min"], panel["y_max"], min(all_values), max(all_values),
                                    panel["y_scale"] == "log", pid)
    prepared.update({
        "categories": categories, "series": styles, "marks": [], "boxes": boxes,
        "annotations": annotations, "lines": [], "cells": [],
        "x_limits": None, "y_limits": y_limits,
        "data_extents": {"x": None, "y": [min(all_values), max(all_values)]},
        "heatmap": None,
    })


def prepare_heatmap(prepared, panel, table, config, libs):
    pid = panel["id"]
    admitted = prepared["admitted"]
    mode = panel["heatmap_mode"]
    cells_by_key = {}
    row_cells = []
    if mode == "long":
        x_field, y_field, value_field = panel["x_field"], panel["y_field"], panel["value_field"]
        for row in admitted:
            start, end = row["__source_row"], row["__source_end_row"]
            x_val, y_val = row[x_field], row[y_field]
            if x_val == "" or y_val == "":
                raise ChartError(f"panel {pid}: row {start} has an empty heatmap category label")
            v_raw = row[value_field]
            v = numeric_cell(v_raw, start, value_field)
            key = (x_val, y_val)
            if key in cells_by_key:
                raise ChartError(f"panel {pid}: row {start} duplicates heatmap cell (x={x_val!r}, y={y_val!r}) first present at row {cells_by_key[key]['source_row']}")
            cell = {
                "x_value": x_val, "y_value": y_val, "value_raw": v_raw, "value": v,
                "source_row": start, "source_end_row": end,
                "x_ref": {"field": x_field, "value": x_val},
                "y_ref": {"field": y_field, "value": y_val},
                "value_ref": {"field": value_field, "value": v_raw, "parsed": v},
            }
            cells_by_key[key] = cell
        observed_x = []
        observed_y = []
        for row in admitted:
            if row[x_field] not in observed_x:
                observed_x.append(row[x_field])
            if row[y_field] not in observed_y:
                observed_y.append(row[y_field])
        x_categories = match_ordered(observed_x, panel["x_categories_spec"], "x_categories", pid)
        y_categories = match_ordered(observed_y, panel["y_categories_spec"], "y_categories", pid)
        missing = []
        for y_val in y_categories:
            for x_val in x_categories:
                if (x_val, y_val) not in cells_by_key:
                    missing.append(f"(x={x_val!r}, y={y_val!r})")
        if missing:
            raise ChartError(f"panel {pid}: heatmap matrix is incomplete; missing cells: " + ", ".join(missing[:8])
                             + (" ..." if len(missing) > 8 else ""))
    else:
        row_field = panel["row_field"]
        value_fields = list(panel["value_fields"])
        seen_rows = {}
        for row in admitted:
            start, end = row["__source_row"], row["__source_end_row"]
            y_val = row[row_field]
            if y_val == "":
                raise ChartError(f"panel {pid}: row {start} field {row_field!r} has an empty row category")
            if y_val in seen_rows:
                raise ChartError(f"panel {pid}: row {start} duplicates heatmap matrix row label {y_val!r} first present at row {seen_rows[y_val]}")
            seen_rows[y_val] = start
            for col_field in value_fields:
                v_raw = row[col_field]
                v = numeric_cell(v_raw, start, col_field)
                cells_by_key[(col_field, y_val)] = {
                    "x_value": col_field, "y_value": y_val, "value_raw": v_raw, "value": v,
                    "source_row": start, "source_end_row": end,
                    "x_ref": {"field": col_field, "value": col_field},
                    "y_ref": {"field": row_field, "value": y_val},
                    "value_ref": {"field": col_field, "value": v_raw, "parsed": v},
                }
        observed_y = list(seen_rows.keys())
        observed_x = value_fields
        x_categories = match_ordered(observed_x, panel["x_categories_spec"], "x_categories", pid)
        y_categories = match_ordered(observed_y, panel["y_categories_spec"], "y_categories", pid)
    matrix = []
    cells = []
    for i, y_val in enumerate(y_categories):
        row_values = []
        for j, x_val in enumerate(x_categories):
            cell = cells_by_key[(x_val, y_val)]
            value = cell["value"]
            row_values.append(value)
            cell_id = f"panel-{pid}-cell-{i}-{j}"
            text_id = f"panel-{pid}-celltext-{i}-{j}" if panel["show_values"] else None
            cells.append({
                "cell_id": cell_id, "panel_id": pid, "kind": "heatmap_cell",
                "artist_id": cell_id, "value_text_artist_id": text_id,
                "row_index": i, "col_index": j,
                "x_category": x_val, "y_category": y_val,
                "x": cell["x_ref"], "y": cell["y_ref"], "value": cell["value_ref"],
                "source_id": config["source_id"],
                "source_sha256": table["sha256"],
                "source_row": cell["source_row"], "source_end_row": cell["source_end_row"],
            })
        matrix.append(row_values)
    data_min, data_max = min(min(r) for r in matrix), max(max(r) for r in matrix)
    if panel["value_min"] is not None and panel["value_min"] > data_min:
        raise ChartError(f"panel {pid}: value_min={panel['value_min']!r} clips smallest cell value {data_min!r}")
    if panel["value_max"] is not None and panel["value_max"] < data_max:
        raise ChartError(f"panel {pid}: value_max={panel['value_max']!r} clips largest cell value {data_max!r}")
    constant_expanded = False
    if data_min == data_max:
        vmin = panel["value_min"] if panel["value_min"] is not None else data_min - 0.5
        vmax = panel["value_max"] if panel["value_max"] is not None else data_max + 0.5
        if panel["value_min"] is None or panel["value_max"] is None:
            constant_expanded = True
    else:
        vmin = panel["value_min"] if panel["value_min"] is not None else data_min
        vmax = panel["value_max"] if panel["value_max"] is not None else data_max
    if vmin >= vmax:
        raise ChartError(f"panel {pid}: heatmap color scale limits [{vmin!r}, {vmax!r}] do not span cell values")
    annotations = resolve_annotations(panel, [])
    prepared.update({
        "categories": x_categories, "y_categories": y_categories,
        "series": [], "marks": [], "boxes": [], "lines": [], "cells": cells,
        "annotations": annotations, "x_limits": None, "y_limits": None,
        "data_extents": {"x": None, "y": [data_min, data_max]},
        "heatmap": {
            "mode": mode, "x_categories": x_categories, "y_categories": y_categories,
            "matrix": matrix, "cells": cells, "colormap": panel["colormap"],
            "colorbar": panel["colorbar"], "colorbar_label": panel["colorbar_label"],
            "value_min": vmin, "value_max": vmax, "data_min": data_min, "data_max": data_max,
            "constant_expanded": constant_expanded,
            "show_values": panel["show_values"], "value_format": panel["value_format"],
        },
    })


# ---------- drawing ----------

class GidState:
    def __init__(self):
        self.gids = []
        self._seen = set()

    def assign(self, artist, gid):
        if not isinstance(gid, str) or not gid:
            raise ChartError("internal error: empty artist gid")
        if gid in self._seen:
            raise ChartError(f"internal error: duplicate artist gid {gid!r}")
        if artist is None or not hasattr(artist, "set_gid"):
            raise ChartError(f"internal error: artist for gid {gid!r} cannot take a gid")
        artist.set_gid(gid)
        self._seen.add(gid)
        self.gids.append(gid)
        return gid


def style_axis(ax, panel, config, state):
    pid = panel["id"]
    fonts = config["fonts"]
    axis_color = config["axis_color"]
    state.assign(ax, f"panel-{pid}-axes")
    for spine in ax.spines.values():
        spine.set_color(axis_color)
        spine.set_linewidth(0.8)
    ax.tick_params(axis="both", which="major", labelsize=fonts["tick"], colors=axis_color, width=0.7, length=3.5)
    ax.tick_params(axis="both", which="minor", colors=axis_color, width=0.6, length=2.0)
    ax.set_facecolor(config["background"])
    if panel["grid"]:
        ax.grid(True, which="major", color="#bfbfbf", linewidth=0.5, alpha=0.6, zorder=0)
        ax.set_axisbelow(True)
    rendered_x = compose_label(panel["x_label"], panel["x_unit"])
    rendered_y = compose_label(panel["y_label"], panel["y_unit"])
    artist_ids = [f"panel-{pid}-axes"]
    if panel["title"]:
        artist = ax.set_title(panel["title"], fontsize=fonts["title"], pad=6, color="#111111")
        artist_ids.append(state.assign(artist, f"panel-{pid}-title"))
    if rendered_x:
        artist = ax.set_xlabel(rendered_x, fontsize=fonts["base"], labelpad=4)
        artist_ids.append(state.assign(artist, f"panel-{pid}-xlabel"))
    if rendered_y:
        artist = ax.set_ylabel(rendered_y, fontsize=fonts["base"], labelpad=4)
        artist_ids.append(state.assign(artist, f"panel-{pid}-ylabel"))
    return {"rendered_x": rendered_x, "rendered_y": rendered_y, "artist_ids": artist_ids}


def assign_category_ticks(ax, axis, labels, gid_prefix, state):
    positions = list(range(len(labels)))
    if axis == "x":
        ax.set_xticks(positions)
        ax.set_xticklabels(labels)
        texts = ax.get_xticklabels()
    else:
        ax.set_yticks(positions)
        ax.set_yticklabels(labels)
        texts = ax.get_yticklabels()
    ids = []
    for i, text in enumerate(texts):
        ids.append(state.assign(text, f"{gid_prefix}-{i}"))
    return ids


def assign_single_errorbar(ax, x, y, error, gid_base, panel, state):
    if error["mode"] == "symmetric":
        yerr = error["parsed"]
    else:
        yerr = [[error["low_parsed"]], [error["high_parsed"]]]
    line_width = panel["line_width"]
    container = ax.errorbar(
        [x], [y], yerr=yerr, fmt="none", ecolor="#222222",
        elinewidth=max(0.8, line_width * 0.75), capsize=panel["capsize"],
        capthick=max(0.8, line_width * 0.75), zorder=3,
    )
    _, caps, barlines = container.lines
    ids = []
    for index, barline in enumerate(barlines):
        suffix = "" if len(barlines) == 1 else f"-{index}"
        ids.append(state.assign(barline, f"{gid_base}-errorbar{suffix}"))
    for cap, suffix in zip(caps, ("-caplow", "-caphigh")):
        ids.append(state.assign(cap, f"{gid_base}{suffix}"))
    return ids


def add_annotation(ax, ann, state):
    kwargs = {
        "xy": (ann["x"], ann["y"]),
        "xycoords": "axes fraction" if ann["coordinate_system"] == "axes" else "data",
        "xytext": tuple(ann["xytext"]) if ann["xytext"] is not None else (ann["x"], ann["y"]),
        "textcoords": "axes fraction" if ann["coordinate_system"] == "axes" else "data",
        "ha": ann["ha"], "va": ann["va"], "fontsize": ann["font_size"],
        "color": ann["color"], "zorder": 5,
    }
    if ann["arrow"] and ann["xytext"] is not None:
        kwargs["arrowprops"] = {"arrowstyle": "->", "color": ann["arrow_color"],
                                "linewidth": 0.9, "shrinkA": 2, "shrinkB": 2}
    artist = ax.annotate(ann["text"], **kwargs)
    state.assign(artist, ann["annotation_id"])
    arrow_id = None
    if artist.arrow_patch is not None:
        arrow_id = state.assign(artist.arrow_patch, ann["annotation_id"] + "-arrow")
    return arrow_id


def draw_non_heatmap_panel(ax, prepared, panel, config, state, libs):
    pid = panel["id"]
    chart_type = panel["chart_type"]
    fonts = config["fonts"]
    np = libs["np"]
    handles_by_series = {}
    labels = [style["name"] for style in prepared["series"]]

    def handle_for(style, series_idx):
        if style["name"] not in handles_by_series:
            if chart_type == "bar":
                handle = libs["Patch"](facecolor=style["color"], edgecolor="#333333", linewidth=0.6)
            elif chart_type == "box":
                handle = libs["Patch"](facecolor=style["color"], edgecolor="#333333", linewidth=0.8)
            elif chart_type in ("scatter", "errorbar"):
                handle_line_style = "-" if chart_type == "errorbar" and panel["connect"] else "None"
                handle = libs["Line2D"]([0], [0], color=style["color"], linestyle=handle_line_style,
                                        linewidth=panel["line_width"], marker=style["marker"],
                                        markersize=style["markersize"], markerfacecolor=style["color"],
                                        markeredgecolor="#333333", markeredgewidth=0.5)
            else:
                linestyle = style["linestyle"] if chart_type == "line" else "-"
                handle = libs["Line2D"]([0], [0], color=style["color"], linestyle=linestyle,
                                        linewidth=panel["line_width"],
                                        marker=style["marker"] if panel["markers"] or chart_type in ("scatter", "errorbar") else "None",
                                        markersize=style["markersize"], markerfacecolor=style["color"],
                                        markeredgecolor="#333333", markeredgewidth=0.5)
            handles_by_series[style["name"]] = handle
        return handles_by_series[style["name"]]

    if chart_type == "bar":
        styles = prepared["series"]
        categories = prepared["categories"]
        group_width = panel["bar_width"]
        each_width = group_width / len(styles)
        for s_idx, style in enumerate(styles):
            subset = [m for m in prepared["marks"] if m["series"] == style["name"]]
            if not subset:
                continue
            offset = -group_width / 2.0 + (s_idx + 0.5) * each_width
            xs = [m["cat_index"] + offset for m in subset]
            ys = [m["y_parsed"] for m in subset]
            bars = ax.bar(xs, ys, width=each_width, color=style["color"], edgecolor="#333333",
                          linewidth=0.6, zorder=2, label=None)
            if len(bars.patches) != len(subset):
                raise ChartError(f"panel {pid}: internal bar patch count mismatch")
            for patch, mark, xpos in zip(bars.patches, subset, xs):
                mark["plot_x"] = float(xpos)
                gid = f"panel-{pid}-mark-r{mark['row']}-bar"
                state.assign(patch, gid)
                mark["artist_ids"].append(gid)
            handle_for(style, s_idx)
        tick_ids = assign_category_ticks(ax, "x", categories, f"panel-{pid}-xtick", state)
        for mark in prepared["marks"]:
            if mark["error"] is not None:
                error_ids = assign_single_errorbar(ax, mark["plot_x"], mark["y_parsed"], mark["error"],
                                                   f"panel-{pid}-mark-r{mark['row']}", panel, state)
                mark["error"]["artist_ids"] = error_ids
                mark["artist_ids"].extend(error_ids)

    elif chart_type in ("line", "scatter", "errorbar"):
        styles = prepared["series"]
        categories = prepared["categories"]
        draw_lines = chart_type == "line" or (chart_type == "errorbar" and panel["connect"])
        draw_markers = chart_type != "line" or panel["markers"]
        for s_idx, style in enumerate(styles):
            subset = [m for m in prepared["marks"] if m["series"] == style["name"]]
            if not subset:
                continue
            for mark in subset:
                mark["plot_x"] = float(mark["x_parsed"]) if panel["x_type"] == "number" else float(mark["cat_index"])
            ordered = subset
            if draw_lines:
                if panel["line_order"] == "x":
                    key = (lambda m: (m["x_parsed"], m["row"])) if panel["x_type"] == "number" else (lambda m: (m["cat_index"], m["row"]))
                    ordered = sorted(subset, key=key)
                xs = [m["plot_x"] for m in ordered]
                ys = [m["y_parsed"] for m in ordered]
                line, = ax.plot(xs, ys, color=style["color"], linestyle=style["linestyle"],
                                linewidth=style["linewidth"], marker="None", zorder=2, label=None)
                line_gid = f"panel-{pid}-line-{s_idx}"
                state.assign(line, line_gid)
                line_record = {
                    "line_id": f"panel-{pid}-line-{s_idx}", "artist_id": line_gid,
                    "panel_id": pid, "series": style["name"],
                    "x_field": panel["x_field"], "y_field": panel["y_field"],
                    "line_order": panel["line_order"],
                    "source_rows": [m["row"] for m in ordered],
                    "points": [{
                        "source_row": m["row"], "source_end_row": m["end_row"],
                        "x_verbatim": m["x_raw"], "y_verbatim": m["y_raw"],
                        "x": m["x_parsed"] if panel["x_type"] == "number" else m["x_raw"],
                        "x_category_index": m["cat_index"], "plot_x": m["plot_x"], "y": m["y_parsed"],
                    } for m in ordered],
                }
                prepared["lines"].append(line_record)
                for mark in ordered:
                    mark["line_id"] = line_record["line_id"]
                    mark["line_artist_id"] = line_gid
        if chart_type == "line" and draw_markers:
            for mark in prepared["marks"]:
                style = mark["style"]
                point, = ax.plot([mark["plot_x"]], [mark["y_parsed"]], linestyle="None",
                                 marker=style["marker"], markersize=style["markersize"],
                                 color=style["color"], markerfacecolor=style["color"],
                                 markeredgecolor="#333333", markeredgewidth=0.5, zorder=4)
                gid = f"panel-{pid}-mark-r{mark['row']}-point"
                state.assign(point, gid)
                mark["artist_ids"].append(gid)
        elif chart_type != "line" or not draw_markers:
            if chart_type != "line":
                for mark in prepared["marks"]:
                    style = mark["style"]
                    point, = ax.plot([mark["plot_x"]], [mark["y_parsed"]], linestyle="None",
                                     marker=style["marker"], markersize=style["markersize"],
                                     color=style["color"], markerfacecolor=style["color"],
                                     markeredgecolor="#333333", markeredgewidth=0.5, zorder=4)
                    gid = f"panel-{pid}-mark-r{mark['row']}-point"
                    state.assign(point, gid)
                    mark["artist_ids"].append(gid)
            else:
                for mark in prepared["marks"]:
                    mark["artist_ids"].append(mark["line_artist_id"])
        for mark in prepared["marks"]:
            if "plot_x" not in mark:
                mark["plot_x"] = float(mark["x_parsed"]) if panel["x_type"] == "number" else float(mark["cat_index"])
            if mark["error"] is not None:
                error_ids = assign_single_errorbar(ax, mark["plot_x"], mark["y_parsed"], mark["error"],
                                                   f"panel-{pid}-mark-r{mark['row']}", panel, state)
                mark["error"]["artist_ids"] = error_ids
                mark["artist_ids"].extend(error_ids)
        for style in styles:
            handle_for(style, 0)
        if panel["x_type"] == "category":
            tick_ids = assign_category_ticks(ax, "x", categories, f"panel-{pid}-xtick", state)
        else:
            tick_ids = []

    elif chart_type == "box":
        styles = prepared["series"]
        categories = prepared["categories"]
        all_boxes = prepared["boxes"]
        for s_idx, style in enumerate(styles):
            series_boxes = [box for box in all_boxes if box["series"] == style["name"]]
            if not series_boxes:
                continue
            stats_inputs = []
            for box in series_boxes:
                summary = box["summary"]
                stats_inputs.append({
                    "med": summary["median"], "q1": summary["q1"], "q3": summary["q3"],
                    "whislo": summary["whislo"], "whishi": summary["whishi"],
                    "fliers": list(summary["fliers"]), "label": "",
                })
            positions = [box["position_x"] for box in series_boxes]
            widths = [box["width"] for box in series_boxes]
            result = ax.bxp(stats_inputs, positions=positions, widths=widths, patch_artist=True,
                            showfliers=True, manage_ticks=False, zorder=2)
            for bi, box in enumerate(series_boxes):
                box_id = box["box_id"]
                patch = result["boxes"][bi]
                patch.set_facecolor(style["color"])
                patch.set_alpha(0.85)
                patch.set_edgecolor("#333333")
                patch.set_linewidth(0.8)
                state.assign(patch, box_id)
                box["artist_ids"].append(box_id)
                median = result["medians"][bi]
                median.set_color("#222222")
                median.set_linewidth(1.3)
                box["artist_ids"].append(state.assign(median, f"{box_id}-median"))
                for wi, suffix in ((0, "whisker-low"), (1, "whisker-high")):
                    line = result["whiskers"][2 * bi + wi]
                    line.set_color("#333333")
                    line.set_linewidth(0.9)
                    box["artist_ids"].append(state.assign(line, f"{box_id}-{suffix}"))
                for ci, suffix in ((0, "cap-low"), (1, "cap-high")):
                    cap = result["caps"][2 * bi + ci]
                    cap.set_color("#333333")
                    cap.set_linewidth(0.9)
                    box["artist_ids"].append(state.assign(cap, f"{box_id}-{suffix}"))
                fliers = result["fliers"][bi]
                fliers.set_linestyle("None")
                fliers.set_marker(style["marker"])
                fliers.set_markerfacecolor("none")
                fliers.set_markeredgecolor(style["color"])
                fliers.set_markersize(max(3.0, panel["marker_size"] * 0.8))
                fliers.set_markeredgewidth(1.0)
                box["artist_ids"].append(state.assign(fliers, f"{box_id}-fliers"))
            handle_for(style, s_idx)
        tick_ids = assign_category_ticks(ax, "x", categories, f"panel-{pid}-xtick", state)
    else:  # pragma: no cover
        raise ChartError(f"internal error: unknown chart type {chart_type}")

    # axes scales and explicit limits
    if panel["x_scale"] == "log":
        ax.set_xscale("log")
    if panel["y_scale"] == "log":
        ax.set_yscale("log")
    if prepared["x_limits"] is not None:
        ax.set_xlim(prepared["x_limits"][0], prepared["x_limits"][1])
    if prepared["y_limits"] is not None:
        ax.set_ylim(prepared["y_limits"][0], prepared["y_limits"][1])
    if panel["x_tick_rotation"]:
        ax.tick_params(axis="x", labelrotation=panel["x_tick_rotation"])

    # legend
    legend_info = {"type": "none", "present": False, "labels": labels,
                   "artist_id": None, "label_artist_ids": [], "handle_artist_ids": [], "title": None}
    if config["shared_legend"]:
        legend_info["type"] = "shared"
        legend_info["present"] = True
        legend_info["artist_id"] = "figure-legend"
    else:
        if panel["legend"] is not None:
            show_legend = panel["legend"]
        else:
            show_legend = (len(styles) > 1 or panel["series_field"] is not None
                           or panel["series_spec"] is not None)
        if show_legend and labels:
            handles = [handles_by_series[name] for name in labels if name in handles_by_series]
            leg = ax.legend(handles, labels, loc=panel["legend_loc"],
                            title=panel["legend_title"] or None, fontsize=fonts["legend"],
                            frameon=False)
            leg_gid = state.assign(leg, f"panel-{pid}-legend")
            legend_handles = getattr(leg, "legend_handles", None)
            if legend_handles is None:
                legend_handles = getattr(leg, "legendHandles", [])
            handle_ids = []
            for i, handle in enumerate(legend_handles):
                handle_ids.append(state.assign(handle, f"panel-{pid}-legend-handle-{i}"))
            label_ids = []
            for i, text in enumerate(leg.get_texts()):
                label_ids.append(state.assign(text, f"panel-{pid}-legend-label-{i}"))
            title_id = None
            if leg.get_title() is not None and leg.get_title().get_text():
                title_id = state.assign(leg.get_title(), f"panel-{pid}-legend-title")
            legend_info = {"type": "panel", "present": True, "labels": labels,
                           "artist_id": leg_gid, "label_artist_ids": label_ids,
                           "handle_artist_ids": handle_ids, "title": panel["legend_title"] or None,
                           "title_artist_id": title_id}
    return {
        "tick_artist_ids": tick_ids, "legend": legend_info,
        "handles_by_series": handles_by_series, "series_styles": styles if chart_type != "box" else prepared["series"],
    }


def draw_heatmap_panel(ax, fig, prepared, panel, config, state, libs):
    pid = panel["id"]
    fonts = config["fonts"]
    heat = prepared["heatmap"]
    mcolors = libs["mcolors"]
    Rectangle = libs["Rectangle"]
    cmap = libs["mpl"].colormaps[heat["colormap"]]
    norm = libs["Normalize"](vmin=heat["value_min"], vmax=heat["value_max"])
    matrix = heat["matrix"]
    ny, nx = len(matrix), len(matrix[0])
    cells = heat["cells"]
    cell_index = 0
    for i in range(ny):
        for j in range(nx):
            value = matrix[i][j]
            rgba = cmap(norm(value))
            rect = Rectangle((j, i), 1.0, 1.0, facecolor=rgba, edgecolor=config["background"], linewidth=0.6, zorder=1)
            cell = cells[cell_index]
            state.assign(rect, cell["artist_id"])
            ax.add_patch(rect)
            if heat["show_values"] and cell["value_text_artist_id"]:
                r, g, b = rgba[0], rgba[1], rgba[2]
                luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
                text_color = "#ffffff" if luminance < 0.5 else "#111111"
                label = format(value, heat["value_format"])
                txt = ax.text(j + 0.5, i + 0.5, label, ha="center", va="center",
                              fontsize=max(6.5, fonts["tick"] * 0.9), color=text_color, zorder=3)
                state.assign(txt, cell["value_text_artist_id"])
            cell_index += 1
    ax.set_xlim(0.0, float(nx))
    ax.set_ylim(float(ny), 0.0)
    tick_ids = []
    ax.set_xticks([j + 0.5 for j in range(nx)])
    ax.set_xticklabels(heat["x_categories"])
    for j, text in enumerate(ax.get_xticklabels()):
        tick_ids.append(state.assign(text, f"panel-{pid}-xtick-{j}"))
    ax.set_yticks([i + 0.5 for i in range(ny)])
    ax.set_yticklabels(heat["y_categories"])
    for i, text in enumerate(ax.get_yticklabels()):
        tick_ids.append(state.assign(text, f"panel-{pid}-ytick-{i}"))
    if panel["x_tick_rotation"]:
        ax.tick_params(axis="x", labelrotation=panel["x_tick_rotation"])
    colorbar_info = {"present": False, "label": heat["colorbar_label"], "vmin": heat["value_min"],
                     "vmax": heat["value_max"], "colormap": heat["colormap"], "artist_ids": []}
    if heat["colorbar"]:
        sm = libs["ScalarMappable"](norm=norm, cmap=cmap)
        sm.set_array([])
        cb = fig.colorbar(sm, ax=ax, label=heat["colorbar_label"] or None)
        # Matplotlib rasterizes colorbar solids by default; keep the SVG fully vector/editable.
        if hasattr(cb, "solids") and hasattr(cb.solids, "set_rasterized"):
            cb.solids.set_rasterized(False)
        state.assign(cb.ax, f"panel-{pid}-colorbar-axes")
        colorbar_info["present"] = True
        colorbar_info["artist_ids"].append(f"panel-{pid}-colorbar-axes")
        cb.ax.tick_params(labelsize=fonts["colorbar"], colors=config["axis_color"])
        cb.outline.set_edgecolor(config["axis_color"])
        if heat["colorbar_label"]:
            label_artist = cb.ax.yaxis.label
            label_artist.set_fontsize(fonts["base"])
            gid = f"panel-{pid}-colorbar-label"
            state.assign(label_artist, gid)
            colorbar_info["artist_ids"].append(gid)
    return {"tick_artist_ids": tick_ids, "colorbar": colorbar_info,
            "legend": {"type": "none", "present": False, "labels": [], "artist_id": None,
                       "label_artist_ids": [], "handle_artist_ids": [], "title": None},
            "handles_by_series": {}, "series_styles": []}


def draw_panel_annotations(ax, prepared, state):
    annotations = []
    for ann in prepared["annotations"]:
        arrow_id = add_annotation(ax, ann, state)
        annotations.append({
            "annotation_id": ann["annotation_id"], "panel_id": ann["panel_id"],
            "artist_id": ann["annotation_id"], "arrow_artist_id": arrow_id,
            "text": ann["text"], "x": ann["x"], "y": ann["y"],
            "spec_x": ann["x_spec"], "spec_y": ann["y_spec"],
            "coordinate_system": ann["coordinate_system"],
            "xytext": ann["xytext"], "arrow": ann["arrow"],
            "ha": ann["ha"], "va": ann["va"], "font_size": ann["font_size"],
            "source": ann["source"],
            "note": "annotation text, position, and optional source locator come from the specification; not independently verified against source material",
        })
    return annotations


def figure_rc(config, fonts):
    """Matplotlib rc settings that keep SVG text editable and serialization deterministic."""
    return {
        "svg.fonttype": "none",
        "svg.hashsalt": config["hash_salt"],
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.family": "sans-serif",
        "font.sans-serif": [config["font_family"], "DejaVu Sans"],
        "font.size": fonts["base"],
        "axes.titlesize": fonts["title"],
        "axes.labelsize": fonts["base"],
        "xtick.labelsize": fonts["tick"],
        "ytick.labelsize": fonts["tick"],
        "legend.fontsize": fonts["legend"],
        "figure.titlesize": fonts["suptitle"],
        "text.usetex": False,
        "axes.unicode_minus": False,
        "figure.facecolor": config["background"],
        "axes.facecolor": config["background"],
        "savefig.facecolor": config["background"],
        "savefig.edgecolor": config["background"],
        "text.color": "#111111",
        "axes.labelcolor": config["axis_color"],
        "axes.edgecolor": config["axis_color"],
        "xtick.color": config["axis_color"],
        "ytick.color": config["axis_color"],
        "axes.titlecolor": "#111111",
        "legend.frameon": False,
    }


def build_figure(prepared_panels, table, config, libs):
    plt = libs["plt"]
    state = GidState()
    fonts = config["fonts"]
    fig = plt.figure(figsize=(config["width_in"], config["height_in"]),
                     layout="constrained", facecolor=config["background"])
    try:
        bottom = config["bottom_frac"]
        top = config["top_frac"]
        if bottom > 0 or top > 0:
            fig.get_layout_engine().set(rect=(0.0, bottom, 1.0, 1.0 - bottom - top))
        grid = config["grid"]
        gs = fig.add_gridspec(grid["rows"], grid["cols"])
        panel_outputs = []
        shared_handles = {}
        shared_labels = []
        shared_signatures = {}
        for index, prepared in enumerate(prepared_panels):
            panel = prepared["panel"]
            r, c = grid["positions"][index]
            ax = fig.add_subplot(gs[r, c])
            axis_info = style_axis(ax, panel, config, state)
            if panel["chart_type"] == "heatmap":
                draw_info = draw_heatmap_panel(ax, fig, prepared, panel, config, state, libs)
            else:
                draw_info = draw_non_heatmap_panel(ax, prepared, panel, config, state, libs)
            annotations = draw_panel_annotations(ax, prepared, state)
            prepared["annotations_out"] = annotations
            prepared["rendered_limits"] = {
                "x": [float(v) for v in ax.get_xlim()],
                "y": [float(v) for v in ax.get_ylim()],
            }
            panel_artist_ids = list(axis_info["artist_ids"]) + list(draw_info["tick_artist_ids"])
            legend_info = draw_info["legend"]
            if legend_info.get("artist_id") and legend_info["type"] == "panel":
                panel_artist_ids.append(legend_info["artist_id"])
                panel_artist_ids.extend(legend_info.get("label_artist_ids", []))
                panel_artist_ids.extend(legend_info.get("handle_artist_ids", []))
                if legend_info.get("title_artist_id"):
                    panel_artist_ids.append(legend_info["title_artist_id"])
            if draw_info.get("colorbar", {}).get("present"):
                panel_artist_ids.extend(draw_info["colorbar"]["artist_ids"])
            if config["shared_legend"]:
                for style in draw_info["series_styles"]:
                    name = style["name"]
                    traits = {
                        "color": style["color"],
                        "marker": style["marker"] if panel["chart_type"] != "bar" else None,
                        "linestyle": style["linestyle"] if panel["chart_type"] == "line" else None,
                    }
                    if name in shared_signatures:
                        existing = shared_signatures[name]
                        for key, value in traits.items():
                            if value is not None and existing.get(key) is not None and existing[key] != value:
                                raise ChartError(f"panel {panel['id']}: shared legend series {name!r} has conflicting {key} style across panels")
                            if value is not None:
                                existing[key] = value
                    else:
                        shared_signatures[name] = traits
                        shared_labels.append(name)
                        handle = draw_info["handles_by_series"].get(name)
                        if handle is not None:
                            shared_handles[name] = handle
            panel_outputs.append({
                "prepared": prepared, "axis_info": axis_info,
                "draw_info": draw_info, "annotations": annotations,
                "panel_artist_ids": panel_artist_ids,
                "grid_position": {"row": r, "col": c},
            })

        # figure-level title and shared labels
        figure_artist_ids = []
        if config["title"]:
            y = 1.0 - (config["top_in"] * 0.5) / config["height_in"]
            artist = fig.suptitle(config["title"], x=0.5, y=y, ha="center", va="center",
                                  fontsize=fonts["suptitle"], fontweight="bold", color="#111111")
            figure_artist_ids.append(state.assign(artist, "figure-title"))
        if config["shared_x_label"]:
            artist = fig.supxlabel(config["shared_x_label"], fontsize=fonts["base"])
            figure_artist_ids.append(state.assign(artist, "figure-x-label"))
        if config["shared_y_label"]:
            artist = fig.supylabel(config["shared_y_label"], fontsize=fonts["base"])
            figure_artist_ids.append(state.assign(artist, "figure-y-label"))

        # shared legend
        figure_legend = {"present": False, "artist_id": None, "label_artist_ids": [],
                         "handle_artist_ids": [], "labels": [], "title": config["shared_legend_title"] or None,
                         "loc": config["shared_legend_loc"]}
        if config["shared_legend"] and shared_labels:
            handles = [shared_handles[name] for name in shared_labels if name in shared_handles]
            labels = [name for name in shared_labels if name in shared_handles]
            if handles:
                leg = fig.legend(handles, labels, loc=config["shared_legend_loc"],
                                 title=config["shared_legend_title"] or None,
                                 fontsize=fonts["legend"], frameon=False)
                leg_gid = state.assign(leg, "figure-legend")
                legend_handles = getattr(leg, "legend_handles", None)
                if legend_handles is None:
                    legend_handles = getattr(leg, "legendHandles", [])
                handle_ids = [state.assign(handle, f"figure-legend-handle-{i}") for i, handle in enumerate(legend_handles)]
                label_ids = [state.assign(text, f"figure-legend-label-{i}") for i, text in enumerate(leg.get_texts())]
                title_id = None
                if leg.get_title() is not None and leg.get_title().get_text():
                    title_id = state.assign(leg.get_title(), "figure-legend-title")
                figure_legend = {"present": True, "artist_id": leg_gid, "label_artist_ids": label_ids,
                                 "handle_artist_ids": handle_ids, "labels": labels,
                                 "title": config["shared_legend_title"] or None,
                                 "title_artist_id": title_id, "loc": config["shared_legend_loc"]}

        # figure notes (footnotes + error meanings) inside reserved bottom strip
        notes_out = []
        margin_in = 0.6
        x_frac = margin_in / config["width_in"]
        cursor_in = 0.05
        for note in config["notes"]:
            y_frac = cursor_in / config["height_in"]
            artist = fig.text(x_frac, y_frac, "\n".join(note["wrapped_lines"]), ha="left", va="bottom",
                              fontsize=fonts["note"], color="#444444", linespacing=1.25)
            gid = state.assign(artist, note["note_id"])
            notes_out.append({
                "note_id": note["note_id"], "panel_id": note["panel_id"], "kind": note["kind"],
                "text": note["text"], "wrapped_lines": note["wrapped_lines"], "artist_id": gid,
                "error_label": note["error_label"],
            })
            cursor_in += len(note["wrapped_lines"]) * fonts["note"] * 1.25 / 72.0 + 0.04
        return {
            "fig": fig, "state": state, "panel_outputs": panel_outputs,
            "figure_artist_ids": figure_artist_ids, "figure_legend": figure_legend,
            "notes": notes_out, "shared_labels": shared_labels,
        }
    except Exception:
        plt.close(fig)
        raise


# ---------- output validation ----------

def svg_ids_and_check(path, expected_gids):
    try:
        raw = Path(path).read_bytes()
        root = ET.fromstring(raw)
    except (OSError, ET.ParseError) as exc:
        raise ChartError(f"SVG output is not valid XML: {exc}") from None
    if local_name(root.tag) != "svg":
        raise ChartError("SVG output root element is not <svg>")
    elements = list(root.iter())
    ids = [element.get("id") for element in elements if element.get("id")]
    if len(ids) != len(set(ids)):
        duplicates = sorted({value for value in ids if ids.count(value) > 1})
        raise ChartError("SVG output contains duplicate ids: " + ", ".join(duplicates[:10]))
    images = [element for element in elements if local_name(element.tag) == "image"]
    if images:
        raise ChartError("SVG output contains raster <image> elements; expected editable vector marks")
    texts = [element for element in elements if local_name(element.tag) == "text"]
    if not texts:
        raise ChartError("SVG output contains no editable <text> elements")
    missing = sorted(set(expected_gids) - set(ids))
    if missing:
        raise ChartError("assigned artist gids missing from SVG output: " + ", ".join(missing[:12])
                         + (" ..." if len(missing) > 12 else ""))
    return {"ids": set(ids), "text_elements": len(texts), "bytes": len(raw)}


def structural_check(fmt, path):
    checks = []

    def add(name, ok, detail):
        checks.append({"name": name, "status": "pass" if ok else "fail", "detail": detail})
    if fmt == "pdf":
        check_pdf(Path(path), add)
    else:
        check_png(Path(path), add)
    failed = [check for check in checks if check["status"] != "pass"]
    if failed:
        raise ChartError(f"{fmt.upper()} structural validation failed: " + "; ".join(check["detail"] for check in failed))
    return checks


def png_dimensions(path):
    data = Path(path).read_bytes()
    if len(data) < 24 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ChartError("PNG output is not a valid PNG file")
    return list(struct.unpack(">II", data[16:24]))


# ---------- mapping ----------

def build_limitations(prepared_panels, config, cjk_present, annotations_present, errors_present, row_filter_used):
    limitations = [
        "This mapping and the exported figures were generated by matplotlib_chart.py from the listed source table(s) and specification; no statistical test, significance calculation, aggregation, error-meaning inference, imputation, outlier removal, or data filtering beyond explicit row_filter fields was performed.",
        "Matplotlib styling (fonts, palette, sizing, ticks, legends) is a configurable aid, not journal-specific or publisher certification; verify target-journal requirements separately.",
        "Text, tick, legend, and annotation fit/overlap were not certified by pixel inspection during generation; inspect the actual rendered PNG/PDF preview before delivery and adjust width_in/height_in, labels, or legend_loc if needed.",
        "SVG text is serialized with svg.fonttype='none' so labels remain editable <text> elements; font substitution and glyph coverage depend on the viewing/rendering environment and are not certified.",
        "The SVG hash salt and metadata dates are fixed for deterministic serialization within the same matplotlib/font environment; other environments may produce different SVG bytes while preserving the same data mappings.",
        "PNG resolution is the requested dpi; color-mode, DPI metadata, font embedding, transparency, and print compliance require separate checks with actual target tools.",
        "Matplotlib-generated numeric ticks and colorbar ticks are display aids, not source data values.",
    ]
    if any(p["panel"]["chart_type"] == "box" for p in prepared_panels):
        limitations.append(
            "Boxplot summaries are derived from source values using matplotlib.cbook.boxplot_stats defaults (linear-interpolation quartiles; whiskers extend to the furthest datum within 1.5*IQR; values beyond are shown as fliers). This summarizes supplied values for display and does not select or certify a statistical method; confirm the required quartile/whisker convention before publication.")
    if any(p["panel"]["chart_type"] == "heatmap" for p in prepared_panels):
        limitations.append(
            "Heatmap cell colors use a linear Normalize over the recorded value range with the named colormap; color mapping is a visual encoding only and does not alter cell values. Colorbar ticks are generated by matplotlib.")
    if any(p.get("heatmap") and p["heatmap"].get("constant_expanded") for p in prepared_panels):
        limitations.append(
            "All heatmap cell values are equal; an unspecified color-normalization bound was expanded symmetrically by 0.5 so the colormap can be displayed. Cell values are unchanged.")
    if any(p.get("heatmap") and p["heatmap"].get("show_values") for p in prepared_panels):
        formats = sorted({p["heatmap"]["value_format"] for p in prepared_panels if p.get("heatmap") and p["heatmap"].get("show_values")})
        limitations.append(
            "Heatmap in-cell value labels are formatted with value_format " + ", ".join(repr(f) for f in formats)
            + "; verbatim source values are recorded in the cells mapping.")
    if row_filter_used:
        limitations.append(
            "Per-panel row_filter selections are taken explicitly from the specification; rows not matching a panel's filter are not plotted in that panel, and admitted physical source lines are recorded per panel.")
    if any(p["panel"].get("x_scale") == "log" or p["panel"].get("y_scale") == "log" for p in prepared_panels):
        limitations.append(
            "Log axes use matplotlib base-10 scaling; nonpositive plotted values, error extents, or limits are rejected rather than clipped or transformed.")
    if errors_present:
        limitations.append(
            "Error bar values and their stated meaning are taken from the supplied fields and error_label; no error meaning is inferred or converted between SD/SE/CI.")
    if annotations_present:
        limitations.append(
            "Annotation text, coordinates, and optional source locators come from the specification; they are not inferred or independently verified against source material.")
    if config["shared_legend"]:
        limitations.append(
            "The shared figure legend uses the first occurrence of each series name across panels; conflicting color, marker, or line styles for the same series name across panels are rejected rather than merged silently.")
    if cjk_present:
        limitations.append(
            "CJK/non-Latin text is present; glyph coverage depends on the resolved font (the default DejaVu Sans lacks many CJK glyphs). Verify rendered glyphs in the actual preview or set font_family to an installed font that covers the text.")
    return limitations


def build_mapping(config, table, render_result, output_records, svg_sha, dpi, cjk_present):
    panel_records = []
    all_marks = []
    all_lines = []
    all_cells = []
    all_boxes = []
    all_annotations = []
    summary = {"source_rows": len(table["rows"]), "panels": len(render_result["panel_outputs"]),
               "marks": 0, "lines": 0, "cells": 0, "boxes": 0, "annotations": 0, "notes": 0}
    errors_present = False
    row_filter_used = False
    for index, output in enumerate(render_result["panel_outputs"]):
        prepared = output["prepared"]
        panel = prepared["panel"]
        pid = panel["id"]
        axis_info = output["axis_info"]
        draw_info = output["draw_info"]
        annotations = output["annotations"]
        all_annotations.extend(annotations)
        if panel.get("has_error"):
            errors_present = True
        if panel["row_filter"] is not None:
            row_filter_used = True
        mark_ids = []
        if panel["chart_type"] == "heatmap":
            cell_ids = []
            for cell in prepared["cells"]:
                cell_ids.append(cell["cell_id"])
                all_cells.append(cell)
            series_records = []
            fields = {"x": panel["x_field"], "y": panel["y_field"], "value": panel["value_field"],
                      "row": panel["row_field"], "value_fields": panel["value_fields"]}
            heat = prepared["heatmap"]
            heat_info = {
                "mode": heat["mode"], "x_categories": heat["x_categories"],
                "y_categories": heat["y_categories"], "matrix": heat["matrix"],
                "colormap": heat["colormap"], "colorbar": draw_info["colorbar"],
                "colorbar_label": heat["colorbar_label"],
                "norm_limits": [heat["value_min"], heat["value_max"]],
                "data_range": [heat["data_min"], heat["data_max"]],
                "constant_range_expanded": heat["constant_expanded"],
                "show_values": heat["show_values"], "value_format": heat["value_format"],
                "cell_ids": cell_ids,
            }
            line_ids, box_ids = [], []
            categories = heat["x_categories"]
            y_categories = heat["y_categories"]
            display_categories = categories
        else:
            for mark in prepared["marks"]:
                mark_id = f"panel-{pid}-mark-r{mark['row']}"
                mark_ids.append(mark_id)
                error_record = None
                if mark["error"] is not None:
                    err = mark["error"]
                    if err["mode"] == "symmetric":
                        error_record = {
                            "mode": "symmetric", "field": err["field"], "value": err["value"],
                            "parsed": err["parsed"], "meaning": err["meaning"],
                            "extent": [err["lower_extent"], err["upper_extent"]],
                            "artist_ids": err.get("artist_ids", []),
                        }
                    else:
                        error_record = {
                            "mode": "asymmetric",
                            "low_field": err["low_field"], "low_value": err["low_value"], "low_parsed": err["low_parsed"],
                            "high_field": err["high_field"], "high_value": err["high_value"], "high_parsed": err["high_parsed"],
                            "meaning": err["meaning"],
                            "extent": [err["lower_extent"], err["upper_extent"]],
                            "artist_ids": err.get("artist_ids", []),
                        }
                x_record = {"field": panel["x_field"], "value": mark["x_raw"]}
                if panel["x_type"] == "number":
                    x_record["parsed"] = mark["x_parsed"]
                else:
                    x_record["parsed"] = None
                    x_record["category_index"] = mark["cat_index"]
                mark_record = {
                    "mark_id": mark_id, "panel_id": pid,
                    "kind": "bar" if panel["chart_type"] == "bar" else "point",
                    "artist_ids": list(mark["artist_ids"]),
                    "source_id": config["source_id"], "source_sha256": table["sha256"],
                    "source_row": mark["row"], "source_end_row": mark["end_row"],
                    "x": x_record,
                    "y": {"field": panel["y_field"], "value": mark["y_raw"], "parsed": mark["y_parsed"]},
                    "series": {"field": panel["series_field"], "value": mark["series"],
                               "style": {"color": mark["style"]["color"], "marker": mark["style"]["marker"],
                                         "linestyle": mark["style"]["linestyle"]}},
                    "error": error_record,
                    "plot_x": mark.get("plot_x"),
                }
                if mark.get("line_id"):
                    mark_record["line_id"] = mark["line_id"]
                    mark_record["line_artist_id"] = mark["line_artist_id"]
                all_marks.append(mark_record)
            for line in prepared["lines"]:
                all_lines.append(line)
            for box in prepared["boxes"]:
                all_boxes.append(box)
            mark_ids.extend(box["box_id"] for box in prepared["boxes"])
            categories = prepared["categories"]
            display_categories = categories
            y_categories = None
            series_records = prepared["series"]
            fields = {
                "x": panel["x_field"], "y": panel["y_field"],
                "series": panel.get("series_field"), "error": panel.get("error_field"),
                "yerr_low": panel.get("yerr_low_field"), "yerr_high": panel.get("yerr_high_field"),
                "value": None, "row": None, "value_fields": None,
            }
            heat_info = None
            cell_ids = []
            line_ids = [line["line_id"] for line in prepared["lines"]]
            box_ids = [box["box_id"] for box in prepared["boxes"]]
        panel_errors = None
        if panel.get("has_error"):
            panel_errors = {"label": panel["error_label"], "note_id": f"panel-{pid}-error-label"}
        panel_artist_ids = list(output["panel_artist_ids"])
        annotation_ids = [ann["annotation_id"] for ann in annotations]
        panel_artist_ids.extend(annotation_ids)
        for ann in annotations:
            if ann.get("arrow_artist_id"):
                panel_artist_ids.append(ann["arrow_artist_id"])
        legend_info = draw_info["legend"]
        panel_record = {
            "panel_id": pid, "index": index, "grid_position": output["grid_position"],
            "chart_type": panel["chart_type"], "title": panel["title"],
            "labels": {
                "x": {"label": panel["x_label"], "unit": panel["x_unit"], "rendered": axis_info["rendered_x"]},
                "y": {"label": panel["y_label"], "unit": panel["y_unit"], "rendered": axis_info["rendered_y"]},
            },
            "scales": {"x": panel["x_scale"], "y": panel["y_scale"]},
            "limits": {
                "specified": {"x_min": panel["x_min"], "x_max": panel["x_max"],
                              "y_min": panel["y_min"], "y_max": panel["y_max"]},
                "rendered": prepared["rendered_limits"],
            },
            "fields": fields,
            "row_filter": panel["row_filter"],
            "admitted_rows": prepared["admitted_rows"],
            "categories": display_categories,
            "y_categories": y_categories,
            "series": series_records,
            "mark_ids": mark_ids, "line_ids": line_ids, "cell_ids": cell_ids, "box_ids": box_ids,
            "annotation_ids": annotation_ids,
            "legend": legend_info,
            "heatmap": heat_info,
            "error": panel_errors,
            "artist_ids": panel_artist_ids,
            "data_extents": prepared["data_extents"],
        }
        panel_records.append(panel_record)
    summary["marks"] = len(all_marks)
    summary["lines"] = len(all_lines)
    summary["cells"] = len(all_cells)
    summary["boxes"] = len(all_boxes)
    summary["annotations"] = len(all_annotations)
    summary["notes"] = len(render_result["notes"])
    limitations = build_limitations(
        [output["prepared"] for output in render_result["panel_outputs"]], config,
        cjk_present, bool(all_annotations), errors_present, row_filter_used,
    )
    used_rows = sorted({row for output in render_result["panel_outputs"]
                        for row in output["prepared"]["admitted_rows"]})
    source_record = {
        "id": config["source_id"], "path": table["path"], "sha256": table["sha256"],
        "bytes": table["bytes"], "encoding": table["encoding"],
        "delimiter": table["delimiter"], "delimiter_char": table["delimiter_char"],
        "headers": table["headers"], "data_records": len(table["rows"]),
        "row_semantics": table["row_semantics"],
    }
    hashes = {
        "data_sha256": table["sha256"], "spec_sha256": config["sha256"],
        "svg_sha256": svg_sha,
        "pdf_sha256": next(item["sha256"] for item in output_records if item["format"] == "pdf"),
        "png_sha256": next(item["sha256"] for item in output_records if item["format"] == "png"),
        "svg_hash_salt": config["hash_salt"],
    }
    export_records = []
    for record in output_records:
        if record["format"] in ("pdf", "png"):
            export = {
                "path": record["path"], "format": record["format"],
                "renderer": "matplotlib", "version": libs_version(),
                "command": record["command"], "source_sha256": svg_sha,
                "sha256": record["sha256"], "requested_dpi": dpi,
                "pixel_dimensions": record.get("pixel_dimensions"),
                "status": "rendered directly by matplotlib from the recorded data/spec; structural checks passed",
            }
            if export["pixel_dimensions"] is None:
                export.pop("pixel_dimensions")
            export_records.append(export)
    mapping = {
        "schema_version": 1,
        "mapping_version": 1,
        "generator": {
            "skill": "scientific-data-chart-editing", "script": "matplotlib_chart.py",
            "matplotlib": OUTPUT_VERSIONS.get("matplotlib"), "numpy": OUTPUT_VERSIONS.get("numpy"),
            "python": sys.version.split()[0],
        },
        "spec": {"path": config["path"], "sha256": config["sha256"]},
        "style_profile": config.get("style_profile"),
        "source_id": config["source_id"], "data_sha256": table["sha256"],
        "sources": [source_record],
        "figure": {
            "width_in": config["width_in"], "height_in": config["height_in"],
            "width_in_defaulted": config["width_in_defaulted"],
            "height_in_defaulted": config["height_in_defaulted"],
            "dpi": dpi, "background": config["background"], "axis_color": config["axis_color"],
            "font_family": config["font_family"], "font": config.get("font_resolved"),
            "font_size": config["font_size"], "font_sizes": config["fonts"],
            "svg_hash_salt": config["hash_salt"],
            "svg_fonttype": "none", "pdf_fonttype": 42,
            "layout": {"rows": config["grid"]["rows"], "cols": config["grid"]["cols"],
                       "order": config["grid"]["order"]},
            "title": config["title"], "shared_x_label": config["shared_x_label"],
            "shared_y_label": config["shared_y_label"],
            "shared_legend": config["shared_legend"],
            "figure_legend": render_result["figure_legend"],
            "figure_artist_ids": render_result["figure_artist_ids"],
            "metadata": config["metadata"],
        },
        "panels": panel_records,
        "marks": all_marks,
        "lines": all_lines,
        "cells": all_cells,
        "boxes": all_boxes,
        "annotations": all_annotations,
        "notes": render_result["notes"],
        "outputs": output_records,
        "hashes": hashes,
        "exports": export_records,
        "used_source_rows": used_rows,
        "counters": summary,
        "changes": [{
            "object_id": "chart", "field": "created", "before": None,
            "after": "chart.svg + chart.pdf + chart.png (matplotlib_chart.py)",
            "reason": "deterministic matplotlib build from the recorded data and spec hashes",
        }],
        "limitations": limitations,
    }
    return mapping


OUTPUT_VERSIONS = {}


def libs_version():
    return OUTPUT_VERSIONS.get("matplotlib", "unknown")


# ---------- orchestration ----------

def save_figure_outputs(fig, config, paths, dpi, libs):
    svg_path, pdf_path, png_path = Path(paths["svg"]), Path(paths["pdf"]), Path(paths["png"])
    for target in (svg_path, pdf_path, png_path):
        target.parent.mkdir(parents=True, exist_ok=True)
    temporaries = {}
    try:
        for fmt, target in (("svg", svg_path), ("pdf", pdf_path), ("png", png_path)):
            fd, temporary = tempfile.mkstemp(prefix=target.name + ".", suffix="." + fmt, dir=target.parent)
            os.close(fd)
            temporaries[fmt] = Path(temporary)
        fig.savefig(temporaries["svg"], format="svg", metadata={"Date": None})
        fig.savefig(temporaries["pdf"], format="pdf",
                    metadata={"CreationDate": None, "ModDate": None,
                              "Creator": "scientific-data-chart-editing matplotlib_chart.py"})
        fig.savefig(temporaries["png"], format="png", dpi=dpi)
        structural_check("pdf", temporaries["pdf"])
        structural_check("png", temporaries["png"])
        dims = png_dimensions(temporaries["png"])
        expected = [int(round(config["width_in"] * dpi)), int(round(config["height_in"] * dpi))]
        if abs(dims[0] - expected[0]) > 1 or abs(dims[1] - expected[1]) > 1:
            raise ChartError(f"PNG pixel dimensions {dims} do not match width_in/height_in x dpi expected {expected}")
        for fmt, target in (("svg", svg_path), ("pdf", pdf_path), ("png", png_path)):
            os.replace(temporaries[fmt], target)
            temporaries.pop(fmt)
        return dims
    except Exception as exc:
        if isinstance(exc, ChartError):
            raise
        raise ChartError(f"failed to serialize real figure outputs: {type(exc).__name__}: {exc}") from None
    finally:
        for temporary in temporaries.values():
            try:
                if temporary.exists():
                    temporary.unlink()
            except OSError:
                pass


def build_chart_files(data_path: Path, spec_path: Path, svg_path: Path, pdf_path: Path, png_path: Path,
                      mapping_path: Path, dpi_override=None, style_profile_path=None):
    libs = require_libraries()
    OUTPUT_VERSIONS["matplotlib"] = libs["mpl"].__version__
    OUTPUT_VERSIONS["numpy"] = libs["np"].__version__
    data_path, spec_path = Path(data_path), Path(spec_path)
    svg_path, pdf_path, png_path = Path(svg_path), Path(pdf_path), Path(png_path)
    mapping_path = Path(mapping_path)
    resolved = [str(p.resolve()) for p in (data_path, spec_path, svg_path, pdf_path, png_path, mapping_path)]
    if len(set(resolved)) != len(resolved):
        raise ChartError("data, spec, svg, pdf, png, and mapping paths must all be distinct files")
    spec = parse_spec(spec_path, libs, style_profile_path)
    font_resolved = resolve_font(spec["font_family"], libs)
    table = read_table(data_path, spec["delimiter"])
    config = finalize_config(spec, len(spec["panels"]))
    config["font_resolved"] = font_resolved
    dpi = config["dpi"]
    if dpi_override is not None:
        dpi = finite_number(dpi_override, "dpi override", 72.0, 1200.0)
    prepared_panels = [prepare_panel(panel, table, config, libs) for panel in config["panels"]]

    # detect CJK/non-Latin text for an honest glyph-coverage limitation
    texts_to_check = [config["title"], config["shared_x_label"], config["shared_y_label"]]
    for item in config["panels"]:
        texts_to_check.extend([item.get("title", ""), item.get("x_label", ""), item.get("y_label", ""),
                               item.get("x_unit", ""), item.get("y_unit", ""), item.get("error_label") or "",
                               item.get("legend_title") or "", item.get("colorbar_label") or ""])
    for prepared in prepared_panels:
        texts_to_check.extend(str(v) for v in prepared.get("categories", []) or [])
        texts_to_check.extend(str(v) for v in prepared.get("y_categories", []) or [])
        texts_to_check.extend(style["name"] for style in prepared.get("series", []))
        texts_to_check.extend(ann["text"] for ann in prepared.get("annotations", []))
    texts_to_check.extend(note["text"] for note in config["notes"])
    cjk_present = any(CJK_RE.search(str(text)) for text in texts_to_check if text)

    render_result = None
    with libs["rc_context"](figure_rc(config, config["fonts"])):
        render_result = build_figure(prepared_panels, table, config, libs)
        fig = render_result["fig"]
        try:
            dims = save_figure_outputs(fig, config, {"svg": svg_path, "pdf": pdf_path, "png": png_path}, dpi, libs)
        finally:
            libs["plt"].close(fig)

    expected_gids = render_result["state"].gids
    svg_info = svg_ids_and_check(svg_path, expected_gids)
    # verify all mapping artist ids exist in SVG before writing anything else
    svg_hash = sha256_file(svg_path)
    pdf_hash = sha256_file(pdf_path)
    png_hash = sha256_file(png_path)
    version = libs["mpl"].__version__
    command = (f"matplotlib_chart.py --data {data_path} --spec {spec_path} --svg {svg_path} "
               f"--pdf {pdf_path} --png {png_path} --mapping {mapping_path} --dpi {dpi}")
    if config.get("style_profile"):
        command += f" --style-profile {config['style_profile']['path']}"
    output_records = [
        {"format": "svg", "path": str(svg_path), "sha256": svg_hash, "bytes": svg_path.stat().st_size,
         "renderer": "matplotlib", "version": version, "command": command,
         "text_elements": svg_info["text_elements"], "editable_text": True,
         "status": "written by matplotlib with svg.fonttype='none'; unique ids and assigned gids verified"},
        {"format": "pdf", "path": str(pdf_path), "sha256": pdf_hash, "bytes": pdf_path.stat().st_size,
         "renderer": "matplotlib", "version": version, "command": command,
         "source_sha256": svg_hash,
         "status": "written by matplotlib with pdf.fonttype=42; PDF structure checked"},
        {"format": "png", "path": str(png_path), "sha256": png_hash, "bytes": png_path.stat().st_size,
         "renderer": "matplotlib", "version": version, "command": command,
         "source_sha256": svg_hash, "pixel_dimensions": dims, "requested_dpi": dpi,
         "status": "rasterized by matplotlib Agg; PNG chunks/CRC/IEND and pixel dimensions checked"},
    ]
    mapping = build_mapping(config, table, render_result, output_records, svg_hash, dpi, cjk_present)
    # confirm every artist id recorded in the mapping exists in the SVG
    all_mapping_gids = set()
    for panel in mapping["panels"]:
        all_mapping_gids.update(panel["artist_ids"])
    for mark in mapping["marks"]:
        all_mapping_gids.update(mark["artist_ids"])
    for line in mapping["lines"]:
        all_mapping_gids.add(line["artist_id"])
    for cell in mapping["cells"]:
        all_mapping_gids.add(cell["artist_id"])
        if cell.get("value_text_artist_id"):
            all_mapping_gids.add(cell["value_text_artist_id"])
    for box in mapping["boxes"]:
        all_mapping_gids.update(box["artist_ids"])
    for ann in mapping["annotations"]:
        all_mapping_gids.add(ann["artist_id"])
        if ann.get("arrow_artist_id"):
            all_mapping_gids.add(ann["arrow_artist_id"])
    for note in mapping["notes"]:
        all_mapping_gids.add(note["artist_id"])
    fig_legend = mapping["figure"]["figure_legend"]
    if fig_legend.get("present"):
        all_mapping_gids.add(fig_legend["artist_id"])
        all_mapping_gids.update(fig_legend.get("label_artist_ids", []))
        all_mapping_gids.update(fig_legend.get("handle_artist_ids", []))
        if fig_legend.get("title_artist_id"):
            all_mapping_gids.add(fig_legend["title_artist_id"])
    missing = sorted(g for g in all_mapping_gids if g not in svg_info["ids"])
    if missing:
        raise ChartError("mapping references artist ids not present in SVG: " + ", ".join(missing[:12]))
    atomic_write_json(mapping_path, mapping)
    warnings = []
    if cjk_present:
        warnings.append("CJK/non-Latin text present; verify glyph coverage in the rendered preview")
    return {
        "status": "warning" if warnings else "ok",
        "svg": str(svg_path), "pdf": str(pdf_path), "png": str(png_path),
        "mapping": str(mapping_path),
        "source_rows": len(table["rows"]),
        "panels": len(mapping["panels"]),
        "marks": len(mapping["marks"]), "lines": len(mapping["lines"]),
        "cells": len(mapping["cells"]), "boxes": len(mapping["boxes"]),
        "annotations": len(mapping["annotations"]),
        "data_sha256": table["sha256"],
        "outputs_sha256": {"svg": svg_hash, "pdf": pdf_hash, "png": png_hash},
        "pixel_dimensions": dims,
        "warnings": warnings,
        "limitations": mapping["limitations"],
        "mapping_payload": mapping,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--svg", required=True, type=Path)
    parser.add_argument("--pdf", required=True, type=Path)
    parser.add_argument("--png", required=True, type=Path)
    parser.add_argument("--mapping", required=True, type=Path)
    parser.add_argument("--report", type=Path, help="optional JSON build report")
    parser.add_argument("--dpi", type=float, default=None, help="optional PNG dpi override (72..1200)")
    parser.add_argument("--style-profile", type=Path, default=None,
                        help="optional reusable style-profile JSON; explicit spec style fields take precedence")
    args = parser.parse_args(argv)
    try:
        result = build_chart_files(args.data, args.spec, args.svg, args.pdf, args.png, args.mapping,
                                   args.dpi, style_profile_path=args.style_profile)
    except Exception as exc:
        message = str(exc) if isinstance(exc, ChartError) else f"{type(exc).__name__}: {exc}"
        if args.report:
            try:
                atomic_write_json(args.report, {"status": "failed", "error": message})
            except OSError:
                pass
        print(f"ERROR: {message}", file=sys.stderr)
        return 2
    mapping = result.pop("mapping_payload")
    if args.report:
        report = dict(result)
        report["mapping_summary"] = {"panels": len(mapping["panels"]), "hashes": mapping["hashes"]}
        try:
            atomic_write_json(args.report, report)
        except OSError as exc:
            print(f"ERROR: could not write report: {exc}", file=sys.stderr)
            return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
