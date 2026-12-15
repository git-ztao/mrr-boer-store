#!/usr/bin/env python3
"""Build a deterministic, source-annotated, editable schematic SVG (stdlib only)."""
import argparse
import html
import json
import math
import re
import sys
from pathlib import Path

from svg_common import (LayoutError, crossing_count, edge_label_position, fit_text,
                        on_boundary, orthogonal_route, port_point, rectangle_overlap_count,
                        segment_hits_rectangle, shape_boundary, text_width, wrap_text)

ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
COLOR_RE = re.compile(r"^(#[0-9A-Fa-f]{3,8}|[A-Za-z]+|none)$")
DIRECTED = {"directed", "causal", "sequence"}
KINDS = DIRECTED | {"inhibition", "association", "uncertain"}
PORTS = {"auto", "north", "south", "east", "west"}


class SpecError(ValueError):
    pass


def number(value, name, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SpecError(f"{name} must be a number")
    value = float(value)
    if not math.isfinite(value) or (positive and value <= 0):
        raise SpecError(f"{name} must be finite" + (" and > 0" if positive else ""))
    return value


def text(value, name, allow_empty=False):
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise SpecError(f"{name} must be a non-empty string")
    return value


def identifier(value, name):
    text(value, name)
    if not ID_RE.fullmatch(value):
        raise SpecError(f"{name} has invalid characters")
    return value


def color(value, name):
    text(value, name)
    if not COLOR_RE.fullmatch(value):
        raise SpecError(f"{name} must be a hex/named SVG color or 'none'")
    return value


def fmt(value):
    return f"{value:.4f}".rstrip("0").rstrip(".")


def at(**kwargs):
    return " ".join(f'{key.rstrip("_").replace("_", "-")}="{html.escape(str(value), quote=True)}"'
                    for key, value in kwargs.items() if value is not None)


def evidence(item, name, required=False):
    values = item.get("evidence", [])
    if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
        raise SpecError(f"{name}.evidence must be an array of non-empty strings")
    if required and not values:
        raise SpecError(f"{name}.evidence is required for scientific traceability")
    return " | ".join(values)


def coordinates(value, name, width, height, minimum=1):
    if not isinstance(value, list) or len(value) < minimum:
        raise SpecError(f"{name} needs at least {minimum} coordinate pair(s)")
    result = []
    for index, point in enumerate(value):
        if not isinstance(point, list) or len(point) != 2:
            raise SpecError(f"{name}[{index}] must be [x,y]")
        x, y = number(point[0], f"{name}[{index}].x"), number(point[1], f"{name}[{index}].y")
        if not (0 <= x <= width and 0 <= y <= height):
            raise SpecError(f"{name}[{index}] is outside canvas")
        result.append((x, y))
    return result


def parse_spec(raw):
    if not isinstance(raw, dict):
        raise SpecError("specification root must be an object")
    width = number(raw.get("width"), "width", True)
    height = number(raw.get("height"), "height", True)
    if width > 20000 or height > 20000:
        raise SpecError("canvas exceeds 20000 units")
    font_size = number(raw.get("font_size", 18), "font_size", True)
    min_font_size = number(raw.get("min_font_size", max(8, font_size * .65)), "min_font_size", True)
    if min_font_size > font_size:
        raise SpecError("min_font_size cannot exceed font_size")
    text_fit = raw.get("text_fit", "shrink")
    if text_fit not in {"shrink", "error"}:
        raise SpecError("text_fit must be shrink or error")
    routing = raw.get("routing", "orthogonal")
    if routing not in {"orthogonal", "straight"}:
        raise SpecError("routing must be orthogonal or straight")
    font_family = text(raw.get("font_family", "Arial, Helvetica, sans-serif"), "font_family")
    title = text(raw.get("title", ""), "title", True)
    metadata = raw.get("metadata", {})
    if not isinstance(metadata, dict):
        raise SpecError("metadata must be an object")
    try:
        json.dumps(metadata, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError) as exc:
        raise SpecError(f"metadata must be JSON serializable: {exc}")
    groups, nodes, edges, legend = [], [], [], []
    used = set()

    def unique(item, name):
        value = identifier(item.get("id"), name + ".id")
        if value in used:
            raise SpecError(f"duplicate id: {value}")
        used.add(value)
        return value

    def fitted(label, box_width, box_height, item, name, shape="rect"):
        local_minimum = number(item.get("min_font_size", min_font_size), name + ".min_font_size", True)
        local_fit = item.get("text_fit", text_fit)
        if local_fit not in {"shrink", "error"}:
            raise SpecError(f"{name}.text_fit must be shrink or error")
        inner_width = box_width * (.72 if shape == "diamond" else (.86 if shape == "ellipse" else 1.0))
        try:
            return fit_text(label, inner_width, box_height, font_size, local_minimum,
                            allow_shrink=local_fit == "shrink")
        except LayoutError as exc:
            raise SpecError(f"{name}: {exc}")

    for index, item in enumerate(raw.get("groups", [])):
        name = f"groups[{index}]"
        if not isinstance(item, dict):
            raise SpecError(f"{name} must be an object")
        g = {"id": unique(item, name), "label": text(item.get("label", ""), name + ".label", True),
             "x": number(item.get("x"), name + ".x"), "y": number(item.get("y"), name + ".y"),
             "width": number(item.get("width"), name + ".width", True),
             "height": number(item.get("height"), name + ".height", True),
             "fill": color(item.get("fill", "#f7f7f7"), name + ".fill"),
             "stroke": color(item.get("stroke", "#555555"), name + ".stroke"),
             "evidence": evidence(item, name)}
        if g["x"] < 0 or g["y"] < 0 or g["x"] + g["width"] > width or g["y"] + g["height"] > height:
            raise SpecError(f"{name} extends outside canvas")
        g["text_layout"] = (fitted(g["label"], g["width"] - 12, min(g["height"], font_size * 3.6), item, name)
                            if g["label"] else None)
        groups.append(g)

    for index, item in enumerate(raw.get("nodes", [])):
        name = f"nodes[{index}]"
        if not isinstance(item, dict):
            raise SpecError(f"{name} must be an object")
        shape = item.get("shape", "rounded")
        if shape not in {"rounded", "rect", "ellipse", "diamond"}:
            raise SpecError(f"{name}.shape is unsupported")
        n = {"id": unique(item, name), "label": text(item.get("label"), name + ".label"),
             "x": number(item.get("x"), name + ".x"), "y": number(item.get("y"), name + ".y"),
             "width": number(item.get("width"), name + ".width", True),
             "height": number(item.get("height"), name + ".height", True),
             "shape": shape, "fill": color(item.get("fill", "#ffffff"), name + ".fill"),
             "stroke": color(item.get("stroke", "#222222"), name + ".stroke"),
             "evidence": evidence(item, name, True)}
        if n["x"] < 0 or n["y"] < 0 or n["x"] + n["width"] > width or n["y"] + n["height"] > height:
            raise SpecError(f"{name} extends outside canvas")
        n["text_layout"] = fitted(n["label"], n["width"], n["height"], item, name, shape)
        nodes.append(n)
    if not nodes:
        raise SpecError("at least one source-evidenced node is required")
    node_map = {n["id"]: n for n in nodes}

    for index, item in enumerate(raw.get("edges", [])):
        name = f"edges[{index}]"
        if not isinstance(item, dict):
            raise SpecError(f"{name} must be an object")
        kind = item.get("kind", "directed")
        if kind not in KINDS:
            raise SpecError(f"{name}.kind must be one of {sorted(KINDS)}")
        source, target = item.get("source"), item.get("target")
        if source not in node_map or target not in node_map:
            raise SpecError(f"{name} has a missing source/target node")
        source_port, target_port = item.get("source_port", "auto"), item.get("target_port", "auto")
        if source_port not in PORTS or target_port not in PORTS:
            raise SpecError(f"{name} ports must be auto/north/south/east/west")
        e = {"id": unique(item, name), "source": source, "target": target, "kind": kind,
             "label": text(item.get("label", ""), name + ".label", True),
             "stroke": color(item.get("stroke", "#222222"), name + ".stroke"),
             "source_port": source_port, "target_port": target_port,
             "evidence": evidence(item, name, True)}
        sn, tn = node_map[source], node_map[target]
        points, via = item.get("points"), item.get("via")
        if points is not None and via is not None:
            raise SpecError(f"{name} cannot combine full points with via")
        try:
            if points is not None:
                parsed = coordinates(points, name + ".points", width, height, 2)
                if any(math.dist(parsed[pidx], parsed[pidx + 1]) < 1e-7 for pidx in range(len(parsed) - 1)):
                    raise SpecError(f"{name}.points contains a zero-length segment")
                if not on_boundary(sn, parsed[0], sn["shape"]) or not on_boundary(tn, parsed[-1], tn["shape"]):
                    raise SpecError(f"{name}.points must start/end on actual source/target shape boundaries")
                e["points"] = parsed
            else:
                parsed_via = coordinates(via, name + ".via", width, height) if via is not None else []
                if routing == "orthogonal" or parsed_via:
                    e["points"] = orthogonal_route(sn, tn, sn["shape"], tn["shape"], nodes,
                                                   width, height, source_port, target_port, parsed_via)
                else:
                    sc, tc = ((sn["x"] + sn["width"] / 2, sn["y"] + sn["height"] / 2),
                              (tn["x"] + tn["width"] / 2, tn["y"] + tn["height"] / 2))
                    start = port_point(sn, source_port, sn["shape"]) if source_port != "auto" else shape_boundary(sn, tc, sn["shape"])
                    end = port_point(tn, target_port, tn["shape"]) if target_port != "auto" else shape_boundary(tn, sc, tn["shape"])
                    e["points"] = [start, end]
        except LayoutError as exc:
            raise SpecError(f"{name}: {exc}")
        edges.append(e)

    for index, item in enumerate(raw.get("legend", [])):
        name = f"legend[{index}]"
        if not isinstance(item, dict):
            raise SpecError(f"{name} must be an object")
        kind = item.get("kind", "node")
        if kind not in KINDS | {"node"}:
            raise SpecError(f"{name}.kind is unsupported")
        legend.append({"label": text(item.get("label"), name + ".label"), "kind": kind,
                       "color": color(item.get("color", "#222222"), name + ".color"),
                       "evidence": evidence(item, name)})
    footnotes = raw.get("footnotes", [])
    if not isinstance(footnotes, list) or any(not isinstance(v, str) for v in footnotes):
        raise SpecError("footnotes must be an array of strings")
    return {"width": width, "height": height, "font_size": font_size, "min_font_size": min_font_size,
            "font_family": font_family, "title": title, "metadata": metadata, "routing": routing,
            "groups": groups, "nodes": nodes, "edges": edges, "legend": legend, "footnotes": footnotes}


def endpoint_shape(points, kind, stroke):
    """Use explicit vector endpoints so renderers without SVG marker support preserve semantics."""
    if kind in {"association", "node"}:
        return ""
    tip = points[-1]
    previous = next((point for point in reversed(points[:-1]) if point != tip), None)
    if previous is None:
        raise SpecError("connector needs a non-zero final segment")
    dx, dy = tip[0] - previous[0], tip[1] - previous[1]
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    if kind == "inhibition":
        a, b = (tip[0] + px * 6, tip[1] + py * 6), (tip[0] - px * 6, tip[1] - py * 6)
        return (f'<line data-endpoint="bar" x1="{fmt(a[0])}" y1="{fmt(a[1])}" '
                f'x2="{fmt(b[0])}" y2="{fmt(b[1])}" stroke="{stroke}" stroke-width="2.5"/>')
    base = (tip[0] - ux * 10, tip[1] - uy * 10)
    a, b = (base[0] + px * 4, base[1] + py * 4), (base[0] - px * 4, base[1] - py * 4)
    coords = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in (tip, a, b))
    return f'<polygon data-endpoint="arrow" points="{coords}" fill="{stroke}" stroke="none"/>'


