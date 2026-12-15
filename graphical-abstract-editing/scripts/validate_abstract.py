#!/usr/bin/env python3
"""Strict source, semantics, geometry, encoding and change validation for abstract IR."""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

ROLES = {"question", "method", "result", "conclusion"}
CHANNELS = {"color", "length", "area", "brightness", "position", "shape", "line", "text"}
QUANTITATIVE = {"color", "length", "area", "brightness", "position"}
DIRECTIONAL = {"causal", "temporal", "transport", "inhibition", "promotion"}
STATUSES = {"confirmed", "inferred", "uncertain"}
CHANGE_KINDS = {"scientific", "encoding", "layout", "asset", "export", "repair"}
GEOMETRY = ("x", "y", "width", "height")


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def items(value):
    return value if isinstance(value, list) else []


def _load_strict(path):
    def no_constant(value):
        raise ValueError(f"non-finite JSON number {value!r} is not allowed")

    def no_duplicates(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key {key!r}")
            result[key] = value
        return result

    return json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=no_constant,
                      object_pairs_hook=no_duplicates)


def rectangle(item):
    return tuple(float(item[key]) for key in GEOMETRY)


def overlaps(a, b):
    return a[0] < b[0] + b[2] and a[0] + a[2] > b[0] and a[1] < b[1] + b[3] and a[1] + a[3] > b[1]


