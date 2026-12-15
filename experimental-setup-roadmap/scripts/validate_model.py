#!/usr/bin/env python3
"""Structural, evidence-reference and geometry validator for diagram IR."""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

MEDIA = {"material", "energy", "information"}
STATUSES = {"confirmed", "inferred", "uncertain"}
PORT_ROLES = {"inlet", "outlet", "interface", "unknown"}
CHANGE_KINDS = {"scientific", "layout", "export", "repair"}


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _list(value):
    return value if isinstance(value, list) else []


def _cycle_errors(items, label):
    errors = []
    ids = {x.get("id") for x in items if isinstance(x, dict) and isinstance(x.get("id"), str)}
    graph = {x.get("id"): [d for d in _list(x.get("depends_on", [])) if d in ids]
             for x in items if isinstance(x, dict) and x.get("id") in ids}
    state = {}

    def visit(node, trail):
        if state.get(node) == 1:
            errors.append(f"{label}: dependency cycle involving {node} ({' -> '.join(trail + [node])})")
            return
        if state.get(node) == 2:
            return
        state[node] = 1
        for dep in graph.get(node, []):
            visit(dep, trail + [node])
        state[node] = 2

    for node in sorted(graph):
        visit(node, [])
    return errors


def _overlap(a, b):
    return (a[0] < b[0] + b[2] and a[0] + a[2] > b[0]
            and a[1] < b[1] + b[3] and a[1] + a[3] > b[1])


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


