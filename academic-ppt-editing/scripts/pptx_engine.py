#!/usr/bin/env python3
"""Deterministic editable-PPTX builder and package-preserving OOXML editor.

Commands: build (python-pptx), edit/adapt (direct OPC/OOXML). No network, installs,
rendering claims, or scientific validation. See references/engine-schema.md.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import math
import os
import posixpath
import re
import sys
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree as ET

try:
    from pptx_audit import audit_pptx
except ModuleNotFoundError:  # Support importlib-based test/module loading too.
    import importlib.util
    _spec = importlib.util.spec_from_file_location("local_pptx_audit", Path(__file__).with_name("pptx_audit.py"))
    if _spec is None or _spec.loader is None:
        raise
    _audit_module = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_audit_module)
    audit_pptx = _audit_module.audit_pptx

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
XML = "http://www.w3.org/XML/1998/namespace"
NS = {"a": A, "p": P, "r": R, "pr": PR, "ct": CT}
for prefix, uri in (("a", A), ("p", P), ("r", R), ("pr", PR), ("ct", CT)):
    ET.register_namespace(prefix, uri)
EMU_PER_INCH = 914400
EMU_PER_PT = 12700
SHAPE_TAGS = {f"{{{P}}}{x}" for x in ("sp", "pic", "graphicFrame", "cxnSp", "grpSp")}
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".gif": "image/gif", ".bmp": "image/bmp", ".tif": "image/tiff",
               ".tiff": "image/tiff"}


class EngineError(ValueError):
    pass


def qn(uri: str, tag: str) -> str:
    return f"{{{uri}}}{tag}"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_hash(path: str | Path) -> str:
    return sha256(Path(path).read_bytes())


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _finite_json_number(value):
    raise ValueError(f"Non-finite JSON number is not allowed: {value}")


def read_json(path: str | Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                          object_pairs_hook=_unique_json_object,
                          parse_constant=_finite_json_number)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise EngineError(f"Cannot read JSON {path}: {exc}") from exc


def write_json(path: str | Path, value: Any) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(destination.name + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, destination)


def rels_part(part: str) -> str:
    return posixpath.join(posixpath.dirname(part), "_rels", posixpath.basename(part) + ".rels")


def resolve_target(source_part: str, target: str) -> str:
    if target.startswith("/"):
        return posixpath.normpath(target.lstrip("/"))
    return posixpath.normpath(posixpath.join(posixpath.dirname(source_part), target))


def relative_target(source_part: str, target_part: str) -> str:
    return posixpath.relpath(target_part, posixpath.dirname(source_part))


def xml_bytes(root: ET.Element) -> bytes:
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


class Package:
    """In-memory OPC package; unmodified parts retain their original bytes."""

    def __init__(self, parts: dict[str, bytes]):
        self.parts = dict(parts)
        self.import_maps: dict[tuple[int, str], str] = {}

    @classmethod
    def load(cls, path: str | Path) -> "Package":
        try:
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                if len(names) != len(set(names)):
                    raise EngineError(f"Duplicate ZIP member name in {path}")
                if archive.testzip() is not None:
                    raise EngineError(f"Corrupt ZIP member in {path}")
                return cls({n: archive.read(n) for n in names if not n.endswith("/")})
        except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
            raise EngineError(f"Cannot open PPTX package {path}: {exc}") from exc

    @classmethod
    def from_bytes(cls, data: bytes) -> "Package":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = archive.namelist()
                if len(names) != len(set(names)):
                    raise EngineError("Duplicate ZIP member name in generated PPTX package")
                return cls({n: archive.read(n) for n in names if not n.endswith("/")})
        except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
            raise EngineError(f"Cannot parse generated PPTX package: {exc}") from exc

    def xml(self, part: str) -> ET.Element:
        try:
            return ET.fromstring(self.parts[part])
        except (KeyError, ET.ParseError) as exc:
            raise EngineError(f"Cannot parse required XML part {part}: {exc}") from exc

    def put_xml(self, part: str, root: ET.Element) -> None:
        self.parts[part] = xml_bytes(root)

    def relationships(self, part: str) -> list[ET.Element]:
        rp = rels_part(part)
        if rp not in self.parts:
            return []
        return list(self.xml(rp).findall("pr:Relationship", NS))

    def put_relationships(self, part: str, relationships: Iterable[ET.Element]) -> None:
        root = ET.Element(qn(PR, "Relationships"))
        for rel in relationships:
            root.append(rel)
        self.put_xml(rels_part(part), root)

    def new_rid(self, part: str) -> str:
        used = {rel.get("Id") for rel in self.relationships(part)}
        number = 1
        while f"rId{number}" in used:
            number += 1
        return f"rId{number}"

    def allocate_part(self, desired: str) -> str:
        if desired not in self.parts:
            return desired
        directory, basename = posixpath.split(desired)
        match = re.match(r"^(.*?)(\d+)(\.[^.]+)$", basename)
        if match:
            prefix, _, suffix = match.groups()
        else:
            stem, suffix = posixpath.splitext(basename)
            prefix = stem + "_import"
        number = 1
        while True:
            candidate = posixpath.join(directory, f"{prefix}{number}{suffix}")
            if candidate not in self.parts:
                return candidate
            number += 1

    def _content_type(self, source: "Package", part: str) -> tuple[str, str]:
        root = source.xml("[Content_Types].xml")
        part_name = "/" + part
        for node in root.findall("ct:Override", NS):
            if node.get("PartName") == part_name:
                return "override", node.get("ContentType", "application/octet-stream")
        extension = posixpath.splitext(part)[1].lstrip(".").lower()
        for node in root.findall("ct:Default", NS):
            if node.get("Extension", "").lower() == extension:
                return "default", node.get("ContentType", "application/octet-stream")
        return "default", "application/octet-stream"

    def _ensure_content_type(self, source: "Package", old_part: str, new_part: str) -> None:
        kind, content_type = self._content_type(source, old_part)
        root = self.xml("[Content_Types].xml")
        part_name = "/" + new_part
        for node in root.findall("ct:Override", NS):
            if node.get("PartName") == part_name:
                return
        extension = posixpath.splitext(new_part)[1].lstrip(".").lower()
        matching_default = next((n for n in root.findall("ct:Default", NS)
                                 if n.get("Extension", "").lower() == extension), None)
        if kind == "default" and matching_default is None:
            node = ET.SubElement(root, qn(CT, "Default"))
            node.set("Extension", extension)
            node.set("ContentType", content_type)
        elif kind == "override" or matching_default.get("ContentType") != content_type:
            node = ET.SubElement(root, qn(CT, "Override"))
            node.set("PartName", part_name)
            node.set("ContentType", content_type)
        self.put_xml("[Content_Types].xml", root)

    def import_part(self, source: "Package", old_part: str,
                    skip_rel_suffixes: frozenset[str] = frozenset()) -> str:
        """Copy a part graph, allocating collision-free names and repairing targets."""
        key = (id(source), old_part)
        if key in self.import_maps:
            return self.import_maps[key]
        if old_part not in source.parts:
            raise EngineError(f"Related part is missing from source package: {old_part}")
        new_part = self.allocate_part(old_part)
        self.import_maps[key] = new_part
        self.parts[new_part] = source.parts[old_part]
        self._ensure_content_type(source, old_part, new_part)
        new_rels: list[ET.Element] = []
        for old_rel in source.relationships(old_part):
            rel_type = old_rel.get("Type", "")
            if any(rel_type.endswith(suffix) for suffix in skip_rel_suffixes):
                continue
            rel = ET.Element(qn(PR, "Relationship"), dict(old_rel.attrib))
            if old_rel.get("TargetMode", "Internal").lower() != "external":
                old_target = resolve_target(old_part, old_rel.get("Target", ""))
                new_target = self.import_part(source, old_target, skip_rel_suffixes)
                rel.set("Target", relative_target(new_part, new_target))
            new_rels.append(rel)
        if new_rels or rels_part(old_part) in source.parts:
            self.put_relationships(new_part, new_rels)
        return new_part

    def save(self, path: str | Path) -> None:
        """Write a new deterministic ZIP: sorted names and fixed metadata."""
        destination = Path(path)
        if destination.exists():
            raise EngineError(f"Refusing to overwrite existing output: {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp = destination.with_name(destination.name + ".tmp")
        try:
            with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as out:
                for name in sorted(self.parts):
                    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = 0o600 << 16
                    out.writestr(info, self.parts[name])
            os.replace(temp, destination)
        finally:
            if temp.exists():
                temp.unlink()


def presentation_slide_parts(package: Package) -> list[str]:
    presentation = package.xml("ppt/presentation.xml")
    relationships = {r.get("Id"): r for r in package.relationships("ppt/presentation.xml")}
    result = []
    for node in presentation.findall("p:sldIdLst/p:sldId", NS):
        rid = node.get(qn(R, "id"), "")
        rel = relationships.get(rid)
        if rel is None or not rel.get("Type", "").endswith("/slide"):
            raise EngineError(f"Presentation slide relationship is missing or invalid: {rid}")
        result.append(resolve_target("ppt/presentation.xml", rel.get("Target", "")))
    if not result:
        raise EngineError("Presentation has no slides.")
    return result


def slide_at(package: Package, number: Any) -> str:
    if isinstance(number, bool) or not isinstance(number, int):
        raise EngineError("slide must be a 1-based integer.")
    slides = presentation_slide_parts(package)
    if number < 1 or number > len(slides):
        raise EngineError(f"slide {number} is outside 1..{len(slides)}")
    return slides[number - 1]


def shape_identity(shape: ET.Element) -> tuple[str, str]:
    node = shape.find(".//p:cNvPr", NS)
    return (node.get("id", ""), node.get("name", "")) if node is not None else ("", "")


def shapes_on_slide(root: ET.Element) -> list[ET.Element]:
    tree = root.find("p:cSld/p:spTree", NS)
    if tree is None:
        raise EngineError("Slide has no shape tree.")
    return [node for node in tree.iter() if node.tag in SHAPE_TAGS]


def find_shape(root: ET.Element, selector: Any) -> ET.Element:
    if not isinstance(selector, (str, int)) or isinstance(selector, bool) or not str(selector):
        raise EngineError("shape must be a non-empty shape name or numeric ID.")
    wanted = str(selector)
    matches = [s for s in shapes_on_slide(root) if wanted in shape_identity(s)]
    if len(matches) != 1:
        raise EngineError(f"Shape selector {wanted!r} matched {len(matches)} objects; use a unique name/ID.")
    return matches[0]


def shape_text(shape: ET.Element) -> str:
    body = shape.find("p:txBody", NS)
    if body is None:
        return ""
    return "\n".join("".join(t.text or "" for t in p.findall(".//a:t", NS))
                     for p in body.findall("a:p", NS))


def _make_run(text: str, run_template: ET.Element | None,
              end_template: ET.Element | None) -> ET.Element:
    run = ET.Element(qn(A, "r"))
    if run_template is not None:
        props = copy.deepcopy(run_template)
    elif end_template is not None:
        props = copy.deepcopy(end_template)
        props.tag = qn(A, "rPr")
    else:
        props = ET.Element(qn(A, "rPr"), {"lang": "en-US"})
    run.append(props)
    node = ET.SubElement(run, qn(A, "t"))
    node.text = text
    if text.startswith(" ") or text.endswith(" "):
        node.set(qn(XML, "space"), "preserve")
    return run


def set_shape_text(shape: ET.Element, text: Any) -> None:
    if not isinstance(text, str):
        raise EngineError("Replacement text must be a string.")
    body = shape.find("p:txBody", NS)
    if body is None:
        raise EngineError("Selected object has no editable text body.")
    paragraphs = body.findall("a:p", NS)
    p_template = copy.deepcopy(paragraphs[0]) if paragraphs else ET.Element(qn(A, "p"))
    run_props = p_template.find("a:r/a:rPr", NS)
    end_props = p_template.find("a:endParaRPr", NS)
    for node in list(p_template):
        if node.tag not in {qn(A, "pPr"), qn(A, "endParaRPr")}:
            p_template.remove(node)
    for paragraph in paragraphs:
        body.remove(paragraph)
    for line in text.split("\n"):
        paragraph = copy.deepcopy(p_template)
        paragraph.append(_make_run(line, run_props, end_props))
        body.append(paragraph)


def xfrm_for(shape: ET.Element) -> ET.Element | None:
    if shape.tag == qn(P, "graphicFrame"):
        return shape.find("p:xfrm", NS)
    if shape.tag == qn(P, "grpSp"):
        return shape.find("p:grpSpPr/a:xfrm", NS)
    return shape.find("p:spPr/a:xfrm", NS)


def read_xfrm(shape: ET.Element) -> list[int] | None:
    xfrm = xfrm_for(shape)
    if xfrm is None:
        return None
    off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
    if off is None or ext is None:
        return None
    try:
        return [int(off.get("x", "")), int(off.get("y", "")),
                int(ext.get("cx", "")), int(ext.get("cy", ""))]
    except ValueError as exc:
        raise EngineError(f"Invalid shape geometry: {exc}") from exc


def set_xfrm(shape: ET.Element, box: list[int]) -> None:
    if len(box) != 4 or min(box[2:]) <= 0:
        raise EngineError("A shape box requires positive width/height: [x,y,cx,cy] EMU.")
    xfrm = xfrm_for(shape)
    if xfrm is None:
        if shape.tag == qn(P, "graphicFrame"):
            xfrm = ET.Element(qn(P, "xfrm"))
            shape.insert(1, xfrm)
        else:
            prop_path = "p:grpSpPr" if shape.tag == qn(P, "grpSp") else "p:spPr"
            props = shape.find(prop_path, NS)
            if props is None:
                props = ET.SubElement(shape, qn(P, "grpSpPr" if shape.tag == qn(P, "grpSp") else "spPr"))
            xfrm = ET.Element(qn(A, "xfrm"))
            props.insert(0, xfrm)
    off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
    if off is None:
        off = ET.SubElement(xfrm, qn(A, "off"))
    if ext is None:
        ext = ET.SubElement(xfrm, qn(A, "ext"))
    off.set("x", str(box[0])); off.set("y", str(box[1]))
    ext.set("cx", str(box[2])); ext.set("cy", str(box[3]))


def inches_box(value: Any) -> list[int]:
    if not isinstance(value, list) or len(value) != 4:
        raise EngineError("box_inches must be [left,top,width,height].")
    try:
        numeric = [float(v) for v in value]
        if not all(math.isfinite(v) for v in numeric):
            raise EngineError("box_inches values must be finite.")
        box = [round(v * EMU_PER_INCH) for v in numeric]
    except (TypeError, ValueError) as exc:
        raise EngineError(f"Invalid box_inches: {exc}") from exc
    if min(box[2:]) <= 0:
        raise EngineError("box_inches width and height must be positive.")
    return box


def image_dimensions(data: bytes) -> tuple[int, int]:
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            return int(image.width), int(image.height)
    except Exception as exc:
        raise EngineError(f"Cannot determine bitmap dimensions with installed Pillow: {exc}") from exc


def contain_box(native: tuple[int, int], container: list[int]) -> list[int]:
    width, height = native
    if width <= 0 or height <= 0:
        raise EngineError("Image has non-positive dimensions.")
    x, y, cx, cy = container
    scale = min(cx / width, cy / height)
    w, h = max(1, round(width * scale)), max(1, round(height * scale))
    return [x + (cx - w) // 2, y + (cy - h) // 2, w, h]


def boxes_overlap(first, second):
    return (first[0] < second[0] + second[2] and first[0] + first[2] > second[0]
            and first[1] < second[1] + second[3] and first[1] + first[3] > second[1])


def character_units(text: str) -> float:
    total = 0.0
    for char in text:
        if char == "\t":
            total += 2.0
        elif char.isspace():
            total += 0.30
        elif unicodedata.east_asian_width(char) in {"W", "F"}:
            total += 1.0
        elif char.isupper() or char.isdigit():
            total += 0.60
        else:
            total += 0.52
    return total


def estimate_font_size(paragraphs: list[tuple[str, int]], box: list[int],
                       margins_pt: tuple[float, float, float, float], max_pt: float,
                       min_pt: float, line_spacing: float = 1.20) -> tuple[float, bool, list[dict[str, Any]]]:
    """Conservative deterministic estimate; not renderer/font-metric certification."""
    if (not math.isfinite(min_pt) or not math.isfinite(max_pt)
            or min_pt <= 0 or max_pt < min_pt):
        raise EngineError("Text fit requires finite 0 < min_pt <= max_pt.")
    usable_w = max(1.0, box[2] / EMU_PER_PT - margins_pt[0] - margins_pt[2])
    usable_h = max(1.0, box[3] / EMU_PER_PT - margins_pt[1] - margins_pt[3])
    details: list[dict[str, Any]] = []
    chosen = min_pt
    steps = round((max_pt - min_pt) * 2)
    for step in range(steps + 1):
        size = max_pt - step / 2
        total_height = 0.0
        details = []
        for text, level in paragraphs:
            width = max(1.0, usable_w - level * size * 0.8)
            lines = max(1, math.ceil(character_units(text) * size / width))
            height = lines * size * line_spacing + (2.0 if text else 0.0)
            total_height += height
            details.append({"text_characters": len(text), "estimated_lines": lines,
                            "estimated_height_pt": round(height, 2)})
        chosen = size
        if total_height <= usable_h:
            return size, True, details
    return chosen, False, details


def direct_text_fit(shape: ET.Element, operation: dict[str, Any], box: list[int]) -> dict[str, Any]:
    body = shape.find("p:txBody", NS)
    if body is None:
        raise EngineError("Text fit requires a text shape.")
    body_pr = body.find("a:bodyPr", NS)
    attrs = body_pr.attrib if body_pr is not None else {}
    margins = tuple(int(attrs.get(k, str(default))) / EMU_PER_PT
                    for k, default in (("lIns", 91440), ("tIns", 45720),
                                       ("rIns", 91440), ("bIns", 45720)))
    sizes = []
    for node in body.findall(".//a:rPr", NS) + body.findall(".//a:defRPr", NS):
        try:
            if node.get("sz"):
                sizes.append(int(node.get("sz", "")) / 100)
        except ValueError:
            pass
    max_pt = float(operation.get("max_pt", max(sizes) if sizes else 18.0))
    min_pt = float(operation.get("min_pt", max_pt))
    paragraphs = [("".join(t.text or "" for t in p.findall(".//a:t", NS)),
                   int(p.find("a:pPr", NS).get("lvl", "0")) if p.find("a:pPr", NS) is not None else 0)
                  for p in body.findall("a:p", NS)]
    size, fits, details = estimate_font_size(paragraphs, box, margins, max_pt, min_pt)
    policy = operation.get("on_overflow", "fail")
    if policy not in {"fail", "warn"}:
        raise EngineError("on_overflow must be fail or warn.")
    if not fits and policy == "fail":
        raise EngineError(f"Estimated text overflow remains at {min_pt} pt; no output written.")
    for run in body.findall(".//a:r", NS) + body.findall(".//a:fld", NS):
        props = run.find("a:rPr", NS)
        if props is None:
            props = ET.Element(qn(A, "rPr"), {"lang": "en-US"})
            run.insert(0, props)
        props.set("sz", str(round(size * 100)))
    for props in body.findall(".//a:defRPr", NS) + body.findall(".//a:endParaRPr", NS):
        props.set("sz", str(round(size * 100)))
    if body_pr is not None:
        body_pr.set("wrap", "square")
    return {"font_pt": size, "estimated_fit": fits, "paragraphs": details,
            "method": "deterministic character-weight estimate; rendered fit not certified",
            "warning": None if fits else "Estimated overflow remains at minimum font size."}


def add_internal_relationship(package: Package, source_part: str, rel_type: str,
                              target_part: str) -> str:
    relationships = package.relationships(source_part)
    rid = package.new_rid(source_part)
    node = ET.Element(qn(PR, "Relationship"), {"Id": rid, "Type": rel_type,
                      "Target": relative_target(source_part, target_part)})
    relationships.append(node)
    package.put_relationships(source_part, relationships)
    return rid


def add_image_to_slide(package: Package, slide_part: str, operation: dict[str, Any]) -> dict[str, Any]:
    path = Path(operation.get("path", ""))
    if not path.is_file():
        raise EngineError(f"Image does not exist: {path}")
    if operation.get("fit", "contain") != "contain":
        raise EngineError("Only proportional contain fitting is supported; crop/fill is not silently applied.")
    box = inches_box(operation.get("box_inches"))
    data = path.read_bytes()
    extension = path.suffix.lower()
    if extension not in IMAGE_TYPES:
        raise EngineError(f"Unsupported image extension {extension}; use PNG/JPEG/GIF/BMP/TIFF.")
    image_dimensions(data)
    fitted = contain_box(image_dimensions(data), box)
    media = package.allocate_part(posixpath.join("ppt/media", "image1" + extension))
    package.parts[media] = data
    ct = package.xml("[Content_Types].xml")
    ext = extension.lstrip(".")
    if not any(n.get("Extension", "").lower() == ext for n in ct.findall("ct:Default", NS)):
        node = ET.SubElement(ct, qn(CT, "Default")); node.set("Extension", ext)
        node.set("ContentType", IMAGE_TYPES[extension]); package.put_xml("[Content_Types].xml", ct)
    rid = add_internal_relationship(package, slide_part, R + "/image", media)
    root = package.xml(slide_part)
    ids = [int(i) for shape in shapes_on_slide(root) for i, _ in [shape_identity(shape)] if i.isdigit()]
    shape_id = max(ids + [1]) + 1
    name = operation.get("name", f"Inserted image {shape_id}")
    if not isinstance(name, str) or not name.strip():
        raise EngineError("Inserted image name must be a nonempty string.")
    if any(existing_name == name for _, existing_name in map(shape_identity, shapes_on_slide(root))):
        raise EngineError(f"An object named {name!r} already exists on the slide.")
    pic = ET.Element(qn(P, "pic"))
    nv = ET.SubElement(pic, qn(P, "nvPicPr"))
    c_nv_pr = ET.SubElement(nv, qn(P, "cNvPr"), {"id": str(shape_id), "name": name})
    if "alt_text" in operation:
        if not isinstance(operation["alt_text"], str):
            raise EngineError("alt_text must be a string when supplied.")
        c_nv_pr.set("descr", operation["alt_text"])
    ET.SubElement(nv, qn(P, "cNvPicPr"))
    ET.SubElement(nv, qn(P, "nvPr"))
    blip_fill = ET.SubElement(pic, qn(P, "blipFill"))
    ET.SubElement(blip_fill, qn(A, "blip"), {qn(R, "embed"): rid})
    stretch = ET.SubElement(blip_fill, qn(A, "stretch")); ET.SubElement(stretch, qn(A, "fillRect"))
    ET.SubElement(pic, qn(P, "spPr"))
    set_xfrm(pic, fitted)
    geom = ET.SubElement(pic.find("p:spPr", NS), qn(A, "prstGeom"), {"prst": "rect"})
    ET.SubElement(geom, qn(A, "avLst"))
    root.find("p:cSld/p:spTree", NS).append(pic)
    package.put_xml(slide_part, root)
    return {"image": str(path), "image_sha256": sha256(data), "media_part": media,
            "relationship": rid, "shape_id": shape_id, "shape_name": name,
            "alt_text": operation.get("alt_text"),
            "container_emu": box, "fitted_box_emu": fitted, "fit": "contain", "crop": "none"}


def _ensure_media_content_type(package: Package, media_part: str, extension: str) -> None:
    content_type = IMAGE_TYPES[extension]
    root = package.xml("[Content_Types].xml")
    ext = extension.lstrip(".")
    matching = next((n for n in root.findall("ct:Default", NS)
                     if n.get("Extension", "").lower() == ext), None)
    if matching is None:
        node = ET.SubElement(root, qn(CT, "Default"))
        node.set("Extension", ext); node.set("ContentType", content_type)
        package.put_xml("[Content_Types].xml", root)
    elif matching.get("ContentType") != content_type:
        part_name = "/" + media_part
        if not any(n.get("PartName") == part_name for n in root.findall("ct:Override", NS)):
            node = ET.SubElement(root, qn(CT, "Override"))
            node.set("PartName", part_name); node.set("ContentType", content_type)
            package.put_xml("[Content_Types].xml", root)


def _remove_content_type_override(package: Package, part: str) -> None:
    root = package.xml("[Content_Types].xml")
    changed = False
    for node in list(root.findall("ct:Override", NS)):
        if node.get("PartName") == "/" + part:
            root.remove(node); changed = True
    if changed:
        package.put_xml("[Content_Types].xml", root)


def _relationship_sources(package: Package) -> list[str]:
    sources = [""] if "_rels/.rels" in package.parts else []
    sources.extend(part for part in package.parts
                   if not part.endswith(".rels") and rels_part(part) in package.parts)
    return sources


def _internal_references(package: Package, target_part: str) -> list[tuple[str, str]]:
    references = []
    for source in _relationship_sources(package):
        for rel in package.relationships(source):
            if rel.get("TargetMode", "Internal").lower() == "external":
                continue
            if resolve_target(source, rel.get("Target", "")) == target_part:
                references.append((source, rel.get("Id", "")))
    return references


def replace_image_on_slide(package: Package, slide_part: str, root: ET.Element,
                           operation: dict[str, Any], shape: ET.Element) -> dict[str, Any]:
    """Replace an existing p:pic's media atomically, preserving identity and notes."""
    id_text, shape_name = shape_identity(shape)
    shape_id: int | str = int(id_text) if id_text.isdigit() else id_text
    if shape.tag != qn(P, "pic"):
        raise EngineError(f"replace_image target {shape_name or id_text!r} is not a p:pic picture.")
    fit = operation.get("fit", "contain")
    if fit != "contain":
        raise EngineError("replace_image supports only fit='contain'; crop/fill/stretch is not silently applied.")
    path_value = operation.get("path")
    if not isinstance(path_value, str) or not path_value.strip():
        raise EngineError("replace_image requires a nonempty image path.")
    path = Path(path_value)
    if not path.is_file():
        raise EngineError(f"Image does not exist: {path}")
    extension = path.suffix.lower()
    if extension not in IMAGE_TYPES:
        raise EngineError(f"Unsupported image extension {extension}; use PNG/JPEG/GIF/BMP/TIFF.")
    data = path.read_bytes()
    if not data:
        raise EngineError(f"Image file is empty: {path}")
    new_pixel_size = image_dimensions(data)
    if min(new_pixel_size) <= 0:
        raise EngineError("Replacement image has non-positive dimensions.")
    if "box_inches" in operation:
        container = inches_box(operation["box_inches"])
        container_source = "box_inches"
    else:
        container = read_xfrm(shape)
        container_source = "original_shape"
        if container is None:
            raise EngineError("Picture has no explicit geometry; supply box_inches to define the container.")
    if (not isinstance(container, list) or len(container) != 4
            or any(isinstance(v, bool) or not isinstance(v, int) or not math.isfinite(v) for v in container)):
        raise EngineError("Picture container geometry must be four finite integers (EMU).")
    if container[2] <= 0 or container[3] <= 0:
        raise EngineError("Picture container width and height must be positive.")
    fitted = contain_box(new_pixel_size, container)

    blip_fill = shape.find("p:blipFill", NS)
    blip = blip_fill.find("a:blip", NS) if blip_fill is not None else None
    if blip is None:
        raise EngineError("Selected picture has no a:blip element.")
    old_rid = blip.get(qn(R, "embed"))
    if not old_rid:
        raise EngineError("Selected picture has no embedded image relationship (r:embed).")
    slide_rels = package.relationships(slide_part)
    old_rel = next((r for r in slide_rels if r.get("Id") == old_rid), None)
    if old_rel is None:
        raise EngineError(f"Picture relationship {old_rid!r} is missing from the slide relationships.")
    if old_rel.get("TargetMode", "Internal").lower() == "external":
        raise EngineError("Cannot replace an externally linked picture; only embedded images are supported.")
    if not old_rel.get("Type", "").endswith("/image"):
        raise EngineError(f"Picture relationship {old_rid!r} is not an image relationship.")
    old_media = resolve_target(slide_part, old_rel.get("Target", ""))
    if old_media not in package.parts:
        raise EngineError(f"Existing picture media part is missing: {old_media}")
    old_data = package.parts[old_media]
    old_hash = sha256(old_data)
    try:
        old_pixel_size = list(image_dimensions(old_data))
    except EngineError:
        old_pixel_size = None
    old_box = read_xfrm(shape)
    c_nv_pr = shape.find("p:nvPicPr/p:cNvPr", NS)
    alt_text = c_nv_pr.get("descr") if c_nv_pr is not None else None

    media = package.allocate_part(posixpath.join("ppt/media", "image1" + extension))
    package.parts[media] = data
    _ensure_media_content_type(package, media, extension)
    new_rid = add_internal_relationship(package, slide_part, R + "/image", media)
    blip.set(qn(R, "embed"), new_rid)
    removed_crop = False
    src_rect = blip_fill.find("a:srcRect", NS)
    if src_rect is not None:
        blip_fill.remove(src_rect); removed_crop = True
    set_xfrm(shape, fitted)
    package.put_xml(slide_part, root)

    old_rid_in_use = any(value == old_rid for node in root.iter()
                         for key, value in node.attrib.items() if key.startswith("{" + R + "}"))
    old_rel_removed = False
    if not old_rid_in_use:
        remaining_rels = [r for r in package.relationships(slide_part) if r.get("Id") != old_rid]
        package.put_relationships(slide_part, remaining_rels)
        old_rel_removed = True
    remaining_refs = _internal_references(package, old_media)
    old_media_shared = bool(remaining_refs)
    old_media_removed = False
    if not old_media_shared and old_media != media and rels_part(old_media) not in package.parts:
        package.parts.pop(old_media, None)
        _remove_content_type_override(package, old_media)
        old_media_removed = True
    return {"image": str(path), "image_sha256": sha256(data), "media_part": media,
            "relationship": new_rid, "shape_id": shape_id, "shape_name": shape_name,
            "alt_text": alt_text, "alt_text_preserved": True,
            "old_media_part": old_media, "old_media_sha256": old_hash,
            "old_pixel_size": old_pixel_size, "old_box_emu": old_box,
            "old_relationship": old_rid, "old_relationship_removed": old_rel_removed,
            "old_media_shared": old_media_shared, "old_media_removed": old_media_removed,
            "new_pixel_size": list(new_pixel_size), "container_emu": container,
            "container_source": container_source, "fitted_box_emu": fitted,
            "fit": "contain", "crop": "none", "removed_source_crop": removed_crop}