def validate(model):
    errors, warnings = [], []
    if not isinstance(model, dict):
        return ["root: expected object"], warnings
    if not isinstance(model.get("case_id"), str) or not model.get("case_id", "").strip():
        errors.append("case_id: required nonempty string")
    sources = model.get("sources", [])
    if not isinstance(sources, list) or not sources:
        errors.append("sources: nonempty list required")
        sources = []
    source_ids, locator_ids, data_locators = set(), set(), set()
    for i, source in enumerate(sources):
        path = f"sources[{i}]"
        if not isinstance(source, dict):
            errors.append(f"{path}: object required")
            continue
        sid = source.get("id")
        if not isinstance(sid, str) or not sid:
            errors.append(f"{path}.id: required")
        elif sid in source_ids:
            errors.append(f"{path}.id: duplicate {sid}")
        else:
            source_ids.add(sid)
        if "sha256" in source and not re.fullmatch(r"[0-9a-f]{64}", str(source["sha256"])):
            errors.append(f"{path}.sha256: expected lowercase SHA-256")
        locators = source.get("locators", {})
        if not isinstance(locators, dict):
            errors.append(f"{path}.locators: object required")
            continue
        for lid, locator in locators.items():
            if lid in locator_ids:
                errors.append(f"{path}.locators.{lid}: duplicate")
            locator_ids.add(lid)
            if not isinstance(locator, dict) or not any(k in locator for k in ("page", "section", "figure", "table", "data", "object", "line", "paragraph")):
                warnings.append(f"{path}.locators.{lid}: precise locator recommended")
            if isinstance(locator, dict) and "data" in locator:
                data_locators.add(lid)
            if isinstance(locator, dict) and not str(locator.get("excerpt", "")).strip() and "data" not in locator:
                warnings.append(f"{path}.locators.{lid}: excerpt recommended")
    valid_refs = source_ids | locator_ids

    uncertainties = model.get("uncertainties", [])
    if not isinstance(uncertainties, list):
        errors.append("uncertainties: list required")
        uncertainties = []
    uncertainty_ids = set()
    for i, item in enumerate(uncertainties):
        if not isinstance(item, dict) or not item.get("id"):
            errors.append(f"uncertainties[{i}]: object with id required")
            continue
        if item["id"] in uncertainty_ids:
            errors.append(f"uncertainties[{i}].id: duplicate {item['id']}")
        uncertainty_ids.add(item["id"])
        if not str(item.get("description", "")).strip():
            errors.append(f"uncertainties[{i}].description: required")
        if not str(item.get("kind", "")).strip():
            errors.append(f"uncertainties[{i}].kind: required")
        if not str(item.get("impact", "")).strip():
            warnings.append(f"uncertainties[{i}].impact: explain the drawing impact")
        for ref in items(item.get("source_refs", [])):
            if ref not in valid_refs:
                errors.append(f"uncertainties[{i}].source_refs: unknown {ref!r}")

    def refs(item, path, required=True):
        values = item.get("source_refs", []) if isinstance(item, dict) else []
        if required and (not isinstance(values, list) or not values):
            errors.append(f"{path}.source_refs: nonempty list required")
            return
        if not isinstance(values, list):
            errors.append(f"{path}.source_refs: list required")
            return
        for ref in values:
            if ref not in valid_refs:
                errors.append(f"{path}.source_refs: unknown {ref!r}")

    message = model.get("message")
    if not isinstance(message, dict):
        errors.append("message: object required")
        message = {}
    message_text = message.get("text", "")
    if not isinstance(message_text, str) or not message_text.strip():
        errors.append("message.text: one nonempty sentence required")
    else:
        if "\n" in message_text.strip():
            errors.append("message.text: keep one single-line central message")
        if len(message_text) > 240:
            warnings.append("message.text: over 240 characters; tighten the central message")
    refs(message, "message")
    qualifiers = message.get("qualifiers", [])
    if not isinstance(qualifiers, list):
        errors.append("message.qualifiers: list required")
        qualifiers = []
    for i, qualifier in enumerate(qualifiers):
        if not isinstance(qualifier, dict) or not str(qualifier.get("text", "")).strip():
            errors.append(f"message.qualifiers[{i}]: text required")
        else:
            refs(qualifier, f"message.qualifiers[{i}]")

    collections = {}
    all_ids = set()
    for name in ("panels", "entities", "relations", "encodings", "legends", "assets"):
        collection = model.get(name, [])
        if not isinstance(collection, list):
            errors.append(f"{name}: list required")
            collection = []
        collections[name] = collection
        local = set()
        for i, item in enumerate(collection):
            if not isinstance(item, dict):
                errors.append(f"{name}[{i}]: object required")
                continue
            iid = item.get("id")
            if not isinstance(iid, str) or not iid:
                errors.append(f"{name}[{i}].id: required")
            else:
                if iid in local or iid in all_ids:
                    errors.append(f"{name}[{i}].id: duplicate ID {iid}")
                local.add(iid)
                all_ids.add(iid)
            refs(item, f"{name}[{i}]", required=name not in {"legends"})

    canvas = model.get("canvas", {})
    if not isinstance(canvas, dict):
        errors.append("canvas: object required")
        canvas = {}
    width, height = canvas.get("width", 1400), canvas.get("height", 700)
    for key, value in (("width", width), ("height", height)):
        if not number(value) or value <= 0:
            errors.append(f"canvas.{key}: positive finite number required")

    def check_box(item, path, container=None):
        present = [key in item for key in GEOMETRY]
        if not any(present):
            warnings.append(f"{path}: set explicit final layout coordinates")
            return None
        if not all(present):
            errors.append(f"{path}: x/y/width/height must be supplied together")
            return None
        if not all(number(item.get(key)) for key in GEOMETRY):
            errors.append(f"{path}: finite numeric x/y/width/height required")
            return None
        x, y, w, h = rectangle(item)
        if w <= 0 or h <= 0 or x < 0 or y < 0 or (number(width) and x + w > width) or (number(height) and y + h > height):
            errors.append(f"{path}: rectangle must be positive and inside canvas")
            return None
        if container is not None:
            cx, cy, cw, ch = container
            if x < cx or y < cy or x + w > cx + cw or y + h > cy + ch:
                errors.append(f"{path}: rectangle must remain inside its assigned panel")
        return (x, y, w, h)

    panels = collections["panels"]
    panel_ids = {x.get("id") for x in panels if isinstance(x, dict)}
    panel_boxes, roles, orders = {}, [], []
    for i, panel in enumerate(panels):
        if not isinstance(panel, dict):
            continue
        path = f"panels[{i}]"
        if panel.get("role") not in ROLES:
            errors.append(f"{path}.role: expected one of {sorted(ROLES)}")
        else:
            roles.append(panel["role"])
        if not is_int(panel.get("order")):
            errors.append(f"{path}.order: integer required")
        else:
            orders.append(panel["order"])
        status = panel.get("status", "supported")
        if status not in {"supported", "not_reported"}:
            errors.append(f"{path}.status: invalid")
        if status == "supported" and not str(panel.get("claim", "")).strip():
            errors.append(f"{path}.claim: required for supported panel")
        if status == "not_reported":
            if str(panel.get("claim", "")).strip():
                errors.append(f"{path}.claim: must be empty for not_reported")
            if panel.get("uncertainty_id") not in uncertainty_ids:
                errors.append(f"{path}.uncertainty_id: declared uncertainty required")
        box = check_box(panel, path)
        if box:
            panel_boxes[panel.get("id")] = box
    for role in sorted(ROLES - set(roles)):
        errors.append(f"panels: missing {role} role")
    if len(roles) != len(set(roles)):
        errors.append("panels.role: roles must be unique")
    if len(orders) != len(set(orders)):
        errors.append("panels.order: orders must be unique")
    panel_rects = [(path, rectangle(panel)) for path, panel in zip((f"panels[{i}]" for i in range(len(panels))), panels)
                   if isinstance(panel, dict) and all(key in panel and number(panel[key]) for key in GEOMETRY)]
    for index, (name_a, rect_a) in enumerate(panel_rects):
        for name_b, rect_b in panel_rects[index + 1:]:
            if overlaps(rect_a, rect_b):
                errors.append(f"layout: {name_a} overlaps {name_b}")

    entities = collections["entities"]
    entity_ids = {x.get("id") for x in entities if isinstance(x, dict)}
    parents, entity_rects = {}, []
    for i, entity in enumerate(entities):
        if not isinstance(entity, dict):
            continue
        path = f"entities[{i}]"
        if not str(entity.get("label", "")).strip() or not str(entity.get("kind", "")).strip():
            errors.append(f"{path}: label and kind required")
        if entity.get("panel_id") not in panel_ids:
            errors.append(f"{path}.panel_id: unknown panel")
        parent = entity.get("parent_id")
        if parent is not None:
            if parent not in entity_ids or parent == entity.get("id"):
                errors.append(f"{path}.parent_id: invalid parent")
            else:
                parents[entity.get("id")] = parent
        box = check_box(entity, path, panel_boxes.get(entity.get("panel_id")))
        if box:
            entity_rects.append((path, box))
    for index, (name_a, rect_a) in enumerate(entity_rects):
        for name_b, rect_b in entity_rects[index + 1:]:
            if overlaps(rect_a, rect_b):
                errors.append(f"layout: {name_a} overlaps {name_b}")
    for start in parents:
        seen, node = set(), start
        while node in parents:
            if node in seen:
                errors.append(f"entities: parent cycle involving {start}")
                break
            seen.add(node)
            node = parents[node]

    for i, relation in enumerate(collections["relations"]):
        if not isinstance(relation, dict):
            continue
        path = f"relations[{i}]"
        for key in ("from", "to"):
            if relation.get(key) not in entity_ids:
                errors.append(f"{path}.{key}: unknown entity {relation.get(key)!r}")
        if relation.get("panel_id") not in panel_ids:
            errors.append(f"{path}.panel_id: unknown panel")
        rtype = relation.get("relation_type")
        if rtype not in DIRECTIONAL | {"spatial", "interaction", "comparison", "correlation", "other"}:
            errors.append(f"{path}.relation_type: invalid")
        direction = relation.get("direction")
        if direction not in {"forward", "bidirectional", "none"}:
            errors.append(f"{path}.direction: invalid")
        if rtype in DIRECTIONAL and direction == "none":
            errors.append(f"{path}.direction: {rtype} cannot be undirected")
        status = relation.get("status", "confirmed")
        if status not in STATUSES:
            errors.append(f"{path}.status: invalid")
        if status == "inferred" and not str(relation.get("rationale", "")).strip():
            errors.append(f"{path}.rationale: required for inference")
        if status == "uncertain" and relation.get("uncertainty_id") not in uncertainty_ids:
            errors.append(f"{path}.uncertainty_id: declared uncertainty required")
        waypoints = relation.get("waypoints", [])
        if not isinstance(waypoints, list):
            errors.append(f"{path}.waypoints: list required")
        else:
            for j, point in enumerate(waypoints):
                if not isinstance(point, dict) or not all(number(point.get(k)) for k in ("x", "y")):
                    errors.append(f"{path}.waypoints[{j}]: finite x/y required")
                elif number(width) and number(height) and not (0 <= point["x"] <= width and 0 <= point["y"] <= height):
                    errors.append(f"{path}.waypoints[{j}]: outside canvas")

    legend_ids = {x.get("id") for x in collections["legends"] if isinstance(x, dict)}
    legend_by_id = {x.get("id"): x for x in collections["legends"] if isinstance(x, dict)}
    used_legends = set()
    encoding_by_id = {x.get("id"): x for x in collections["encodings"] if isinstance(x, dict)}
    for i, encoding in enumerate(collections["encodings"]):
        if not isinstance(encoding, dict):
            continue
        path = f"encodings[{i}]"
        if encoding.get("panel_id") not in panel_ids:
            errors.append(f"{path}.panel_id: unknown panel")
        if encoding.get("channel") not in CHANNELS:
            errors.append(f"{path}.channel: invalid")
        data_ref = encoding.get("data_ref")
        if data_ref not in valid_refs:
            errors.append(f"{path}.data_ref: must be a declared source/data locator")
        if data_ref not in encoding.get("source_refs", []):
            errors.append(f"{path}.data_ref: must also appear in source_refs")
        if encoding.get("channel") in QUANTITATIVE and data_ref not in data_locators:
            errors.append(f"{path}.data_ref: quantitative encoding must reference a locator with a data field")
        if encoding.get("legend_id") not in legend_ids:
            errors.append(f"{path}.legend_id: unknown legend")
        else:
            used_legends.add(encoding.get("legend_id"))
        if encoding.get("channel") in {"length", "area", "brightness", "position"} and not str(encoding.get("unit", "")).strip():
            warnings.append(f"{path}.unit: numeric encodings should declare unit or 'dimensionless'")
        if encoding.get("channel") in QUANTITATIVE and not encoding.get("scale"):
            warnings.append(f"{path}.scale: declare scale for quantitative encoding")
        if encoding.get("status", "confirmed") not in STATUSES:
            errors.append(f"{path}.status: invalid")
        if encoding.get("status") == "uncertain" and encoding.get("uncertainty_id") not in uncertainty_ids:
            errors.append(f"{path}.uncertainty_id: declared uncertainty required")
    for lid in sorted(legend_ids - used_legends):
        warnings.append(f"legends: {lid} is not referenced by an encoding")

    for i, legend in enumerate(collections["legends"]):
        if not isinstance(legend, dict):
            continue
        path = f"legends[{i}]"
        entries = legend.get("entries", [])
        if not isinstance(entries, list):
            errors.append(f"{path}.entries: list required")
            continue
        values = set()
        for j, entry in enumerate(entries):
            epath = f"{path}.entries[{j}]"
            if not isinstance(entry, dict) or "value" not in entry or not str(entry.get("label", "")).strip():
                errors.append(f"{epath}: object with value and label required")
                continue
            marker = json.dumps(entry["value"], ensure_ascii=False, sort_keys=True)
            if marker in values:
                errors.append(f"{epath}: duplicate value")
            values.add(marker)
            if "color" in entry and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(entry["color"])):
                errors.append(f"{epath}.color: expected #RRGGBB")
            if entry.get("shape", "rect") not in {"rect", "ellipse", "diamond"}:
                errors.append(f"{epath}.shape: rect, ellipse or diamond required")
        if "x" in legend or "y" in legend:
            if not number(legend.get("x")) or not number(legend.get("y")):
                errors.append(f"{path}: legend x/y must be finite numbers")
        if "width" in legend and (not number(legend["width"]) or legend["width"] <= 0):
            errors.append(f"{path}.width: positive finite number required")

    for i, entity in enumerate(entities):
        if not isinstance(entity, dict) or "encoding" not in entity:
            continue
        path = f"entities[{i}].encoding"
        link = entity["encoding"]
        if not isinstance(link, dict):
            errors.append(f"{path}: object required")
            continue
        encoding = encoding_by_id.get(link.get("encoding_id"))
        if encoding is None:
            errors.append(f"{path}.encoding_id: unknown encoding")
            continue
        if encoding.get("channel") not in {"color", "shape", "line", "brightness"}:
            errors.append(f"{path}: generic entity marks support color/shape/line/brightness only; draw quantitative marks explicitly")
        legend = legend_by_id.get(encoding.get("legend_id"), {})
        if not any(isinstance(entry, dict) and entry.get("value") == link.get("value") for entry in legend.get("entries", [])):
            errors.append(f"{path}.value: no matching entry in linked legend")

    for i, asset in enumerate(collections["assets"]):
        if not isinstance(asset, dict):
            continue
        path = f"assets[{i}]"
        if not str(asset.get("path", "")).strip() or asset.get("kind") not in {"raster", "vector", "native"}:
            errors.append(f"{path}: path and valid kind required")
        if "sha256" in asset and not re.fullmatch(r"[0-9a-f]{64}", str(asset["sha256"])):
            errors.append(f"{path}.sha256: expected lowercase SHA-256")
        if any(key in asset for key in GEOMETRY):
            check_box(asset, path)
        data_mapping = asset.get("data_mapping")
        if data_mapping is not None:
            if asset.get("kind") != "vector":
                errors.append(f"{path}.data_mapping: only a vector SVG asset may declare source-data provenance")
            if not isinstance(data_mapping, dict):
                errors.append(f"{path}.data_mapping: object required")
            else:
                for key in ("data_path", "mapping_path"):
                    if not isinstance(data_mapping.get(key), str) or not data_mapping.get(key, "").strip():
                        errors.append(f"{path}.data_mapping.{key}: non-empty path required")
                if not re.fullmatch(r"[0-9a-f]{64}", str(data_mapping.get("data_sha256", ""))):
                    errors.append(f"{path}.data_mapping.data_sha256: lowercase SHA-256 required")
                if not isinstance(asset.get("source_refs"), list) or not asset.get("source_refs"):
                    errors.append(f"{path}.data_mapping: source_refs must tie the chart to declared source/data locators")
                if "used_source_rows" in data_mapping:
                    rows = data_mapping["used_source_rows"]
                    if not isinstance(rows, list) or any(not isinstance(row, int) or isinstance(row, bool) or row < 1 for row in rows):
                        errors.append(f"{path}.data_mapping.used_source_rows: positive integer row numbers required")
                if "chart_type" in data_mapping and (not isinstance(data_mapping["chart_type"], str) or not data_mapping["chart_type"].strip()):
                    errors.append(f"{path}.data_mapping.chart_type: non-empty string required when supplied")

    for i, uncertainty in enumerate(uncertainties):
        if isinstance(uncertainty, dict):
            for affected in items(uncertainty.get("affected_ids", [])):
                if affected not in all_ids:
                    errors.append(f"uncertainties[{i}].affected_ids: unknown ID {affected!r}")

    changes = model.get("changes", [])
    if not isinstance(changes, list):
        errors.append("changes: list required")
    else:
        change_ids = set()
        for i, change in enumerate(changes):
            path = f"changes[{i}]"
            if not isinstance(change, dict) or not change.get("id"):
                errors.append(f"{path}: object with id required")
                continue
            if change["id"] in change_ids:
                errors.append(f"{path}.id: duplicate")
            change_ids.add(change["id"])
            if change.get("kind") not in CHANGE_KINDS:
                errors.append(f"{path}.kind: expected one of {sorted(CHANGE_KINDS)}")
            if not str(change.get("reason", "")).strip() or "before" not in change or "after" not in change:
                errors.append(f"{path}: before, after and reason required")
            if change.get("kind") in {"scientific", "encoding", "asset"}:
                refs(change, path)
    return errors, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        model = _load_strict(args.model)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"valid": False, "errors": [f"input: {exc}"], "warnings": []}, ensure_ascii=False, indent=2))
        return 2
    errors, warnings = validate(model)
    text = json.dumps({"valid": not errors, "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
