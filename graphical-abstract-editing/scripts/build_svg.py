#!/usr/bin/env python3
"""Build deterministic editable SVG with fitted text, routed relations and linked legends."""
from __future__ import annotations

import argparse
import base64
import hashlib
import heapq
import html
import json
import math
import mimetypes
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

from validate_abstract import _load_strict, validate

PADDING = 9.0


def esc(value):
    return html.escape(str(value), quote=True)


def n(value, default):
    return (float(value) if isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) else float(default))


def fmt(value):
    value = float(value)
    return str(int(value)) if value.is_integer() else f"{value:.2f}".rstrip("0").rstrip(".")


def char_weight(char):
    if char.isspace():
        return 0.32
    if unicodedata.east_asian_width(char) in {"W", "F"}:
        return 1.0
    if char.isupper():
        return 0.66
    if char.isdigit():
        return 0.58
    return 0.54


def text_width(value, size):
    return sum(char_weight(char) for char in str(value)) * float(size) * 1.06


def split_token(token, width, size):
    lines, current = [], ""
    for char in token:
        candidate = current + char
        if current and text_width(candidate, size) > width:
            lines.append(current)
            current = char
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def wrap_text(value, width, size):
    """Wrap whitespace, CJK and long tokens without silently clipping."""
    if width <= 0:
        return [str(value)]
    output = []
    for source in str(value).splitlines() or [""]:
        tokens = re.findall(r"\s+|[^\s]+", source)
        lines, current = [], ""
        for token in tokens:
            if token.isspace():
                candidate = current + " " if current else ""
            elif text_width(token, size) > width:
                if current:
                    lines.append(current.rstrip())
                    current = ""
                pieces = split_token(token, width, size)
                lines.extend(pieces[:-1])
                current = pieces[-1] if pieces else ""
                continue
            else:
                candidate = current + token
            if current and text_width(candidate, size) > width:
                lines.append(current.rstrip())
                current = "" if token.isspace() else token
            else:
                current = candidate
        if current or not lines:
            lines.append(current.rstrip())
        output.extend(lines)
    return output or [""]


def fit_text(value, width, height, base=15, minimum=9, line_height=1.2):
    size = float(base)
    while size >= minimum - 1e-9:
        lines = wrap_text(value, width, size)
        if len(lines) * size * line_height <= height + 1e-9:
            return lines, size
        size -= 0.5
    raise ValueError(f"text cannot fit {width:.1f} x {height:.1f} at minimum {minimum}px: {str(value)[:100]!r}")


def text(x, y, value=None, cls="label", anchor="start", lines=None, size=None, element_id=None, fill=None):
    if lines is None:
        lines = wrap_text(value, 10**9, size or 15)
    id_attr = f' id="{esc(element_id)}"' if element_id else ""
    size_attr = f' font-size="{fmt(size)}" data-font-size="{fmt(size)}"' if size is not None else ""
    fill = fill or ("#263746" if "small" in cls.split() else "#15212b")
    weight = "bold" if {"title", "message"}.intersection(cls.split()) else "normal"
    effects = ";paint-order:stroke;stroke:#fff;stroke-width:4;stroke-linejoin:round" if "edge-label" in cls.split() else ""
    style_attr = f' style="fill:{esc(fill)}{effects}"'
    out = [f'<text{id_attr} x="{fmt(x)}" y="{fmt(y)}" class="{cls}" text-anchor="{anchor}" font-family="sans-serif" font-weight="{weight}"{size_attr}{style_attr}>']
    for index, line in enumerate(lines):
        dy = "0" if index == 0 else fmt((size or 15) * 1.2)
        out.append(f'<tspan x="{fmt(x)}" dy="{dy}">{esc(line)}</tspan>')
    return "".join(out) + "</text>"


def overlap(a, b, gap=0):
    return (a[0] < b[0] + b[2] + gap and a[0] + a[2] + gap > b[0]
            and a[1] < b[1] + b[3] + gap and a[1] + a[3] + gap > b[1])


