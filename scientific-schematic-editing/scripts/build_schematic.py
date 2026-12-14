#!/usr/bin/env python3
"""Build a deterministic, source-annotated, editable schematic SVG (stdlib only)."""
import argparse
import html
import json
import math
import re
import sys
from pathlib import Path

ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
COLOR_RE = re.compile(r"^(#[0-9A-Fa-f]{3,8}|[A-Za-z]+|none)$")
DIRECTED = {"directed", "causal", "sequence"}
KINDS = DIRECTED | {"inhibition", "association", "uncertain"}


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


def label_lines(label, width, font_size):
    # Conservative character-width estimate; rendered output still requires inspection.
    capacity = max(1.0, (width - 12) / (font_size * 0.58))
    result = []
    for original in label.split("\n"):
        line = ""
        units = 0.0
        for char in original:
            weight = 1.7 if ord(char) > 255 else (0.55 if char == " " else 1.0)
            if line and units + weight > capacity:
                result.append(line)
                line, units = char, weight
            else:
                line += char
                units += weight
        result.append(line)
    return result or [""]


def boundary(node, toward):
    cx = node["x"] + node["width"] / 2
    cy = node["y"] + node["height"] / 2
    dx, dy = toward[0] - cx, toward[1] - cy
    if dx == 0 and dy == 0:
        return cx, cy
    rx, ry = node["width"] / 2, node["height"] / 2
    scale = min(rx / abs(dx) if dx else float("inf"),
                ry / abs(dy) if dy else float("inf"))
    return cx + dx * scale, cy + dy * scale


def parse_spec(raw):
    if not isinstance(raw, dict):
        raise SpecError("specification root must be an object")
    width = number(raw.get("width"), "width", True)
    height = number(raw.get("height"), "height", True)
    if width > 20000 or height > 20000:
        raise SpecError("canvas exceeds 20000 units")
    font_size = number(raw.get("font_size", 18), "font_size", True)
    font_family = text(raw.get("font_family", "Arial, Helvetica, sans-serif"), "font_family")
    title = text(raw.get("title", ""), "title", True)
    metadata = raw.get("metadata", {})
    if not isinstance(metadata, dict):
        raise SpecError("metadata must be an object")
    groups, nodes, edges, legend = [], [], [], []
    used = set()

    def unique(item, name):
        value = identifier(item.get("id"), name + ".id")
        if value in used:
            raise SpecError(f"duplicate id: {value}")
        used.add(value)
        return value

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
        e = {"id": unique(item, name), "source": source, "target": target, "kind": kind,
             "label": text(item.get("label", ""), name + ".label", True),
             "stroke": color(item.get("stroke", "#222222"), name + ".stroke"),
             "evidence": evidence(item, name, True)}
        points = item.get("points")
        if points is not None:
            if not isinstance(points, list) or len(points) < 2:
                raise SpecError(f"{name}.points needs at least two coordinate pairs")
            parsed = []
            for pidx, point in enumerate(points):
                if not isinstance(point, list) or len(point) != 2:
                    raise SpecError(f"{name}.points[{pidx}] must be [x,y]")
                x = number(point[0], f"{name}.points[{pidx}].x")
                y = number(point[1], f"{name}.points[{pidx}].y")
                if not (0 <= x <= width and 0 <= y <= height):
                    raise SpecError(f"{name}.points[{pidx}] is outside canvas")
                parsed.append((x, y))
            e["points"] = parsed
        else:
            sn, tn = node_map[source], node_map[target]
            sc = (sn["x"] + sn["width"] / 2, sn["y"] + sn["height"] / 2)
            tc = (tn["x"] + tn["width"] / 2, tn["y"] + tn["height"] / 2)
            e["points"] = [boundary(sn, tc), boundary(tn, sc)]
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
    return {"width": width, "height": height, "font_size": font_size, "font_family": font_family,
            "title": title, "metadata": metadata, "groups": groups, "nodes": nodes,
            "edges": edges, "legend": legend, "footnotes": footnotes}


def endpoint_shape(points, kind, stroke):
    """Use explicit vector endpoints so renderers without SVG marker support preserve semantics."""
    if kind in {"association", "node"}:
        return ""
    tip = points[-1]
    previous = None
    for point in reversed(points[:-1]):
        if point != tip:
            previous = point
            break
    if previous is None:
        raise SpecError("connector needs a non-zero final segment")
    dx, dy = tip[0] - previous[0], tip[1] - previous[1]
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    if kind == "inhibition":
        a = (tip[0] + px * 6, tip[1] + py * 6)
        b = (tip[0] - px * 6, tip[1] - py * 6)
        return (f'<line data-endpoint="bar" x1="{fmt(a[0])}" y1="{fmt(a[1])}" '
                f'x2="{fmt(b[0])}" y2="{fmt(b[1])}" stroke="{stroke}" stroke-width="2.5"/>')
    base = (tip[0] - ux * 10, tip[1] - uy * 10)
    a = (base[0] + px * 4, base[1] + py * 4)
    b = (base[0] - px * 4, base[1] - py * 4)
    coords = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in (tip, a, b))
    return f'<polygon data-endpoint="arrow" points="{coords}" fill="{stroke}" stroke="none"/>'