def multiline_text(lines, x, start_y, font_size, family, extra="", line_height=1.2):
    result = [f'<text x="{fmt(x)}" y="{fmt(start_y)}" font-family="{html.escape(family, quote=True)}" font-size="{fmt(font_size)}"{extra}>']
    for index, line in enumerate(lines):
        result.append(f'<tspan x="{fmt(x)}" dy="{fmt(0 if index == 0 else font_size * line_height)}">{html.escape(line)}</tspan>')
    result.append('</text>')
    return result


def annotation_metrics(spec):
    fs, usable = spec["font_size"], spec["width"] - 90
    legend_rows = []
    for item in spec["legend"]:
        size = fs * .8
        lines = wrap_text(item["label"], usable, size)
        legend_rows.append((item, lines, max(24, len(lines) * size * 1.2 + 6)))
    note_rows = []
    for note in spec["footnotes"]:
        size = fs * .75
        lines = wrap_text(note, spec["width"] - 40, size)
        note_rows.append((lines, max(20, len(lines) * size * 1.2 + 5)))
    legend_height = (fs + 12 + sum(row[2] for row in legend_rows)) if legend_rows else 0
    notes_height = sum(row[1] for row in note_rows)
    top = spec["height"] - 10 - notes_height - legend_height
    return top, legend_rows, note_rows


