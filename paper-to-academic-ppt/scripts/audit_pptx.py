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

from validate_deck import is_int, load_json, norm, validate
from text_layout import paragraph_height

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


def template_layout_parts(archive, presentation_part="ppt/presentation.xml"):
    """Flatten layouts across all masters in presentation order (matches builder indices)."""
    names = set(archive.namelist())
    if presentation_part not in names:
        return []
    root = xml(archive, presentation_part)
    rels = relationships(archive, presentation_part)
    result = []
    for node in root.findall("p:sldMasterIdLst/p:sldMasterId", NS):
        rid = node.get("{%s}id" % NS["r"])
        if rid not in rels:
            continue
        master = rels[rid][0]
        if master not in names:
            continue
        mrels = relationships(archive, master)
        mroot = xml(archive, master)
        for layout_node in mroot.findall("p:sldLayoutIdLst/p:sldLayoutId", NS):
            layout_rid = layout_node.get("{%s}id" % NS["r"])
            if layout_rid in mrels:
                result.append(mrels[layout_rid][0])
    return result


def shape_records(archive, part):
    """Read direct shape/picture bounds and explicit text sizes (stdlib only)."""
    root = xml(archive, part)
    tree = root.find(".//p:spTree", NS)
    if tree is None:
        return []
    records = []
    for shape in list(tree):
        kind = "sp" if shape.tag == "{%s}sp" % NS["p"] else "pic" if shape.tag == "{%s}pic" % NS["p"] else None
        if kind is None:
            continue
        c_nv_pr = shape.find(f"p:nv{'Pic' if kind == 'pic' else 'Sp'}Pr/p:cNvPr", NS)
        name = c_nv_pr.get("name", "") if c_nv_pr is not None else ""
        transform = shape.find("p:spPr/a:xfrm", NS)
        off = transform.find("a:off", NS) if transform is not None else None
        ext = transform.find("a:ext", NS) if transform is not None else None
        bounds = None
        if off is not None and ext is not None:
            try:
                bounds = tuple(int(value) for value in (off.get("x"), off.get("y"), ext.get("cx"), ext.get("cy")))
            except (TypeError, ValueError):
                bounds = None
        paragraphs = []
        body_pr = shape.find("p:txBody/a:bodyPr", NS)
        for paragraph in shape.findall("p:txBody/a:p", NS):
            text = "".join((node.text or "") for node in paragraph.findall(".//a:t", NS))
            default = paragraph.find("a:pPr/a:defRPr", NS)
            run = paragraph.find("a:r/a:rPr", NS)
            size_node = default if default is not None and default.get("sz") else run
            size = int(size_node.get("sz")) / 100.0 if size_node is not None and size_node.get("sz") else None
            bold = size_node is not None and size_node.get("b") in {"1", "true"}
            space_after_node = paragraph.find("a:pPr/a:spAft/a:spcPts", NS)
            space_after = int(space_after_node.get("val")) / 100.0 if space_after_node is not None else 0.0
            paragraphs.append({"text": text, "size": size, "bold": bold, "space_after": space_after})
        margins = {"lIns": 91440, "rIns": 91440, "tIns": 45720, "bIns": 45720}
        if body_pr is not None:
            for key in margins:
                if body_pr.get(key) is not None:
                    margins[key] = int(body_pr.get(key))
        records.append({"name": name, "kind": kind, "bounds": bounds,
                        "paragraphs": paragraphs, "margins": margins})
    return records


def geometry_audit(records, presentation):
    errors, warnings, details = [], [], []
    size = presentation.find("p:sldSz", NS)
    if size is None:
        return errors, warnings, details
    slide_w, slide_h = int(size.get("cx")), int(size.get("cy"))
    managed = [record for record in records if record["name"].startswith(
        ("Evidence Body ", "Evidence Title ", "Evidence Figure ", "Caption ", "Citations "))]
    seen = set()
    for record in records:
        name, bounds = record["name"], record["bounds"]
        if name in seen and name.startswith(("Evidence ", "Caption ", "Citations ")):
            errors.append(f"duplicate managed shape name {name!r}")
        seen.add(name)
        if bounds is not None:
            x, y, w, h = bounds
            if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > slide_w or y + h > slide_h:
                errors.append(f"shape {name!r} has nonpositive size or extends outside slide bounds")
        if record["paragraphs"] and bounds is not None and all(p["size"] for p in record["paragraphs"] if p["text"]):
            x, y, w, h = bounds
            margins = record["margins"]
            usable_w = (w - margins["lIns"] - margins["rIns"]) / 12700.0
            usable_h = (h - margins["tIns"] - margins["bIns"]) / 12700.0
            used = sum(paragraph_height(p["text"], usable_w, p["size"], p["bold"], p["space_after"])
                       for p in record["paragraphs"] if p["text"])
            if used > usable_h + 0.5:
                errors.append(f"shape {name!r} estimated text height {used:.1f}pt exceeds usable {usable_h:.1f}pt")
        for paragraph in record["paragraphs"]:
            font = paragraph["size"]
            if not font:
                continue
            if name.startswith("Evidence Body ") and font < 14:
                errors.append(f"body text in {name!r} is below 14pt")
            if name.startswith("Citations ") and font < 9:
                errors.append(f"citation text in {name!r} is below 9pt")
            if name.startswith("Caption ") and font < 8:
                errors.append(f"caption text in {name!r} is below 8pt")
        details.append({"name": name, "kind": record["kind"], "bounds_emu": bounds})
    for i, first in enumerate(managed):
        if first["bounds"] is None:
            continue
        for second in managed[i + 1:]:
            if second["bounds"] is None:
                continue
            a, b = first["bounds"], second["bounds"]
            if a[0] < b[0] + b[2] and a[0] + a[2] > b[0] and a[1] < b[1] + b[3] and a[1] + a[3] > b[1]:
                errors.append(f"managed shapes overlap: {first['name']!r} and {second['name']!r}")
    return errors, warnings, details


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
        template_layouts = template_layout_parts(archive)
        adaptation = bool(spec["slides"]) and "source_slide" in spec["slides"][0]
        if adaptation:
            ordered_specs = sorted(spec["slides"], key=lambda item: item.get("source_slide", 0))
            slide_specs = {index + 1: slide for index, slide in enumerate(ordered_specs)}
        else:
            slide_specs = {index + 1: slide for index, slide in enumerate(spec["slides"])}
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
                if is_int(expected_layout) and not slide_spec.get("source_slide"):
                    if expected_layout >= len(template_layouts) or layout_part != template_layouts[expected_layout]:
                        errors.append(f"{path}: slide does not use template layout index {expected_layout}")
            records = shape_records(archive, part)
            geometry_errors, geometry_warnings, geometry_details = geometry_audit(records, presentation)
            errors.extend(f"{path}: {message}" for message in geometry_errors)
            warnings.extend(f"{path}: {message}" for message in geometry_warnings)
            details.append({"slide": index + 1, "part": part, "layout": actual_layout, "notes_part": notes_part,
                            "shapes": geometry_details})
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
        spec = load_json(args.spec)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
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
