#!/usr/bin/env python3
"""Validate source-bound graphical abstract IR using only Python stdlib."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROLES = {"question", "method", "result", "conclusion"}
CHANNELS = {"color", "length", "area", "brightness", "position", "shape", "line", "text"}
DIRECTIONAL = {"causal", "temporal", "transport", "inhibition", "promotion"}
STATUSES = {"confirmed", "inferred", "uncertain"}


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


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
    source_ids, locator_ids = set(), set()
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
    text = message.get("text", "")
    if not isinstance(text, str) or not text.strip():
        errors.append("message.text: one nonempty sentence required")
    else:
        if "\n" in text.strip():
            errors.append("message.text: keep one single-line central message")
        if len(text) > 240:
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
        items = model.get(name, [])
        if not isinstance(items, list):
            errors.append(f"{name}: list required")
            items = []
        collections[name] = items
        local = set()
        for i, item in enumerate(items):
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

    panels = collections["panels"]
    panel_ids = {x.get("id") for x in panels if isinstance(x, dict)}
    roles, orders = [], []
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
        if not all(k in panel for k in ("x", "y", "width", "height")):
            warnings.append(f"{path}: set explicit final layout coordinates")
    for role in sorted(ROLES - set(roles)):
        errors.append(f"panels: missing {role} role")
    if len(roles) != len(set(roles)):
        errors.append("panels.role: roles must be unique")
    if len(orders) != len(set(orders)):
        errors.append("panels.order: orders must be unique")

    entities = collections["entities"]
    entity_ids = {x.get("id") for x in entities if isinstance(x, dict)}
    parents = {}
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

    legend_ids = {x.get("id") for x in collections["legends"] if isinstance(x, dict)}
    used_legends = set()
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
        if encoding.get("legend_id") not in legend_ids:
            errors.append(f"{path}.legend_id: unknown legend")
        else:
            used_legends.add(encoding.get("legend_id"))
        if encoding.get("channel") in {"length", "area", "brightness", "position"} and not str(encoding.get("unit", "")).strip():
            warnings.append(f"{path}.unit: numeric encodings should declare unit or 'dimensionless'")
        if encoding.get("channel") in {"length", "area", "brightness", "position", "color"} and not encoding.get("scale"):
            warnings.append(f"{path}.scale: declare scale for quantitative encoding")
    for lid in sorted(legend_ids - used_legends):
        warnings.append(f"legends: {lid} is not referenced by an encoding")

    for i, asset in enumerate(collections["assets"]):
        if not isinstance(asset, dict):
            continue
        if not str(asset.get("path", "")).strip() or asset.get("kind") not in {"raster", "vector", "native"}:
            errors.append(f"assets[{i}]: path and valid kind required")
        if "sha256" in asset and not re.fullmatch(r"[0-9a-f]{64}", str(asset["sha256"])):
            errors.append(f"assets[{i}].sha256: expected lowercase SHA-256")

    canvas = model.get("canvas", {})
    if not isinstance(canvas, dict):
        errors.append("canvas: object required")
    else:
        for key, default in (("width", 1400), ("height", 700)):
            value = canvas.get(key, default)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                errors.append(f"canvas.{key}: positive number required")
    return errors, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        model = json.loads(args.model.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [f"input: {exc}"], "warnings": []}, ensure_ascii=False, indent=2))
        return 2
    errors, warnings = validate(model)
    text = json.dumps({"valid": not errors, "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
