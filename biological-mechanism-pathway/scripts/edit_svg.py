#!/usr/bin/env python3
"""Apply sparse text/attribute edits while preserving all unrelated SVG source bytes."""
import argparse
import hashlib
import html
import json
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ATTR_RE = re.compile(r"([A-Za-z_][\w:.-]*)(\s*=\s*)([\"'])(.*?)\3", re.DOTALL)
NAME_RE = re.compile(r"[A-Za-z_][\w:.-]*")


class EditError(ValueError):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def tag_end(source, start):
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


def scan(source):
    tokens = []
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
                       "start": start, "end": end, "self_closing": self_closing,
                       "raw": raw})
        index = end
    return tokens


def attributes(token):
    raw = token["raw"]
    name_match = NAME_RE.search(raw, 1)
    body_start = name_match.end() if name_match else 1
    body_end = raw.rfind("/>") if token["self_closing"] else raw.rfind(">")
    body = raw[body_start:body_end]
    result = {}
    for match in ATTR_RE.finditer(body):
        name = match.group(1)
        if name in result:
            raise EditError(f"duplicate attribute {name}")
        result[name] = {"value": match.group(4), "quote": match.group(3),
                        "start": token["start"] + body_start + match.start(4),
                        "end": token["start"] + body_start + match.end(4)}
    return result


def inventory(tokens):
    objects = {}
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


def matching_end(tokens, token):
    depth = 1
    children = []
    for candidate in tokens:
        if candidate["start"] <= token["start"]:
            continue
        if candidate.get("kind") == "cdata" and depth == 1:
            children.append(candidate)
        if candidate["kind"] == "start" and depth == 1:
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


def apply_edits(source, operations):
    tokens = scan(source)
    objects = inventory(tokens)
    patches, changes, claimed = [], [], set()
    for index, operation in enumerate(operations):
        if not isinstance(operation, dict):
            raise EditError(f"operations[{index}] must be an object")
        object_id = operation.get("id")
        if not isinstance(object_id, str) or object_id not in objects:
            raise EditError(f"operations[{index}] references a missing/invalid id")
        token, attrs = objects[object_id]
        has_text = "text" in operation
        has_attribute = "attribute" in operation
        if has_text == has_attribute:
            raise EditError(f"operations[{index}] needs exactly one of text or attribute")
        reason = operation.get("reason", "requested SVG edit")
        source_ids = operation.get("source_ids", [])
        actor = operation.get("actor", "agent")
        if not isinstance(reason, str) or not isinstance(source_ids, list) or any(not isinstance(v, str) for v in source_ids):
            raise EditError(f"operations[{index}] has invalid reason/source_ids")
        if actor not in {"agent", "human"}:
            raise EditError(f"operations[{index}].actor must be agent or observed human")
        if has_text:
            key = (object_id, "text")
            value = operation["text"]
            if not isinstance(value, str):
                raise EditError(f"operations[{index}].text must be a string")
            if token["self_closing"]:
                raise EditError(f"{object_id} is self-closing and cannot contain text")
            end_token, children = matching_end(tokens, token)
            if children:
                raise EditError(f"{object_id} contains child markup; edit a leaf text element or use attribute edits")
            start, end = token["end"], end_token["start"]
            before = html.unescape(source[start:end])
            replacement = html.escape(value, quote=False)
            field, after = "text", value
        else:
            attribute = operation["attribute"]
            if not isinstance(attribute, str) or not NAME_RE.fullmatch(attribute) or attribute == "id":
                raise EditError(f"operations[{index}].attribute is invalid or attempts to replace stable id")
            if "value" in operation and "remove" in operation:
                raise EditError(f"operations[{index}] cannot set and remove an attribute")
            if "value" not in operation and operation.get("remove") is not True:
                raise EditError(f"operations[{index}] needs value or remove=true")
            key = (object_id, attribute)
            existing = attrs.get(attribute)
            before = existing["value"] if existing else None
            if "value" in operation:
                value = operation["value"]
                if not isinstance(value, (str, int, float)) or isinstance(value, bool):
                    raise EditError(f"operations[{index}].value must be text or a finite number")
                if isinstance(value, float) and not (-float("inf") < value < float("inf")):
                    raise EditError(f"operations[{index}].value must be finite")
                value = str(value)
                replacement = html.escape(value, quote=True)
                if existing:
                    start, end = existing["start"], existing["end"]
                else:
                    start = end = token["end"] - (2 if token["self_closing"] else 1)
                    replacement = f' {attribute}="{replacement}"'
                after = value
            else:
                if not existing:
                    raise EditError(f"{object_id} has no attribute {attribute} to remove")
                start, end = existing["start"], existing["end"]
                while start > token["start"] and source[start - 1].isspace():
                    start -= 1
                replacement, after = "", None
            field = "attribute:" + attribute
        if key in claimed:
            raise EditError(f"duplicate operation for {object_id} {field}")
        claimed.add(key)
        for old_start, old_end, _ in patches:
            if start < old_end and old_start < end:
                raise EditError("overlapping source edits are not allowed")
        patches.append((start, end, replacement))
        changes.append({"object_id": object_id, "field": field, "before": before, "after": after,
                        "reason": reason, "source_ids": source_ids, "actor": actor})
    result = source
    for start, end, replacement in sorted(patches, reverse=True):
        result = result[:start] + replacement + result[end:]
    return result, changes


def atomic_write(path, data):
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--operations", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.source.resolve() == args.output.resolve():
            raise EditError("source and output must differ so the original remains preserved")
        original = args.source.read_bytes()
        source = original.decode("utf-8")
        ET.fromstring(source)
        payload = json.loads(args.operations.read_text(encoding="utf-8"))
        operations = payload.get("operations") if isinstance(payload, dict) else payload
        if not isinstance(operations, list) or not operations:
            raise EditError("operations must be a non-empty array or an object containing one")
        edited, changes = apply_edits(source, operations)
        root = ET.fromstring(edited)
        if root.tag.rsplit("}", 1)[-1] != "svg":
            raise EditError("edited root is not SVG")
        output = edited.encode("utf-8")
        report = {"status": "pass", "source": str(args.source), "output": str(args.output),
                  "source_sha256": sha256(original), "output_sha256": sha256(output),
                  "edit_mode": "sparse UTF-8 source spans; unrelated bytes retained",
                  "changes": changes}
        atomic_write(args.output, output)
        atomic_write(args.report, (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print(json.dumps({"status": "pass", "changes": len(changes), "output": str(args.output)}, ensure_ascii=False))
        return 0
    except (OSError, UnicodeError, ET.ParseError, json.JSONDecodeError, EditError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
