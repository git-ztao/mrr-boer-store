#!/usr/bin/env python3
"""Build a deterministic editable biological pathway SVG with semantic checks."""
import argparse
import hashlib
import html
import json
import math
import re
import sys
from pathlib import Path

ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
COLOR_RE = re.compile(r"^(#[0-9A-Fa-f]{3,8}|[A-Za-z]+|none)$")
ENTITY_TYPES = {"gene", "protein", "complex", "family", "cell_type", "small_molecule", "other"}
COMPARTMENTS = {"extracellular", "membrane", "cytoplasm", "nucleus", "other"}
DIRECTED = {"activation", "inhibition", "phosphorylation", "ubiquitination", "modification", "recruitment", "transport"}
RELATIONS = DIRECTED | {"binding", "unknown"}
DIRECTIONS = {"source_to_target", "undirected", "unknown"}
SHAPES = {"auto", "rounded", "rect", "ellipse", "diamond", "hexagon"}


class PathwayError(ValueError):
    pass


def number(value, name, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PathwayError(f"{name} must be numeric")
    result = float(value)
    if not math.isfinite(result) or (positive and result <= 0):
        raise PathwayError(f"{name} must be finite" + (" and > 0" if positive else ""))
    return result


def text(value, name, empty=False):
    if not isinstance(value, str) or (not empty and not value.strip()):
        raise PathwayError(f"{name} must be a non-empty string")
    return value


def ident(value, name):
    text(value, name)
    if not ID_RE.fullmatch(value):
        raise PathwayError(f"{name} contains invalid characters")
    return value


def color(value, name):
    text(value, name)
    if not COLOR_RE.fullmatch(value):
        raise PathwayError(f"{name} is not a supported SVG color")
    return value


def fmt(value):
    return f"{value:.4f}".rstrip("0").rstrip(".")


def esc(value):
    return html.escape(str(value), quote=True)


def evidence(item, name):
    result = item.get("evidence")
    if not isinstance(result, list) or not result or any(not isinstance(v, str) or not v.strip() for v in result):
        raise PathwayError(f"{name}.evidence must be a non-empty string array")
    return " | ".join(result)


def wrap_label(label, width, font_size):
    capacity = max(1.0, (width - 12) / (font_size * 0.58))
    lines = []
    for source_line in label.split("\n"):
        line, units = "", 0.0
        for char in source_line:
            weight = 1.7 if ord(char) > 255 else (0.55 if char == " " else 1.0)
            if line and units + weight > capacity:
                lines.append(line)
                line, units = char, weight
            else:
                line += char
                units += weight
        lines.append(line)
    return lines


def boundary(node, toward):
    cx, cy = node["x"] + node["width"] / 2, node["y"] + node["height"] / 2
    dx, dy = toward[0] - cx, toward[1] - cy
    if dx == 0 and dy == 0:
        return cx, cy
    scale = min(node["width"] / 2 / abs(dx) if dx else float("inf"),
                node["height"] / 2 / abs(dy) if dy else float("inf"))
    return cx + dx * scale, cy + dy * scale


def parse(raw):
    if not isinstance(raw, dict):
        raise PathwayError("specification root must be an object")
    width, height = number(raw.get("width"), "width", True), number(raw.get("height"), "height", True)
    if width > 20000 or height > 20000:
        raise PathwayError("canvas exceeds 20000 units")
    font_size = number(raw.get("font_size", 17), "font_size", True)
    family = text(raw.get("font_family", "Arial, Helvetica, sans-serif"), "font_family")
    title = text(raw.get("title", ""), "title", True)
    metadata = raw.get("metadata", {})
    if not isinstance(metadata, dict):
        raise PathwayError("metadata must be an object")
    used = set()

    def unique(item, name):
        value = ident(item.get("id"), name + ".id")
        if value in used:
            raise PathwayError(f"duplicate id {value}")
        used.add(value)
        return value

    compartments = []
    for index, item in enumerate(raw.get("compartments", [])):
        name = f"compartments[{index}]"
        if not isinstance(item, dict):
            raise PathwayError(f"{name} must be an object")
        kind = item.get("kind", "other")
        if kind not in COMPARTMENTS:
            raise PathwayError(f"{name}.kind is unsupported")
        c = {"id": unique(item, name), "label": text(item.get("label"), name + ".label"), "kind": kind,
             "x": number(item.get("x"), name + ".x"), "y": number(item.get("y"), name + ".y"),
             "width": number(item.get("width"), name + ".width", True),
             "height": number(item.get("height"), name + ".height", True),
             "fill": color(item.get("fill", "#f7f7f7"), name + ".fill"),
             "stroke": color(item.get("stroke", "#555555"), name + ".stroke"), "evidence": evidence(item, name)}
        if c["x"] < 0 or c["y"] < 0 or c["x"] + c["width"] > width or c["y"] + c["height"] > height:
            raise PathwayError(f"{name} extends outside canvas")
        compartments.append(c)
    compartment_map = {c["id"]: c for c in compartments}

    nodes = []
    for index, item in enumerate(raw.get("nodes", [])):
        name = f"nodes[{index}]"
        if not isinstance(item, dict):
            raise PathwayError(f"{name} must be an object")
        entity_type = item.get("entity_type")
        if entity_type not in ENTITY_TYPES:
            raise PathwayError(f"{name}.entity_type is unsupported")
        shape = item.get("shape", "auto")
        if shape not in SHAPES:
            raise PathwayError(f"{name}.shape is unsupported")
        location = item.get("location", "inside")
        if location not in {"inside", "membrane"}:
            raise PathwayError(f"{name}.location must be inside or membrane")
        compartment = item.get("compartment")
        if compartment not in compartment_map:
            raise PathwayError(f"{name}.compartment does not exist")
        n = {"id": unique(item, name), "label": text(item.get("label"), name + ".label"),
             "entity_type": entity_type, "compartment": compartment, "location": location,
             "x": number(item.get("x"), name + ".x"), "y": number(item.get("y"), name + ".y"),
             "width": number(item.get("width"), name + ".width", True),
             "height": number(item.get("height"), name + ".height", True), "shape": shape,
             "fill": color(item.get("fill", "#ffffff"), name + ".fill"),
             "stroke": color(item.get("stroke", "#222222"), name + ".stroke"), "evidence": evidence(item, name),
             "external_id": item.get("external_id"), "aliases": item.get("aliases", [])}
        if n["external_id"] is not None and not isinstance(n["external_id"], str):
            raise PathwayError(f"{name}.external_id must be a string or null")
        if not isinstance(n["aliases"], list) or any(not isinstance(v, str) for v in n["aliases"]):
            raise PathwayError(f"{name}.aliases must be a string array")
        if n["x"] < 0 or n["y"] < 0 or n["x"] + n["width"] > width or n["y"] + n["height"] > height:
            raise PathwayError(f"{name} extends outside canvas")
        c = compartment_map[compartment]
        if location == "inside":
            inside = (n["x"] >= c["x"] and n["y"] >= c["y"] and
                      n["x"] + n["width"] <= c["x"] + c["width"] and
                      n["y"] + n["height"] <= c["y"] + c["height"])
            if not inside:
                raise PathwayError(f"{name} is not fully inside compartment {compartment}")
        else:
            cx, cy = n["x"] + n["width"] / 2, n["y"] + n["height"] / 2
            if c["kind"] != "membrane" or not (c["x"] <= cx <= c["x"] + c["width"] and c["y"] <= cy <= c["y"] + c["height"]):
                raise PathwayError(f"{name} membrane center must lie in a membrane compartment")
        nodes.append(n)
    if not nodes:
        raise PathwayError("at least one evidenced biological node is required")
    node_map = {n["id"]: n for n in nodes}

    edges = []
    for index, item in enumerate(raw.get("edges", [])):
        name = f"edges[{index}]"
        if not isinstance(item, dict):
            raise PathwayError(f"{name} must be an object")
        relation = item.get("relation")
        if relation not in RELATIONS:
            raise PathwayError(f"{name}.relation is unsupported")
        default_direction = "undirected" if relation == "binding" else ("unknown" if relation == "unknown" else "source_to_target")
        direction = item.get("direction", default_direction)
        if direction not in DIRECTIONS:
            raise PathwayError(f"{name}.direction is unsupported")
        if relation in DIRECTED and direction != "source_to_target":
            raise PathwayError(f"{name} directed biological relation requires source_to_target")
        if relation == "binding" and direction != "undirected":
            raise PathwayError(f"{name} binding must be undirected in this builder")
        source, target = item.get("source"), item.get("target")
        if source not in node_map or target not in node_map:
            raise PathwayError(f"{name} has missing source/target")
        label = item.get("label", "")
        if not isinstance(label, str):
            raise PathwayError(f"{name}.label must be a string")
        if relation == "unknown" and not label.strip():
            raise PathwayError(f"{name} unknown relation must be explicitly labeled")
        uncertain = item.get("uncertain", False)
        if not isinstance(uncertain, bool):
            raise PathwayError(f"{name}.uncertain must be boolean")
        strength = item.get("evidence_strength")
        if strength is not None and not isinstance(strength, str):
            raise PathwayError(f"{name}.evidence_strength must be a string or null")
        e = {"id": unique(item, name), "source": source, "target": target, "relation": relation,
             "direction": direction, "label": label, "uncertain": uncertain, "evidence_strength": strength,
             "stroke": color(item.get("stroke", "#222222"), name + ".stroke"), "evidence": evidence(item, name)}
        points = item.get("points")
        if points is not None:
            if not isinstance(points, list) or len(points) < 2:
                raise PathwayError(f"{name}.points needs at least two pairs")
            e["points"] = []
            for pidx, point in enumerate(points):
                if not isinstance(point, list) or len(point) != 2:
                    raise PathwayError(f"{name}.points[{pidx}] must be [x,y]")
                x, y = number(point[0], name + ".x"), number(point[1], name + ".y")
                if not (0 <= x <= width and 0 <= y <= height):
                    raise PathwayError(f"{name}.points[{pidx}] outside canvas")
                e["points"].append((x, y))
        else:
            sn, tn = node_map[source], node_map[target]
            sc = (sn["x"] + sn["width"] / 2, sn["y"] + sn["height"] / 2)
            tc = (tn["x"] + tn["width"] / 2, tn["y"] + tn["height"] / 2)
            e["points"] = [boundary(sn, tc), boundary(tn, sc)]
        edges.append(e)

    encodings = []
    for index, item in enumerate(raw.get("encodings", [])):
        name = f"encodings[{index}]"
        if not isinstance(item, dict):
            raise PathwayError(f"{name} must be an object")
        attribute = item.get("attribute")
        if attribute not in {"fill", "size", "stroke_width", "shape", "group"}:
            raise PathwayError(f"{name}.attribute is unsupported")
        source_ids = item.get("source_ids")
        if not isinstance(source_ids, list) or not source_ids or any(not isinstance(v, str) or not v for v in source_ids):
            raise PathwayError(f"{name}.source_ids must be non-empty")
        encodings.append({"attribute": attribute, "label": text(item.get("label"), name + ".label"),
                          "color": color(item.get("color", "#777777"), name + ".color"),
                          "source_ids": source_ids, "locator": text(item.get("locator"), name + ".locator")})
    footnotes = raw.get("footnotes", [])
    if not isinstance(footnotes, list) or any(not isinstance(v, str) for v in footnotes):
        raise PathwayError("footnotes must be a string array")
    return {"width": width, "height": height, "font_size": font_size, "font_family": family,
            "title": title, "metadata": metadata, "compartments": compartments, "nodes": nodes,
            "edges": edges, "encodings": encodings, "footnotes": footnotes}


def auto_shape(node):
    if node["shape"] != "auto":
        return node["shape"]
    return {"gene": "rect", "protein": "rounded", "complex": "hexagon", "family": "rect",
            "cell_type": "rounded", "small_molecule": "diamond", "other": "ellipse"}[node["entity_type"]]


def endpoint_shape(points, relation, direction, stroke):
    """Draw explicit vector arrow/bar endpoints for renderer-independent semantics."""
    if relation == "binding" or direction != "source_to_target":
        return ""
    tip = points[-1]
    previous = None
    for point in reversed(points[:-1]):
        if point != tip:
            previous = point
            break
    if previous is None:
        raise PathwayError("connector needs a non-zero final segment")
    dx, dy = tip[0] - previous[0], tip[1] - previous[1]
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    if relation == "inhibition":
        a = (tip[0] + px * 6, tip[1] + py * 6)
        b = (tip[0] - px * 6, tip[1] - py * 6)
        return (f'<line data-endpoint="bar" x1="{fmt(a[0])}" y1="{fmt(a[1])}" '
                f'x2="{fmt(b[0])}" y2="{fmt(b[1])}" stroke="{stroke}" stroke-width="2.5"/>')
    base = (tip[0] - ux * 10, tip[1] - uy * 10)
    a = (base[0] + px * 4, base[1] + py * 4)
    b = (base[0] - px * 4, base[1] - py * 4)
    coords = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in (tip, a, b))
    return f'<polygon data-endpoint="arrow" points="{coords}" fill="{stroke}" stroke="none"/>'