def validate(model):
    errors, warnings = [], []
    if not isinstance(model, dict):
        return ["root: expected an object"], warnings
    if not isinstance(model.get("case_id"), str) or not model.get("case_id", "").strip():
        errors.append("case_id: required nonempty string")

    sources = model.get("sources", [])
    if not isinstance(sources, list) or not sources:
        errors.append("sources: required nonempty list")
        sources = []
    source_ids, locator_ids = set(), set()
    for i, source in enumerate(sources):
        path = f"sources[{i}]"
        if not isinstance(source, dict):
            errors.append(f"{path}: expected object")
            continue
        sid = source.get("id")
        if not isinstance(sid, str) or not sid:
            errors.append(f"{path}.id: required")
        elif sid in source_ids:
            errors.append(f"{path}.id: duplicate {sid}")
        else:
            source_ids.add(sid)
        if "sha256" in source and not re.fullmatch(r"[0-9a-f]{64}", str(source["sha256"])):
            errors.append(f"{path}.sha256: expected 64 lowercase hex characters")
        locators = source.get("locators", {})
        if not isinstance(locators, dict):
            errors.append(f"{path}.locators: expected object")
            continue
        for lid, locator in locators.items():
            if lid in locator_ids:
                errors.append(f"{path}.locators.{lid}: duplicate locator")
            locator_ids.add(lid)
            if not isinstance(locator, dict) or not any(k in locator for k in ("page", "section", "figure", "table", "object", "line", "paragraph")):
                warnings.append(f"{path}.locators.{lid}: add a precise page/section/figure/table/object/line/paragraph")
            if isinstance(locator, dict) and not str(locator.get("excerpt", "")).strip():
                warnings.append(f"{path}.locators.{lid}: missing supporting excerpt")
    valid_refs = source_ids | locator_ids

    uncertainties = model.get("uncertainties", [])
    if not isinstance(uncertainties, list):
        errors.append("uncertainties: expected list")
        uncertainties = []
    uncertainty_ids = set()
    for i, item in enumerate(uncertainties):
        if not isinstance(item, dict) or not item.get("id"):
            errors.append(f"uncertainties[{i}]: object with id required")
            continue
        uid = item["id"]
        if uid in uncertainty_ids:
            errors.append(f"uncertainties[{i}].id: duplicate {uid}")
        uncertainty_ids.add(uid)
        if not str(item.get("description", "")).strip():
            errors.append(f"uncertainties[{i}].description: required")
        if not str(item.get("kind", "")).strip():
            errors.append(f"uncertainties[{i}].kind: required")
        if not str(item.get("impact", "")).strip():
            warnings.append(f"uncertainties[{i}].impact: explain the effect on the drawing")
        if "source_refs" in item:
            for ref in _list(item.get("source_refs")):
                if ref not in valid_refs:
                    errors.append(f"uncertainties[{i}].source_refs: unknown reference {ref!r}")

    def check_refs(item, path, required=True):
        refs = item.get("source_refs", []) if isinstance(item, dict) else []
        if required and (not isinstance(refs, list) or not refs):
            errors.append(f"{path}.source_refs: nonempty list required")
            return
        if not isinstance(refs, list):
            errors.append(f"{path}.source_refs: expected list")
            return
        for ref in refs:
            if ref not in valid_refs:
                errors.append(f"{path}.source_refs: unknown reference {ref!r}")

    collections = {}
    global_ids = set()
    for name in ("components", "ports", "connections", "steps", "controls", "stages"):
        items = model.get(name, [])
        if not isinstance(items, list):
            errors.append(f"{name}: expected list")
            items = []
        collections[name] = items
        local = set()
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"{name}[{i}]: expected object")
                continue
            iid = item.get("id")
            if not isinstance(iid, str) or not iid:
                errors.append(f"{name}[{i}].id: required nonempty string")
            else:
                if iid in local or iid in global_ids:
                    errors.append(f"{name}[{i}].id: duplicate scientific ID {iid}")
                local.add(iid)
                global_ids.add(iid)
            if name != "ports" or item.get("role") != "unknown":
                check_refs(item, f"{name}[{i}]")

    if not collections["components"] and not collections["stages"]:
        errors.append("model: at least one component or stage is required")
    component_ids = {x.get("id") for x in collections["components"] if isinstance(x, dict)}
    port_ids = {x.get("id") for x in collections["ports"] if isinstance(x, dict)}
    step_ids = {x.get("id") for x in collections["steps"] if isinstance(x, dict)}
    control_ids = {x.get("id") for x in collections["controls"] if isinstance(x, dict)}
    stage_ids = {x.get("id") for x in collections["stages"] if isinstance(x, dict)}
    port_owners = {x.get("id"): x.get("component_id") for x in collections["ports"] if isinstance(x, dict)}

    for i, component in enumerate(collections["components"]):
        if not isinstance(component, dict):
            continue
        path = f"components[{i}]"
        if not str(component.get("label", "")).strip():
            errors.append(f"{path}.label: required")
        alias = component.get("alias_of")
        if alias is not None and (alias not in component_ids or alias == component.get("id")):
            errors.append(f"{path}.alias_of: unknown or self component {alias!r}")
        params = component.get("parameters", [])
        if not isinstance(params, list):
            errors.append(f"{path}.parameters: expected list")
            continue
        for j, param in enumerate(params):
            ppath = f"{path}.parameters[{j}]"
            if not isinstance(param, dict) or not param.get("name") or "value" not in param:
                errors.append(f"{ppath}: name and value required")
                continue
            if "source_refs" in param:
                check_refs(param, ppath)
            else:
                warnings.append(f"{ppath}: inherits component evidence; precise parameter source_refs preferred")
        if not all(k in component for k in ("x", "y", "width", "height")):
            warnings.append(f"{path}: final artwork should set explicit x/y/width/height")

    for i, port in enumerate(collections["ports"]):
        if not isinstance(port, dict):
            continue
        path = f"ports[{i}]"
        if port.get("component_id") not in component_ids:
            errors.append(f"{path}.component_id: unknown component {port.get('component_id')!r}")
        role = port.get("role", "interface")
        if role not in PORT_ROLES:
            errors.append(f"{path}.role: expected one of {sorted(PORT_ROLES)}")
        if not str(port.get("label", "")).strip():
            errors.append(f"{path}.label: required")
        if role == "unknown":
            linked = any(port.get("id") in _list(u.get("affected_ids", [])) for u in uncertainties if isinstance(u, dict))
            if not linked:
                errors.append(f"{path}: unknown role must be linked by uncertainties[].affected_ids")
            warnings.append(f"{path}: unknown role is disclosed; resolve before treating the connection as confirmed")

    for i, edge in enumerate(collections["connections"]):
        if not isinstance(edge, dict):
            continue
        path = f"connections[{i}]"
        for endpoint in ("from", "to"):
            value = edge.get(endpoint)
            if not isinstance(value, dict):
                errors.append(f"{path}.{endpoint}: endpoint object required")
                continue
            cid, pid = value.get("component_id"), value.get("port_id")
            if cid not in component_ids:
                errors.append(f"{path}.{endpoint}: unknown component {cid!r}")
            if pid is not None:
                if pid not in port_ids:
                    errors.append(f"{path}.{endpoint}: unknown port {pid!r}")
                elif cid in component_ids and port_owners.get(pid) != cid:
                    errors.append(f"{path}.{endpoint}: port {pid!r} belongs to another component")
        if edge.get("medium") not in MEDIA:
            errors.append(f"{path}.medium: expected one of {sorted(MEDIA)}")
        if edge.get("direction", "forward") not in {"forward", "bidirectional"}:
            errors.append(f"{path}.direction: forward or bidirectional required")
        status = edge.get("status", "confirmed")
        if status not in STATUSES:
            errors.append(f"{path}.status: invalid {status!r}")
        if status == "inferred" and not str(edge.get("rationale", "")).strip():
            errors.append(f"{path}.rationale: required for inferred connection")
        if status == "uncertain" and edge.get("uncertainty_id") not in uncertainty_ids:
            errors.append(f"{path}.uncertainty_id: must reference an uncertainty")
        if edge.get("from") == edge.get("to") and not edge.get("recycle"):
            errors.append(f"{path}: self-loop requires recycle: true")
        waypoints = edge.get("waypoints", [])
        if not isinstance(waypoints, list):
            errors.append(f"{path}.waypoints: expected list")
        else:
            for j, point in enumerate(waypoints):
                if not isinstance(point, dict) or not all(_is_number(point.get(k)) for k in ("x", "y")):
                    errors.append(f"{path}.waypoints[{j}]: finite x/y required")

    orders = []
    for i, step in enumerate(collections["steps"]):
        if not isinstance(step, dict):
            continue
        path = f"steps[{i}]"
        if not _is_int(step.get("order")):
            errors.append(f"{path}.order: integer required")
        else:
            orders.append(step["order"])
        if not str(step.get("label", "")).strip():
            errors.append(f"{path}.label: required")
        for field in ("depends_on", "component_ids", "input_refs", "output_refs", "parameter_refs", "control_refs"):
            if field in step and not isinstance(step[field], list):
                errors.append(f"{path}.{field}: expected list")
        for dep in _list(step.get("depends_on", [])):
            if dep not in step_ids:
                errors.append(f"{path}.depends_on: unknown step {dep!r}")
            if dep == step.get("id"):
                errors.append(f"{path}.depends_on: self-dependency")
        for cid in _list(step.get("component_ids", [])):
            if cid not in component_ids:
                errors.append(f"{path}.component_ids: unknown component {cid!r}")
        for cid in _list(step.get("control_refs", [])):
            if cid not in control_ids:
                errors.append(f"{path}.control_refs: unknown control {cid!r}")
    if len(orders) != len(set(orders)):
        errors.append("steps.order: values must be unique")
    errors.extend(_cycle_errors(collections["steps"], "steps"))

    for i, control in enumerate(collections["controls"]):
        if not isinstance(control, dict):
            continue
        path = f"controls[{i}]"
        target = control.get("target_component_id")
        if target not in component_ids:
            errors.append(f"{path}.target_component_id: unknown component")
        target_port = control.get("target_port_id")
        if target_port is not None:
            if target_port not in port_ids:
                errors.append(f"{path}.target_port_id: unknown port")
            elif port_owners.get(target_port) != target:
                errors.append(f"{path}.target_port_id: port belongs to another component")
        if not str(control.get("kind", "")).strip() or not str(control.get("label", "")).strip():
            errors.append(f"{path}: kind and label required")

    stage_orders = []
    for i, stage in enumerate(collections["stages"]):
        if not isinstance(stage, dict):
            continue
        path = f"stages[{i}]"
        if not _is_int(stage.get("order")):
            errors.append(f"{path}.order: integer required")
        else:
            stage_orders.append(stage["order"])
        if not str(stage.get("objective", "")).strip():
            errors.append(f"{path}.objective: required")
        if "depends_on" in stage and not isinstance(stage["depends_on"], list):
            errors.append(f"{path}.depends_on: expected list")
        for dep in _list(stage.get("depends_on", [])):
            if dep not in stage_ids:
                errors.append(f"{path}.depends_on: unknown stage {dep!r}")
            if dep == stage.get("id"):
                errors.append(f"{path}.depends_on: self-dependency")
        for field in ("method_refs", "input_refs", "output_refs"):
            if field in stage and not isinstance(stage[field], list):
                errors.append(f"{path}.{field}: expected list")
            for ref in _list(stage.get(field, [])):
                if ref not in global_ids and ref not in valid_refs:
                    errors.append(f"{path}.{field}: unknown reference {ref!r}")
    if len(stage_orders) != len(set(stage_orders)):
        errors.append("stages.order: values must be unique")
    errors.extend(_cycle_errors(collections["stages"], "stages"))

    canvas = model.get("canvas", {})
    if not isinstance(canvas, dict):
        errors.append("canvas: expected object")
        canvas = {}
    width = canvas.get("width", 1200)
    height = canvas.get("height", 700)
    for key, value in (("width", width), ("height", height)):
        if not _is_number(value) or value <= 0:
            errors.append(f"canvas.{key}: positive finite number required")
    if _is_number(width) and _is_number(height):
        rectangles = []
        for name in ("components", "controls", "stages"):
            for i, item in enumerate(collections[name]):
                if not isinstance(item, dict):
                    continue
                path = f"{name}[{i}]"
                if all(k in item for k in ("x", "y", "width", "height")):
                    if not all(_is_number(item.get(k)) for k in ("x", "y", "width", "height")):
                        errors.append(f"{path}: finite numeric x/y/width/height required")
                        continue
                    x, y, w, h = (float(item[k]) for k in ("x", "y", "width", "height"))
                    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > width or y + h > height:
                        errors.append(f"{path}: rectangle must be positive and inside canvas")
                    else:
                        rectangles.append((path, (x, y, w, h)))
                for key in ("x", "y", "width", "height"):
                    if key in item and not _is_number(item[key]):
                        errors.append(f"{path}.{key}: finite number required")
        for index, (name_a, rect_a) in enumerate(rectangles):
            for name_b, rect_b in rectangles[index + 1:]:
                if _overlap(rect_a, rect_b):
                    errors.append(f"layout: {name_a} overlaps {name_b}; adjust explicit geometry")
        for i, port in enumerate(collections["ports"]):
            if isinstance(port, dict) and ("x" in port or "y" in port):
                if not all(_is_number(port.get(k)) for k in ("x", "y")):
                    errors.append(f"ports[{i}]: explicit port position requires finite x and y")
                elif not (0 <= port["x"] <= width and 0 <= port["y"] <= height):
                    errors.append(f"ports[{i}]: position outside canvas")
        for i, edge in enumerate(collections["connections"]):
            if isinstance(edge, dict):
                for j, point in enumerate(_list(edge.get("waypoints", []))):
                    if isinstance(point, dict) and all(_is_number(point.get(k)) for k in ("x", "y")):
                        if not (0 <= point["x"] <= width and 0 <= point["y"] <= height):
                            errors.append(f"connections[{i}].waypoints[{j}]: outside canvas")

    for i, uncertainty in enumerate(uncertainties):
        if isinstance(uncertainty, dict):
            for affected in _list(uncertainty.get("affected_ids", [])):
                if affected not in global_ids:
                    errors.append(f"uncertainties[{i}].affected_ids: unknown scientific ID {affected!r}")

    legend = model.get("legend", [])
    if not isinstance(legend, list):
        errors.append("legend: expected list")
        legend = []
    legend_ids, legend_media, legend_statuses = set(), set(), set()
    for i, item in enumerate(legend):
        if not isinstance(item, dict) or not item.get("id") or not str(item.get("label", "")).strip():
            errors.append(f"legend[{i}]: object with id and label required")
            continue
        if item["id"] in legend_ids:
            errors.append(f"legend[{i}].id: duplicate {item['id']}")
        legend_ids.add(item["id"])
        if item.get("medium") is not None:
            if item["medium"] not in MEDIA:
                errors.append(f"legend[{i}].medium: invalid {item['medium']!r}")
            legend_media.add(item["medium"])
        if item.get("status") is not None:
            if item["status"] not in STATUSES:
                errors.append(f"legend[{i}].status: invalid {item['status']!r}")
            legend_statuses.add(item["status"])
    used_media = {x.get("medium") for x in collections["connections"] if isinstance(x, dict)}
    if any(stage.get("depends_on") for stage in collections["stages"] if isinstance(stage, dict)):
        used_media.add("information")
    for medium in sorted(used_media - legend_media):
        warnings.append(f"legend: no entry declares used medium {medium!r}")
    used_statuses = {x.get("status", "confirmed") for x in collections["connections"] if isinstance(x, dict)}
    for status in sorted(used_statuses - {"confirmed"} - legend_statuses):
        warnings.append(f"legend: no entry declares used status {status!r}")

    changes = model.get("changes", [])
    if not isinstance(changes, list):
        errors.append("changes: expected list")
    else:
        change_ids = set()
        for i, change in enumerate(changes):
            path = f"changes[{i}]"
            if not isinstance(change, dict) or not change.get("id"):
                errors.append(f"{path}: object with id required")
                continue
            if change["id"] in change_ids:
                errors.append(f"{path}.id: duplicate {change['id']}")
            change_ids.add(change["id"])
            if change.get("kind") not in CHANGE_KINDS:
                errors.append(f"{path}.kind: expected one of {sorted(CHANGE_KINDS)}")
            if not str(change.get("reason", "")).strip() or "before" not in change or "after" not in change:
                errors.append(f"{path}: before, after and reason required")
            if change.get("kind") == "scientific":
                check_refs(change, path)
    return errors, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--report", type=Path, help="also write UTF-8 JSON report")
    args = parser.parse_args(argv)
    try:
        model = _load_strict(args.model)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"valid": False, "errors": [f"input: {exc}"], "warnings": []}, ensure_ascii=False, indent=2))
        return 2
    errors, warnings = validate(model)
    report = {"valid": not errors, "errors": errors, "warnings": warnings}
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
