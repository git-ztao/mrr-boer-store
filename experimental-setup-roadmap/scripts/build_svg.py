#!/usr/bin/env python3
"""Deterministically render validated IR as editable, fitted and routed SVG."""
from __future__ import annotations

import argparse
import heapq
import html
import json
import math
import re
import sys
import unicodedata
from pathlib import Path

from validate_model import validate

COLORS = {"material": "#176b87", "energy": "#b35a00", "information": "#6c4aa0"}
PADDING = 10.0


def esc(value):
    return html.escape(str(value), quote=True)


def num(value, default):
    return (float(value) if isinstance(value, (int, float))
            and not isinstance(value, bool) and math.isfinite(value) else float(default))


def fnum(value):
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


def text_width(text, size):
    """Conservative font-independent width estimate in SVG user units."""
    return sum(char_weight(char) for char in str(text)) * float(size) * 1.06


def _split_long_token(token, max_width, size):
    lines, current = [], ""
    for char in token:
        candidate = current + char
        if current and text_width(candidate, size) > max_width:
            lines.append(current)
            current = char
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def wrap_text(text, max_width, size):
    """Wrap English at spaces and CJK/long tokens at characters deterministically."""
    if max_width <= 0:
        return [str(text)]
    all_lines = []
    for source_line in str(text).splitlines() or [""]:
        tokens = re.findall(r"\s+|[^\s]+", source_line)
        lines, current = [], ""
        for token in tokens:
            if token.isspace():
                candidate = current + " " if current else ""
            elif text_width(token, size) > max_width:
                if current:
                    lines.append(current.rstrip())
                    current = ""
                pieces = _split_long_token(token, max_width, size)
                lines.extend(pieces[:-1])
                current = pieces[-1] if pieces else ""
                continue
            else:
                candidate = current + token
            if current and text_width(candidate, size) > max_width:
                lines.append(current.rstrip())
                current = "" if token.isspace() else token
            else:
                current = candidate
        if current or not lines:
            lines.append(current.rstrip())
        all_lines.extend(lines)
    return all_lines or [""]


def fit_text(text, max_width, max_height, base_size, min_size, line_height=1.2):
    """Return (lines, size), halving points until fit; never silently overflow."""
    size = float(base_size)
    while size >= min_size - 1e-9:
        lines = wrap_text(text, max_width, size)
        if len(lines) * size * line_height <= max_height + 1e-9:
            return lines, size
        size -= 0.5
    raise ValueError(
        f"text cannot fit {max_width:.1f} x {max_height:.1f} at minimum {min_size}px: {str(text)[:100]!r}"
    )


def text_lines(x, y, lines, size, css="label", anchor="start", extra=""):
    weight = ' font-weight="bold"' if "title" in css.split() else ""
    out = [f'<text x="{fnum(x)}" y="{fnum(y)}" class="{css}" text-anchor="{anchor}" '
           f'font-family="sans-serif" fill="#17212b"{weight} font-size="{fnum(size)}" data-font-size="{fnum(size)}"{extra}>']
    for i, line in enumerate(lines):
        dy = "0" if i == 0 else f"{fnum(size * 1.2)}"
        out.append(f'<tspan x="{fnum(x)}" dy="{dy}">{esc(line)}</tspan>')
    out.append("</text>")
    return "".join(out)


def _rects_overlap(a, b, gap=0):
    ax, ay, aw, ah = a[:4]
    bx, by, bw, bh = b[:4]
    return ax < bx + bw + gap and ax + aw + gap > bx and ay < by + bh + gap and ay + ah + gap > by


def layout_nodes(model, width, height):
    """Keep explicit geometry stable and place omitted geometry in free grid cells."""
    nodes, placed = {}, []
    pending = []
    for collection in ("components", "stages", "controls"):
        for item in model.get(collection, []):
            if all(key in item for key in ("x", "y", "width", "height")):
                rect = (num(item["x"], 0), num(item["y"], 0), num(item["width"], 180),
                        num(item["height"], 90), collection)
                nodes[item["id"]] = rect
                placed.append(rect)
            else:
                pending.append((collection, item))
    top = 80 if model.get("canvas", {}).get("title") else 30
    default_w, default_h, gap = 180.0, 100.0, 30.0
    for collection, item in pending:
        w = num(item.get("width"), default_w)
        h = num(item.get("height"), default_h)
        found = None
        y = top
        while y + h <= height - 20 and found is None:
            x = 30.0
            while x + w <= width - 30:
                candidate = (x, y, w, h, collection)
                if not any(_rects_overlap(candidate, other, gap) for other in placed):
                    found = candidate
                    break
                x += default_w + gap
            y += default_h + gap
        if found is None:
            raise ValueError(f"automatic layout has no free canvas cell for {item['id']!r}; set explicit geometry")
        nodes[item["id"]] = found
        placed.append(found)
    return nodes


