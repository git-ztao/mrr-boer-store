#!/usr/bin/env python3
"""Build a deterministic editable biological pathway SVG with semantic checks."""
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
ENTITY_TYPES = {"gene", "protein", "complex", "family", "cell_type", "small_molecule", "other"}
COMPARTMENTS = {"extracellular", "membrane", "cytoplasm", "nucleus", "other"}
DIRECTED = {"activation", "inhibition", "phosphorylation", "ubiquitination", "modification", "recruitment", "transport"}
RELATIONS = DIRECTED | {"binding", "unknown"}
DIRECTIONS = {"source_to_target", "undirected", "unknown"}
SHAPES = {"auto", "rounded", "rect", "ellipse", "diamond", "hexagon"}
PORTS = {"auto", "north", "south", "east", "west"}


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


def coordinates(value, name, width, height, minimum=1):
    if not isinstance(value, list) or len(value) < minimum:
        raise PathwayError(f"{name} needs at least {minimum} coordinate pair(s)")
    result = []
    for index, point in enumerate(value):
        if not isinstance(point, list) or len(point) != 2:
            raise PathwayError(f"{name}[{index}] must be [x,y]")
        x, y = number(point[0], name + ".x"), number(point[1], name + ".y")
        if not (0 <= x <= width and 0 <= y <= height):
            raise PathwayError(f"{name}[{index}] outside canvas")
        result.append((x, y))
    return result


def auto_shape(node):
    if node["shape"] != "auto":
        return node["shape"]
    return {"gene": "rect", "protein": "rounded", "complex": "hexagon", "family": "rect",
            "cell_type": "rounded", "small_molecule": "diamond", "other": "ellipse"}[node["entity_type"]]


