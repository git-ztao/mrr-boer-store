#!/usr/bin/env python3
"""Structural validator for source-bound apparatus/roadmap IR (stdlib only)."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

MEDIA = {"material", "energy", "information"}
STATUSES = {"confirmed", "inferred", "uncertain"}


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _cycle_errors(items, label):
    errors = []
    ids = {x.get("id") for x in items if isinstance(x, dict) and isinstance(x.get("id"), str)}
    graph = {x.get("id"): [d for d in x.get("depends_on", []) if d in ids]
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
        if port.get("component_id") not in component_ids:
            errors.append(f"ports[{i}].component_id: unknown component {port.get('component_id')!r}")
        if port.get("role") == "unknown":
            warnings.append(f"ports[{i}]: unknown role must be disclosed in uncertainties")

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
        for dep in step.get("depends_on", []):
            if dep not in step_ids:
                errors.append(f"{path}.depends_on: unknown step {dep!r}")
            if dep == step.get("id"):
                errors.append(f"{path}.depends_on: self-dependency")
        for cid in step.get("component_ids", []):
            if cid not in component_ids:
                errors.append(f"{path}.component_ids: unknown component {cid!r}")
        for cid in step.get("control_refs", []):
            if cid not in control_ids:
                errors.append(f"{path}.control_refs: unknown control {cid!r}")
    if len(orders) != len(set(orders)):
        errors.append("steps.order: values must be unique")
    errors.extend(_cycle_errors(collections["steps"], "steps"))

    for i, control in enumerate(collections["controls"]):
        if not isinstance(control, dict):
            continue
        path = f"controls[{i}]"
        if control.get("target_component_id") not in component_ids:
            errors.append(f"{path}.target_component_id: unknown component")
        if control.get("target_port_id") is not None and control.get("target_port_id") not in port_ids:
            errors.append(f"{path}.target_port_id: unknown port")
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
        for dep in stage.get("depends_on", []):
            if dep not in stage_ids:
                errors.append(f"{path}.depends_on: unknown stage {dep!r}")
            if dep == stage.get("id"):
                errors.append(f"{path}.depends_on: self-dependency")
        for field in ("method_refs", "input_refs", "output_refs"):
            for ref in stage.get(field, []):
                if ref not in global_ids and ref not in valid_refs:
                    errors.append(f"{path}.{field}: unknown reference {ref!r}")
    if len(stage_orders) != len(set(stage_orders)):
        errors.append("stages.order: values must be unique")
    errors.extend(_cycle_errors(collections["stages"], "stages"))

    canvas = model.get("canvas", {})
    if not isinstance(canvas, dict):
        errors.append("canvas: expected object")
    else:
        for key in ("width", "height"):
            value = canvas.get(key, 1200 if key == "width" else 700)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                errors.append(f"canvas.{key}: positive number required")
    legend = model.get("legend", [])
    if not isinstance(legend, list):
        errors.append("legend: expected list")
        legend = []
    legend_media = {x.get("medium") for x in legend if isinstance(x, dict)}
    used_media = {x.get("medium") for x in collections["connections"] if isinstance(x, dict)}
    for medium in sorted(used_media - legend_media):
        warnings.append(f"legend: no entry declares used medium {medium!r}")
    return errors, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--report", type=Path, help="also write UTF-8 JSON report")
    args = parser.parse_args(argv)
    try:
        model = json.loads(args.model.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [f"input: {exc}"], "warnings": []}, ensure_ascii=False, indent=2))
        return 2
    errors, warnings = validate(model)
    report = {"valid": not errors, "errors": errors, "warnings": warnings}
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