def add_textbox_to_slide(package: Package, slide_part: str, operation: dict[str, Any]) -> dict[str, Any]:
    text = operation.get("text")
    if not isinstance(text, str) or not text.strip():
        raise EngineError("add_textbox requires nonempty string text.")
    box = inches_box(operation.get("box_inches"))
    font_pt = operation.get("font_pt", 18)
    if isinstance(font_pt, bool) or not isinstance(font_pt, (int, float)) or not math.isfinite(font_pt) or font_pt <= 0:
        raise EngineError("font_pt must be a finite positive number.")
    bold = operation.get("bold", False)
    if not isinstance(bold, bool):
        raise EngineError("bold must be a boolean.")
    root = package.xml(slide_part)
    existing = shapes_on_slide(root)
    ids = [int(i) for shape in existing for i, _ in [shape_identity(shape)] if i.isdigit()]
    shape_id = max(ids + [1]) + 1
    name = operation.get("name", f"Inserted text {shape_id}")
    if not isinstance(name, str) or not name.strip():
        raise EngineError("Inserted textbox name must be a nonempty string.")
    if any(existing_name == name for _, existing_name in map(shape_identity, existing)):
        raise EngineError(f"An object named {name!r} already exists on the slide.")
    sp = ET.Element(qn(P, "sp"))
    nv = ET.SubElement(sp, qn(P, "nvSpPr"))
    c_nv_pr = ET.SubElement(nv, qn(P, "cNvPr"), {"id": str(shape_id), "name": name})
    if "alt_text" in operation:
        if not isinstance(operation["alt_text"], str):
            raise EngineError("alt_text must be a string when supplied.")
        c_nv_pr.set("descr", operation["alt_text"])
    ET.SubElement(nv, qn(P, "cNvSpPr"), {"txBox": "1"})
    ET.SubElement(nv, qn(P, "nvPr"))
    sp_pr = ET.SubElement(sp, qn(P, "spPr"))
    set_xfrm(sp, box)
    geometry = ET.SubElement(sp_pr, qn(A, "prstGeom"), {"prst": "rect"})
    ET.SubElement(geometry, qn(A, "avLst"))
    ET.SubElement(sp_pr, qn(A, "noFill"))
    tx_body = ET.SubElement(sp, qn(P, "txBody"))
    body_pr = ET.SubElement(tx_body, qn(A, "bodyPr"), {
        "wrap": "square", "lIns": "91440", "tIns": "45720", "rIns": "91440", "bIns": "45720"})
    ET.SubElement(body_pr, qn(A, "noAutofit"))
    ET.SubElement(tx_body, qn(A, "lstStyle"))
    for line in text.split("\n"):
        paragraph = ET.SubElement(tx_body, qn(A, "p"))
        run = ET.SubElement(paragraph, qn(A, "r"))
        run_props = ET.SubElement(run, qn(A, "rPr"), {"lang": "en-US", "sz": str(round(font_pt * 100))})
        if bold:
            run_props.set("b", "1")
        node = ET.SubElement(run, qn(A, "t"))
        node.text = line
        if line.startswith(" ") or line.endswith(" "):
            node.set(qn(XML, "space"), "preserve")
    root.find("p:cSld/p:spTree", NS).append(sp)
    record: dict[str, Any] = {"text": text, "box_emu": box, "shape_id": shape_id, "shape_name": name,
                              "font_pt": float(font_pt), "bold": bold,
                              "alt_text": operation.get("alt_text")}
    if operation.get("fit"):
        record["text_fit"] = direct_text_fit(sp, operation["fit"] if isinstance(operation["fit"], dict) else {}, box)
    package.put_xml(slide_part, root)
    return record