def parse(raw):
    if not isinstance(raw, dict):
        raise PathwayError("specification root must be an object")
    width, height = number(raw.get("width"), "width", True), number(raw.get("height"), "height", True)
    if width > 20000 or height > 20000:
        raise PathwayError("canvas exceeds 20000 units")
    font_size = number(raw.get("font_size", 17), "font_size", True)
    min_font_size = number(raw.get("min_font_size", max(8, font_size * .65)), "min_font_size", True)
    if min_font_size > font_size:
        raise PathwayError("min_font_size cannot exceed font_size")
    text_fit = raw.get("text_fit", "shrink")
    if text_fit not in {"shrink", "error"}:
        raise PathwayError("text_fit must be shrink or error")
    routing = raw.get("routing", "orthogonal")
    if routing not in {"orthogonal", "straight"}:
        raise PathwayError("routing must be orthogonal or straight")
    family = text(raw.get("font_family", "Arial, Helvetica, sans-serif"), "font_family")
    title = text(raw.get("title", ""), "title", True)
    metadata = raw.get("metadata", {})
    if not isinstance(metadata, dict):
        raise PathwayError("metadata must be an object")
    try:
        json.dumps(metadata, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError) as exc:
        raise PathwayError(f"metadata must be JSON serializable: {exc}")
    used = set()

    def unique(item, name):
        value = ident(item.get("id"), name + ".id")
        if value in used:
            raise PathwayError(f"duplicate id {value}")
        used.add(value)
        return value

    def fitted(label, box_width, box_height, item, name, shape="rect"):
        local_minimum = number(item.get("min_font_size", min_font_size), name + ".min_font_size", True)
        local_fit = item.get("text_fit", text_fit)
        if local_fit not in {"shrink", "error"}:
            raise PathwayError(f"{name}.text_fit must be shrink or error")
        inner_width = box_width * (.72 if shape == "diamond" else (.86 if shape == "ellipse" else 1.0))
        try:
            return fit_text(label, inner_width, box_height, font_size, local_minimum,
                            allow_shrink=local_fit == "shrink")
        except LayoutError as exc:
            raise PathwayError(f"{name}: {exc}")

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
        c["text_layout"] = fitted(c["label"], c["width"] - 12, min(c["height"], font_size * 3.6), item, name)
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
        n["render_shape"] = auto_shape(n)
        n["text_layout"] = fitted(n["label"], n["width"], n["height"], item, name, n["render_shape"])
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
        crosses_compartment = item.get("crosses_compartment", False)
        if not isinstance(crosses_compartment, bool):
            raise PathwayError(f"{name}.crosses_compartment must be boolean")
        if crosses_compartment and relation != "transport":
            raise PathwayError(f"{name}.crosses_compartment is only valid for transport")
        if crosses_compartment and node_map[source]["compartment"] == node_map[target]["compartment"]:
            raise PathwayError(f"{name} cross-compartment transport needs different source/target compartments")
        strength = item.get("evidence_strength")
        if strength is not None and not isinstance(strength, str):
            raise PathwayError(f"{name}.evidence_strength must be a string or null")
        source_port, target_port = item.get("source_port", "auto"), item.get("target_port", "auto")
        if source_port not in PORTS or target_port not in PORTS:
            raise PathwayError(f"{name} ports must be auto/north/south/east/west")
        e = {"id": unique(item, name), "source": source, "target": target, "relation": relation,
             "direction": direction, "label": label, "uncertain": uncertain, "evidence_strength": strength,
             "crosses_compartment": crosses_compartment, "source_port": source_port, "target_port": target_port,
             "stroke": color(item.get("stroke", "#222222"), name + ".stroke"), "evidence": evidence(item, name)}
        sn, tn = node_map[source], node_map[target]
        points, via = item.get("points"), item.get("via")
        if points is not None and via is not None:
            raise PathwayError(f"{name} cannot combine full points with via")
        try:
            if points is not None:
                parsed = coordinates(points, name + ".points", width, height, 2)
                if any(math.dist(parsed[pidx], parsed[pidx + 1]) < 1e-7 for pidx in range(len(parsed) - 1)):
                    raise PathwayError(f"{name}.points contains a zero-length segment")
                if not on_boundary(sn, parsed[0], sn["render_shape"]) or not on_boundary(tn, parsed[-1], tn["render_shape"]):
                    raise PathwayError(f"{name}.points must start/end on actual source/target shape boundaries")
                e["points"] = parsed
            else:
                parsed_via = coordinates(via, name + ".via", width, height) if via is not None else []
                if routing == "orthogonal" or parsed_via:
                    e["points"] = orthogonal_route(sn, tn, sn["render_shape"], tn["render_shape"], nodes,
                                                   width, height, source_port, target_port, parsed_via)
                else:
                    sc = (sn["x"] + sn["width"] / 2, sn["y"] + sn["height"] / 2)
                    tc = (tn["x"] + tn["width"] / 2, tn["y"] + tn["height"] / 2)
                    start = port_point(sn, source_port, sn["render_shape"]) if source_port != "auto" else shape_boundary(sn, tc, sn["render_shape"])
                    end = port_point(tn, target_port, tn["render_shape"]) if target_port != "auto" else shape_boundary(tn, sc, tn["render_shape"])
                    e["points"] = [start, end]
        except LayoutError as exc:
            raise PathwayError(f"{name}: {exc}")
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
    return {"width": width, "height": height, "font_size": font_size, "min_font_size": min_font_size,
            "font_family": family, "title": title, "metadata": metadata, "routing": routing,
            "compartments": compartments, "nodes": nodes, "edges": edges, "encodings": encodings,
            "footnotes": footnotes}