def layout(model, width, height):
    panels = sorted(model.get("panels", []), key=lambda p: p.get("order", 0))
    panel_boxes = {}
    for index, panel in enumerate(panels):
        default = (30 + index * (width - 60) / max(1, len(panels)), 165,
                   (width - 90) / max(1, len(panels)), height - 275)
        box = tuple(n(panel.get(key), default[i]) for i, key in enumerate(("x", "y", "width", "height")))
        panel_boxes[panel["id"]] = box
    entities = {}
    for panel_id, panel_box in panel_boxes.items():
        items = [e for e in model.get("entities", []) if e.get("panel_id") == panel_id]
        px, py, pw, ph = panel_box
        columns = 2 if pw >= 280 else 1
        gap = 12.0
        default_w = (pw - 20 - gap * (columns - 1)) / columns
        for index, entity in enumerate(items):
            ew, eh = n(entity.get("width"), default_w), n(entity.get("height"), 78)
            ex = n(entity.get("x"), px + 10 + (index % columns) * (default_w + gap))
            ey = n(entity.get("y"), py + 108 + (index // columns) * (eh + 12))
            if ey + eh > py + ph - 8:
                raise ValueError(f"automatic entity layout overflows panel {panel_id!r}; set geometry or reduce content")
            entities[entity["id"]] = (ex, ey, ew, eh, panel_id)
    return panel_boxes, entities


def endpoint(owner, other, entities):
    x, y, w, h, _ = entities[owner]
    ox, oy, ow, oh, _ = entities[other]
    dx, dy = ox + ow / 2 - x - w / 2, oy + oh / 2 - y - h / 2
    if abs(dx) >= abs(dy):
        return (x + w if dx >= 0 else x, y + h / 2)
    return (x + w / 2, y + h if dy >= 0 else y)


def strictly_inside(point, rect):
    x, y = point
    rx, ry, rw, rh = rect[:4]
    return rx < x < rx + rw and ry < y < ry + rh


def segment_blocked(a, b, rect, margin=7):
    x, y, w, h = rect[:4]
    left, right, top, bottom = x - margin, x + w + margin, y - margin, y + h + margin
    x1, y1 = a
    x2, y2 = b
    if abs(y1 - y2) < 1e-9:
        if top < y1 < bottom:
            lo, hi = sorted((x1, x2))
            return max(lo, left) < min(hi, right)
        return False
    if abs(x1 - x2) < 1e-9:
        if left < x1 < right:
            lo, hi = sorted((y1, y2))
            return max(lo, top) < min(hi, bottom)
        return False
    for index in range(101):
        t = index / 100
        px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        if left < px < right and top < py < bottom:
            return True
    return False


def collinear(a, b, c):
    return ((abs(a[0] - b[0]) < 1e-9 and abs(b[0] - c[0]) < 1e-9)
            or (abs(a[1] - b[1]) < 1e-9 and abs(b[1] - c[1]) < 1e-9))


def simplify(points):
    if len(points) < 3:
        return points
    result = [points[0]]
    for index in range(1, len(points) - 1):
        if not collinear(result[-1], points[index], points[index + 1]):
            result.append(points[index])
    result.append(points[-1])
    return result


def route(start, end, owners, entities, width, height, waypoints=None):
    if waypoints is not None:
        points = simplify([start] + [(n(p["x"], 0), n(p["y"], 0)) for p in waypoints] + [end])
        obstacles = [box for key, box in entities.items() if key not in owners]
        for a, b in zip(points, points[1:]):
            if any(segment_blocked(a, b, box, 0) for box in obstacles):
                raise ValueError(f"explicit relation route intersects an unrelated entity: {a} -> {b}")
        return points
    if start == end:
        x, y = start
        return [start, (min(width - 8, x + 50), max(8, y - 50)), (max(8, x - 50), max(8, y - 50)), end]
    obstacles = [box for key, box in entities.items() if key not in owners]
    if not any(segment_blocked(start, end, box, 0) for box in obstacles):
        if abs(start[0] - end[0]) < 1e-9 or abs(start[1] - end[1]) < 1e-9:
            return [start, end]
    xs = {max(8.0, min(width - 8, v)) for v in (start[0], end[0], 8.0, width - 8)}
    ys = {max(8.0, min(height - 8, v)) for v in (start[1], end[1], 8.0, height - 8)}
    for box in entities.values():
        x, y, w, h = box[:4]
        xs.update(float(v) for v in (x - 12, x + w + 12) if 8 <= v <= width - 8)
        ys.update(float(v) for v in (y - 12, y + h + 12) if 8 <= v <= height - 8)
    xs, ys = sorted(xs), sorted(ys)
    vertices = {(x, y): [] for x in xs for y in ys
                if not any(strictly_inside((x, y), box) for box in obstacles)}
    for y in ys:
        row = sorted((x, y) for x in xs if (x, y) in vertices)
        for a, b in zip(row, row[1:]):
            if not any(segment_blocked(a, b, box) for box in obstacles):
                vertices[a].append(b); vertices[b].append(a)
    for x in xs:
        column = sorted((x, y) for y in ys if (x, y) in vertices)
        for a, b in zip(column, column[1:]):
            if not any(segment_blocked(a, b, box) for box in obstacles):
                vertices[a].append(b); vertices[b].append(a)
    if start not in vertices or end not in vertices:
        raise ValueError("relation endpoint is inside an obstacle or outside the routing grid")
    queue = [(0.0, 0.0, 0, start[0], start[1], -1)]
    best = {(start, -1): 0.0}
    previous, goal = {}, None
    while queue:
        cost, distance, bends, x, y, direction = heapq.heappop(queue)
        state = ((x, y), direction)
        if cost > best.get(state, float("inf")) + 1e-9:
            continue
        if (x, y) == end:
            goal = state
            break
        for nxt in sorted(vertices.get((x, y), [])):
            nd = 0 if abs(nxt[0] - x) > 1e-9 else 1
            step = abs(nxt[0] - x) + abs(nxt[1] - y)
            new_bends = bends + (1 if direction >= 0 and nd != direction else 0)
            new_distance = distance + step
            new_cost = new_distance + new_bends * 35
            new_state = (nxt, nd)
            if new_cost + 1e-9 < best.get(new_state, float("inf")):
                best[new_state] = new_cost
                previous[new_state] = state
                heapq.heappush(queue, (new_cost, new_distance, new_bends, nxt[0], nxt[1], nd))
    if goal is None:
        raise ValueError(f"no obstacle-free relation route between {start} and {end}; set geometry/waypoints")
    points = [goal[0]]
    while goal in previous:
        goal = previous[goal]
        points.append(goal[0])
    return simplify(list(reversed(points)))


def path_d(points):
    return "M " + " L ".join(f"{fmt(x)} {fmt(y)}" for x, y in points)


def label_position(points):
    segments = [(math.hypot(b[0] - a[0], b[1] - a[1]), a, b) for a, b in zip(points, points[1:])]
    if not segments:
        return points[0]
    _, a, b = max(segments, key=lambda item: (item[0], -item[1][1], -item[1][0]))
    x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    return (x + 12, y) if abs(a[0] - b[0]) < 1e-9 else (x, y - 45)


def legend_entry(model, entity):
    link = entity.get("encoding")
    if not link:
        return None, None
    encoding = next(e for e in model.get("encodings", []) if e["id"] == link["encoding_id"])
    legend = next(l for l in model.get("legends", []) if l["id"] == encoding["legend_id"])
    entry = next(e for e in legend.get("entries", []) if e.get("value") == link.get("value"))
    return encoding, entry


def contrast(color):
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(color)):
        return "#15212b"
    red, green, blue = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    return "#ffffff" if luminance < 0.45 else "#15212b"


def entity_shape(x, y, w, h, entry, entity_id):
    entry = entry or {}
    fill = entry.get("color", "#ffffff")
    dash = entry.get("dash", "none")
    common = f'fill="{esc(fill)}" stroke="#28738a" stroke-width="1.5" stroke-dasharray="{esc(dash)}"'
    shape = entry.get("shape", "rect")
    if shape == "ellipse":
        return f'<ellipse cx="{fmt(x+w/2)}" cy="{fmt(y+h/2)}" rx="{fmt(w/2)}" ry="{fmt(h/2)}" {common}/>'
    if shape == "diamond":
        points = f"{fmt(x+w/2)},{fmt(y)} {fmt(x+w)},{fmt(y+h/2)} {fmt(x+w/2)},{fmt(y+h)} {fmt(x)},{fmt(y+h/2)}"
        return f'<polygon points="{points}" {common}/>'
    return f'<rect x="{fmt(x)}" y="{fmt(y)}" width="{fmt(w)}" height="{fmt(h)}" rx="8" {common}/>'


def inline_vector_asset(asset):
    """Inline an embedded SVG with namespaced IDs and proportional contain fitting."""
    uri = asset.get("data_uri", "")
    if asset.get("kind") != "vector" or not uri.startswith("data:image/svg+xml;base64,"):
        return None
    root = ET.fromstring(base64.b64decode(uri.split(",", 1)[1]))
    view_box = [float(v) for v in root.get("viewBox", "").replace(",", " ").split()]
    if len(view_box) == 4 and min(view_box[2:]) > 0:
        vx, vy, native_w, native_h = view_box
    else:
        native_w, native_h = float(root.get("width", "1").rstrip("px")), float(root.get("height", "1").rstrip("px"))
        vx = vy = 0.0
    if native_w <= 0 or native_h <= 0:
        raise ValueError(f'asset {asset["id"]}: invalid SVG dimensions')
    x, y = n(asset["x"], 0), n(asset["y"], 0)
    w, h = n(asset["width"], 1), n(asset["height"], 1)
    scale = min(w / native_w, h / native_h)
    tx, ty = x + (w - native_w * scale) / 2 - vx * scale, y + (h - native_h * scale) / 2 - vy * scale
    replacements = {}
    for element in root.iter():
        old = element.get("id")
        if old:
            replacements[old] = f'{asset["id"]}-{old}'
            element.set("id", replacements[old])
    for element in root.iter():
        for key, value in list(element.attrib.items()):
            for old, new in replacements.items():
                value = value.replace(f"url(#{old})", f"url(#{new})")
                if value == f"#{old}":
                    value = f"#{new}"
            element.set(key, value)
    children = "".join(ET.tostring(child, encoding="unicode") for child in list(root))
    return f'<g data-inline-vector="true" transform="matrix({fmt(scale)} 0 0 {fmt(scale)} {fmt(tx)} {fmt(ty)})">{children}</g>'


def build(model):
    errors, warnings = validate(model)
    if errors:
        raise ValueError("invalid model: " + "; ".join(errors))
    canvas = model.get("canvas", {})
    width, height = n(canvas.get("width"), 1400), n(canvas.get("height"), 700)
    panel_boxes, entities = layout(model, width, height)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{fmt(width)}" height="{fmt(height)}" viewBox="0 0 {fmt(width)} {fmt(height)}">',
           f'<title>{esc(canvas.get("title", "Source-bound graphical abstract"))}</title>',
           '<desc>Editable source-bound artwork. Text is fitted, relations are obstacle-routed, and encoding marks share legend entries.</desc>',
           '<style>.title{font:bold 23px sans-serif;fill:#15212b}.message{font:bold 19px sans-serif;fill:#15212b}.label{font:15px sans-serif;fill:#15212b}.small{font:12px sans-serif;fill:#263746}.panel{fill:#f8fafb;stroke:#9aabb6;stroke-width:1.3}.edge{fill:none;stroke:#435b6b;stroke-width:2;stroke-linejoin:round}.inferred{stroke-dasharray:8 5}.uncertain{stroke-dasharray:3 4}.edge-label{paint-order:stroke;stroke:#fff;stroke-width:4;stroke-linejoin:round}</style>',
           '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="#435b6b"/></marker>',
           '<marker id="bar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M8 0 L8 10" stroke="#435b6b" stroke-width="2"/></marker></defs>',
           f'<rect id="background" width="100%" height="100%" fill="{esc(canvas.get("background", "#ffffff"))}"/>',
           '<g id="message">']
    lines, size = fit_text(canvas.get("title", "Graphical abstract"), width - 60, 34, 23, 16)
    out.append(text(30, 25 + size, cls="title", lines=lines, size=size, element_id="canvas-title"))
    message = model.get("message", {})
    lines, size = fit_text(message.get("text", ""), width - 60, 48, 19, 12)
    out.append(text(30, 68, cls="message", lines=lines, size=size, element_id="central-message"))
    qualifiers = "; ".join(q.get("text", "") for q in message.get("qualifiers", []))
    if qualifiers:
        lines, size = fit_text("Conditions: " + qualifiers, width - 60, 34, 12, 9)
        out.append(text(30, 122, cls="small", lines=lines, size=size, element_id="message-qualifiers"))
    out.append('</g><g id="panels">')
    for panel in sorted(model.get("panels", []), key=lambda p: p.get("order", 0)):
        x, y, w, h = panel_boxes[panel["id"]]
        out.append(f'<g id="{esc(panel["id"])}" data-role="{esc(panel["role"])}" data-source-refs="{esc(",".join(panel.get("source_refs", [])))}">')
        out.append(f'<rect class="panel" x="{fmt(x)}" y="{fmt(y)}" width="{fmt(w)}" height="{fmt(h)}" rx="10" fill="#f8fafb" stroke="#9aabb6" stroke-width="1.3"/>')
        title_value = f'{panel.get("order")}. {panel.get("title", panel["role"])}'
        claim = panel.get("claim", "") if panel.get("status", "supported") == "supported" else "Not reported in supplied material"
        fitted = None
        for decrement in range(13):
            title_size, claim_size = 15 - decrement * 0.5, max(9, 12 - decrement * 0.5)
            title_lines = wrap_text(title_value, w - 28, title_size)
            claim_lines = wrap_text(claim, w - 28, claim_size)
            if len(title_lines) * title_size * 1.2 + len(claim_lines) * claim_size * 1.2 + 8 <= 88:
                fitted = title_lines, claim_lines, title_size, claim_size
                break
        if fitted is None:
            raise ValueError(f"panel {panel['id']!r} heading/claim cannot fit; enlarge panel or shorten text")
        title_lines, claim_lines, title_size, claim_size = fitted
        baseline = y + 15 + title_size
        out.append(text(x + 14, baseline, cls="label", lines=title_lines, size=title_size, element_id=f'title-{panel["id"]}'))
        claim_y = baseline + (len(title_lines) - 1) * title_size * 1.2 + 8 + claim_size
        out.append(text(x + 14, claim_y, cls="small", lines=claim_lines, size=claim_size, element_id=f'claim-{panel["id"]}'))
        out.append('</g>')
    out.append('</g><g id="relations">')
    for relation in model.get("relations", []):
        start = endpoint(relation["from"], relation["to"], entities)
        end = endpoint(relation["to"], relation["from"], entities)
        points = route(start, end, {relation["from"], relation["to"]}, entities, width, height, relation.get("waypoints"))
        status = relation.get("status", "confirmed")
        direction = relation.get("direction", "forward")
        marker = "bar" if relation.get("relation_type") == "inhibition" else "arrow"
        marker_end = "" if direction == "none" else f' marker-end="url(#{marker})"'
        marker_start = ' marker-start="url(#arrow)"' if direction == "bidirectional" else ""
        out.append(f'<g id="{esc(relation["id"])}" data-relation-type="{esc(relation.get("relation_type", "other"))}" data-status="{status}" data-routing="{"explicit" if relation.get("waypoints") is not None else "auto"}">')
        dash = ' stroke-dasharray="8 5"' if status == "inferred" else ' stroke-dasharray="3 4"' if status == "uncertain" else ""
        out.append(f'<path class="edge {status}" d="{path_d(points)}" fill="none" stroke="#435b6b" stroke-width="2" stroke-linejoin="round"{dash}{marker_start}{marker_end}/>')
        label = relation.get("label") or relation.get("relation_type", "")
        if status != "confirmed":
            label += f" [{status}]"
        lx, ly = label_position(points)
        lines, size = fit_text(label, min(230, width - 40), 60, 12, 9)
        out.append(text(max(20, min(width - 20, lx)), max(15, min(height - 15, ly)), cls="small edge-label", anchor="middle", lines=lines, size=size, element_id=f'label-{relation["id"]}') + '</g>')
    out.append('</g><g id="entities">')
    for entity in model.get("entities", []):
        x, y, w, h, _ = entities[entity["id"]]
        encoding, entry = legend_entry(model, entity)
        link_attrs = ""
        if encoding:
            link_attrs = f' data-encoding-id="{esc(encoding["id"])}" data-encoding-value="{esc(entity["encoding"]["value"])}"'
        out.append(f'<g id="{esc(entity["id"])}" data-kind="{esc(entity.get("kind", ""))}" data-source-refs="{esc(",".join(entity.get("source_refs", [])))}"{link_attrs}>')
        out.append(entity_shape(x, y, w, h, entry, entity["id"]))
        label_lines = wrap_text(entity.get("label", ""), w - 18, 15)
        kind_lines = wrap_text(entity.get("kind", ""), w - 18, 11)
        fitted = None
        for decrement in range(13):
            ls, ks = 15 - decrement * 0.5, max(9, 11 - decrement * 0.5)
            label_lines, kind_lines = wrap_text(entity.get("label", ""), w - 18, ls), wrap_text(entity.get("kind", ""), w - 18, ks)
            if len(label_lines) * ls * 1.2 + len(kind_lines) * ks * 1.2 + 5 <= h - 18:
                fitted = label_lines, kind_lines, ls, ks
                break
        if fitted is None:
            raise ValueError(f"entity {entity['id']!r} text cannot fit; enlarge it or shorten/split content")
        label_lines, kind_lines, ls, ks = fitted
        fill = contrast((entry or {}).get("color", "#ffffff"))
        out.append(f'<g data-label-contrast="{fill}">')
        baseline = y + 9 + ls
        out.append(text(x + w / 2, baseline, cls="label", anchor="middle", lines=label_lines, size=ls, element_id=f'label-{entity["id"]}', fill=fill))
        kind_y = baseline + (len(label_lines) - 1) * ls * 1.2 + 5 + ks
        out.append(text(x + w / 2, kind_y, cls="small", anchor="middle", lines=kind_lines, size=ks, element_id=f'kind-{entity["id"]}', fill=fill))
        out.append('</g></g>')
    out.append('</g><g id="assets">')
    for asset in model.get("assets", []):
        if not all(k in asset for k in ("x", "y", "width", "height")):
            warnings.append(f'asset {asset.get("id")}: not rendered without explicit x/y/width/height')
            continue
        href = asset.get("data_uri", asset.get("path", ""))
        inline = inline_vector_asset(asset)
        content = inline if inline is not None else f'<image x="{fmt(n(asset["x"], 0))}" y="{fmt(n(asset["y"], 0))}" width="{fmt(n(asset["width"], 1))}" height="{fmt(n(asset["height"], 1))}" href="{esc(href)}" preserveAspectRatio="xMidYMid meet"/>'
        provenance = asset.get("data_mapping") if isinstance(asset.get("data_mapping"), dict) else {}
        provenance_attrs = ""
        if provenance:
            provenance_attrs = (f' data-source-data-sha256="{esc(str(provenance.get("data_sha256", "")))}"'
                                f' data-chart-mapping="{esc(str(provenance.get("mapping_path", "")))}"')
        out.append(f'<g id="{esc(asset["id"])}" data-source-refs="{esc(",".join(asset.get("source_refs", [])))}" data-sha256="{esc(asset.get("sha256", ""))}"{provenance_attrs}>{content}</g>')
    out.append('</g><g id="encodings">')
    for encoding in model.get("encodings", []):
        out.append(f'<g id="{esc(encoding["id"])}" data-channel="{esc(encoding["channel"])}" data-legend-id="{esc(encoding["legend_id"])}"><desc>{esc(json.dumps(encoding, ensure_ascii=False, sort_keys=True))}</desc></g>')
    out.append('</g><g id="legends">')
    legends = model.get("legends", [])
    slot = (width - 60) / max(1, len(legends))
    for index, legend in enumerate(legends):
        entries = legend.get("entries", [])
        x = n(legend.get("x"), 30 + index * slot)
        y = n(legend.get("y"), height - 20 * (len(entries) + 1) - 12)
        legend_width = n(legend.get("width"), slot - 12)
        out.append(f'<g id="{esc(legend["id"])}">')
        heading = legend.get("label", "") + (f' ({legend["unit"]})' if legend.get("unit") else "")
        lines, size = fit_text(heading, legend_width, 22, 12, 9)
        out.append(text(x, y, cls="small", lines=lines, size=size, element_id=f'legend-title-{legend["id"]}'))
        for entry_index, entry in enumerate(entries):
            ey = y + 20 * (entry_index + 1)
            color = entry.get("color", "#ffffff")
            shape = entry.get("shape", "rect")
            if shape == "ellipse":
                out.append(f'<ellipse cx="{fmt(x+9)}" cy="{fmt(ey-4)}" rx="9" ry="6" fill="{esc(color)}" stroke="#435b6b"/>')
            elif shape == "diamond":
                out.append(f'<polygon points="{fmt(x+9)},{fmt(ey-12)} {fmt(x+18)},{fmt(ey-4)} {fmt(x+9)},{fmt(ey+4)} {fmt(x)},{fmt(ey-4)}" fill="{esc(color)}" stroke="#435b6b"/>')
            else:
                out.append(f'<rect x="{fmt(x)}" y="{fmt(ey-11)}" width="18" height="13" fill="{esc(color)}" stroke="#435b6b" stroke-dasharray="{esc(entry.get("dash", "none"))}"/>')
            label = entry.get("label", entry.get("value", ""))
            lines, size = fit_text(label, legend_width - 26, 18, 11, 9)
            out.append(text(x + 26, ey, cls="small", lines=lines, size=size, element_id=f'legend-entry-{legend["id"]}-{entry_index}'))
        out.append('</g>')
    out.append('</g></svg>')
    return "\n".join(out) + "\n", warnings


def embed_assets(model, root):
    for asset in model.get("assets", []):
        path = Path(asset.get("path", ""))
        path = path if path.is_absolute() else root / path
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if asset.get("sha256") and asset["sha256"] != digest:
            raise ValueError(f'asset {asset["id"]}: SHA-256 mismatch for {path}')
        mime = "image/svg+xml" if path.suffix.lower() == ".svg" else mimetypes.guess_type(path.name)[0]
        if not mime or not mime.startswith("image/"):
            raise ValueError(f'asset {asset["id"]}: unsupported image type {path.suffix}')
        asset["data_uri"] = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
        asset["sha256"] = digest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--embed-assets", action="store_true", help="Embed verified image bytes as data URIs; originals remain separate editable assets.")
    args = parser.parse_args(argv)
    try:
        model = _load_strict(args.model)
        if args.embed_assets:
            embed_assets(model, args.model.resolve().parent)
        svg, warnings = build(model)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(svg, encoding="utf-8", newline="\n")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for warning in warnings:
        print("warning: " + warning, file=sys.stderr)
    print(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
