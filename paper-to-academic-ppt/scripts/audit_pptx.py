#!/usr/bin/env python3
"""Audit actual PPTX package text, notes, layouts, and source-image inclusion."""
from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from validate_deck import norm, validate

NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def xml(archive, name):
    return ET.fromstring(archive.read(name))


def relationships(archive, part):
    directory, filename = posixpath.split(part)
    rel_name = posixpath.join(directory, "_rels", filename + ".rels")
    if rel_name not in archive.namelist():
        return {}
    root = xml(archive, rel_name)
    result = {}
    for rel in root.findall("pr:Relationship", NS):
        target = rel.get("Target", "")
        resolved = target if target.startswith("/") else posixpath.normpath(posixpath.join(directory, target))
        result[rel.get("Id")] = (resolved.lstrip("/"), rel.get("Type", ""))
    return result


def part_text(archive, part):
    root = xml(archive, part)
    return " ".join((node.text or "") for node in root.findall(".//a:t", NS))


def related_part(archive, part, suffix):
    for target, kind in relationships(archive, part).values():
        if kind.endswith("/" + suffix):
            return target
    return None


def slide_order(archive):
    presentation = "ppt/presentation.xml"
    root = xml(archive, presentation)
    rels = relationships(archive, presentation)
    order = []
    for node in root.findall(".//p:sldId", NS):
        rid = node.get("{%s}id" % NS["r"])
        if rid in rels:
            order.append(rels[rid][0])
    return order, root


def file_hash(data):
    return hashlib.sha256(data).hexdigest()


def audit(pptx, spec, assets_root=None):
    errors, warnings = [], []
    spec_errors, spec_warnings = validate(spec)
    errors.extend("spec: " + x for x in spec_errors)
    warnings.extend("spec: " + x for x in spec_warnings)
    if spec_errors:
        return errors, warnings, {}
    try:
        archive = zipfile.ZipFile(pptx)
    except (OSError, zipfile.BadZipFile) as exc:
        return [f"pptx: cannot open package: {exc}"], warnings, {}
    with archive:
        names = set(archive.namelist())
        if "ppt/presentation.xml" not in names or "[Content_Types].xml" not in names:
            return ["pptx: missing presentation or content types"], warnings, {}
        try:
            order, presentation = slide_order(archive)
        except (ET.ParseError, KeyError) as exc:
            return [f"pptx: unreadable presentation relationships: {exc}"], warnings, {}
        if len(order) != spec["slide_count"]:
            errors.append(f"pptx: expected {spec['slide_count']} slides, found {len(order)}")
        masters = [n for n in names if n.startswith("ppt/slideMasters/slideMaster") and n.endswith(".xml")]
        layouts = [n for n in names if n.startswith("ppt/slideLayouts/slideLayout") and n.endswith(".xml")]
        if not masters or not layouts:
            errors.append("pptx: actual slide master/layout parts are missing")
        media_hashes = {file_hash(archive.read(name)): name for name in names if name.startswith("ppt/media/")}
        details = []
        adaptation = bool(spec["slides"]) and "source_slide" in spec["slides"][0]
        slide_specs = {
            (slide["source_slide"] if adaptation else index + 1): slide
            for index, slide in enumerate(spec["slides"])
        }
        for index, part in enumerate(order):
            slide_spec = slide_specs.get(index + 1)
            if slide_spec is None:
                continue
            path = f"slide {index + 1}"
            try:
                visible = part_text(archive, part)
            except ET.ParseError as exc:
                errors.append(f"{path}: invalid slide XML: {exc}")
                continue
            expected = [("title", slide_spec["title"]), ("claim", slide_spec["claim"]["text"])]
            expected += [("bullet " + b["id"], b["text"]) for b in slide_spec.get("bullets", [])]
            expected += [("citation", c["text"]) for c in slide_spec.get("citations", [])]
            for figure in slide_spec.get("figures", []):
                expected.append(("figure caption " + figure["id"], figure["label"]))
                expected.append(("figure caption text " + figure["id"], figure["caption"]))
                expected.append(("figure attribution " + figure["id"], figure["attribution"]))
                asset = Path(figure["asset_path"])
                if not asset.is_absolute():
                    asset = (assets_root or Path.cwd()) / asset
                if not asset.is_file():
                    errors.append(f"{path}: source asset unavailable for audit: {asset}")
                elif file_hash(asset.read_bytes()) not in media_hashes:
                    errors.append(f"{path}: source image bytes not found in PPTX media for {figure['id']}")
            for label, value in expected:
                if norm(value) not in norm(visible):
                    errors.append(f"{path}: expected editable {label} text not found")
            notes_part = related_part(archive, part, "notesSlide")
            if not notes_part:
                errors.append(f"{path}: native notes part missing")
            else:
                notes_text = part_text(archive, notes_part)
                if norm(slide_spec["notes"]["text"]) not in norm(notes_text):
                    errors.append(f"{path}: expected native speaker notes not found")
            layout_part = related_part(archive, part, "slideLayout")
            actual_layout = None
            if not layout_part:
                errors.append(f"{path}: slide layout relationship missing")
            else:
                layout_root = xml(archive, layout_part)
                c_sld = layout_root.find("p:cSld", NS)
                actual_layout = c_sld.get("name") if c_sld is not None else None
                expected_layout = slide_spec.get("layout")
                if isinstance(expected_layout, str) and actual_layout != expected_layout and not slide_spec.get("source_slide"):
                    errors.append(f"{path}: expected layout {expected_layout!r}, found {actual_layout!r}")
            details.append({"slide": index + 1, "part": part, "layout": actual_layout, "notes_part": notes_part})
        size = presentation.find("p:sldSz", NS)
        metadata = {"slide_count": len(order), "master_count": len(masters), "layout_count": len(layouts),
                    "slide_size": dict(size.attrib) if size is not None else None, "slides": details}
    return errors, warnings, metadata


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx", type=Path)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--assets-root", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [f"spec: {exc}"], "warnings": []}, ensure_ascii=False, indent=2))
        return 2
    root = args.assets_root or args.spec.parent
    errors, warnings, metadata = audit(args.pptx, spec, root)
    report = {"valid": not errors, "errors": errors, "warnings": warnings, "metadata": metadata,
              "scientific_correctness": "not_certified_by_this_audit", "rendered_pdf_png": "not_checked_by_this_audit"}
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