def notes_factory() -> Package:
    try:
        from pptx import Presentation
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.notes_slide.notes_text_frame.text = "placeholder"
        stream = io.BytesIO(); prs.save(stream)
        return Package.from_bytes(stream.getvalue())
    except Exception as exc:
        raise EngineError(f"Cannot create notes support parts with python-pptx: {exc}") from exc


def ensure_notes_part(package: Package, slide_part: str) -> tuple[str, bool]:
    for rel in package.relationships(slide_part):
        if rel.get("Type", "").endswith("/notesSlide"):
            return resolve_target(slide_part, rel.get("Target", "")), False
    factory = notes_factory()
    notes = factory.parts and "ppt/notesSlides/notesSlide1.xml"
    imported = package.import_part(factory, notes, frozenset({"/slide"}))
    add_internal_relationship(package, imported, R + "/slide", slide_part)
    add_internal_relationship(package, slide_part, R + "/notesSlide", imported)
    master = next((resolve_target(imported, r.get("Target", "")) for r in package.relationships(imported)
                   if r.get("Type", "").endswith("/notesMaster")), None)
    if master and not any(r.get("Type", "").endswith("/notesMaster")
                          for r in package.relationships("ppt/presentation.xml")):
        add_internal_relationship(package, "ppt/presentation.xml", R + "/notesMaster", master)
    return imported, True