def build(spec, warnings):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{fmt(spec["width"])}" height="{fmt(spec["height"])}" viewBox="0 0 {fmt(spec["width"])} {fmt(spec["height"])}" role="img">',
           f'<title>{html.escape(spec["title"])}</title>',
           '<metadata id="provenance-json">' + html.escape(json.dumps(spec["metadata"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))) + '</metadata>',
           '<rect id="background" x="0" y="0" width="100%" height="100%" fill="#ffffff"/>',
           '<g id="layer-groups">']
    fs, family = spec["font_size"], spec["font_family"]
    for g in spec["groups"]:
        evidence_attribute = f' data-evidence="{html.escape(g["evidence"], quote=True)}"' if g["evidence"] else ' data-decorative="true"'
        out.append(f'<g id="group-{g["id"]}" data-x="{fmt(g["x"])}" data-y="{fmt(g["y"])}" data-width="{fmt(g["width"])}" data-height="{fmt(g["height"])}"{evidence_attribute}>')
        out.append(f'<rect x="{fmt(g["x"])}" y="{fmt(g["y"])}" width="{fmt(g["width"])}" height="{fmt(g["height"])}" rx="8" fill="{g["fill"]}" stroke="{g["stroke"]}"/>')
        if g["text_layout"]:
            layout = g["text_layout"]
            out.extend(multiline_text(layout["lines"], g["x"] + 10, g["y"] + 6 + layout["font_size"],
                                      layout["font_size"], family, ' font-weight="bold"'))
            if layout["shrunk"]:
                warnings.append(f'group {g["id"]}: label font reduced to {layout["font_size"]:g}')
        out.append('</g>')
    out.extend(['</g>', '<g id="layer-edges">'])
    node_map = {node["id"]: node for node in spec["nodes"]}
    for e in spec["edges"]:
        points = ' '.join(f'{fmt(x)},{fmt(y)}' for x, y in e["points"])
        dash = ' stroke-dasharray="7 5"' if e["kind"] == "uncertain" else None
        data_points = html.escape(json.dumps(e["points"], separators=(",", ":")), quote=True)
        out.append(f'<g id="edge-{e["id"]}" data-source="{e["source"]}" data-target="{e["target"]}" data-source-port="{e["source_port"]}" data-target-port="{e["target_port"]}" data-relation="{e["kind"]}" data-points="{data_points}" data-evidence="{html.escape(e["evidence"], quote=True)}">')
        out.append(f'<polyline points="{points}" fill="none" stroke="{e["stroke"]}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"{dash or ""}/>')
        out.append(endpoint_shape(e["points"], e["kind"], e["stroke"]))
        if e["label"]:
            x, y, segment_length = edge_label_position(e["points"])
            label_size = fs * .8
            label_width = text_width(e["label"], label_size)
            if label_width > max(80, segment_length - 8):
                warnings.append(f'edge {e["id"]}: label exceeds longest segment; add a bend or shorten label')
            out.append(f'<rect x="{fmt(x - label_width / 2 - 2)}" y="{fmt(y - label_size * .86)}" width="{fmt(label_width + 4)}" height="{fmt(label_size * 1.12)}" fill="#ffffff" stroke="none"/>')
            out.append(f'<text x="{fmt(x)}" y="{fmt(y)}" text-anchor="middle" font-family="{html.escape(family, quote=True)}" font-size="{fmt(label_size)}" fill="{e["stroke"]}">{html.escape(e["label"])}</text>')
        for other in spec["nodes"]:
            if other["id"] in {e["source"], e["target"]}:
                continue
            rect = (other["x"], other["y"], other["x"] + other["width"], other["y"] + other["height"])
            if any(segment_hits_rectangle(e["points"][idx], e["points"][idx + 1], rect) for idx in range(len(e["points"]) - 1)):
                warnings.append(f'edge {e["id"]}: explicit route crosses unrelated node {other["id"]}')
        out.append('</g>')
    crossings = crossing_count([edge["points"] for edge in spec["edges"]])
    if crossings:
        warnings.append(f'{crossings} proper edge crossing(s); adjust ports/via or canvas layout')
    overlaps = rectangle_overlap_count(spec["nodes"])
    if overlaps:
        warnings.append(f'{overlaps} node bounding-box overlap(s); adjust node geometry or canvas layout')
    out.extend(['</g>', '<g id="layer-nodes">'])
    for n in spec["nodes"]:
        out.append(f'<g id="node-{n["id"]}" data-x="{fmt(n["x"])}" data-y="{fmt(n["y"])}" data-width="{fmt(n["width"])}" data-height="{fmt(n["height"])}" data-evidence="{html.escape(n["evidence"], quote=True)}">')
        common = f'fill="{n["fill"]}" stroke="{n["stroke"]}" stroke-width="1.5"'
        if n["shape"] == "ellipse":
            out.append(f'<ellipse cx="{fmt(n["x"] + n["width"] / 2)}" cy="{fmt(n["y"] + n["height"] / 2)}" rx="{fmt(n["width"] / 2)}" ry="{fmt(n["height"] / 2)}" {common}/>')
        elif n["shape"] == "diamond":
            pts = [(n["x"] + n["width"] / 2, n["y"]), (n["x"] + n["width"], n["y"] + n["height"] / 2),
                   (n["x"] + n["width"] / 2, n["y"] + n["height"]), (n["x"], n["y"] + n["height"] / 2)]
            out.append(f'<polygon points="{" ".join(f"{fmt(x)},{fmt(y)}" for x,y in pts)}" {common}/>')
        else:
            rx = 10 if n["shape"] == "rounded" else 0
            out.append(f'<rect x="{fmt(n["x"])}" y="{fmt(n["y"])}" width="{fmt(n["width"])}" height="{fmt(n["height"])}" rx="{rx}" {common}/>')
        layout = n["text_layout"]
        if layout["shrunk"]:
            warnings.append(f'node {n["id"]}: label font reduced to {layout["font_size"]:g}')
        start_y = n["y"] + n["height"] / 2 - layout["height"] / 2 + layout["font_size"]
        out.extend(multiline_text(layout["lines"], n["x"] + n["width"] / 2, start_y,
                                  layout["font_size"], family, ' text-anchor="middle" fill="#111111" data-text-fit="estimated"'))
        out.append('</g>')
    out.extend(['</g>', '<g id="layer-annotations">'])
    top, legend_rows, note_rows = annotation_metrics(spec)
    if top < 8:
        warnings.append('legend/footnotes extend above canvas; enlarge canvas or reduce annotations')
    for node in spec["nodes"]:
        if node["y"] + node["height"] > top and (legend_rows or note_rows):
            warnings.append(f'node {node["id"]}: bounding box overlaps reserved annotation region')
    legend_y = top
    if legend_rows:
        out.append(f'<text x="20" y="{fmt(legend_y + fs * .85)}" font-family="{html.escape(family, quote=True)}" font-size="{fmt(fs * .85)}" font-weight="bold">Legend</text>')
        legend_y += fs + 12
        for item, lines, row_height in legend_rows:
            baseline = legend_y + fs * .8
            if item["kind"] == "node":
                out.append(f'<rect x="22" y="{fmt(baseline - 12)}" width="28" height="16" fill="#ffffff" stroke="{item["color"]}"/>')
            else:
                dash = ' stroke-dasharray="7 5"' if item["kind"] == "uncertain" else ""
                out.append(f'<line x1="22" y1="{fmt(baseline - 5)}" x2="58" y2="{fmt(baseline - 5)}" stroke="{item["color"]}" stroke-width="2"{dash}/>')
                out.append(endpoint_shape([(22, baseline - 5), (58, baseline - 5)], item["kind"], item["color"]))
            evidence_extra = (' data-evidence="' + html.escape(item["evidence"], quote=True) + '"'
                              if item["evidence"] else ' data-decorative="true"')
            out.extend(multiline_text(lines, 70, baseline, fs * .8, family, evidence_extra))
            legend_y += row_height
    foot_y = spec["height"] - 10 - sum(row[1] for row in note_rows)
    for lines, row_height in note_rows:
        out.extend(multiline_text(lines, 20, foot_y + fs * .75, fs * .75, family, ' fill="#444444"'))
        foot_y += row_height
    out.extend(['</g>', '</svg>', ''])
    return '\n'.join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--strict", action="store_true", help="return 2 after writing SVG if layout warnings remain")
    args = parser.parse_args()
    try:
        raw = json.loads(args.spec.read_text(encoding="utf-8"))
        spec = parse_spec(raw)
        warnings = []
        svg = build(spec, warnings)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(svg, encoding="utf-8", newline="\n")
        for warning in warnings:
            print("WARNING:", warning, file=sys.stderr)
        print(json.dumps({"status": "warning" if warnings else "ok", "output": str(args.output),
                          "nodes": len(spec["nodes"]), "edges": len(spec["edges"]),
                          "routing": spec["routing"], "warnings": warnings}, ensure_ascii=False))
        return 2 if args.strict and warnings else 0
    except (OSError, json.JSONDecodeError, SpecError, LayoutError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
