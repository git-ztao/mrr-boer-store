#!/usr/bin/env python3
"""Apply explicit text/attribute edits to SVG with sparse UTF-8 byte-span patches.

Unrelated source bytes, existing element IDs, tags, comments, whitespace and
XML formatting remain byte-identical. The original is never overwritten.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ATTR_RE = re.compile(r"([A-Za-z_][\w:.-]*)(\s*=\s*)([\"'])(.*?)\3", re.DOTALL)
NAME_RE = re.compile(r"[A-Za-z_][\w:.-]*")
TEXT_TAGS = {"text", "tspan", "title", "desc"}
NUMERIC_ATTRIBUTES = {"x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
                      "width", "height", "stroke-width", "opacity", "font-size"}


class EditError(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def local_name(name: str) -> str:
    return name.rsplit("}", 1)[-1].rsplit(":", 1)[-1]


def tag_end(source: str, start: int) -> int:
    quote = None
    index = start + 1
    while index < len(source):
        char = source[index]
        if quote:
            if char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char == ">":
            return index + 1
        index += 1
    raise EditError("unterminated XML tag")


def scan(source: str) -> list[dict]:
    tokens: list[dict] = []
    index = 0
    while index < len(source):
        start = source.find("<", index)
        if start < 0:
            break
        if source.startswith("<!--", start):
            end = source.find("-->", start + 4)
            if end < 0:
                raise EditError("unterminated XML comment")
            index = end + 3
            continue
        if source.startswith("<![CDATA[", start):
            end = source.find("]]>", start + 9)
            if end < 0:
                raise EditError("unterminated CDATA section")
            tokens.append({"kind": "cdata", "start": start, "end": end + 3})
            index = end + 3
            continue
        if source.startswith("<?", start):
            end = source.find("?>", start + 2)
            if end < 0:
                raise EditError("unterminated processing instruction")
            index = end + 2
            continue
        end = tag_end(source, start)
        raw = source[start:end]
        if raw.startswith("<!"):
            index = end
            continue
        closing = raw.startswith("</")
        match = NAME_RE.match(raw, 2 if closing else 1)
        if not match:
            raise EditError("malformed XML tag")
        self_closing = raw.rstrip().endswith("/>")
        tokens.append({"kind": "end" if closing else "start", "name": match.group(0),
                       "local": local_name(match.group(0)), "start": start, "end": end,
                       "self_closing": self_closing, "raw": raw})
        index = end
    return tokens


def attributes(token: dict) -> dict[str, dict]:
    raw = token["raw"]
    name_match = NAME_RE.search(raw, 1)
    body_start = name_match.end() if name_match else 1
    body_end = raw.rfind("/>") if token["self_closing"] else raw.rfind(">")
    body = raw[body_start:body_end]
    result: dict[str, dict] = {}
    for match in ATTR_RE.finditer(body):
        name = match.group(1)
        if name in result:
            raise EditError(f"duplicate attribute {name}")
        result[name] = {"value": match.group(4), "quote": match.group(3),
                        "full_start": token["start"] + body_start + match.start(),
                        "full_end": token["start"] + body_start + match.end(),
                        "start": token["start"] + body_start + match.start(4),
                        "end": token["start"] + body_start + match.end(4)}
    return result


def inventory(tokens: list[dict]) -> dict[str, tuple[dict, dict[str, dict]]]:
    objects: dict[str, tuple[dict, dict[str, dict]]] = {}
    for token in tokens:
        if token["kind"] != "start":
            continue
        attrs = attributes(token)
        if "id" not in attrs:
            continue
        object_id = attrs["id"]["value"]
        if object_id in objects:
            raise EditError(f"duplicate SVG id {object_id}")
        objects[object_id] = (token, attrs)
    return objects


def matching_end(tokens: list[dict], token: dict) -> tuple[dict, list[dict]]:
    depth = 1
    children: list[dict] = []
    for candidate in tokens:
        if candidate["start"] <= token["start"]:
            continue
        if candidate.get("kind") == "cdata" and depth == 1:
            children.append(candidate)
        if candidate.get("kind") == "start" and depth == 1:
            children.append(candidate)
        if candidate.get("name") != token["name"]:
            continue
        if candidate["kind"] == "start" and not candidate["self_closing"]:
            depth += 1
        elif candidate["kind"] == "end":
            depth -= 1
            if depth == 0:
                return candidate, children
    raise EditError(f"no closing tag for {token['name']}")


def ranges_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    if a_start == a_end:
        return b_start < a_start < b_end
    if b_start == b_end:
        return a_start < b_start < a_end
    return a_start < b_end and b_start < a_end


def checked_scalar(value, attribute: str):
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise EditError(f"attribute {attribute} value must be a string, integer, or finite number")
    if isinstance(value, float) and not math.isfinite(value):
        raise EditError(f"attribute {attribute} value must be finite")
    text = str(value)
    if attribute in NUMERIC_ATTRIBUTES:
        try:
            numeric = float(text)
        except ValueError:
            numeric = None
        if numeric is not None:
            if not math.isfinite(numeric):
                raise EditError(f"attribute {attribute} value must be finite")
            if attribute in {"width", "height", "r", "rx", "ry", "stroke-width"} and numeric <= 0:
                raise EditError(f"attribute {attribute} value must be positive")
    return text


def validate_operation(operation, index: int) -> None:
    if not isinstance(operation, dict):
        raise EditError(f"operations[{index}] must be an object")
    kind = operation.get("op")
    if kind not in {"replace_text", "set_attribute", "remove_attribute"}:
        raise EditError(f"operations[{index}] has unsupported op {kind!r}")
    reason = operation.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise EditError(f"operations[{index}].reason is required")
    refs = operation.get("source_refs", [])
    if not isinstance(refs, list) or any(not isinstance(ref, str) or not ref.strip() for ref in refs):
        raise EditError(f"operations[{index}].source_refs must be an array of non-empty strings")
    if kind == "replace_text":
        if not isinstance(operation.get("text"), str):
            raise EditError(f"operations[{index}].text must be a string")
        if not refs:
            raise EditError(f"operations[{index}].source_refs is required for replace_text")
    else:
        attribute = operation.get("attribute")
        if not isinstance(attribute, str) or not NAME_RE.fullmatch(attribute):
            raise EditError(f"operations[{index}].attribute is invalid")
        if attribute.rsplit(":", 1)[-1] == "id" or attribute == "xmlns" or attribute.startswith("xmlns:"):
            raise EditError(f"operations[{index}] cannot change stable id or namespace declarations")
        if kind == "set_attribute" and "value" not in operation:
            raise EditError(f"operations[{index}] set_attribute requires value")


def apply_edits(source: str, operations: list) -> tuple[bytes, list[dict], list[str]]:
    tokens = scan(source)
    objects = inventory(tokens)
    starts = [token for token in tokens if token["kind"] == "start"]
    if not starts or starts[0]["local"] != "svg":
        raise EditError("source root is not an SVG element")
    root_token = starts[0]
    patches: list[tuple[int, int, str]] = []
    changes: list[dict] = []
    claimed: set[tuple[str, str]] = set()
    before_ids = sorted(objects)

    def add_patch(start: int, end: int, replacement: str) -> None:
        for old_start, old_end, _ in patches:
            if ranges_overlap(start, end, old_start, old_end):
                raise EditError("overlapping source edits are not allowed")
        patches.append((start, end, replacement))

    for index, operation in enumerate(operations):
        validate_operation(operation, index)
        kind = operation["op"]
        if "target" in operation:
            if operation["target"] != "root" or "target_id" in operation:
                raise EditError(f"operations[{index}] must use either target_id or target: 'root'")
            target_name = "$root"
            token, attrs = root_token, attributes(root_token)
        else:
            target_name = operation.get("target_id")
            if not isinstance(target_name, str) or not target_name:
                raise EditError(f"operations[{index}] requires target_id or target: 'root'")
            if target_name not in objects:
                raise EditError(f"SVG id not found: {target_name}")
            token, attrs = objects[target_name]
        refs = operation.get("source_refs", [])
        reason = operation["reason"]
        if kind == "replace_text":
            key = (target_name, "text")
            if key in claimed:
                raise EditError(f"duplicate operation for {target_name} text")
            claimed.add(key)
            if token["self_closing"]:
                raise EditError(f"{target_name} is self-closing and cannot contain text")
            if token is root_token:
                raise EditError("root SVG cannot be replaced as text; target a leaf text element")
            if token["local"] not in TEXT_TAGS:
                raise EditError(f"{target_name} is not an editable text element ({token['local']})")
            end_token, children = matching_end(tokens, token)
            if not children:
                start, end = token["end"], end_token["start"]
                before = html.unescape(source[start:end])
                add_patch(start, end, html.escape(operation["text"], quote=False))
                changes.append({"op": kind, "target": target_name, "tag": token["local"],
                                "field": "text", "before": before, "after": operation["text"],
                                "reason": reason, "source_refs": refs})
                continue
            if token["local"] != "text":
                raise EditError(f"{target_name} contains child markup; edit a leaf text element instead")
            spans = []
            cursor = token["end"]
            for child in children:
                if child.get("kind") != "start" or child["local"] != "tspan" or child["self_closing"]:
                    raise EditError(f"{target_name} mixes text with non-tspan child markup; edit a leaf text element")
                if source[cursor:child["start"]].strip():
                    raise EditError(f"{target_name} has mixed direct text and tspan content; edit a leaf text element")
                span_end, nested = matching_end(tokens, child)
                if nested:
                    raise EditError(f"{target_name} tspan contains child markup; edit a leaf tspan instead")
                spans.append((child, span_end))
                cursor = span_end["end"]
            if source[cursor:end_token["start"]].strip():
                raise EditError(f"{target_name} has mixed direct text and tspan content; edit a leaf text element")
            local_patches = []
            before_parts = []
            for span_index, (span, span_end) in enumerate(spans):
                before_parts.append(html.unescape(source[span["end"]:span_end["start"]]))
                replacement = operation["text"] if span_index == 0 else ""
                local_patches.append((span["end"], span_end["start"], html.escape(replacement, quote=False)))
            for start, end, replacement in local_patches:
                add_patch(start, end, replacement)
            changes.append({"op": kind, "target": target_name, "tag": token["local"],
                            "field": "text", "before": "".join(before_parts), "after": operation["text"],
                            "tspans_retained": len(spans), "tspans_collapsed": max(0, len(spans) - 1),
                            "reason": reason, "source_refs": refs})
        elif kind == "set_attribute":
            attribute = operation["attribute"]
            key = (target_name, "attribute:" + attribute)
            if key in claimed:
                raise EditError(f"duplicate operation for {target_name} attribute {attribute}")
            claimed.add(key)
            value = checked_scalar(operation["value"], attribute)
            existing = attrs.get(attribute)
            before = html.unescape(existing["value"]) if existing else None
            replacement = html.escape(value, quote=True)
            if existing:
                add_patch(existing["start"], existing["end"], replacement)
            else:
                position = token["end"] - (2 if token["self_closing"] else 1)
                add_patch(position, position, f' {attribute}="{replacement}"')
            changes.append({"op": kind, "target": target_name, "tag": token["local"],
                            "field": "attribute:" + attribute, "before": before, "after": value,
                            "reason": reason, "source_refs": refs})
        else:
            attribute = operation["attribute"]
            key = (target_name, "attribute:" + attribute)
            if key in claimed:
                raise EditError(f"duplicate operation for {target_name} attribute {attribute}")
            claimed.add(key)
            existing = attrs.get(attribute)
            if not existing:
                raise EditError(f"{target_name} has no attribute {attribute} to remove")
            start, end = existing["full_start"], existing["full_end"]
            while start > token["start"] and source[start - 1].isspace():
                start -= 1
            add_patch(start, end, "")
            changes.append({"op": kind, "target": target_name, "tag": token["local"],
                            "field": "attribute:" + attribute, "before": html.unescape(existing["value"]),
                            "after": None, "reason": reason, "source_refs": refs})

    if not patches:
        raise EditError("operations produced no edits")
    result = source
    for start, end, replacement in sorted(patches, key=lambda patch: (patch[0], patch[1]), reverse=True):
        result = result[:start] + replacement + result[end:]
    encoded = result.encode("utf-8")
    try:
        root = ET.fromstring(encoded)
    except ET.ParseError as exc:
        raise EditError(f"edited SVG is not well-formed XML: {exc}") from None
    if local_name(root.tag) != "svg":
        raise EditError("edited root is not SVG")
    after_ids: list[str] = []
    seen: set[str] = set()
    for element in root.iter():
        identifier = element.get("id")
        if not identifier:
            continue
        if identifier in seen:
            raise EditError(f"edited SVG contains duplicate id {identifier}")
        seen.add(identifier)
        after_ids.append(identifier)
    if sorted(after_ids) != before_ids:
        raise EditError("targeted edit must preserve every source SVG id")
    return encoded, changes, before_ids


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def edit(source: Path, operations_path: Path, output: Path, overwrite: bool = False) -> dict:
    source_path = Path(source)
    output_path = Path(output)
    if source_path.resolve() == output_path.resolve():
        raise EditError("source and output must differ so the original remains preserved")
    if output_path.exists() and not overwrite:
        raise EditError(f"refusing to overwrite existing output: {output_path} (use --overwrite for a prior edit output)")
    original = source_path.read_bytes()
    try:
        source_text = original.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise EditError(f"source SVG is not valid UTF-8: {exc}") from None
    try:
        ET.fromstring(original)
    except ET.ParseError as exc:
        raise EditError(f"source SVG is not well-formed XML: {exc}") from None
    try:
        payload = json.loads(operations_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise EditError(f"operations JSON is invalid: {exc}") from None
    operations = payload.get("operations") if isinstance(payload, dict) else None
    if not isinstance(operations, list) or not operations:
        raise EditError("edit JSON requires a nonempty operations array")
    edited_text, changes, before_ids = apply_edits(source_text, operations)
    edited_root = ET.fromstring(edited_text)
    output_hash = sha256(edited_text)
    atomic_write(output_path, edited_text)
    return {
        "schema_version": "1.0",
        "status": "pass",
        "edit_mode": "sparse UTF-8 byte-span patches; unrelated source bytes retained",
        "source": {"path": str(source_path), "sha256": sha256(original), "bytes": len(original)},
        "operations": {"path": str(operations_path), "sha256": sha256(operations_path.read_bytes())},
        "output": {"path": str(output_path), "sha256": output_hash, "bytes": len(edited_text)},
        "changes": changes,
        "preservation": {
            "all_source_ids_retained": True,
            "source_id_count": len(before_ids),
            "source_ids": before_ids,
            "editable_text_elements": sum(1 for node in edited_root.iter() if local_name(node.tag) == "text"),
            "root_attributes_editable_with_target_root": True,
        },
        "limitations": [
            "Layout, text fit, overlap, and scientific meaning are not automatically corrected by this editor.",
            "Attribute edits should be layout-only unless the remaining evidence record supports the change.",
            "A tspan-based text edit writes the new text into the first tspan and empties later tspans while retaining tspan elements and attributes.",
            "Always render and inspect the edited SVG; byte preservation does not certify visual or scientific correctness.",
        ],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--operations", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--overwrite", action="store_true", help="replace an existing non-source output file")
    args = parser.parse_args(argv)
    if args.report.resolve() in {args.source.resolve(), args.output.resolve()}:
        print(json.dumps({"ok": False, "error": "report path must differ from source and output"}, ensure_ascii=False),
              file=sys.stderr)
        return 2
    output_written = False
    try:
        report = edit(args.source, args.operations, args.output, args.overwrite)
        output_written = True
        atomic_write(args.report, (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print(json.dumps({"ok": True, "output": str(args.output), "report": str(args.report),
                          "source_sha256": report["source"]["sha256"],
                          "output_sha256": report["output"]["sha256"], "changes": len(report["changes"])},
                         ensure_ascii=False))
        return 0
    except (OSError, UnicodeError, json.JSONDecodeError, EditError, ValueError) as exc:
        try:
            failure = {"schema_version": "1.0", "status": "failed", "error": str(exc),
                       "output_written": output_written}
            atomic_write(args.report, (json.dumps(failure, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        except OSError:
            pass
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
