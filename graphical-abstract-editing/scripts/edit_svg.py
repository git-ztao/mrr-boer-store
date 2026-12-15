#!/usr/bin/env python3
"""Apply auditable targeted edits to SVG text/attributes without flattening objects."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from build_svg import fit_text

SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)
ALLOWED_ATTRIBUTES = {"x", "y", "width", "height", "fill", "stroke", "stroke-width",
                      "stroke-dasharray", "opacity", "transform"}
NUMERIC_ATTRIBUTES = {"x", "y", "width", "height", "stroke-width", "opacity"}


class EditError(ValueError):
    pass


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, value):
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, destination)


def index_ids(root):
    result = {}
    for element in root.iter():
        identifier = element.get("id")
        if not identifier:
            continue
        if identifier in result:
            raise EditError(f"Duplicate SVG id: {identifier}")
        result[identifier] = element
    return result


def selected(root, identifier):
    if not isinstance(identifier, str) or not identifier:
        raise EditError("target_id must be a nonempty SVG id")
    element = index_ids(root).get(identifier)
    if element is None:
        raise EditError(f"SVG id not found: {identifier}")
    return element


def string_text(element):
    return "\n".join("".join(node.itertext()) for node in list(element) if node.tag.endswith("tspan")) or "".join(element.itertext())


def replace_text(element, operation):
    if not element.tag.endswith("text"):
        raise EditError("replace_text requires a text element with a stable id")
    value = operation.get("text")
    if not isinstance(value, str) or not value.strip():
        raise EditError("replace_text requires nonempty text")
    if not operation.get("source_refs"):
        raise EditError("replace_text requires actual source_refs; use set_attributes for layout-only changes")
    width, height = operation.get("max_width"), operation.get("max_height")
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0
               for x in (width, height)):
        raise EditError("replace_text requires positive finite max_width and max_height")
    base = float(operation.get("base_size", element.get("data-font-size", 15)))
    minimum = float(operation.get("min_size", 9))
    lines, size = fit_text(value, width, height, base, minimum)
    before = string_text(element)
    tspan_ids = [child.get("id") for child in list(element) if child.tag.endswith("tspan") and child.get("id")]
    for child in list(element):
        element.remove(child)
    x = element.get("x", "0")
    # Keep original tspan IDs (for example IDs added by svg_inspect.py) stable;
    # extra empty tspans preserve IDs when the replacement needs fewer lines.
    line_count = max(len(lines), len(tspan_ids))
    for index in range(line_count):
        line = lines[index] if index < len(lines) else ""
        attrs = {"x": x, "dy": "0" if index == 0 else str(size * 1.2)}
        if index < len(tspan_ids):
            attrs["id"] = tspan_ids[index]
        node = ET.SubElement(element, f"{{{SVG}}}tspan", attrs)
        node.text = line
    element.set("font-size", str(size))
    element.set("data-font-size", str(size))
    return {"before": before, "after": value, "fitted_lines": lines, "font_size": size,
            "source_refs": operation["source_refs"], "preserved_tspan_ids": tspan_ids}


def set_attributes(element, operation):
    values = operation.get("attributes")
    if not isinstance(values, dict) or not values:
        raise EditError("set_attributes requires a nonempty attributes object")
    unknown = set(values) - ALLOWED_ATTRIBUTES
    if unknown:
        raise EditError(f"Attributes are not allowed by targeted editor: {sorted(unknown)}")
    before = {}
    for key, value in values.items():
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            raise EditError(f"Attribute {key} must be a scalar")
        if key in NUMERIC_ATTRIBUTES:
            try:
                numeric = float(value)
            except (TypeError, ValueError) as exc:
                raise EditError(f"Attribute {key} must be finite numeric") from exc
            if not math.isfinite(numeric):
                raise EditError(f"Attribute {key} must be finite numeric")
            if key in {"width", "height", "stroke-width"} and numeric <= 0:
                raise EditError(f"Attribute {key} must be positive")
        before[key] = element.get(key)
        element.set(key, str(value))
    return {"before": before, "after": values}


def edit(source, operations_path, output):
    original_bytes = Path(source).read_bytes()
    try:
        root = ET.fromstring(original_bytes)
    except ET.ParseError as exc:
        raise EditError(f"Invalid SVG: {exc}") from exc
    if not root.tag.endswith("svg"):
        raise EditError("Source root is not SVG")
    before_ids = set(index_ids(root))
    data = load_json(operations_path)
    operations = data.get("operations") if isinstance(data, dict) else None
    if not isinstance(operations, list) or not operations:
        raise EditError("Edit JSON requires a nonempty operations array")
    records = []
    for index, operation in enumerate(operations):
        if not isinstance(operation, dict) or not operation.get("op"):
            raise EditError(f"operations[{index}] requires op")
        if not str(operation.get("reason", "")).strip():
            raise EditError(f"operations[{index}].reason is required")
        element = selected(root, operation.get("target_id"))
        kind = operation["op"]
        if kind == "replace_text":
            result = replace_text(element, operation)
        elif kind == "set_attributes":
            result = set_attributes(element, operation)
        else:
            raise EditError(f"Unsupported operation: {kind}")
        records.append({"op": kind, "target_id": operation["target_id"], "reason": operation["reason"], **result})
    if set(index_ids(root)) != before_ids:
        raise EditError("Targeted edit must preserve all SVG IDs")
    if output.exists():
        raise EditError(f"Refusing to overwrite output: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(ET.tostring(root, encoding="utf-8", xml_declaration=True))
    check = ET.parse(output).getroot()
    return {"schema_version": "1.0", "status": "ok", "source": {"path": str(source), "sha256": hashlib.sha256(original_bytes).hexdigest()},
            "output": {"path": str(output), "sha256": sha256(output)}, "changes": records,
            "preservation": {"scientific_ids_retained": sorted(before_ids),
                             "editable_text_elements": sum(1 for node in check.iter() if node.tag.endswith("text"))},
            "limitations": ["Element structure and IDs are retained, but XML formatting/prefix serialization may change.",
                            "Estimated text fit and static SVG structure do not replace rendered visual or scientific review."]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--operations", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--change-log", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.change_log.resolve() in {args.source.resolve(), args.output.resolve()}:
        print(json.dumps({"ok": False, "error": "change log path must differ from source and output"}, ensure_ascii=False),
              file=sys.stderr)
        return 2
    output_written = False
    try:
        report = edit(args.source, args.operations, args.output)
        output_written = True
        write_json(args.change_log, report)
        print(json.dumps({"ok": True, "output": str(args.output), "change_log": str(args.change_log)}, ensure_ascii=False))
        return 0
    except (OSError, UnicodeError, json.JSONDecodeError, EditError, ValueError) as exc:
        write_json(args.change_log, {"schema_version": "1.0", "status": "failed", "error": str(exc),
                                     "output_written": output_written})
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
