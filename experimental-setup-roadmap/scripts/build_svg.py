#!/usr/bin/env python3
"""Deterministically render the validated IR as an editable SVG scaffold."""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

from validate_model import validate

COLORS = {"material": "#176b87", "energy": "#b35a00", "information": "#6c4aa0"}


def esc(value):
    return html.escape(str(value), quote=True)


def num(value, default):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else float(default)


def fnum(value):
    return str(int(value)) if float(value).is_integer() else f"{value:.2f}".rstrip("0").rstrip(".")


def wrap(text, limit=26):
    words = str(text).split()
    lines, current = [], ""
    for word in words:
        candidate = (current + " " + word).strip()
        if current and len(candidate) > limit:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current or not lines:
        lines.append(current)
    return lines


def text_lines(x, y, text, css="label", limit=26, anchor="start"):
    lines = wrap(text, limit)
    out = [f'<text x="{fnum(x)}" y="{fnum(y)}" class="{css}" text-anchor="{anchor}">']
    for i, line in enumerate(lines):
        dy = "0" if i == 0 else "1.2em"
        out.append(f'<tspan x="{fnum(x)}" dy="{dy}">{esc(line)}</tspan>')
    out.append("</text>")
    return "".join(out)


def build(model):
    errors, warnings = validate(model)
    if errors:
        raise ValueError("invalid model: " + "; ".join(errors))
    canvas = model.get("canvas", {})
    width, height = num(canvas.get("width"), 1200), num(canvas.get("height"), 700)
    background = canvas.get("background", "#ffffff")
    nodes = {}
    for collection in ("components", "stages", "controls"):
        for i, item in enumerate(model.get(collection, [])):
            x, y = num(item.get("x"), 70 + (i % 4) * 250), num(item.get("y"), 100 + (i // 4) * 170)
            w, h = num(item.get("width"), 180), num(item.get("height"), 90)
            nodes[item["id"]] = (x, y, w, h, collection)
    ports = {}
    for port in model.get("ports", []):
        owner = nodes.get(port.get("component_id"))
        if owner:
            ports[port["id"]] = (num(port.get("x"), owner[0] + owner[2] / 2), num(port.get("y"), owner[1] + owner[3] / 2))

    def endpoint(spec, other_id):
        pid = spec.get("port_id")
        if pid in ports:
            return ports[pid]
        x, y, w, h, _ = nodes[spec["component_id"]]
        ox, oy, ow, oh, _ = nodes[other_id]
        if ox + ow / 2 >= x + w / 2:
            return x + w, y + h / 2
        return x, y + h / 2

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{fnum(width)}" height="{fnum(height)}" viewBox="0 0 {fnum(width)} {fnum(height)}">',
           '<title>' + esc(canvas.get("title", "Experimental setup and technical roadmap")) + '</title>',
           '<desc>Editable source-bound scaffold. Scientific IDs are preserved in group IDs.</desc>',
           '<style>.label{font:16px sans-serif;fill:#17212b}.small{font:13px sans-serif;fill:#17212b}.title{font:bold 22px sans-serif;fill:#17212b}.box{fill:#f7fafc;stroke:#34495e;stroke-width:1.6}.stage{fill:#f2f7ee;stroke:#476b3a;stroke-width:1.6}.control{fill:#fff8e8;stroke:#8b5e00;stroke-width:1.4}.edge{fill:none;stroke-width:2.2}.inferred{stroke-dasharray:8 5}.uncertain{stroke-dasharray:3 4}</style>',
           '<defs>']
    for medium, color in COLORS.items():
        out.append(f'<marker id="arrow-{medium}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="{color}"/></marker>')
    out.append('</defs>')
    out.append(f'<rect id="background" x="0" y="0" width="100%" height="100%" fill="{esc(background)}"/>')
    if canvas.get("title"):
        out.append(text_lines(30, 36, canvas["title"], "title", 70))
    out.append('<g id="connections">')
    for edge in model.get("connections", []):
        if edge.get("from", {}).get("component_id") not in nodes or edge.get("to", {}).get("component_id") not in nodes:
            continue
        other_to = edge["to"]["component_id"]
        other_from = edge["from"]["component_id"]
        x1, y1 = endpoint(edge["from"], other_to)
        x2, y2 = endpoint(edge["to"], other_from)
        medium = edge.get("medium", "material")
        status = edge.get("status", "confirmed")
        start = f' marker-start="url(#arrow-{medium})"' if edge.get("direction") == "bidirectional" else ""
        label = edge.get("label", "")
        if status != "confirmed":
            label = (label + " " if label else "") + f"[{status}]"
        out.append(f'<g id="connection-{esc(edge["id"])}" data-medium="{esc(medium)}" data-status="{esc(status)}">')
        out.append(f'<path class="edge {status}" d="M {fnum(x1)} {fnum(y1)} L {fnum(x2)} {fnum(y2)}" stroke="{COLORS[medium]}"{start} marker-end="url(#arrow-{medium})"/>')
        if label:
            out.append(text_lines((x1 + x2) / 2, (y1 + y2) / 2 - 7, label, "small", 24, "middle"))
        out.append('</g>')
    for stage in model.get("stages", []):
        for dep in stage.get("depends_on", []):
            if dep not in nodes or stage["id"] not in nodes:
                continue
            x1, y1 = endpoint({"component_id": dep}, stage["id"])
            x2, y2 = endpoint({"component_id": stage["id"]}, dep)
            out.append(f'<g id="dependency-{esc(dep)}-{esc(stage["id"])}" data-kind="roadmap-dependency"><path class="edge" d="M {fnum(x1)} {fnum(y1)} L {fnum(x2)} {fnum(y2)}" stroke="{COLORS["information"]}" stroke-dasharray="10 5" marker-end="url(#arrow-information)"/></g>')
    out.append('</g>')

    for collection in ("components", "stages", "controls"):
        out.append(f'<g id="{collection}">')
        for item in model.get(collection, []):
            x, y, w, h, _ = nodes[item["id"]]
            css = {"components": "box", "stages": "stage", "controls": "control"}[collection]
            label = item.get("label") or item.get("objective", "")
            out.append(f'<g id="{esc(item["id"])}" data-source-refs="{esc(",".join(item.get("source_refs", [])))}">')
            out.append(f'<rect class="{css}" x="{fnum(x)}" y="{fnum(y)}" width="{fnum(w)}" height="{fnum(h)}" rx="8"/>')
            out.append(text_lines(x + 10, y + 24, label, "label", max(8, int(w / 9))))
            details = []
            if collection == "components":
                details = [f'{p.get("name")}: {p.get("value")} {p.get("unit", "")}'.rstrip() for p in item.get("parameters", [])]
            elif collection == "stages":
                details = [f'Stage {item.get("order")}', item.get("milestone", "")]
            else:
                details = [item.get("kind", ""), item.get("parameter", ""), item.get("setpoint", "")]
            detail = " | ".join(str(x) for x in details if str(x).strip())
            if detail:
                out.append(text_lines(x + 10, y + h - 12, detail, "small", max(8, int(w / 8))))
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
            x, y = nx + 10, ny + 10
        else:
            x, y = num(step.get("x"), 25), num(step.get("y"), 70 + 28 * step.get("order", 0))
        out.append(f'<g id="{esc(step["id"])}" data-order="{step.get("order")}"><circle cx="{fnum(x)}" cy="{fnum(y)}" r="12" fill="#17212b"/><text x="{fnum(x)}" y="{fnum(y + 5)}" text-anchor="middle" font-family="sans-serif" font-size="13" fill="#fff">{step.get("order")}</text><title>{esc(step.get("label", ""))}</title></g>')
    out.append('</g><g id="legend">')
    legend = model.get("legend", [])
    lx, ly = num(canvas.get("legend_x"), 25), num(canvas.get("legend_y"), height - 25 - 25 * max(1, len(legend)))
    for i, item in enumerate(legend):
        y = ly + i * 25
        medium = item.get("medium", "material")
        color = item.get("stroke", COLORS.get(medium, "#17212b"))
        dash = item.get("dash", "none")
        out.append(f'<g id="legend-{esc(item.get("id", i))}"><line x1="{fnum(lx)}" y1="{fnum(y)}" x2="{fnum(lx + 45)}" y2="{fnum(y)}" stroke="{esc(color)}" stroke-width="2.2" stroke-dasharray="{esc(dash)}" marker-end="url(#arrow-{medium if medium in COLORS else "material"})"/>')
        out.append(text_lines(lx + 55, y + 5, item.get("label", ""), "small", 50) + '</g>')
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
        print(f"warning: {warning}", file=sys.stderr)
    print(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