def endpoint(spec, other_id, nodes, ports):
    pid = spec.get("port_id")
    if pid in ports:
        return ports[pid]
    x, y, w, h, _ = nodes[spec["component_id"]]
    ox, oy, ow, oh, _ = nodes[other_id]
    dx = ox + ow / 2 - (x + w / 2)
    dy = oy + oh / 2 - (y + h / 2)
    if abs(dx) >= abs(dy):
        return (x + w if dx >= 0 else x, y + h / 2)
    return (x + w / 2, y + h if dy >= 0 else y)


def _strictly_inside(point, rect):
    x, y = point
    rx, ry, rw, rh = rect[:4]
    return rx < x < rx + rw and ry < y < ry + rh


def _segment_blocked(a, b, rect, margin=7):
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
    # Explicit waypoints may be diagonal. Sample conservatively for diagnostics/routing.
    for i in range(101):
        t = i / 100
        px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        if left < px < right and top < py < bottom:
            return True
    return False


def _collinear(a, b, c):
    return ((abs(a[0] - b[0]) < 1e-9 and abs(b[0] - c[0]) < 1e-9)
            or (abs(a[1] - b[1]) < 1e-9 and abs(b[1] - c[1]) < 1e-9))


def simplify_path(points):
    if len(points) < 3:
        return points
    result = [points[0]]
    for i in range(1, len(points) - 1):
        if not _collinear(result[-1], points[i], points[i + 1]):
            result.append(points[i])
    result.append(points[-1])
    return result


def route_edge(start, end, owners, nodes, width, height, waypoints=None):
    """Route on a deterministic orthogonal visibility grid around unrelated nodes."""
    if waypoints is not None:
        points = simplify_path([start] + [(num(p["x"], 0), num(p["y"], 0)) for p in waypoints] + [end])
        obstacles = [rect for key, rect in nodes.items() if key not in owners]
        for a, b in zip(points, points[1:]):
            if any(_segment_blocked(a, b, rect, 0) for rect in obstacles):
                raise ValueError(f"explicit route intersects an unrelated node: {a} -> {b}; adjust waypoints")
        return points
    if start == end:
        x, y = start
        return [start, (min(width - 10, x + 55), max(10, y - 55)),
                (max(10, x - 55), max(10, y - 55)), end]
    obstacles = [rect for key, rect in nodes.items() if key not in owners]
    direct_clear = not any(_segment_blocked(start, end, rect, 0) for rect in obstacles)
    if direct_clear and (abs(start[0] - end[0]) < 1e-9 or abs(start[1] - end[1]) < 1e-9):
        return [start, end]
    xs = {max(8.0, min(width - 8.0, v)) for v in (start[0], end[0], 8.0, width - 8.0)}
    ys = {max(8.0, min(height - 8.0, v)) for v in (start[1], end[1], 8.0, height - 8.0)}
    for rect in nodes.values():
        x, y, w, h = rect[:4]
        for value in (x - 12, x + w + 12):
            if 8 <= value <= width - 8:
                xs.add(float(value))
        for value in (y - 12, y + h + 12):
            if 8 <= value <= height - 8:
                ys.add(float(value))
    xs, ys = sorted(xs), sorted(ys)
    vertices = {}
    for x in xs:
        for y in ys:
            point = (x, y)
            if not any(_strictly_inside(point, rect) for rect in obstacles):
                vertices[(x, y)] = []
    for y in ys:
        row = sorted((x, y) for x in xs if (x, y) in vertices)
        for a, b in zip(row, row[1:]):
            if not any(_segment_blocked(a, b, rect) for rect in obstacles):
                vertices[a].append(b)
                vertices[b].append(a)
    for x in xs:
        column = sorted((x, y) for y in ys if (x, y) in vertices)
        for a, b in zip(column, column[1:]):
            if not any(_segment_blocked(a, b, rect) for rect in obstacles):
                vertices[a].append(b)
                vertices[b].append(a)
    for point in (start, end):
        if point not in vertices:
            raise ValueError(f"route endpoint is inside an obstacle or outside the routing grid: {point}")
    # State includes incoming direction so bends carry a deterministic penalty.
    queue = [(0.0, 0.0, 0, start[0], start[1], -1)]
    best = {(start, -1): 0.0}
    previous = {}
    goal = None
    while queue:
        cost, distance, bends, x, y, direction = heapq.heappop(queue)
        point = (x, y)
        state = (point, direction)
        if cost > best.get(state, float("inf")) + 1e-9:
            continue
        if point == end:
            goal = state
            break
        for nxt in sorted(vertices.get(point, [])):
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
        raise ValueError(f"no obstacle-free route between {start} and {end}; adjust geometry or add waypoints")
    points = [goal[0]]
    while goal in previous:
        goal = previous[goal]
        points.append(goal[0])
    return simplify_path(list(reversed(points)))