def endpoint_shape(points, relation, direction, stroke):
    """Draw explicit vector arrow/bar endpoints for renderer-independent semantics."""
    if relation == "binding" or direction != "source_to_target":
        return ""
    tip = points[-1]
    previous = next((point for point in reversed(points[:-1]) if point != tip), None)
    if previous is None:
        raise PathwayError("connector needs a non-zero final segment")
    dx, dy = tip[0] - previous[0], tip[1] - previous[1]
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    if relation == "inhibition":
        a, b = (tip[0] + px * 6, tip[1] + py * 6), (tip[0] - px * 6, tip[1] - py * 6)
        return (f'<line data-endpoint="bar" x1="{fmt(a[0])}" y1="{fmt(a[1])}" '
                f'x2="{fmt(b[0])}" y2="{fmt(b[1])}" stroke="{stroke}" stroke-width="2.5"/>')
    base = (tip[0] - ux * 10, tip[1] - uy * 10)
    a, b = (base[0] + px * 4, base[1] + py * 4), (base[0] - px * 4, base[1] - py * 4)
    coords = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in (tip, a, b))
    return f'<polygon data-endpoint="arrow" points="{coords}" fill="{stroke}" stroke="none"/>'


def multiline_text(lines, x, start_y, font_size, family, extra="", line_height=1.2):
    result = [f'<text x="{fmt(x)}" y="{fmt(start_y)}" font-family="{esc(family)}" font-size="{fmt(font_size)}"{extra}>']
    for index, line in enumerate(lines):
        result.append(f'<tspan x="{fmt(x)}" dy="{fmt(0 if index == 0 else font_size * line_height)}">{esc(line)}</tspan>')
    result.append('</text>')
    return result


def annotation_metrics(spec, relation_legend):
    fs, usable = spec["font_size"], spec["width"] - 92
    rows = []
    for item in relation_legend:
        lines = wrap_text(item["label"], usable, fs * .78)
        rows.append(("relation", item, lines, max(23, len(lines) * fs * .78 * 1.2 + 6)))
    for item in spec["encodings"]:
        lines = wrap_text(item["attribute"] + ": " + item["label"], usable - 20, fs * .78)
        rows.append(("encoding", item, lines, max(23, len(lines) * fs * .78 * 1.2 + 6)))
    notes = []
    for note in spec["footnotes"]:
        lines = wrap_text(note, spec["width"] - 40, fs * .72)
        notes.append((lines, max(20, len(lines) * fs * .72 * 1.2 + 5)))
    legend_height = fs + 12 + sum(row[3] for row in rows)
    notes_height = sum(row[1] for row in notes)
    return spec["height"] - 10 - notes_height - legend_height, rows, notes