def build(spec, warnings):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{fmt(spec["width"])}" height="{fmt(spec["height"])}" viewBox="0 0 {fmt(spec["width"])} {fmt(spec["height"])}" role="img">',
           f'<title>{html.escape(spec["title"])}</title>',
           '<metadata id="provenance-json">' + html.escape(json.dumps(spec["metadata"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))) + '</metadata>',
           '<rect id="background" x="0" y="0" width="100%" height="100%" fill="#ffffff"/>',
           '<g id="layer-groups">']
    fs = spec["font_size"]
    family = spec["font_family"]
    for g in spec["groups"]:
        out.append(f'<g id="group-{g["id"]}" data-evidence="{html.escape(g["evidence"], quote=True)}">')
        out.append(f'<rect x="{fmt(g["x"])}" y="{fmt(g["y"])}" width="{fmt(g["width"])}" height="{fmt(g["height"])}" rx="8" fill="{g["fill"]}" stroke="{g["stroke"]}"/>')
        if g["label"]:
            out.append(f'<text x="{fmt(g["x"] + 10)}" y="{fmt(g["y"] + fs + 6)}" font-family="{html.escape(family, quote=True)}" font-size="{fmt(fs)}" font-weight="bold">{html.escape(g["label"])}</text>')
        out.append('</g>')
    out.extend(['</g>', '<g id="layer-edges">'])
    for e in spec["edges"]:
        points = ' '.join(f'{fmt(x)},{fmt(y)}' for x, y in e["points"])
        dash = ' stroke-dasharray="7 5"' if e["kind"] == "uncertain" else None
        out.append(f'<g id="edge-{e["id"]}" data-source="{e["source"]}" data-target="{e["target"]}" data-relation="{e["kind"]}" data-evidence="{html.escape(e["evidence"], quote=True)}">')
        out.append(f'<polyline points="{points}" fill="none" stroke="{e["stroke"]}" stroke-width="2"{dash or ""}/>')
        out.append(endpoint_shape(e["points"], e["kind"], e["stroke"]))
        if e["label"]:
            x, y = e["points"][len(e["points"]) // 2]
            out.append(f'<text x="{fmt(x + 5)}" y="{fmt(y - 7)}" font-family="{html.escape(family, quote=True)}" font-size="{fmt(fs * 0.8)}" fill="{e["stroke"]}">{html.escape(e["label"])}</text>')
        out.append('</g>')
    out.extend(['</g>', '<g id="layer-nodes">'])
    for n in spec["nodes"]:
        out.append(f'<g id="node-{n["id"]}" data-evidence="{html.escape(n["evidence"], quote=True)}">')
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
        lines = label_lines(n["label"], n["width"], fs)
        if len(lines) * fs * 1.15 > n["height"] - 6:
            warnings.append(f'node {n["id"]}: label may overflow vertically')
        start_y = n["y"] + n["height"] / 2 - (len(lines) - 1) * fs * 0.58 + fs * 0.35
        out.append(f'<text x="{fmt(n["x"] + n["width"] / 2)}" y="{fmt(start_y)}" text-anchor="middle" font-family="{html.escape(family, quote=True)}" font-size="{fmt(fs)}" fill="#111111">')
        for i, line in enumerate(lines):
            dy = 0 if i == 0 else fs * 1.15
            out.append(f'<tspan x="{fmt(n["x"] + n["width"] / 2)}" dy="{fmt(dy)}">{html.escape(line)}</tspan>')
        out.extend(['</text>', '</g>'])
    out.extend(['</g>', '<g id="layer-annotations">'])
    legend_y = spec["height"] - 28 - 28 * len(spec["footnotes"])
    if spec["legend"]:
        out.append(f'<text x="20" y="{fmt(legend_y)}" font-family="{html.escape(family, quote=True)}" font-size="{fmt(fs * 0.85)}" font-weight="bold">Legend</text>')
        legend_y += 24
        for item in spec["legend"]:
            if item["kind"] == "node":
                out.append(f'<rect x="22" y="{fmt(legend_y - 12)}" width="28" height="16" fill="#ffffff" stroke="{item["color"]}"/>')
            else:
                dash = ' stroke-dasharray="7 5"' if item["kind"] == "uncertain" else ""
                out.append(f'<line x1="22" y1="{fmt(legend_y - 5)}" x2="58" y2="{fmt(legend_y - 5)}" stroke="{item["color"]}" stroke-width="2"{dash}/>')
                out.append(endpoint_shape([(22, legend_y - 5), (58, legend_y - 5)], item["kind"], item["color"]))
            out.append(f'<text x="70" y="{fmt(legend_y)}" font-family="{html.escape(family, quote=True)}" font-size="{fmt(fs * 0.8)}" data-evidence="{html.escape(item["evidence"], quote=True)}">{html.escape(item["label"])}</text>')
            legend_y += 24
    foot_y = spec["height"] - 10 - (len(spec["footnotes"]) - 1) * 22
    for note in spec["footnotes"]:
        out.append(f'<text x="20" y="{fmt(foot_y)}" font-family="{html.escape(family, quote=True)}" font-size="{fmt(fs * 0.75)}" fill="#444444">{html.escape(note)}</text>')
        foot_y += 22
    out.extend(['</g>', '</svg>', ''])
    return '\n'.join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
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
        print(json.dumps({"status": "ok", "output": str(args.output), "nodes": len(spec["nodes"]),
                          "edges": len(spec["edges"]), "warnings": warnings}, ensure_ascii=False))
    except (OSError, json.JSONDecodeError, SpecError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
