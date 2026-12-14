#!/usr/bin/env python3
"""Render a validated graphical-abstract IR as deterministic editable SVG."""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

from validate_abstract import validate


def esc(value):
    return html.escape(str(value), quote=True)


def n(value, default):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else float(default)


def fmt(value):
    return str(int(value)) if float(value).is_integer() else f"{value:.2f}".rstrip("0").rstrip(".")


def wrap(text, width):
    words, lines, line = str(text).split(), [], ""
    for word in words:
        candidate = (line + " " + word).strip()
        if line and len(candidate) > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line or not lines:
        lines.append(line)
    return lines


def text(x, y, value, cls="label", width=28, anchor="start"):
    out = [f'<text x="{fmt(x)}" y="{fmt(y)}" class="{cls}" text-anchor="{anchor}">']
    for i, line in enumerate(wrap(value, width)):
        out.append(f'<tspan x="{fmt(x)}" dy="{0 if i == 0 else "1.2em"}">{esc(line)}</tspan>')
    return "".join(out) + "</text>"


def build(model):
    errors, warnings = validate(model)
    if errors:
        raise ValueError("invalid model: " + "; ".join(errors))
    canvas = model.get("canvas", {})
    width, height = n(canvas.get("width"), 1400), n(canvas.get("height"), 700)
    panels = sorted(model.get("panels", []), key=lambda p: p.get("order", 0))
    panel_boxes = {}
    for i, panel in enumerate(panels):
        x, y = n(panel.get("x"), 30 + i * (width - 60) / max(1, len(panels))), n(panel.get("y"), 155)
        w, h = n(panel.get("width"), (width - 90) / max(1, len(panels))), n(panel.get("height"), height - 260)
        panel_boxes[panel["id"]] = (x, y, w, h)
    entities = {}
    by_panel = {pid: [] for pid in panel_boxes}
    for entity in model.get("entities", []):
        by_panel.setdefault(entity.get("panel_id"), []).append(entity)
    for pid, items in by_panel.items():
        if pid not in panel_boxes:
            continue
        px, py, pw, ph = panel_boxes[pid]
        for i, entity in enumerate(items):
            ew, eh = n(entity.get("width"), min(150, pw - 30)), n(entity.get("height"), 70)
            ex = n(entity.get("x"), px + 20 + (i % 2) * max(10, (pw - ew - 40) / 2))
            ey = n(entity.get("y"), py + 90 + (i // 2) * 100)
            entities[entity["id"]] = (ex, ey, ew, eh, pid)

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{fmt(width)}" height="{fmt(height)}" viewBox="0 0 {fmt(width)} {fmt(height)}">',
           f'<title>{esc(canvas.get("title", "Source-bound graphical abstract"))}</title>',
           '<desc>Editable scaffold; scientific object IDs and source references are retained.</desc>',
           '<style>.title{font:bold 23px sans-serif;fill:#15212b}.message{font:bold 19px sans-serif;fill:#15212b}.label{font:15px sans-serif;fill:#15212b}.small{font:12px sans-serif;fill:#263746}.panel{fill:#f8fafb;stroke:#9aabb6;stroke-width:1.3}.entity{fill:#ffffff;stroke:#28738a;stroke-width:1.5}.edge{fill:none;stroke:#435b6b;stroke-width:2}.inferred{stroke-dasharray:8 5}.uncertain{stroke-dasharray:3 4}</style>',
           '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="#435b6b"/></marker></defs>',
           f'<rect id="background" width="100%" height="100%" fill="{esc(canvas.get("background", "#ffffff"))}"/>',
           '<g id="message">']
    message = model.get("message", {})
    out.append(text(30, 36, canvas.get("title", "Graphical abstract"), "title", 90))
    out.append(text(30, 72, message.get("text", ""), "message", 110))
    qualifiers = "; ".join(q.get("text", "") for q in message.get("qualifiers", []))
    if qualifiers:
        out.append(text(30, 108, "Conditions: " + qualifiers, "small", 125))
    out.append('</g><g id="panels">')
    for panel in panels:
        x, y, w, h = panel_boxes[panel["id"]]
        out.append(f'<g id="{esc(panel["id"])}" data-role="{esc(panel["role"])}" data-source-refs="{esc(",".join(panel.get("source_refs", [])))}">')
        out.append(f'<rect class="panel" x="{fmt(x)}" y="{fmt(y)}" width="{fmt(w)}" height="{fmt(h)}" rx="10"/>')
        out.append(text(x + 14, y + 28, f'{panel.get("order")}. {panel.get("title", panel["role"])}', "label", max(8, int(w / 8))))
        claim = panel.get("claim", "") if panel.get("status", "supported") == "supported" else "Not reported in supplied material"
        out.append(text(x + 14, y + 55, claim, "small", max(8, int(w / 8))))
        out.append('</g>')
    out.append('</g><g id="relations">')
    for relation in model.get("relations", []):
        if relation.get("from") not in entities or relation.get("to") not in entities:
            continue
        x1, y1, w1, h1, _ = entities[relation["from"]]
        x2, y2, w2, h2, _ = entities[relation["to"]]
        start = (x1 + w1, y1 + h1 / 2) if x2 >= x1 else (x1, y1 + h1 / 2)
        end = (x2, y2 + h2 / 2) if x2 >= x1 else (x2 + w2, y2 + h2 / 2)
        status = relation.get("status", "confirmed")
        direction = relation.get("direction", "forward")
        marker_end = "" if direction == "none" else ' marker-end="url(#arrow)"'
        marker_start = ' marker-start="url(#arrow)"' if direction == "bidirectional" else ""
        out.append(f'<g id="{esc(relation["id"])}" data-relation-type="{esc(relation.get("relation_type", "other"))}" data-status="{status}"><path class="edge {status}" d="M {fmt(start[0])} {fmt(start[1])} L {fmt(end[0])} {fmt(end[1])}"{marker_start}{marker_end}/>')
        label = relation.get("label") or relation.get("relation_type", "")
        if status != "confirmed":
            label += f" [{status}]"
        out.append(text((start[0] + end[0]) / 2, (start[1] + end[1]) / 2 - 7, label, "small", 22, "middle") + '</g>')
    out.append('</g><g id="entities">')
    for entity in model.get("entities", []):
        if entity["id"] not in entities:
            continue
        x, y, w, h, _ = entities[entity["id"]]
        out.append(f'<g id="{esc(entity["id"])}" data-kind="{esc(entity.get("kind", ""))}" data-source-refs="{esc(",".join(entity.get("source_refs", [])))}"><rect class="entity" x="{fmt(x)}" y="{fmt(y)}" width="{fmt(w)}" height="{fmt(h)}" rx="8"/>')
        out.append(text(x + w / 2, y + 26, entity.get("label", ""), "label", max(8, int(w / 8)), "middle"))
        out.append(text(x + w / 2, y + h - 12, entity.get("kind", ""), "small", max(8, int(w / 7)), "middle") + '</g>')
    out.append('</g><g id="assets">')
    for asset in model.get("assets", []):
        if not all(k in asset for k in ("x", "y", "width", "height")):
            warnings.append(f'asset {asset.get("id")}: not rendered without explicit x/y/width/height')
            continue
        out.append(f'<g id="{esc(asset["id"])}" data-source-refs="{esc(",".join(asset.get("source_refs", [])))}"><image x="{fmt(n(asset["x"], 0))}" y="{fmt(n(asset["y"], 0))}" width="{fmt(n(asset["width"], 1))}" height="{fmt(n(asset["height"], 1))}" href="{esc(asset.get("path", ""))}" preserveAspectRatio="xMidYMid meet"/></g>')
    out.append('</g><g id="encodings">')
    for encoding in model.get("encodings", []):
        out.append(f'<g id="{esc(encoding["id"])}"><desc>{esc(json.dumps(encoding, ensure_ascii=False, sort_keys=True))}</desc></g>')
    out.append('</g><g id="legends">')
    legends = model.get("legends", [])
    for i, legend in enumerate(legends):
        x, y = n(legend.get("x"), 35 + i * 250), n(legend.get("y"), height - 35)
        entries = legend.get("entries", [])
        detail = "; ".join(str(e.get("label", e)) if isinstance(e, dict) else str(e) for e in entries)
        value = legend.get("label", "") + (f' ({legend["unit"]})' if legend.get("unit") else "") + (": " + detail if detail else "")
        out.append(f'<g id="{esc(legend["id"])}">{text(x, y, value, "small", 45)}</g>')
    out.append('</g></svg>')
    return "\n".join(out) + "\n", warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        model = json.loads(args.model.read_text(encoding="utf-8"))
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
