#!/usr/bin/env python3
"""Inventory an existing SVG and optionally create a working copy with stable IDs.

The optional --output-with-ids write is a derived working copy. It never overwrites
--source and does not change geometry, styles, text content, or existing IDs. The
derived copy may normalize formatting/namespace prefixes outside <text>; the original
source remains byte-identical.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
INKSCAPE = "http://www.inkscape.org/namespaces/inkscape"
SODIPODI = "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"
ET.register_namespace("", SVG)
ET.register_namespace("xlink", XLINK)
ET.register_namespace("inkscape", INKSCAPE)
ET.register_namespace("sodipodi", SODIPODI)

SHAPE_TAGS = {"rect", "circle", "ellipse", "line", "polyline", "polygon", "path", "image", "use", "text"}
GROUP_TAGS = {"g", "svg"}
SELECTABLE = SHAPE_TAGS | GROUP_TAGS | {"tspan"}
NO_INDENT = {"text", "tspan", "textPath", "title", "desc", "style", "script", "metadata"}


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_write(path: Path, data: bytes) -> None:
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


def compact(value: str | None, limit: int = 160) -> str | None:
    if value is None:
        return None
    value = re.sub(r"\s+", " ", value).strip()
    return value if len(value) <= limit else value[:limit - 1] + "…"


def parent_map(root: ET.Element) -> dict[ET.Element, ET.Element]:
    return {child: parent for parent in root.iter() for child in list(parent)}


def element_path(root: ET.Element, element: ET.Element, parents: dict[ET.Element, ET.Element]) -> str:
    parts = []
    node = element
    while node is not root:
        parent = parents.get(node)
        if parent is None:
            break
        name = local(node.tag)
        same = [c for c in list(parent) if local(c.tag) == name]
        index = same.index(node) + 1
        parts.append(f"{name}[{index}]")
        node = parent
    return "/" + "/".join(reversed(parts)) if parts else "/"


def indent_svg(element: ET.Element, level: int = 0, space: str = "  ") -> None:
    """Add readable block indentation without inserting whitespace into text content."""
    if local(element.tag) in NO_INDENT:
        return
    children = list(element)
    if not children:
        return
    if element.text is not None and element.text.strip():
        return
    if any(child.tail is not None and child.tail.strip() for child in children):
        return
    element.text = "\n" + space * (level + 1)
    for index, child in enumerate(children):
        indent_svg(child, level + 1, space)
        child.tail = "\n" + space * level if index == len(children) - 1 else "\n" + space * (level + 1)


def add_missing_ids(root: ET.Element, parents: dict[ET.Element, ET.Element]) -> list[dict]:
    counts: dict[str, int] = {}
    assigned = []
    for element in root.iter():
        if element is root or local(element.tag) not in SELECTABLE or element.get("id"):
            continue
        name = local(element.tag)
        counts[name] = counts.get(name, 0) + 1
        identifier = f"sci-{name}-{counts[name]:04d}"
        used = {node.get("id") for node in root.iter() if node.get("id")}
        suffix = 1
        candidate = identifier
        while candidate in used:
            suffix += 1
            candidate = f"{identifier}-{suffix}"
        element.set("id", candidate)
        assigned.append({"id": candidate, "tag": name, "path": element_path(root, element, parents),
                         "text": compact("".join(element.itertext())) or None})
    return assigned


def geometry(element: ET.Element) -> dict:
    keys = ("x", "y", "width", "height", "cx", "cy", "rx", "ry", "x1", "y1", "x2", "y2",
            "viewBox", "transform", "fill", "stroke", "stroke-width", "font-size", "class",
            "data-role", "aria-label")
    result = {key: element.get(key) for key in keys if element.get(key) is not None}
    if element.get("d"):
        result["d"] = compact(element.get("d"), 180)
    return result


def inspect_svg(path: Path) -> tuple[ET.Element, dict]:
    original = path.read_bytes()
    try:
        root = ET.fromstring(original)
    except ET.ParseError as exc:
        raise ValueError(f"invalid SVG XML: {exc}") from None
    if local(root.tag) != "svg":
        raise ValueError("root element is not svg")
    parents = parent_map(root)
    seen: dict[str, str] = {}
    duplicates = []
    for element in root.iter():
        identifier = element.get("id")
        if not identifier:
            continue
        if identifier in seen:
            duplicates.append(identifier)
        seen[identifier] = local(element.tag)
    if duplicates:
        raise ValueError("duplicate SVG ids: " + ", ".join(sorted(set(duplicates))))
    texts, spans, shapes, groups, missing = [], [], [], [], {}
    for element in root.iter():
        if element is root:
            continue
        tag = local(element.tag)
        if not element.get("id") and tag in SELECTABLE:
            missing[tag] = missing.get(tag, 0) + 1
        if tag in GROUP_TAGS:
            groups.append({
                "id": element.get("id"), "tag": tag, "path": element_path(root, element, parents),
                "children": len(list(element)), "label": compact(element.get("aria-label") or element.get("data-label")),
                "ink_label": compact(element.get("{http://www.inkscape.org/namespaces/inkscape}label")),
                **geometry(element),
            })
        elif tag in SHAPE_TAGS:
            record = {"id": element.get("id"), "tag": tag, "path": element_path(root, element, parents),
                      "parent_id": (parents.get(element).get("id") if parents.get(element) is not None else None),
                      **geometry(element)}
            if tag == "text":
                child_tags = [local(child.tag) for child in list(element)]
                record["text"] = compact("".join(element.itertext()))
                record["child_tags"] = child_tags
                record["has_tspan_children"] = "tspan" in child_tags
                texts.append(record)
            else:
                shapes.append(record)
        elif tag == "tspan":
            spans.append({"id": element.get("id"), "tag": "tspan",
                          "path": element_path(root, element, parents),
                          "parent_id": (parents.get(element).get("id") if parents.get(element) is not None else None),
                          **geometry(element), "text": compact("".join(element.itertext()))})
    report = {
        "schema_version": "1.1", "status": "ok", "source": {"path": str(path), "sha256": sha256(path),
        "bytes": len(original)}, "root": {"width": root.get("width"), "height": root.get("height"),
        "viewBox": root.get("viewBox"), "id": root.get("id")},
        "counts": {"elements": sum(1 for _ in root.iter()), "texts": len(texts), "text_spans": len(spans),
                   "other_shapes": len(shapes), "groups": len(groups), "ids": len(seen), "missing_ids": missing},
        "texts": texts, "spans": spans, "shapes": shapes, "groups": groups,
        "guidance": [
            "Use existing ids as stable edit selectors; do not rename them.",
            "If targets lack ids, run with --output-with-ids to create a derived working copy, then edit the copy with edit_svg.py; keep the original source untouched.",
            "A <text> element with tspan children can be edited through a leaf tspan id when present; replacing the parent <text> inner content is allowed but removes child tspans and may simplify multi-line styling.",
            "Root SVG attributes (width, height, viewBox, ...) can be edited with edit_svg.py selector __root__; id replacement is forbidden.",
            "Counts and text extraction do not certify visual overlap, scientific meaning, or renderer font substitution.",
        ],
    }
    return root, report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--report", type=Path, help="optional JSON inventory path")
    parser.add_argument("--output-with-ids", type=Path,
                        help="optional derived SVG working copy with deterministic ids for previously unlabelled selectable elements")
    args = parser.parse_args(argv)
    try:
        source_path = args.source.resolve()
        if args.output_with_ids and args.output_with_ids.resolve() == source_path:
            raise ValueError("--output-with-ids must differ from --source")
        if args.report and args.report.resolve() == source_path:
            raise ValueError("--report must differ from --source so the original remains preserved")
        if args.report and args.output_with_ids and args.report.resolve() == args.output_with_ids.resolve():
            raise ValueError("--report must differ from --output-with-ids")
        root, report = inspect_svg(args.source)
        if args.output_with_ids:
            parents = parent_map(root)
            assigned = add_missing_ids(root, parents)
            # Do not insert block indentation: whitespace in the SVG DOM can affect
            # itertext comparisons and whitespace-sensitive SVG text layout.
            data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            if not data.endswith(b"\n"):
                data += b"\n"
            atomic_write(args.output_with_ids, data)
            report["derived_copy"] = {
                "path": str(args.output_with_ids), "sha256": sha256(args.output_with_ids),
                "assigned_count": len(assigned), "assigned_ids": assigned,
                "source_sha256": report["source"]["sha256"],
                "source_unchanged": sha256(args.source) == report["source"]["sha256"],
                "scope": ("IDs added only; geometry, styles, text content, namespaces, and existing IDs "
                          "were not intentionally changed. The derived copy is re-serialized, so formatting, "
                          "namespace prefixes, comments, or processing instructions may differ; the original "
                          "source file remains untouched."),
            }
        if args.report:
            atomic_write(args.report, (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print(json.dumps({"ok": True, "inventory": {key: report[key] for key in ("source", "root", "counts", "derived_copy") if key in report}}, ensure_ascii=False))
        return 0
    except (OSError, UnicodeError, ValueError, ET.ParseError) as exc:
        if args.report:
            try:
                report_path = args.report.resolve()
                unsafe = report_path == args.source.resolve()
                if args.output_with_ids and report_path == args.output_with_ids.resolve():
                    unsafe = True
                if not unsafe:
                    atomic_write(args.report, (json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
            except OSError:
                pass
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
