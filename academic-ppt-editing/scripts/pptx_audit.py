#!/usr/bin/env python3
"""Conservative standard-library OOXML audit for editable PPTX deliveries.

Checks package/relationship integrity, slide order, layout-master-theme chains,
editable object inventory, notes presence, explicit fonts, and shape bounds.
It cannot measure rendered text fit, font substitution, visual parity, or science.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import sys
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET


NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}
RID = "{%s}id" % NS["r"]
SHAPE_TAGS = {"sp", "pic", "graphicFrame", "cxnSp", "grpSp"}


def _rels_part(source_part: str) -> str:
    if not source_part:
        return "_rels/.rels"
    return posixpath.join(
        posixpath.dirname(source_part), "_rels", posixpath.basename(source_part) + ".rels"
    )


def _source_part(rels_part: str) -> str:
    if rels_part == "_rels/.rels":
        return ""
    directory = posixpath.dirname(posixpath.dirname(rels_part))
    basename = posixpath.basename(rels_part)
    if not basename.endswith(".rels"):
        raise ValueError(f"Unexpected relationships part: {rels_part}")
    return posixpath.join(directory, basename[:-5])


def _resolve_target(source_part: str, target: str) -> str:
    if target.startswith("/"):
        return posixpath.normpath(target.lstrip("/"))
    return posixpath.normpath(posixpath.join(posixpath.dirname(source_part), target))


def _text(root: ET.Element) -> str:
    return "\n".join(node.text or "" for node in root.findall(".//a:t", NS)).strip()


def _meaningful_notes(root: ET.Element) -> bool:
    values = [(node.text or "").strip() for node in root.findall(".//a:t", NS)]
    return any(value and not value.isdigit() for value in values)


def _shape_xfrm(tag: str, element: ET.Element) -> ET.Element | None:
    if tag == "graphicFrame":
        return element.find("p:xfrm", NS)
    if tag == "grpSp":
        return element.find("p:grpSpPr/a:xfrm", NS)
    return element.find("p:spPr/a:xfrm", NS)


def _shape_id(element: ET.Element) -> str | None:
    node = element.find(".//p:cNvPr", NS)
    if node is None:
        return None
    identifier = node.get("id")
    name = node.get("name", "")
    return f"{identifier}:{name}" if identifier else name or None


def audit_pptx(
    path: str | Path, require_notes: bool = False, strict_geometry: bool = False
) -> dict[str, Any]:
    source = Path(path)
    errors: list[str] = []
    warnings: list[str] = [
        "Static OOXML checks do not certify text fit, font substitution, visual parity, or scientific accuracy."
    ]
    report: dict[str, Any] = {
        "file": str(source),
        "ok": False,
        "errors": errors,
        "warnings": warnings,
        "slide_count": 0,
        "slide_size_emu": None,
        "slides": [],
        "parts": {},
    }
    if not source.is_file():
        errors.append(f"PPTX does not exist as a file: {source}")
        return report

    try:
        with zipfile.ZipFile(source) as package:
            names = set(package.namelist())
            report["parts"] = {
                "total": len(names),
                "layouts": sorted(n for n in names if n.startswith("ppt/slideLayouts/") and n.endswith(".xml")),
                "masters": sorted(n for n in names if n.startswith("ppt/slideMasters/") and n.endswith(".xml")),
                "themes": sorted(n for n in names if n.startswith("ppt/theme/") and n.endswith(".xml")),
                "notes": sorted(n for n in names if n.startswith("ppt/notesSlides/") and n.endswith(".xml")),
                "media": sorted(n for n in names if n.startswith("ppt/media/") and not n.endswith("/")),
                "charts": sorted(n for n in names if n.startswith("ppt/charts/") and n.endswith(".xml")),
            }
            for required in ("[Content_Types].xml", "ppt/presentation.xml", "_rels/.rels"):
                if required not in names:
                    errors.append(f"Missing required package part: {required}")

            xml_cache: dict[str, ET.Element] = {}
            relationships: dict[str, dict[str, dict[str, str]]] = {}

            def parse_xml(part: str) -> ET.Element | None:
                if part in xml_cache:
                    return xml_cache[part]
                if part not in names:
                    return None
                try:
                    root = ET.fromstring(package.read(part))
                    xml_cache[part] = root
                    return root
                except (ET.ParseError, KeyError, OSError) as exc:
                    errors.append(f"Cannot parse XML part {part}: {exc}")
                    return None

            for rels_part in sorted(n for n in names if n.endswith(".rels")):
                try:
                    source_part = _source_part(rels_part)
                except ValueError as exc:
                    errors.append(str(exc))
                    continue
                root = parse_xml(rels_part)
                if root is None:
                    continue
                rel_map: dict[str, dict[str, str]] = {}
                for rel in root.findall("pr:Relationship", NS):
                    rel_id = rel.get("Id", "")
                    target = rel.get("Target", "")
                    mode = rel.get("TargetMode", "Internal")
                    rel_type = rel.get("Type", "")
                    if not rel_id or not target or not rel_type:
                        errors.append(f"Incomplete relationship in {rels_part}: {rel_id!r}")
                        continue
                    if rel_id in rel_map:
                        errors.append(f"Duplicate relationship ID {rel_id} in {rels_part}")
                        continue
                    entry = {"type": rel_type, "mode": mode, "raw_target": target, "target": ""}
                    if mode.lower() != "external":
                        resolved = _resolve_target(source_part, target)
                        entry["target"] = resolved
                        if resolved.startswith("../") or resolved not in names:
                            errors.append(
                                f"Broken internal relationship {rel_id} in {rels_part}: {resolved}"
                            )
                    rel_map[rel_id] = entry
                relationships[source_part] = rel_map

            presentation = parse_xml("ppt/presentation.xml")
            if presentation is None:
                return report
            size = presentation.find("p:sldSz", NS)
            width = height = None
            if size is None:
                errors.append("Presentation has no p:sldSz slide dimensions.")
            else:
                try:
                    width, height = int(size.get("cx", "")), int(size.get("cy", ""))
                    if width <= 0 or height <= 0:
                        raise ValueError("non-positive dimensions")
                    report["slide_size_emu"] = {"cx": width, "cy": height}
                except ValueError as exc:
                    errors.append(f"Invalid slide dimensions: {exc}")

            presentation_rels = relationships.get("ppt/presentation.xml", {})
            slide_parts: list[str] = []
            for index, slide_id in enumerate(presentation.findall("p:sldIdLst/p:sldId", NS), 1):
                rel_id = slide_id.get(RID, "")
                rel = presentation_rels.get(rel_id)
                if rel is None:
                    errors.append(f"Slide {index} references missing relationship {rel_id!r}.")
                    continue
                if not rel["type"].endswith("/slide"):
                    errors.append(f"Slide {index} relationship {rel_id} is not a slide relationship.")
                    continue
                slide_parts.append(rel["target"])
            report["slide_count"] = len(slide_parts)
            if not slide_parts:
                errors.append("Presentation contains no addressable slides.")

            for number, slide_part in enumerate(slide_parts, 1):
                slide_report: dict[str, Any] = {
                    "slide_number": number,
                    "part": slide_part,
                    "layout": None,
                    "master": None,
                    "theme": None,
                    "notes_part": None,
                    "editable_object_count": 0,
                    "object_types": {},
                    "text": "",
                    "explicit_fonts": [],
                    "placeholders": [],
                    "out_of_bounds_candidates": [],
                }
                report["slides"].append(slide_report)
                slide = parse_xml(slide_part)
                if slide is None:
                    errors.append(f"Slide {number} cannot be parsed: {slide_part}")
                    continue
                slide_report["text"] = _text(slide)
                slide_rels = relationships.get(slide_part, {})
                layout_rel = next(
                    (rel for rel in slide_rels.values() if rel["type"].endswith("/slideLayout")), None
                )
                if layout_rel is None:
                    errors.append(f"Slide {number} has no slideLayout relationship: {slide_part}")
                else:
                    layout = layout_rel["target"]
                    slide_report["layout"] = layout
                    layout_rels = relationships.get(layout, {})
                    master_rel = next(
                        (rel for rel in layout_rels.values() if rel["type"].endswith("/slideMaster")), None
                    )
                    if master_rel is None:
                        errors.append(f"Slide {number} layout has no slideMaster relationship: {layout}")
                    else:
                        master = master_rel["target"]
                        slide_report["master"] = master
                        master_rels = relationships.get(master, {})
                        theme_rel = next(
                            (rel for rel in master_rels.values() if rel["type"].endswith("/theme")), None
                        )
                        if theme_rel is None:
                            errors.append(f"Slide {number} master has no theme relationship: {master}")
                        else:
                            slide_report["theme"] = theme_rel["target"]

                notes_rel = next(
                    (rel for rel in slide_rels.values() if rel["type"].endswith("/notesSlide")), None
                )
                if notes_rel is not None:
                    notes_part = notes_rel["target"]
                    slide_report["notes_part"] = notes_part
                    notes = parse_xml(notes_part)
                    if require_notes and (notes is None or not _meaningful_notes(notes)):
                        errors.append(f"Slide {number} has no meaningful notes text: {notes_part}")
                elif require_notes:
                    errors.append(f"Slide {number} has no notesSlide relationship.")

                shape_ids: set[str] = set()
                numeric_shape_ids: set[str] = set()
                tree = slide.find("p:cSld/p:spTree", NS)
                if tree is None:
                    errors.append(f"Slide {number} has no shape tree: {slide_part}")
                    continue
                for shape in list(tree):
                    tag = shape.tag.rsplit("}", 1)[-1]
                    if tag not in SHAPE_TAGS:
                        continue
                    slide_report["editable_object_count"] += 1
                    slide_report["object_types"][tag] = slide_report["object_types"].get(tag, 0) + 1
                    identity = _shape_id(shape)
                    raw_id_node = shape.find(".//p:cNvPr", NS)
                    raw_id = raw_id_node.get("id", "") if raw_id_node is not None else ""
                    if raw_id:
                        if raw_id in numeric_shape_ids:
                            errors.append(f"Slide {number} has duplicate numeric shape ID {raw_id!r}.")
                        numeric_shape_ids.add(raw_id)
                    if identity:
                        if identity in shape_ids:
                            errors.append(f"Slide {number} has duplicate shape identity {identity!r}.")
                        shape_ids.add(identity)
                    xfrm = _shape_xfrm(tag, shape)
                    if xfrm is not None and width is not None and height is not None:
                        off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
                        if off is not None and ext is not None:
                            try:
                                x, y = int(off.get("x", "")), int(off.get("y", ""))
                                cx, cy = int(ext.get("cx", "")), int(ext.get("cy", ""))
                                if x < 0 or y < 0 or cx < 0 or cy < 0 or x + cx > width or y + cy > height:
                                    finding = {
                                        "shape": identity,
                                        "box": [x, y, cx, cy],
                                        "message": "Geometry exceeds slide bounds; inspect render for intentional bleed/rotation.",
                                    }
                                    slide_report["out_of_bounds_candidates"].append(finding)
                                    message = f"Slide {number} out-of-bounds candidate: {identity!r} {finding['box']}"
                                    (errors if strict_geometry else warnings).append(message)
                            except ValueError:
                                errors.append(f"Slide {number} has non-integer shape geometry: {identity!r}")
                    placeholder = shape.find(".//p:ph", NS)
                    if placeholder is not None:
                        slide_report["placeholders"].append(
                            {"shape": identity, "type": placeholder.get("type", "body"), "idx": placeholder.get("idx")}
                        )
                slide_report["explicit_fonts"] = sorted(
                    {
                        node.get("typeface")
                        for node in slide.findall(".//a:latin", NS)
                        + slide.findall(".//a:ea", NS)
                        + slide.findall(".//a:cs", NS)
                        if node.get("typeface")
                    }
                )

            orphan_slides = sorted(
                n
                for n in names
                if n.startswith("ppt/slides/slide") and n.endswith(".xml") and n not in slide_parts
            )
            if orphan_slides:
                warnings.append(f"Slide parts not in presentation order: {orphan_slides}")
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        errors.append(f"Cannot open PPTX package {source}: {exc}")

    report["ok"] = not errors
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx")
    parser.add_argument("--json", dest="json_path")
    parser.add_argument("--require-notes", action="store_true")
    parser.add_argument("--strict-geometry", action="store_true")
    args = parser.parse_args(argv)
    report = audit_pptx(args.pptx, args.require_notes, args.strict_geometry)
    encoded = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.json_path:
        destination = Path(args.json_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(encoded, encoding="utf-8", newline="\n")
    print(encoded, end="")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