def path_label_position(points):
    segments = []
    for a, b in zip(points, points[1:]):
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        segments.append((length, a, b))
    if not segments:
        return points[0]
    _, a, b = max(segments, key=lambda item: (item[0], -item[1][1], -item[1][0]))
    x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    if abs(a[0] - b[0]) < 1e-9:
        x += 12
    else:
        y -= 12
    return x, y


def path_d(points):
    return "M " + " L ".join(f"{fnum(x)} {fnum(y)}" for x, y in points)


def build(model):
    errors, warnings = validate(model)
    if errors:
        raise ValueError("invalid model: " + "; ".join(errors))
    canvas = model.get("canvas", {})
    width, height = num(canvas.get("width"), 1200), num(canvas.get("height"), 700)
    background = canvas.get("background", "#ffffff")
    nodes = layout_nodes(model, width, height)
    ports = {}
    for port in model.get("ports", []):
        owner = nodes.get(port.get("component_id"))
        if owner:
            x, y, w, h, _ = owner
            role = port.get("role")
            default = (x + w, y + h / 2) if role == "outlet" else (x, y + h / 2) if role == "inlet" else (x + w / 2, y)
            ports[port["id"]] = (num(port.get("x"), default[0]), num(port.get("y"), default[1]))

    node_steps = {}
    for step in model.get("steps", []):
        for cid in step.get("component_ids", []):
            node_steps.setdefault(cid, []).append(f'{step.get("order")}. {step.get("label", "")}')

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{fnum(width)}" height="{fnum(height)}" viewBox="0 0 {fnum(width)} {fnum(height)}">',
           '<title>' + esc(canvas.get("title", "Experimental setup and technical roadmap")) + '</title>',
           '<desc>Editable source-bound drawing. Scientific IDs are stable; text is fitted and connections are obstacle-routed.</desc>',
           '<style>.label{font:16px sans-serif;fill:#17212b}.small{font:13px sans-serif;fill:#17212b}.title{font:bold 22px sans-serif;fill:#17212b}.box{fill:#f7fafc;stroke:#34495e;stroke-width:1.6}.stage{fill:#f2f7ee;stroke:#476b3a;stroke-width:1.6}.control{fill:#fff8e8;stroke:#8b5e00;stroke-width:1.4}.edge{fill:none;stroke-width:2.2;stroke-linejoin:round}.inferred{stroke-dasharray:8 5}.uncertain{stroke-dasharray:3 4}.edge-label{paint-order:stroke;stroke:#fff;stroke-width:4;stroke-linejoin:round}</style>',
           '<defs>']
    for medium, color in COLORS.items():
        out.append(f'<marker id="arrow-{medium}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="{color}"/></marker>')
    out.append('</defs>')
    out.append(f'<rect id="background" x="0" y="0" width="100%" height="100%" fill="{esc(background)}"/>')
    if canvas.get("title"):
        lines, size = fit_text(canvas["title"], width - 60, 52, 22, 16)
        out.append(text_lines(30, 30 + size, lines, size, "title"))
    out.append('<g id="connections">')
    for edge in model.get("connections", []):
        from_id = edge.get("from", {}).get("component_id")
        to_id = edge.get("to", {}).get("component_id")
        if from_id not in nodes or to_id not in nodes:
            continue
        start = endpoint(edge["from"], to_id, nodes, ports)
        end = endpoint(edge["to"], from_id, nodes, ports)
        points = route_edge(start, end, {from_id, to_id}, nodes, width, height, edge.get("waypoints"))
        medium = edge.get("medium", "material")
        status = edge.get("status", "confirmed")
        start_marker = f' marker-start="url(#arrow-{medium})"' if edge.get("direction") == "bidirectional" else ""
        label = edge.get("label", "")
        if status != "confirmed":
            label = (label + " " if label else "") + f"[{status}]"
        out.append(f'<g id="connection-{esc(edge["id"])}" data-medium="{esc(medium)}" data-status="{esc(status)}" data-routing="{"explicit" if edge.get("waypoints") is not None else "auto"}">')
        dash = ' stroke-dasharray="8 5"' if status == "inferred" else ' stroke-dasharray="3 4"' if status == "uncertain" else ""
        out.append(f'<path class="edge {status}" d="{path_d(points)}" fill="none" stroke="{COLORS[medium]}" stroke-width="2.2" stroke-linejoin="round"{dash}{start_marker} marker-end="url(#arrow-{medium})"/>')
        if label:
            lx, ly = path_label_position(points)
            lx = max(30, min(width - 30, lx))
            ly = max(20, min(height - 20, ly))
            lines, size = fit_text(label, min(240, width - 40), 70, 13, 9)
            out.append(text_lines(lx, ly, lines, size, "small edge-label", "middle", ' style="paint-order:stroke;stroke:#fff;stroke-width:4;stroke-linejoin:round"'))
        out.append('</g>')
    for stage in model.get("stages", []):
        for dep in stage.get("depends_on", []):
            if dep not in nodes or stage["id"] not in nodes:
                continue
            start = endpoint({"component_id": dep}, stage["id"], nodes, ports)
            end = endpoint({"component_id": stage["id"]}, dep, nodes, ports)
            points = route_edge(start, end, {dep, stage["id"]}, nodes, width, height)
            out.append(f'<g id="dependency-{esc(dep)}-{esc(stage["id"])}" data-kind="roadmap-dependency"><path class="edge" d="{path_d(points)}" fill="none" stroke="{COLORS["information"]}" stroke-width="2.2" stroke-linejoin="round" stroke-dasharray="10 5" marker-end="url(#arrow-information)"/></g>')
    out.append('</g>')

    for collection in ("components", "stages", "controls"):
        out.append(f'<g id="{collection}">')
        for item in model.get(collection, []):
            x, y, w, h, _ = nodes[item["id"]]
            css = {"components": "box", "stages": "stage", "controls": "control"}[collection]
            label = item.get("label") or item.get("objective", "")
            details = []
            if collection == "components":
                details = [" ".join(str(v) for v in (p.get("qualifier"), p.get("name"), p.get("value"), p.get("unit")) if v is not None and str(v).strip())
                           for p in item.get("parameters", [])]
                details += node_steps.get(item["id"], [])
            elif collection == "stages":
                details = [f'Stage {item.get("order")}', item.get("milestone", "")]
            else:
                setpoint = " ".join(str(v) for v in (item.get("setpoint"), item.get("unit")) if v is not None and str(v).strip())
                details = [item.get("kind", ""), item.get("parameter", ""), setpoint]
            detail = "\n".join(str(value) for value in details if str(value).strip())
            # Fit label and details together so parameters can never overlap the title.
            fitted = None
            for decrement in range(0, 13):
                label_size = 16 - decrement * 0.5
                detail_size = max(9, 13 - decrement * 0.5)
                label_lines = wrap_text(label, w - 2 * PADDING, label_size)
                detail_lines = wrap_text(detail, w - 2 * PADDING, detail_size) if detail else []
                used = len(label_lines) * label_size * 1.2
                if detail_lines:
                    used += 5 + len(detail_lines) * detail_size * 1.2
                if used <= h - 2 * PADDING:
                    fitted = label_lines, detail_lines, label_size, detail_size
                    break
            if fitted is None:
                raise ValueError(f"node {item['id']!r} content cannot fit at readable sizes; enlarge the node or shorten/split content")
            label_lines, detail_lines, label_size, detail_size = fitted
            out.append(f'<g id="{esc(item["id"])}" data-source-refs="{esc(",".join(item.get("source_refs", [])))}">')
            fills = {"box": ("#f7fafc", "#34495e", "1.6"), "stage": ("#f2f7ee", "#476b3a", "1.6"), "control": ("#fff8e8", "#8b5e00", "1.4")}
            fill, stroke, stroke_width = fills[css]
            out.append(f'<rect class="{css}" x="{fnum(x)}" y="{fnum(y)}" width="{fnum(w)}" height="{fnum(h)}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>')
            baseline = y + PADDING + label_size
            out.append(text_lines(x + PADDING, baseline, label_lines, label_size, "label"))
            if detail_lines:
                detail_y = baseline + (len(label_lines) - 1) * label_size * 1.2 + label_size * 0.35 + detail_size + 5
                out.append(text_lines(x + PADDING, detail_y, detail_lines, detail_size, "small"))
            out.append('</g>')
        out.append('</g>')

    out.append('<g id="ports">')
    for port in model.get("ports", []):
        if port["id"] not in ports:
            continue
        x, y = ports[port["id"]]
        out.append(f'<g id="{esc(port["id"])}"><circle cx="{fnum(x)}" cy="{fnum(y)}" r="4" fill="#17212b"/><title>{esc(port.get("label", port["id"]))}</title></g>')
    out.append('</g><g id="steps">')
    for step in sorted(model.get("steps", []), key=lambda x: x.get("order", 0)):
        targets = [cid for cid in step.get("component_ids", []) if cid in nodes]
        if targets:
            nx, ny, _, _, _ = nodes[targets[0]]
            # Keep the operation badge outside the label's first-line box.
            x, y = (nx + 12, ny - 16) if ny >= 30 else (max(14, nx - 16), ny + 12)
        else:
            x, y = num(step.get("x"), 25), num(step.get("y"), 70 + 32 * step.get("order", 0))
        out.append(f'<g id="{esc(step["id"])}" data-order="{step.get("order")}"><circle cx="{fnum(x)}" cy="{fnum(y)}" r="12" fill="#17212b"/><text x="{fnum(x)}" y="{fnum(y + 5)}" text-anchor="middle" font-family="sans-serif" font-size="13" fill="#fff">{step.get("order")}</text><title>{esc(step.get("label", ""))}</title>')
        if not targets:
            lines, size = fit_text(step.get("label", ""), min(300, width - x - 45), 60, 13, 10)
            out.append(text_lines(x + 18, y + 4, lines, size, "small"))
        out.append('</g>')
    out.append('</g><g id="legend">')
    legend = model.get("legend", [])
    lx, ly = num(canvas.get("legend_x"), 25), num(canvas.get("legend_y"), height - 25 - 25 * max(1, len(legend)))
    for i, item in enumerate(legend):
        y = ly + i * 25
        medium = item.get("medium", "material")
        color = item.get("stroke", COLORS.get(medium, "#17212b"))
        dash = item.get("dash", "none")
        out.append(f'<g id="legend-{esc(item.get("id", i))}"><line x1="{fnum(lx)}" y1="{fnum(y)}" x2="{fnum(lx + 45)}" y2="{fnum(y)}" stroke="{esc(color)}" stroke-width="2.2" stroke-dasharray="{esc(dash)}" marker-end="url(#arrow-{medium if medium in COLORS else "material"})"/>')
        lines, size = fit_text(item.get("label", ""), max(30, width - lx - 60), 22, 13, 9)
        out.append(text_lines(lx + 55, y + 5, lines, size, "small") + '</g>')
    out.append('</g></svg>')
    return "\n".join(out) + "\n", warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        model = json.loads(args.model.read_text(encoding="utf-8"), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"non-finite number {value}")))
        svg, warnings = build(model)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(svg, encoding="utf-8", newline="\n")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    print(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