def set_notes(package: Package, slide_part: str, text: Any) -> dict[str, Any]:
    notes_part, created = ensure_notes_part(package, slide_part)
    root = package.xml(notes_part)
    bodies = [s for s in shapes_on_slide(root)
              if (s.find(".//p:ph", NS) is not None and s.find(".//p:ph", NS).get("type") == "body")]
    if len(bodies) != 1:
        raise EngineError(f"Notes part {notes_part} does not have exactly one body placeholder.")
    before = shape_text(bodies[0])
    set_shape_text(bodies[0], text)
    package.put_xml(notes_part, root)
    return {"notes_part": notes_part, "created_notes_part": created, "before": before, "after": text}


def apply_operation(package: Package, operation: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(operation, dict):
        raise EngineError("Each edit operation must be an object.")
    kind = operation.get("op")
    slide_part = slide_at(package, operation.get("slide"))
    root = package.xml(slide_part)
    record: dict[str, Any] = {"op": kind, "slide": operation.get("slide"), "slide_part": slide_part,
                              "operator_tool": "scripts/pptx_engine.py direct OPC/OOXML"}
    for metadata_key in ("reason", "source_ids", "timestamp"):
        if metadata_key in operation:
            record[metadata_key] = operation[metadata_key]
    if kind == "delete_slide":
        record.update(delete_slides_from_package(package, [operation.get("slide")]))
        return record
    if kind == "add_image":
        result = add_image_to_slide(package, slide_part, operation)
        record.update(result); return record
    if kind == "add_textbox":
        result = add_textbox_to_slide(package, slide_part, operation)
        record.update(result); return record
    if kind == "set_notes":
        record.update(set_notes(package, slide_part, operation.get("text"))); return record
    shape = find_shape(root, operation.get("shape"))
    record["shape"] = shape_identity(shape)[1] or shape_identity(shape)[0]
    if kind == "replace_image":
        record.update(replace_image_on_slide(package, slide_part, root, operation, shape))
        return record
    if kind == "replace_text":
        before = shape_text(shape)
        set_shape_text(shape, operation.get("text"))
        record.update({"before": before, "after": operation.get("text")})
        if operation.get("fit"):
            box = inches_box(operation["box_inches"]) if "box_inches" in operation else read_xfrm(shape)
            if box is None:
                raise EngineError("Text fit needs explicit geometry or box_inches for an inherited shape.")
            record["text_fit"] = direct_text_fit(shape, operation["fit"] if isinstance(operation["fit"], dict) else {}, box)
        package.put_xml(slide_part, root)
    elif kind == "fit_text":
        box = inches_box(operation["box_inches"]) if "box_inches" in operation else read_xfrm(shape)
        if box is None:
            raise EngineError("Text fit needs explicit geometry or box_inches for an inherited shape.")
        record["text_fit"] = direct_text_fit(shape, operation, box)
        package.put_xml(slide_part, root)
    elif kind == "move_shape":
        before = read_xfrm(shape); box = inches_box(operation.get("box_inches"))
        set_xfrm(shape, box); package.put_xml(slide_part, root)
        record.update({"before_box_emu": before, "after_box_emu": box})
    elif kind == "remove_shape":
        parent = root.find("p:cSld/p:spTree", NS)
        if shape not in list(parent):
            raise EngineError("remove_shape supports top-level shapes only; grouped shapes are preserved.")
        parent.remove(shape); package.put_xml(slide_part, root)
        record["removed"] = True
        record["warning"] = "Related media is retained because it may be shared; no relationship cleanup was performed."
    else:
        raise EngineError(f"Unsupported edit operation: {kind!r}")
    return record


def preservation_report(before: Package, after: Package) -> dict[str, Any]:
    common = set(before.parts) & set(after.parts)
    unchanged = sorted(n for n in common if before.parts[n] == after.parts[n])
    changed = sorted(n for n in common if before.parts[n] != after.parts[n])
    return {"unchanged_common_part_count": len(unchanged), "unchanged_common_parts": unchanged,
            "changed_common_parts": changed, "added_parts": sorted(set(after.parts) - set(before.parts)),
            "removed_parts": sorted(set(before.parts) - set(after.parts))}


def reachable_package_parts(package: Package) -> set[str]:
    reachable: set[str] = set()
    stack = [""] if "_rels/.rels" in package.parts else []
    seen: set[str] = set()
    while stack:
        source = stack.pop()
        if source in seen:
            continue
        seen.add(source)
        for rel in package.relationships(source):
            if rel.get("TargetMode", "Internal").lower() == "external":
                continue
            target = resolve_target(source, rel.get("Target", ""))
            if target in package.parts and target not in reachable:
                reachable.add(target)
                stack.append(target)
    return reachable


def delete_slides_from_package(package: Package, numbers: list[int]) -> dict[str, Any]:
    """Delete whole slides at OPC level and prune only parts they exclusively owned."""
    current = presentation_slide_parts(package)
    validated: list[int] = []
    for number in numbers:
        if isinstance(number, bool) or not isinstance(number, int):
            raise EngineError("delete_slide slide must be a 1-based integer.")
        if number < 1 or number > len(current):
            raise EngineError(f"delete_slide slide {number} is outside 1..{len(current)}")
        validated.append(number)
    if len(set(validated)) != len(validated):
        raise EngineError("delete_slide numbers must be unique.")
    if len(validated) >= len(current):
        raise EngineError("Refusing to delete every slide; at least one slide must remain.")
    targets = {current[number - 1] for number in validated}
    presentation = package.xml("ppt/presentation.xml")
    rels = package.relationships("ppt/presentation.xml")
    rel_by_id = {r.get("Id"): r for r in rels}
    sld_list = presentation.find("p:sldIdLst", NS)
    if sld_list is None:
        raise EngineError("Presentation has no p:sldIdLst.")
    entries = []
    for node in list(sld_list.findall("p:sldId", NS)):
        rid = node.get(qn(R, "id"), "")
        rel = rel_by_id.get(rid)
        if rel is None:
            continue
        part = resolve_target("ppt/presentation.xml", rel.get("Target", ""))
        if part in targets:
            entries.append((node, rid, part))
    missing = sorted(targets - {part for _, _, part in entries})
    if missing:
        raise EngineError(f"Cannot locate slide parts in presentation order: {missing}")
    before_reachable = reachable_package_parts(package)
    deleted_ids = {node.get("id") for node, _, _ in entries if node.get("id")}
    deleted_rids = {rid for _, rid, _ in entries}
    for node, _, _ in entries:
        sld_list.remove(node)
    # Remove optional section/custom-show references to the deleted slide IDs.
    for parent in list(presentation.iter()):
        for child in list(parent):
            local = child.tag.rsplit("}", 1)[-1]
            if local == "sldId" and child.get("id") in deleted_ids:
                parent.remove(child)
            elif local == "sld" and child.get(qn(R, "id")) in deleted_rids:
                parent.remove(child)
    package.put_relationships("ppt/presentation.xml",
                              [r for r in rels if r.get("Id") not in deleted_rids])
    package.put_xml("ppt/presentation.xml", presentation)
    after_reachable = reachable_package_parts(package)
    protected = {"[Content_Types].xml", "ppt/presentation.xml", "_rels/.rels"}
    removable = sorted(((before_reachable - after_reachable) & set(package.parts)) - protected)
    removed: list[str] = []
    for part in removable:
        if part in package.parts:
            package.parts.pop(part, None)
            removed.append(part)
            rel_part = rels_part(part)
            if rel_part in package.parts:
                package.parts.pop(rel_part, None)
    removed_set = set(removed)
    for source in _relationship_sources(package):
        for rel in package.relationships(source):
            if rel.get("TargetMode", "Internal").lower() == "external":
                continue
            target = resolve_target(source, rel.get("Target", ""))
            if target in removed_set:
                raise EngineError(
                    f"Deletion would leave {source} referencing removed part {target} ({rel.get('Id')}).")
    content_types = package.xml("[Content_Types].xml")
    removed_names = {"/" + part for part in removed}
    changed = False
    for node in list(content_types.findall("ct:Override", NS)):
        if node.get("PartName") in removed_names:
            content_types.remove(node); changed = True
    if changed:
        package.put_xml("[Content_Types].xml", content_types)
    remaining_parts = []
    for node in package.xml("ppt/presentation.xml").findall("p:sldIdLst/p:sldId", NS):
        rel = next((r for r in package.relationships("ppt/presentation.xml")
                    if r.get("Id") == node.get(qn(R, "id"))), None)
        if rel is not None:
            remaining_parts.append(resolve_target("ppt/presentation.xml", rel.get("Target", "")))
    return {"deleted_slides": [{"slide": number, "slide_part": current[number - 1]} for number in validated],
            "removed_slide_parts": sorted(targets), "removed_parts": sorted(removed),
            "removed_part_count": len(removed),
            "removed_notes_parts": sorted(p for p in removed if p.startswith("ppt/notesSlides/")),
            "removed_media_parts": sorted(p for p in removed if p.startswith("ppt/media/")),
            "removed_chart_parts": sorted(p for p in removed if p.startswith("ppt/charts/")),
            "remaining_slide_count": len(remaining_parts)}


def command_edit(args: argparse.Namespace) -> dict[str, Any]:
    package = Package.load(args.source)
    original = Package(package.parts)
    data = read_json(args.operations)
    operations = data.get("operations") if isinstance(data, dict) else None
    if not isinstance(operations, list):
        raise EngineError("Edit JSON must be an object with an operations array.")
    records = [apply_operation(package, op) for op in operations]
    package.save(args.output)
    report = audit_pptx(args.output, require_notes=args.require_notes)
    write_json(args.audit, report)
    if not report["ok"]:
        Path(args.output).unlink(missing_ok=True)
        raise EngineError(f"OOXML audit failed; see {args.audit}")
    return {"schema_version": "1.0", "operation": "edit", "status": "ok",
            "inputs": [{"path": str(args.source), "sha256": file_hash(args.source)}],
            "output": {"path": str(args.output), "sha256": file_hash(args.output)},
            "audit": {"path": str(args.audit), "ok": report["ok"]},
            "changes": records, "preservation": preservation_report(original, package),
            "limitations": ["Text fit is estimated, not rendered. Scientific fidelity and visual quality require separate inspection.",
                            "Only targeted XML and necessary relationships/content types were changed."]}


def _python_pptx_build(args: argparse.Namespace) -> tuple[Package, list[dict[str, Any]], list[str]]:
    try:
        from pptx import Presentation
        from pptx.enum.shapes import PP_PLACEHOLDER
        from pptx.util import Inches, Pt
    except Exception as exc:
        raise EngineError(f"build requires the installed python-pptx and Pillow: {exc}") from exc
    plan = read_json(args.plan)
    if not isinstance(plan, dict) or not isinstance(plan.get("slides"), list) or not plan["slides"]:
        raise EngineError("Build plan must contain a non-empty slides array.")
    template = plan.get("template")
    prs = Presentation(template) if template else Presentation()
    changes: list[dict[str, Any]] = []
    warnings: list[str] = []
    template_slide_count = len(prs.slides)
    if template_slide_count:
        if not isinstance(plan.get("remove_template_slides", False), bool):
            raise EngineError("remove_template_slides must be a boolean.")
        if not plan.get("remove_template_slides", False):
            raise EngineError("Template contains existing slides; inspect them and set remove_template_slides=true with template_slide_reason, or use edit/adapt for a starting deck.")
        reason = plan.get("template_slide_reason")
        if not isinstance(reason, str) or not reason.strip():
            raise EngineError("Removing template sample slides requires a nonempty template_slide_reason.")
        changes.append({"operation": "remove_template_slides", "count": template_slide_count,
                        "reason": reason, "operator_tool": "python-pptx build"})
        for slide_id in list(prs.slides._sldIdLst):
            prs.part.drop_rel(slide_id.rId)
            prs.slides._sldIdLst.remove(slide_id)
    prs.core_properties.author = ""
    prs.core_properties.last_modified_by = ""
    fixed = datetime(2000, 1, 1, tzinfo=timezone.utc)
    prs.core_properties.created = fixed; prs.core_properties.modified = fixed

    def layout(selector: Any):
        if isinstance(selector, int) and not isinstance(selector, bool):
            if selector < 0:
                raise EngineError("Layout index must be nonnegative and zero-based.")
            try:
                return prs.slide_layouts[selector]
            except IndexError as exc:
                raise EngineError(f"Layout index {selector} is unavailable (zero-based).") from exc
        matches = [x for x in prs.slide_layouts if x.name == str(selector)]
        if len(matches) != 1:
            raise EngineError(f"Layout {selector!r} matched {len(matches)}; use an exact unique name or zero-based index.")
        return matches[0]

    def placeholder(slide, spec: Any, required: bool = True):
        if spec is None:
            return None
        if isinstance(spec, str) and ":" in spec:
            kind, idx = spec.split(":", 1)
        else:
            kind, idx = str(spec), None
        aliases = {"title": {"TITLE", "CENTER_TITLE"}, "body": {"BODY", "OBJECT"},
                   "picture": {"PICTURE"}, "pic": {"PICTURE"}}
        wanted = aliases.get(kind, {kind.upper()})
        matches = []
        for item in slide.placeholders:
            ph = item.placeholder_format
            if ph.type is not None and ph.type.name in wanted and (idx is None or str(ph.idx) == idx):
                matches.append(item)
        if not matches and not required:
            return None
        if len(matches) != 1:
            raise EngineError(f"Placeholder {spec!r} matched {len(matches)} objects.")
        return matches[0]

    def fit_native_text(shape, role: str, options: dict[str, Any]) -> dict[str, Any]:
        tf = shape.text_frame
        paragraphs = [(p.text, p.level) for p in tf.paragraphs]
        sizes = [r.font.size.pt for p in tf.paragraphs for r in p.runs if r.font.size is not None]
        default_max = 28.0 if role == "title" else 18.0
        max_pt = float(options.get("max_pt", max(sizes) if sizes else default_max))
        min_pt = float(options.get("min_pt", plan.get("min_font_pt", max_pt)))
        margins = tuple(float(getattr(tf, name) or 0) / EMU_PER_PT
                        for name in ("margin_left", "margin_top", "margin_right", "margin_bottom"))
        size, fits, details = estimate_font_size(paragraphs, [0, 0, int(shape.width), int(shape.height)],
                                                  margins, max_pt, min_pt)
        policy = options.get("on_overflow", plan.get("on_overflow", "fail"))
        if policy not in {"fail", "warn"}:
            raise EngineError("on_overflow must be fail or warn.")
        if not fits and policy == "fail":
            raise EngineError(f"Estimated text overflow remains at {min_pt} pt on slide {len(prs.slides)}; no output written.")
        if not fits:
            warnings.append(f"Slide {len(prs.slides)} {role}: estimated overflow remains at {size} pt.")
        # Preserve inherited template sizing when no explicit fit controls were requested.
        apply_size = bool(sizes) or bool(options) or "min_font_pt" in plan or size < max_pt
        if apply_size:
            for paragraph in tf.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(size)
        tf.word_wrap = True
        return {"font_pt": size, "font_size_applied": apply_size, "estimated_fit": fits,
                "paragraphs": details,
                "method": "deterministic character-weight estimate; rendered fit not certified"}

    for number, spec in enumerate(plan["slides"], 1):
        if not isinstance(spec, dict):
            raise EngineError(f"Slide plan {number} must be an object.")
        slide = prs.slides.add_slide(layout(spec.get("layout", 1 if len(prs.slide_layouts) > 1 else 0)))
        slide_record: dict[str, Any] = {"slide": number, "layout": slide.slide_layout.name,
                                        "evidence_ids": spec.get("evidence_ids", []), "operations": []}
        title = spec.get("title")
        if title is not None:
            shape = slide.shapes.title
            if shape is None:
                if not plan.get("allow_fallback", True):
                    raise EngineError(f"Slide {number} has no title placeholder and fallbacks are disabled.")
                shape = slide.shapes.add_textbox(Inches(0.6), Inches(0.35), prs.slide_width - Inches(1.2), Inches(0.8))
                slide_record["operations"].append({"fallback": "editable title textbox; not an inherited placeholder"})
            if "title_box_inches" in spec:
                box = inches_box(spec["title_box_inches"])
                shape.left, shape.top, shape.width, shape.height = box
                slide_record["operations"].append({"title_box_emu": box})
            shape.text = str(title)
            slide_record["operations"].append({"shape": shape.name, "text_fit": fit_native_text(shape, "title", spec.get("title_fit", {}))})
        body = spec.get("body")
        if body is not None:
            items = body if isinstance(body, list) else [body]
            if not all(isinstance(x, str) for x in items):
                raise EngineError(f"Slide {number} body items must be strings.")
            shape = placeholder(slide, spec.get("body_placeholder", "body"), required=False)
            if shape is None:
                if not plan.get("allow_fallback", True):
                    raise EngineError(f"Slide {number} has no body placeholder and fallbacks are disabled.")
                shape = slide.shapes.add_textbox(Inches(0.7), Inches(1.4), prs.slide_width - Inches(1.4), prs.slide_height - Inches(2.0))
                slide_record["operations"].append({"fallback": "editable body textbox; not an inherited placeholder"})
            if "body_box_inches" in spec:
                box = inches_box(spec["body_box_inches"])
                shape.left, shape.top, shape.width, shape.height = box
                slide_record["operations"].append({"body_box_emu": box})
            tf = shape.text_frame; tf.clear()
            for index, text in enumerate(items):
                paragraph = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
                paragraph.text = text; paragraph.level = 0
            slide_record["operations"].append({"shape": shape.name, "text_fit": fit_native_text(shape, "body", spec.get("body_fit", {}))})
        for text_spec in spec.get("texts", []):
            shape = placeholder(slide, text_spec.get("placeholder"))
            if shape is None:
                raise EngineError("Additional texts require an actual target placeholder.")
            shape.text = text_spec.get("text", "")
            slide_record["operations"].append({"shape": shape.name, "text_fit": fit_native_text(shape, "body", text_spec)})
        for image_spec in spec.get("images", []):
            path = Path(image_spec.get("path", ""))
            if not path.is_file():
                raise EngineError(f"Image does not exist: {path}")
            if image_spec.get("fit", "contain") != "contain":
                raise EngineError("Only contain fitting is supported by build.")
            ph = placeholder(slide, image_spec["placeholder"]) if "placeholder" in image_spec else None
            box = [int(ph.left), int(ph.top), int(ph.width), int(ph.height)] if ph is not None else inches_box(image_spec.get("box_inches"))
            fitted = contain_box(image_dimensions(path.read_bytes()), box)
            collisions = []
            for existing in slide.shapes:
                if ph is not None and existing._element is ph._element:
                    continue
                if existing.has_text_frame and not existing.text.strip():
                    continue
                other = [int(existing.left), int(existing.top), int(existing.width), int(existing.height)]
                if boxes_overlap(fitted, other):
                    collisions.append(existing.name)
            if collisions:
                raise EngineError(f"Image on slide {number} overlaps populated objects {collisions}; set body_box_inches or a separate picture container.")
            picture = slide.shapes.add_picture(str(path), fitted[0], fitted[1], fitted[2], fitted[3])
            requested_name = image_spec.get("name", picture.name)
            if not isinstance(requested_name, str) or not requested_name.strip():
                raise EngineError("Picture name must be a nonempty string.")
            if any(existing.name == requested_name for existing in slide.shapes
                   if existing._element is not picture._element):
                raise EngineError(f"An object named {requested_name!r} already exists on slide {number}.")
            picture.name = requested_name
            if "alt_text" in image_spec:
                if not isinstance(image_spec["alt_text"], str):
                    raise EngineError("alt_text must be a string when supplied.")
                picture._element.nvPicPr.cNvPr.set("descr", image_spec["alt_text"])
            if ph is not None:
                ph._element.getparent().remove(ph._element)
                slide_record["operations"].append({"fallback": "Picture uses an editable picture object in the layout placeholder's geometry; empty placeholder removed."})
            slide_record["operations"].append({"shape": picture.name, "image": str(path),
                "image_sha256": file_hash(path), "alt_text": image_spec.get("alt_text"),
                "container_emu": box, "fitted_box_emu": fitted,
                "fit": "contain", "crop": "none"})
        notes = spec.get("notes")
        if notes is not None:
            slide.notes_slide.notes_text_frame.text = str(notes)
            slide_record["operations"].append({"notes": "embedded in notesSlide body"})
        changes.append(slide_record)
    stream = io.BytesIO(); prs.save(stream)
    return Package.from_bytes(stream.getvalue()), changes, warnings


def command_build(args: argparse.Namespace) -> dict[str, Any]:
    package, changes, warnings = _python_pptx_build(args)
    original = Package(package.parts)
    package.save(args.output)
    report = audit_pptx(args.output, require_notes=args.require_notes)
    write_json(args.audit, report)
    if not report["ok"]:
        Path(args.output).unlink(missing_ok=True)
        raise EngineError(f"OOXML audit failed; see {args.audit}")
    plan = read_json(args.plan)
    template = plan.get("template")
    inputs = [{"path": str(template), "sha256": file_hash(template), "role": "template"}] if template else []
    return {"schema_version": "1.0", "operation": "build", "status": "ok",
            "inputs": inputs, "output": {"path": str(args.output), "sha256": file_hash(args.output)},
            "audit": {"path": str(args.audit), "ok": report["ok"]},
            "changes": changes, "warnings": warnings, "preservation": preservation_report(original, package),
            "limitations": ["Build uses actual python-pptx slide layouts; no renderer or scientific validator was run.",
                            "Text fit is a deterministic estimate and must be checked in actual PDF/PNG renders."]}


def target_layouts(target: Package) -> list[dict[str, Any]]:
    presentation_rels = {r.get("Id"): r for r in target.relationships("ppt/presentation.xml")}
    result = []
    presentation = target.xml("ppt/presentation.xml")
    for master_id in presentation.findall("p:sldMasterIdLst/p:sldMasterId", NS):
        rel = presentation_rels.get(master_id.get(qn(R, "id")))
        if rel is None:
            continue
        master_part = resolve_target("ppt/presentation.xml", rel.get("Target", ""))
        master_rels = {r.get("Id"): r for r in target.relationships(master_part)}
        master = target.xml(master_part)
        for layout_id in master.findall("p:sldLayoutIdLst/p:sldLayoutId", NS):
            layout_rel = master_rels.get(layout_id.get(qn(R, "id")))
            if layout_rel is None:
                continue
            part = resolve_target(master_part, layout_rel.get("Target", ""))
            root = target.xml(part)
            name = root.find("p:cSld", NS).get("name", "") if root.find("p:cSld", NS) is not None else ""
            result.append({"part": part, "master": master_part, "name": name or posixpath.basename(part),
                           "index": len(result)})
    if not result:
        raise EngineError("Target template exposes no actual slide layouts.")
    return result


def select_target_layout(target: Package, selector: Any) -> dict[str, Any]:
    layouts = target_layouts(target)
    if isinstance(selector, int) and not isinstance(selector, bool):
        if selector < 0 or selector >= len(layouts):
            raise EngineError(f"Target layout index {selector} is outside 0..{len(layouts)-1}.")
        return layouts[selector]
    matches = [x for x in layouts if x["name"] == str(selector)]
    if len(matches) != 1:
        raise EngineError(f"Target layout {selector!r} matched {len(matches)}; use exact unique name or zero-based index.")
    return matches[0]


def placeholders_in_layout(root: ET.Element) -> list[ET.Element]:
    return [shape for shape in shapes_on_slide(root) if shape.find(".//p:ph", NS) is not None]


def parse_placeholder_spec(spec: Any) -> tuple[str, str | None]:
    if not isinstance(spec, str) or not spec:
        raise EngineError("placeholder must be 'type' or 'type:idx', for example body:1 or pic:2.")
    kind, separator, idx = spec.partition(":")
    return kind, idx if separator else None


def layout_placeholder(root: ET.Element, spec: Any) -> ET.Element:
    kind, idx = parse_placeholder_spec(spec)
    aliases = {"title": {"title", "ctrTitle"}, "body": {"body", "obj"},
               "pic": {"pic"}, "picture": {"pic"}}
    kinds = aliases.get(kind, {kind})
    matches = []
    for shape in placeholders_in_layout(root):
        ph = shape.find(".//p:ph", NS)
        if ph.get("type", "body") in kinds and (idx is None or ph.get("idx") == idx):
            matches.append(shape)
    if len(matches) != 1:
        raise EngineError(f"Target placeholder {spec!r} matched {len(matches)} objects.")
    return matches[0]


def inherited_placeholder_box(package: Package, layout_part: str, target_ph: ET.Element) -> list[int] | None:
    """Resolve explicit layout geometry, then the matching master placeholder."""
    box = read_xfrm(target_ph)
    if box is not None:
        return box
    ph = target_ph.find(".//p:ph", NS)
    if ph is None:
        return None
    master_part = next((resolve_target(layout_part, rel.get("Target", ""))
                        for rel in package.relationships(layout_part)
                        if rel.get("Type", "").endswith("/slideMaster")), None)
    if master_part is None:
        return None
    master = package.xml(master_part)
    for candidate in placeholders_in_layout(master):
        candidate_ph = candidate.find(".//p:ph", NS)
        if (candidate_ph.get("type", "body") == ph.get("type", "body")
                and candidate_ph.get("idx") == ph.get("idx")):
            return read_xfrm(candidate)
    return None


def assign_placeholder(shape: ET.Element, target_ph: ET.Element, clear_formatting: bool) -> dict[str, Any]:
    ph = target_ph.find(".//p:ph", NS)
    if ph is None:
        raise EngineError("Selected target layout object is not a placeholder.")
    nvpr = shape.find("p:nvSpPr/p:nvPr", NS)
    if nvpr is None:
        nvpr = shape.find("p:nvPicPr/p:nvPr", NS)
    if nvpr is None:
        nvpr = shape.find("p:nvGraphicFramePr/p:nvPr", NS)
    if nvpr is None:
        raise EngineError("Only ordinary shapes, pictures, and graphic frames can be assigned to placeholders.")
    old = nvpr.find("p:ph", NS)
    if old is not None:
        nvpr.remove(old)
    new = ET.Element(qn(P, "ph"))
    if ph.get("type"):
        new.set("type", ph.get("type"))
    if ph.get("idx"):
        new.set("idx", ph.get("idx"))
    nvpr.insert(0, new)
    if shape.tag != qn(P, "pic"):
        xfrm = xfrm_for(shape)
        if xfrm is not None:
            # stdlib Element has no getparent; remove through known property parent.
            if shape.tag == qn(P, "graphicFrame"):
                if xfrm in list(shape): shape.remove(xfrm)
            else:
                props = shape.find("p:spPr", NS) if shape.tag != qn(P, "grpSp") else shape.find("p:grpSpPr", NS)
                if props is not None and xfrm in list(props): props.remove(xfrm)
    if clear_formatting:
        for props in shape.findall(".//a:rPr", NS) + shape.findall(".//a:defRPr", NS):
            props.attrib.pop("sz", None)
            for child in list(props):
                if child.tag in {qn(A, "latin"), qn(A, "ea"), qn(A, "cs"), qn(A, "solidFill")}:
                    props.remove(child)
    return {"target_type": ph.get("type", "body"), "target_idx": ph.get("idx"),
            "clear_direct_font_size_typeface_color": clear_formatting,
            "geometry": "explicit proportional fit retained" if shape.tag == qn(P, "pic") else "inherited from target placeholder"}


def scale_slide_geometry(root: ET.Element, sx: float, sy: float) -> int:
    tree = root.find("p:cSld/p:spTree", NS)
    count = 0
    for shape in list(tree):
        if shape.tag not in SHAPE_TAGS:
            continue
        box = read_xfrm(shape)
        if box is not None:
            scaled = [round(box[0]*sx), round(box[1]*sy), round(box[2]*sx), round(box[3]*sy)]
            if shape.tag in {qn(P, "pic"), qn(P, "grpSp")}:
                # Independent x/y canvas scaling must not stretch scientific images.
                # Contain pictures and whole groups; nested pictures inherit the group's
                # uniform outer scale and retain their own child coordinate system.
                scaled = contain_box((box[2], box[3]), scaled)
            set_xfrm(shape, scaled)
            count += 1
    return count


def add_master_to_presentation(package: Package, master_part: str) -> None:
    presentation = package.xml("ppt/presentation.xml")
    existing = {resolve_target("ppt/presentation.xml", r.get("Target", ""))
                for r in package.relationships("ppt/presentation.xml") if r.get("Type", "").endswith("/slideMaster")}
    if master_part in existing:
        return
    rid = add_internal_relationship(package, "ppt/presentation.xml", R + "/slideMaster", master_part)
    listing = presentation.find("p:sldMasterIdLst", NS)
    if listing is None:
        listing = ET.Element(qn(P, "sldMasterIdLst")); presentation.insert(0, listing)
    ids = [int(n.get("id", "0")) for n in listing.findall("p:sldMasterId", NS)]
    node = ET.SubElement(listing, qn(P, "sldMasterId"))
    node.set("id", str(max(ids + [2147483647]) + 1)); node.set(qn(R, "id"), rid)
    package.put_xml("ppt/presentation.xml", presentation)


def command_adapt(args: argparse.Namespace) -> dict[str, Any]:
    package = Package.load(args.source)
    original = Package(package.parts)
    target = Package.load(args.template)
    plan = read_json(args.plan)
    if not isinstance(plan, dict):
        raise EngineError("Adaptation plan must be an object.")
    slide_parts = presentation_slide_parts(package)
    specs = {s.get("slide"): s for s in plan.get("slides", []) if isinstance(s, dict)}
    if len(specs) != len(plan.get("slides", [])):
        raise EngineError("Adaptation slides must be unique objects with slide numbers.")
    raw_drops = plan.get("drop_slides", [])
    if not isinstance(raw_drops, list):
        raise EngineError("drop_slides must be a list of {slide, reason} objects.")
    drop_reasons: dict[int, str] = {}
    for item in raw_drops:
        if not isinstance(item, dict):
            raise EngineError("Each drop_slides entry must be an object with slide and reason.")
        dropped_number = item.get("slide")
        if (isinstance(dropped_number, bool) or not isinstance(dropped_number, int)
                or dropped_number < 1 or dropped_number > len(slide_parts)):
            raise EngineError(f"drop_slides slide {dropped_number!r} must be a 1-based source slide index.")
        if dropped_number in drop_reasons:
            raise EngineError(f"drop_slides slide {dropped_number} is duplicated.")
        reason = item.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise EngineError("drop_slides requires a nonempty reason for every dropped slide.")
        if dropped_number in specs:
            raise EngineError(f"Slide {dropped_number} is listed in both drop_slides and slides; choose one.")
        drop_reasons[dropped_number] = reason.strip()
    if len(drop_reasons) >= len(slide_parts):
        raise EngineError("Refusing to drop every source slide; at least one adapted slide must remain.")
    kept_numbers = [n for n in range(1, len(slide_parts) + 1) if n not in drop_reasons]
    if "default_layout" not in plan and any(n not in specs or "layout" not in specs[n] for n in kept_numbers):
        raise EngineError("Supply default_layout or an explicit layout for every kept source slide.")
    source_size = package.xml("ppt/presentation.xml").find("p:sldSz", NS)
    target_size = target.xml("ppt/presentation.xml").find("p:sldSz", NS)
    if source_size is None or target_size is None:
        raise EngineError("Both source and target need slide dimensions.")
    sx = int(target_size.get("cx")) / int(source_size.get("cx"))
    sy = int(target_size.get("cy")) / int(source_size.get("cy"))
    presentation = package.xml("ppt/presentation.xml")
    stored_size = presentation.find("p:sldSz", NS)
    stored_size.set("cx", target_size.get("cx")); stored_size.set("cy", target_size.get("cy"))
    if target_size.get("type"): stored_size.set("type", target_size.get("type"))
    else: stored_size.attrib.pop("type", None)
    package.put_xml("ppt/presentation.xml", presentation)

    changes: list[dict[str, Any]] = []
    map_slides: list[dict[str, Any]] = []
    warnings: list[str] = []
    output_number = 0
    for number, slide_part in enumerate(slide_parts, 1):
        if number in drop_reasons:
            continue
        output_number += 1
        spec = specs.get(number, {})
        chosen = select_target_layout(target, spec.get("layout", plan.get("default_layout")))
        imported_layout = package.import_part(target, chosen["part"])
        layout_rels = package.relationships(imported_layout)
        imported_master = next(resolve_target(imported_layout, r.get("Target", "")) for r in layout_rels
                               if r.get("Type", "").endswith("/slideMaster"))
        add_master_to_presentation(package, imported_master)
        relationships = package.relationships(slide_part)
        layout_rel = next((r for r in relationships if r.get("Type", "").endswith("/slideLayout")), None)
        if layout_rel is None:
            layout_rel = ET.Element(qn(PR, "Relationship"), {"Id": package.new_rid(slide_part), "Type": R + "/slideLayout"})
            relationships.append(layout_rel)
        old_layout = resolve_target(slide_part, layout_rel.get("Target", "")) if layout_rel.get("Target") else None
        layout_rel.set("Target", relative_target(slide_part, imported_layout))
        package.put_relationships(slide_part, relationships)
        root = package.xml(slide_part)
        dirty = False
        record: dict[str, Any] = {"slide": output_number, "source_slide_number": number,
                                  "source_layout": old_layout,
                                  "target_layout_source_part": chosen["part"], "output_layout": imported_layout,
                                  "operator_tool": "scripts/pptx_engine.py direct OPC/OOXML",
                                  "evidence_ids": spec.get("evidence_ids", []), "operations": []}
        if "reason" in spec:
            record["reason"] = spec["reason"]
        if plan.get("clear_slide_background", False):
            csld = root.find("p:cSld", NS); bg = csld.find("p:bg", NS)
            if bg is not None:
                csld.remove(bg); dirty = True
                record["operations"].append({"removed_slide_background": "target inheritance enabled"})
        if plan.get("resize_geometry", True) and (sx != 1 or sy != 1):
            count = scale_slide_geometry(root, sx, sy)
            dirty = dirty or count > 0
            record["operations"].append({"scaled_top_level_shape_boxes": count, "scale_x": sx, "scale_y": sy,
                                         "note": "Pictures and whole groups were uniformly contained in scaled boxes; nested group child transforms were left intact to prevent distortion."})
        layout_root = package.xml(imported_layout)
        resolved_boxes: dict[str, list[int]] = {}
        for assignment in spec.get("placeholders", []):
            shape = find_shape(root, assignment.get("shape"))
            target_ph = layout_placeholder(layout_root, assignment.get("placeholder"))
            result = assign_placeholder(shape, target_ph, bool(assignment.get("clear_formatting", False)))
            dirty = True
            box = inherited_placeholder_box(package, imported_layout, target_ph)
            if box is not None:
                resolved_boxes[shape_identity(shape)[0]] = box
            record["operations"].append({"shape": shape_identity(shape)[1], "placeholder": result})
        for image_spec in spec.get("images", []):
            shape = find_shape(root, image_spec.get("shape"))
            if shape.tag != qn(P, "pic"):
                raise EngineError("Image fitting selector must identify a p:pic object.")
            if image_spec.get("fit", "contain") != "contain":
                raise EngineError("Adaptation supports contain only; no scientific-image crop/fill is applied.")
            if "placeholder" in image_spec:
                target_ph = layout_placeholder(layout_root, image_spec.get("placeholder"))
                container = inherited_placeholder_box(package, imported_layout, target_ph)
                if container is None:
                    raise EngineError("Picture fitting requires explicit target placeholder geometry.")
                assign_placeholder(shape, target_ph, False)
            else:
                container = inches_box(image_spec.get("box_inches"))
            blip = shape.find("p:blipFill/a:blip", NS)
            rid = blip.get(qn(R, "embed")) if blip is not None else None
            image_rel = next((r for r in package.relationships(slide_part) if r.get("Id") == rid), None)
            if image_rel is None:
                raise EngineError("Picture has no valid embedded-image relationship.")
            media = resolve_target(slide_part, image_rel.get("Target", ""))
            fitted = contain_box(image_dimensions(package.parts[media]), container)
            set_xfrm(shape, fitted)
            dirty = True
            if image_spec.get("clear_crop", False):
                src_rect = shape.find("p:blipFill/a:srcRect", NS)
                if src_rect is not None:
                    shape.find("p:blipFill", NS).remove(src_rect)
            record["operations"].append({"shape": shape_identity(shape)[1], "media_part": media,
                "container_emu": container, "fitted_box_emu": fitted, "fit": "contain",
                "crop": "source crop retained" if not image_spec.get("clear_crop", False) else "source crop cleared by request"})
        for fit_spec in spec.get("fit_text", []):
            shape = find_shape(root, fit_spec.get("shape"))
            sid = shape_identity(shape)[0]
            box = inches_box(fit_spec["box_inches"]) if "box_inches" in fit_spec else resolved_boxes.get(sid) or read_xfrm(shape)
            if box is None:
                raise EngineError(f"Text fit needs box_inches, assigned target geometry, or explicit source geometry; shape id={sid!r}, assigned boxes={sorted(resolved_boxes)}.")
            fit_record = direct_text_fit(shape, fit_spec, box)
            dirty = True
            record["operations"].append({"shape": shape_identity(shape)[1], "text_fit": fit_record})
            if fit_record.get("warning"):
                warnings.append(f"Slide {output_number}: {fit_record['warning']}")
        if "notes" in spec:
            record["operations"].append(set_notes(package, slide_part, spec.get("notes")))
        if dirty:
            package.put_xml(slide_part, root)
        changes.append(record)
        map_slides.append({"slide_number": output_number, "source_slide_number": number,
                           "source_slide": slide_part, "output_slide": slide_part,
                           "source_layout": old_layout, "target_layout_source_part": chosen["part"],
                           "target_layout": imported_layout, "target_master": imported_master,
                           "placeholder_map": [op for op in record["operations"] if "placeholder" in op],
                           "fallback_objects": [], "exceptions": []})
    dropped_record = None
    dropped_slides = [{"source_slide": n, "reason": drop_reasons[n]} for n in sorted(drop_reasons)]
    if drop_reasons:
        dropped_record = delete_slides_from_package(package, sorted(drop_reasons))
        dropped_record["dropped_slides"] = dropped_slides
    package.save(args.output)
    report = audit_pptx(args.output, require_notes=args.require_notes)
    write_json(args.audit, report)
    if not report["ok"]:
        Path(args.output).unlink(missing_ok=True)
        raise EngineError(f"OOXML audit failed; see {args.audit}")
    template_map = {"schema_version": "1.0", "source": str(args.source), "template": str(args.template),
                    "slides": map_slides, "dropped_slides": dropped_slides,
                    "limitations": ["Layout inheritance is structural; visual fidelity is not certified."]}
    if args.template_map:
        write_json(args.template_map, template_map)
    if args.deviations:
        deviations = []
        for mapping in map_slides:
            slide_report = report["slides"][mapping["slide_number"] - 1]
            findings = slide_report["out_of_bounds_candidates"]
            deviations.append({"slide_number": mapping["slide_number"], "source_slide": mapping["source_slide"],
                "target_layout": mapping["target_layout"], "static_findings": findings, "render_findings": [],
                "content_changes": changes[mapping["slide_number"]-1]["operations"], "intentional_exceptions": [],
                "repair": "See recorded adaptation operations; no rendered repair claimed.",
                "status": "partial" if findings else "uninspected", "preview": ""})
        write_json(args.deviations, {"schema_version": "1.0", "slides": deviations})
    return {"schema_version": "1.0", "operation": "adapt", "status": "ok",
            "inputs": [{"path": str(args.source), "sha256": file_hash(args.source), "role": "source"},
                       {"path": str(args.template), "sha256": file_hash(args.template), "role": "target_template"}],
            "output": {"path": str(args.output), "sha256": file_hash(args.output)},
            "audit": {"path": str(args.audit), "ok": report["ok"]},
            "changes": changes, "warnings": warnings,
            "dropped_slides": dropped_slides, "deletion": dropped_record,
            "preservation": preservation_report(original, package),
            "limitations": ["Source slide objects/notes/media remain package parts; only recorded XML was modified.",
                            "Target layouts/masters/themes and their dependencies were imported with collision-free names.",
                            "No render, font availability, scientific fidelity, or true text-fit certification was performed."]}


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    sub = result.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build", help="Build a new editable deck from a JSON plan and real layouts.")
    build.add_argument("--plan", required=True); build.add_argument("--output", required=True)
    edit = sub.add_parser("edit", help="Apply local OOXML edits while preserving unaffected package parts.")
    edit.add_argument("--source", required=True); edit.add_argument("--operations", required=True); edit.add_argument("--output", required=True)
    adapt = sub.add_parser("adapt", help="Migrate source slides to actual target layouts at OPC level.")
    adapt.add_argument("--source", required=True); adapt.add_argument("--template", required=True)
    adapt.add_argument("--plan", required=True); adapt.add_argument("--output", required=True)
    adapt.add_argument("--template-map"); adapt.add_argument("--deviations")
    for command in (build, edit, adapt):
        command.add_argument("--change-log", required=True); command.add_argument("--audit", required=True)
        command.add_argument("--require-notes", action="store_true")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        record = {"build": command_build, "edit": command_edit, "adapt": command_adapt}[args.command](args)
        write_json(args.change_log, record)
        print(json.dumps({"ok": True, "output": args.output, "change_log": args.change_log,
                          "audit": args.audit}, ensure_ascii=False))
        return 0
    except (EngineError, OSError, KeyError, TypeError, ValueError, IndexError, AttributeError) as exc:
        failure = {"schema_version": "1.0", "operation": args.command, "status": "failed",
                   "error": str(exc), "output_written": Path(args.output).exists()}
        if getattr(args, "change_log", None):
            write_json(args.change_log, failure)
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
