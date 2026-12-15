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
ROOT_SELECTOR = "__root__"


class EditError(ValueError):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def local_name(name):
    return name.rsplit(":", 1)[-1].rsplit("}", 1)[-1]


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
                        "end": token["start"] + body_start + match.end(4),
                        "full_start": token["start"] + body_start + match.start(0),
                        "full_end": token["start"] + body_start + match.end(0)}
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
        if object_id == ROOT_SELECTOR:
            raise EditError("SVG id '__root__' is reserved for the root SVG selector")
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


def inner_text(source, tokens, start, end):
    parts, cursor = [], start
    for token in tokens:
        if token["start"] < start or token["end"] > end:
            continue
        if token["kind"] == "cdata":
            parts.append(html.unescape(source[cursor:token["start"]]))
            parts.append(source[token["start"] + 9:token["end"] - 3])
            cursor = token["end"]
        elif token["kind"] in {"start", "end"}:
            parts.append(html.unescape(source[cursor:token["start"]]))
            cursor = token["end"]
    parts.append(html.unescape(source[cursor:end]))
    return "".join(parts)


def warnings_for(changes):
    warnings = []
    for change in changes:
        if change.get("child_markup_replaced"):
            warnings.append(
                f"{change['object_id']}: replaced {change.get('replaced_child_elements', 0)} child "
                "element(s) inside <text>; child tspan elements (and any styling/IDs) were removed "
                "and the label is now single-line. Use a leaf <tspan> id when multi-line styling matters."
            )
    return warnings


def apply_edits(source, operations):
    tokens = scan(source)
    objects = inventory(tokens)
    root_token = next((token for token in tokens if token["kind"] == "start"), None)
    if root_token is None:
        raise EditError("SVG has no root element")
    attr_cache = {}

    def attrs_for(token):
        key = token["start"]
        if key not in attr_cache:
            attr_cache[key] = attributes(token)
        return attr_cache[key]

    patches, changes, claimed = [], [], set()
    for index, operation in enumerate(operations):
        if not isinstance(operation, dict):
            raise EditError(f"operations[{index}] must be an object")
        object_id = operation.get("id")
        if object_id == ROOT_SELECTOR:
            token = root_token
            if local_name(token["name"]) != "svg":
                raise EditError("__root__ selector requires an <svg> root element")
            attrs = attrs_for(token)
        else:
            if not isinstance(object_id, str) or object_id not in objects:
                raise EditError(f"operations[{index}] references a missing/invalid id")
            token, attrs = objects[object_id]
        claim_id = ROOT_SELECTOR if token is root_token else object_id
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
        extra = {}
        if has_text:
            key = (claim_id, "text")
            value = operation["text"]
            if not isinstance(value, str):
                raise EditError(f"operations[{index}].text must be a string")
            if token is root_token:
                raise EditError("__root__ only supports attribute edits; text edits require a <text> element")
            if token["self_closing"]:
                raise EditError(f"{object_id} is self-closing and cannot contain text")
            end_token, children = matching_end(tokens, token)
            start, end = token["end"], end_token["start"]
            tag = local_name(token["name"])
            if children:
                if tag != "text":
                    raise EditError(f"{object_id} contains child markup; edit a leaf element or "
                                    "replace inner text only on a <text> with tspan children")
                child_starts = [c for c in children if c["kind"] == "start"]
                if child_starts:
                    nested_starts = [c for c in tokens if c["kind"] == "start" and start <= c["start"] < end]
                    nested_tags = [local_name(c["name"]) for c in nested_starts]
                    if any(name != "tspan" for name in nested_tags):
                        raise EditError(f"{object_id} contains non-tspan child markup inside <text>")
                    removed_ids = []
                    for child in nested_starts:
                        child_attrs = attrs_for(child)
                        if "id" in child_attrs:
                            removed_ids.append(child_attrs["id"]["value"])
                    before = inner_text(source, tokens, start, end)
                    extra = {"child_markup_replaced": True,
                             "replaced_child_elements": len(child_starts),
                             "removed_child_ids": removed_ids}
                else:
                    before = inner_text(source, tokens, start, end)
            else:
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
            key = (claim_id, attribute)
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
                start, end = existing["full_start"], existing["full_end"]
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
        change = {"object_id": object_id, "field": field, "before": before, "after": after,
                  "reason": reason, "source_ids": source_ids, "actor": actor}
        change.update(extra)
        changes.append(change)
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
        source_path, operations_path = args.source.resolve(), args.operations.resolve()
        output_path, report_path = args.output.resolve(), args.report.resolve()
        if source_path == output_path:
            raise EditError("source and output must differ so the original remains preserved")
        if report_path == source_path:
            raise EditError("report path must differ from source so the original remains preserved")
        if report_path == output_path:
            raise EditError("report and output paths must differ")
        if output_path == operations_path or report_path == operations_path:
            raise EditError("output/report paths must differ from the operations input")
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
        report = {"schema_version": "1.1", "status": "pass", "source": str(args.source),
                  "output": str(args.output),
                  "source_sha256": sha256(original), "output_sha256": sha256(output),
                  "edit_mode": "sparse UTF-8 source spans; unrelated bytes retained",
                  "warnings": warnings_for(changes), "changes": changes}
        atomic_write(args.output, output)
        atomic_write(args.report, (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print(json.dumps({"status": "pass", "changes": len(changes), "warnings": len(report["warnings"]),
                          "output": str(args.output)}, ensure_ascii=False))
        return 0
    except (OSError, UnicodeError, ET.ParseError, json.JSONDecodeError, EditError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