def build(spec):
    relation_types = sorted({(e["relation"], e["direction"], e["stroke"], e["uncertain"]) for e in spec["edges"]})
    relation_legend = []
    for relation, direction, stroke, uncertain in relation_types:
        label = relation + (" (unknown direction)" if direction == "unknown" else "") + (" (uncertain)" if uncertain else "")
        relation_legend.append({"label": label, "relation": relation, "direction": direction,
                                "uncertain": uncertain, "color": stroke})
    fs, family = spec["font_size"], spec["font_family"]
    metadata = dict(spec["metadata"])
    metadata["encodings"] = spec["encodings"]
    warnings = []
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{fmt(spec["width"])}" height="{fmt(spec["height"])}" viewBox="0 0 {fmt(spec["width"])} {fmt(spec["height"])}" role="img">',
           f'<title>{esc(spec["title"])}</title>', f'<metadata id="pathway-provenance">{esc(json.dumps(metadata, ensure_ascii=False, sort_keys=True, separators=(",", ":")))}</metadata>',
           '<g id="layer-compartments">']
    for c in spec["compartments"]:
        out.append(f'<g id="compartment-{c["id"]}" data-compartment-kind="{c["kind"]}" data-x="{fmt(c["x"])}" data-y="{fmt(c["y"])}" data-width="{fmt(c["width"])}" data-height="{fmt(c["height"])}" data-evidence="{esc(c["evidence"])}">')
        out.append(f'<rect x="{fmt(c["x"])}" y="{fmt(c["y"])}" width="{fmt(c["width"])}" height="{fmt(c["height"])}" rx="6" fill="{c["fill"]}" stroke="{c["stroke"]}" stroke-width="1.5"/>')
        layout = c["text_layout"]
        out.extend(multiline_text(layout["lines"], c["x"] + 9, c["y"] + 5 + layout["font_size"],
                                  layout["font_size"], family, ' font-weight="bold"'))
        if layout["shrunk"]:
            warnings.append(f'compartment {c["id"]}: label font reduced to {layout["font_size"]:g}')
        out.append('</g>')
    out.extend(['</g>', '<g id="layer-edges">'])
    for e in spec["edges"]:
        dash = ' stroke-dasharray="3 4"' if e["relation"] == "unknown" else (' stroke-dasharray="7 5"' if e["relation"] == "transport" or e["uncertain"] else "")
        points = ' '.join(f'{fmt(x)},{fmt(y)}' for x, y in e["points"])
        data_points = esc(json.dumps(e["points"], separators=(",", ":")))
        out.append(f'<g id="edge-{e["id"]}" data-source="{e["source"]}" data-target="{e["target"]}" data-source-port="{e["source_port"]}" data-target-port="{e["target_port"]}" data-relation="{e["relation"]}" data-direction="{e["direction"]}" data-uncertain="{str(e["uncertain"]).lower()}" data-crosses-compartment="{str(e["crosses_compartment"]).lower()}" data-points="{data_points}" data-evidence-strength="{esc(e["evidence_strength"] or "")}" data-evidence="{esc(e["evidence"])}">')
        out.append(f'<polyline points="{points}" fill="none" stroke="{e["stroke"]}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"{dash}/>')
        out.append(endpoint_shape(e["points"], e["relation"], e["direction"], e["stroke"]))
        label = e["label"] or (e["relation"] if e["relation"] in {"phosphorylation", "ubiquitination", "modification", "recruitment", "transport", "unknown"} else "")
        if label:
            x, y, segment_length = edge_label_position(e["points"])
            label_size = fs * .78
            label_width = text_width(label, label_size)
            if label_width > max(80, segment_length - 8):
                warnings.append(f'edge {e["id"]}: label exceeds longest segment; add a bend or shorten label')
            out.append(f'<rect x="{fmt(x - label_width / 2 - 2)}" y="{fmt(y - label_size * .86)}" width="{fmt(label_width + 4)}" height="{fmt(label_size * 1.12)}" fill="#ffffff" stroke="none"/>')
            out.append(f'<text x="{fmt(x)}" y="{fmt(y)}" text-anchor="middle" font-family="{esc(family)}" font-size="{fmt(label_size)}" fill="{e["stroke"]}">{esc(label)}</text>')
        for other in spec["nodes"]:
            if other["id"] in {e["source"], e["target"]}:
                continue
            rect = (other["x"], other["y"], other["x"] + other["width"], other["y"] + other["height"])
            if any(segment_hits_rectangle(e["points"][idx], e["points"][idx + 1], rect) for idx in range(len(e["points"]) - 1)):
                warnings.append(f'edge {e["id"]}: route crosses unrelated node {other["id"]}')
        out.append('</g>')
    crossings = crossing_count([edge["points"] for edge in spec["edges"]])
    if crossings:
        warnings.append(f'{crossings} proper edge crossing(s); adjust ports/via or canvas layout')
    overlaps = rectangle_overlap_count(spec["nodes"])
    if overlaps:
        warnings.append(f'{overlaps} node bounding-box overlap(s); adjust node geometry or canvas layout')
    out.extend(['</g>', '<g id="layer-nodes">'])
    for n in spec["nodes"]:
        aliases = json.dumps(n["aliases"], ensure_ascii=False, separators=(",", ":"))
        out.append(f'<g id="node-{n["id"]}" data-entity-type="{n["entity_type"]}" data-compartment="{n["compartment"]}" data-location="{n["location"]}" data-x="{fmt(n["x"])}" data-y="{fmt(n["y"])}" data-width="{fmt(n["width"])}" data-height="{fmt(n["height"])}" data-external-id="{esc(n["external_id"] or "")}" data-aliases="{esc(aliases)}" data-evidence="{esc(n["evidence"])}">')
        shape, common = n["render_shape"], f'fill="{n["fill"]}" stroke="{n["stroke"]}" stroke-width="1.5"'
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
        layout = n["text_layout"]
        if layout["shrunk"]:
            warnings.append(f'node {n["id"]}: label font reduced to {layout["font_size"]:g}')
        start_y = y + h / 2 - layout["height"] / 2 + layout["font_size"]
        out.extend(multiline_text(layout["lines"], x + w / 2, start_y, layout["font_size"], family,
                                  ' text-anchor="middle" fill="#111111" data-text-fit="estimated"'))
        out.append('</g>')
    out.extend(['</g>', '<g id="layer-legend" font-family="' + esc(family) + f'" font-size="{fmt(fs * .78)}">'])
    legend_top, legend_rows, note_rows = annotation_metrics(spec, relation_legend)
    if legend_top < 8:
        warnings.append("legend/footnotes extend above canvas; enlarge canvas or reduce annotations")
    for node in spec["nodes"]:
        if node["y"] + node["height"] > legend_top:
            warnings.append(f'node {node["id"]}: bounding box overlaps reserved annotation region')
    ly = legend_top
    out.append(f'<text x="20" y="{fmt(ly + fs * .78)}" font-weight="bold">Legend</text>')
    ly += fs + 12
    relation_index = encoding_index = 0
    for row_kind, item, lines, row_height in legend_rows:
        baseline = ly + fs * .78
        if row_kind == "relation":
            dash = ' stroke-dasharray="3 4"' if item["relation"] == "unknown" else (' stroke-dasharray="7 5"' if item["relation"] == "transport" or item["uncertain"] else "")
            out.append(f'<g id="legend-relation-{relation_index}" data-relation="{item["relation"]}" data-direction="{item["direction"]}" data-uncertain="{str(item["uncertain"]).lower()}"><line x1="22" y1="{fmt(baseline - 5)}" x2="60" y2="{fmt(baseline - 5)}" stroke="{item["color"]}" stroke-width="2"{dash}/>{endpoint_shape([(22, baseline - 5), (60, baseline - 5)], item["relation"], item["direction"], item["color"])}</g>')
            out.extend(multiline_text(lines, 72, baseline, fs * .78, family))
            relation_index += 1
        else:
            out.append(f'<g id="legend-encoding-{encoding_index}" data-encoding-attribute="{item["attribute"]}" data-evidence="{esc(" | ".join(item["source_ids"]) + " | " + item["locator"])}"><rect x="22" y="{fmt(baseline - 13)}" width="18" height="15" fill="{item["color"]}" stroke="#444444"/></g>')
            out.extend(multiline_text(lines, 52, baseline, fs * .78, family))
            encoding_index += 1
        ly += row_height
    out.extend(['</g>', '<g id="layer-footnotes" font-family="' + esc(family) + f'" font-size="{fmt(fs * .72)}" fill="#444444">'])
    fy = spec["height"] - 10 - sum(row[1] for row in note_rows)
    for lines, row_height in note_rows:
        out.extend(multiline_text(lines, 20, fy + fs * .72, fs * .72, family))
        fy += row_height
    out.extend(['</g>', '</svg>', ''])
    return '\n'.join(out), warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--strict", action="store_true", help="return 2 after writing SVG if layout warnings remain")
    args = parser.parse_args()
    try:
        raw = json.loads(args.spec.read_text(encoding="utf-8"))
        spec = parse(raw)
        svg, warnings = build(spec)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(svg, encoding="utf-8", newline="\n")
        for warning in warnings:
            print("WARNING:", warning, file=sys.stderr)
        print(json.dumps({"status": "warning" if warnings else "ok", "output": str(args.output),
                          "nodes": len(spec["nodes"]), "edges": len(spec["edges"]),
                          "compartments": len(spec["compartments"]), "routing": spec["routing"],
                          "warnings": warnings}, ensure_ascii=False))
        return 2 if args.strict and warnings else 0
    except (OSError, json.JSONDecodeError, PathwayError, LayoutError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