def build(spec):
    relation_types = sorted({(e["relation"], e["direction"], e["stroke"]) for e in spec["edges"]})
    relation_legend = []
    for relation, direction, stroke in relation_types:
        relation_legend.append({"label": relation + (" (unknown direction)" if direction == "unknown" else ""),
                                "relation": relation, "direction": direction, "color": stroke})
    fs, family = spec["font_size"], spec["font_family"]
    metadata = dict(spec["metadata"])
    metadata["encodings"] = spec["encodings"]
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{fmt(spec["width"])}" height="{fmt(spec["height"])}" viewBox="0 0 {fmt(spec["width"])} {fmt(spec["height"])}">',
           f'<title>{esc(spec["title"])}</title>', f'<metadata id="pathway-provenance">{esc(json.dumps(metadata, ensure_ascii=False, sort_keys=True, separators=(",", ":")))}</metadata>',
           '<g id="layer-compartments">']
    for c in spec["compartments"]:
        out.append(f'<g id="compartment-{c["id"]}" data-compartment-kind="{c["kind"]}" data-x="{fmt(c["x"])}" data-y="{fmt(c["y"])}" data-width="{fmt(c["width"])}" data-height="{fmt(c["height"])}" data-evidence="{esc(c["evidence"])}">')
        out.append(f'<rect x="{fmt(c["x"])}" y="{fmt(c["y"])}" width="{fmt(c["width"])}" height="{fmt(c["height"])}" rx="6" fill="{c["fill"]}" stroke="{c["stroke"]}" stroke-width="1.5"/>')
        out.append(f'<text x="{fmt(c["x"] + 9)}" y="{fmt(c["y"] + fs + 5)}" font-family="{esc(family)}" font-size="{fmt(fs)}" font-weight="bold">{esc(c["label"])}</text></g>')
    out.extend(['</g>', '<g id="layer-edges">'])
    for e in spec["edges"]:
        dash = ' stroke-dasharray="3 4"' if e["relation"] == "unknown" else (' stroke-dasharray="7 5"' if e["relation"] == "transport" or e["uncertain"] else "")
        points = ' '.join(f'{fmt(x)},{fmt(y)}' for x, y in e["points"])
        out.append(f'<g id="edge-{e["id"]}" data-source="{e["source"]}" data-target="{e["target"]}" data-relation="{e["relation"]}" data-direction="{e["direction"]}" data-uncertain="{str(e["uncertain"]).lower()}" data-evidence-strength="{esc(e["evidence_strength"] or "")}" data-evidence="{esc(e["evidence"])}">')
        out.append(f'<polyline points="{points}" fill="none" stroke="{e["stroke"]}" stroke-width="2"{dash}/>')
        out.append(endpoint_shape(e["points"], e["relation"], e["direction"], e["stroke"]))
        label = e["label"] or (e["relation"] if e["relation"] in {"phosphorylation", "ubiquitination", "modification", "recruitment", "transport", "unknown"} else "")
        if label:
            x, y = e["points"][len(e["points"]) // 2]
            out.append(f'<text x="{fmt(x + 5)}" y="{fmt(y - 7)}" font-family="{esc(family)}" font-size="{fmt(fs * 0.78)}" fill="{e["stroke"]}">{esc(label)}</text>')
        out.append('</g>')
    out.extend(['</g>', '<g id="layer-nodes">'])
    warnings = []
    for n in spec["nodes"]:
        aliases = json.dumps(n["aliases"], ensure_ascii=False, separators=(",", ":"))
        out.append(f'<g id="node-{n["id"]}" data-entity-type="{n["entity_type"]}" data-compartment="{n["compartment"]}" data-location="{n["location"]}" data-x="{fmt(n["x"])}" data-y="{fmt(n["y"])}" data-width="{fmt(n["width"])}" data-height="{fmt(n["height"])}" data-external-id="{esc(n["external_id"] or "")}" data-aliases="{esc(aliases)}" data-evidence="{esc(n["evidence"])}">')
        shape, common = auto_shape(n), f'fill="{n["fill"]}" stroke="{n["stroke"]}" stroke-width="1.5"'
        x, y, w, h = n["x"], n["y"], n["width"], n["height"]
        if shape == "ellipse":
            out.append(f'<ellipse cx="{fmt(x + w / 2)}" cy="{fmt(y + h / 2)}" rx="{fmt(w / 2)}" ry="{fmt(h / 2)}" {common}/>')
        elif shape == "diamond":
            pts = [(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h), (x, y + h / 2)]
            out.append(f'<polygon points="{" ".join(f"{fmt(a)},{fmt(b)}" for a,b in pts)}" {common}/>')
        elif shape == "hexagon":
            pts = [(x + w * .2, y), (x + w * .8, y), (x + w, y + h / 2), (x + w * .8, y + h), (x + w * .2, y + h), (x, y + h / 2)]
            out.append(f'<polygon points="{" ".join(f"{fmt(a)},{fmt(b)}" for a,b in pts)}" {common}/>')
        else:
            out.append(f'<rect x="{fmt(x)}" y="{fmt(y)}" width="{fmt(w)}" height="{fmt(h)}" rx="{10 if shape == "rounded" else 0}" {common}/>')
        lines = wrap_label(n["label"], w, fs)
        if len(lines) * fs * 1.15 > h - 6:
            warnings.append(f'node {n["id"]}: label may overflow')
        start_y = y + h / 2 - (len(lines) - 1) * fs * .58 + fs * .35
        out.append(f'<text x="{fmt(x + w / 2)}" y="{fmt(start_y)}" text-anchor="middle" font-family="{esc(family)}" font-size="{fmt(fs)}" fill="#111111">')
        for i, line in enumerate(lines):
            out.append(f'<tspan x="{fmt(x + w / 2)}" dy="{fmt(0 if i == 0 else fs * 1.15)}">{esc(line)}</tspan>')
        out.extend(['</text>', '</g>'])
    out.extend(['</g>', '<g id="layer-legend" font-family="' + esc(family) + f'" font-size="{fmt(fs * .78)}">'])
    legend_top = spec["height"] - 30 - 20 * len(spec["footnotes"]) - 23 * (len(relation_legend) + len(spec["encodings"]))
    ly = legend_top
    out.append(f'<text x="20" y="{fmt(ly)}" font-weight="bold">Legend</text>')
    ly += 23
    for index, item in enumerate(relation_legend):
        dash = ' stroke-dasharray="3 4"' if item["relation"] == "unknown" else (' stroke-dasharray="7 5"' if item["relation"] == "transport" else "")
        out.append(f'<g id="legend-relation-{index}" data-relation="{item["relation"]}" data-direction="{item["direction"]}"><line x1="22" y1="{fmt(ly - 5)}" x2="60" y2="{fmt(ly - 5)}" stroke="{item["color"]}" stroke-width="2"{dash}/>{endpoint_shape([(22, ly - 5), (60, ly - 5)], item["relation"], item["direction"], item["color"])}<text x="72" y="{fmt(ly)}">{esc(item["label"])}</text></g>')
        ly += 23
    for index, item in enumerate(spec["encodings"]):
        out.append(f'<g id="legend-encoding-{index}" data-encoding-attribute="{item["attribute"]}" data-evidence="{esc(" | ".join(item["source_ids"]) + " | " + item["locator"])}"><rect x="22" y="{fmt(ly - 13)}" width="18" height="15" fill="{item["color"]}" stroke="#444444"/><text x="52" y="{fmt(ly)}">{esc(item["attribute"] + ": " + item["label"])}</text></g>')
        ly += 23
    out.extend(['</g>', '<g id="layer-footnotes" font-family="' + esc(family) + f'" font-size="{fmt(fs * .72)}" fill="#444444">'])
    fy = spec["height"] - 10 - (len(spec["footnotes"]) - 1) * 20
    for note in spec["footnotes"]:
        out.append(f'<text x="20" y="{fmt(fy)}">{esc(note)}</text>')
        fy += 20
    out.extend(['</g>', '</svg>', ''])
    if legend_top < 30:
        warnings.append("legend may overlap or extend beyond intended region")
    return '\n'.join(out), warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        raw = json.loads(args.spec.read_text(encoding="utf-8"))
        spec = parse(raw)
        svg, warnings = build(spec)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(svg, encoding="utf-8", newline="\n")
        for warning in warnings:
            print("WARNING:", warning, file=sys.stderr)
        print(json.dumps({"status": "ok", "output": str(args.output), "nodes": len(spec["nodes"]),
                          "edges": len(spec["edges"]), "compartments": len(spec["compartments"]),
                          "warnings": warnings}, ensure_ascii=False))
    except (OSError, json.JSONDecodeError, PathwayError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
