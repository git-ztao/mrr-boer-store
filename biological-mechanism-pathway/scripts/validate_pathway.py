#!/usr/bin/env python3
"""Validate biological pathway semantics, compartments, provenance, and exports."""
import argparse
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
DIRECTED = {"activation", "inhibition", "phosphorylation", "ubiquitination", "modification", "recruitment", "transport"}


class Report:
    def __init__(self):
        self.checks = []

    def add(self, name, ok, detail):
        self.checks.append({"name": name, "status": "pass" if ok else "fail", "detail": detail})

    @property
    def ok(self):
        return all(item["status"] == "pass" for item in self.checks)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def contract_fields(contract):
    if isinstance(contract, list):
        return [item if isinstance(item, str) else item.get("name", item.get("field"))
                for item in contract if isinstance(item, str) or isinstance(item, dict)]
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            return list(contract["properties"])
        if isinstance(contract.get("fields"), list):
            return contract_fields(contract["fields"])
        return list(contract)
    return []


def check_contract(case_path, result_path, report):
    case, result = read_json(case_path), read_json(result_path)
    if not isinstance(case, dict) or not isinstance(result, dict):
        report.add("json_roots", False, "case and result must be objects")
        return
    report.add("case_id", result.get("case_id") == case.get("case_id"),
               f"expected {case.get('case_id')!r}, got {result.get('case_id')!r}")
    expected = [field for field in contract_fields(case.get("output_contract")) if isinstance(field, str)]
    missing = [field for field in expected if field not in result]
    report.add("output_contract_fields", not missing, "all fields present" if not missing else "missing: " + ", ".join(missing))
    report.add("status_present", isinstance(result.get("status"), (str, dict)), "status must reflect actual runtime state")


def geometry(element):
    try:
        return tuple(float(element.get("data-" + key)) for key in ("x", "y", "width", "height"))
    except (TypeError, ValueError):
        return None


def check_pathway(spec_path, svg_path, report):
    spec = read_json(spec_path)
    root = ET.parse(svg_path).getroot()
    elements = list(root.iter())
    by_id = {element.get("id"): element for element in elements if element.get("id")}
    images = [element for element in elements if element.tag.rsplit("}", 1)[-1] == "image"]
    texts = [element for element in elements if element.tag.rsplit("}", 1)[-1] == "text"]
    report.add("svg_editable_vector", bool(texts) and not images, f"{len(texts)} text elements; {len(images)} raster images")
    errors = []
    compartments = {}
    for item in spec.get("compartments", []):
        element = by_id.get("compartment-" + item.get("id", ""))
        if element is None:
            errors.append(f"missing compartment {item.get('id')}")
            continue
        compartments[item["id"]] = (element, item)
        if element.get("data-compartment-kind") != item.get("kind", "other") or not element.get("data-evidence"):
            errors.append(f"compartment {item['id']} kind/evidence differs")
        if geometry(element) != tuple(float(item[key]) for key in ("x", "y", "width", "height")):
            errors.append(f"compartment {item['id']} geometry differs")
    for item in spec.get("nodes", []):
        element = by_id.get("node-" + item.get("id", ""))
        if element is None:
            errors.append(f"missing node {item.get('id')}")
            continue
        if element.get("data-entity-type") != item.get("entity_type") or element.get("data-compartment") != item.get("compartment"):
            errors.append(f"node {item['id']} entity/compartment differs")
        if not element.get("data-evidence"):
            errors.append(f"node {item['id']} lacks evidence")
        actual_geometry = geometry(element)
        expected_geometry = tuple(float(item[key]) for key in ("x", "y", "width", "height"))
        if actual_geometry != expected_geometry:
            errors.append(f"node {item['id']} geometry differs")
            continue
        pair = compartments.get(item.get("compartment"))
        if pair is None:
            errors.append(f"node {item['id']} has unknown compartment")
            continue
        compartment_element, compartment_spec = pair
        cg = geometry(compartment_element)
        if cg is None:
            errors.append(f"compartment {item['id']} geometry invalid")
            continue
        x, y, w, h = actual_geometry
        cx, cy, cw, ch = cg
        location = item.get("location", "inside")
        if location == "inside":
            if not (x >= cx and y >= cy and x + w <= cx + cw and y + h <= cy + ch):
                errors.append(f"node {item['id']} escapes its compartment")
        else:
            center_x, center_y = x + w / 2, y + h / 2
            if compartment_spec.get("kind") != "membrane" or not (cx <= center_x <= cx + cw and cy <= center_y <= cy + ch):
                errors.append(f"node {item['id']} is not on declared membrane")
    report.add("entities_and_compartments", not errors, errors or f"{len(spec.get('nodes', []))} nodes constrained")

    edge_errors = []
    expected_legend = set()
    for item in spec.get("edges", []):
        element = by_id.get("edge-" + item.get("id", ""))
        if element is None:
            edge_errors.append(f"missing edge {item.get('id')}")
            continue
        relation = item.get("relation")
        default_direction = "undirected" if relation == "binding" else ("unknown" if relation == "unknown" else "source_to_target")
        direction = item.get("direction", default_direction)
        expected_legend.add((relation, direction))
        if element.get("data-source") != item.get("source") or element.get("data-target") != item.get("target"):
            edge_errors.append(f"edge {item['id']} endpoints differ")
        if element.get("data-relation") != relation or element.get("data-direction") != direction:
            edge_errors.append(f"edge {item['id']} relation/direction differs")
        if element.get("data-uncertain") != str(item.get("uncertain", False)).lower() or not element.get("data-evidence"):
            edge_errors.append(f"edge {item['id']} uncertainty/evidence differs")
        if relation in DIRECTED and direction != "source_to_target":
            edge_errors.append(f"edge {item['id']} directed relation has invalid direction")
        if relation == "binding" and direction != "undirected":
            edge_errors.append(f"edge {item['id']} binding must be undirected")
        polylines = [child for child in element if child.tag.rsplit("}", 1)[-1] == "polyline"]
        if len(polylines) != 1:
            edge_errors.append(f"edge {item['id']} needs one connector")
        endpoints = [child.get("data-endpoint") for child in element if child.get("data-endpoint")]
        should_point = direction == "source_to_target" and relation != "binding"
        expected_endpoint = "bar" if relation == "inhibition" and should_point else ("arrow" if should_point else None)
        if expected_endpoint and endpoints != [expected_endpoint]:
            edge_errors.append(f"edge {item['id']} requires exactly one {expected_endpoint} endpoint")
        if not should_point and endpoints:
            edge_errors.append(f"edge {item['id']} has an unsupported directed endpoint")
    actual_legend = {(element.get("data-relation"), element.get("data-direction")) for element in elements
                     if element.get("id", "").startswith("legend-relation-")}
    if actual_legend != expected_legend:
        edge_errors.append(f"legend relation set differs: expected {sorted(expected_legend)}, got {sorted(actual_legend)}")
    report.add("edge_semantics_and_legend", not edge_errors, edge_errors or f"{len(spec.get('edges', []))} edges checked")
    return set(by_id)


def check_png(path, report):
    data = Path(path).read_bytes()
    ok = len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    width = height = 0
    if ok:
        width, height = struct.unpack(">II", data[16:24])
        ok = width > 0 and height > 0
    report.add("png_integrity", ok, f"{width}x{height}; signature/dimensions only, not DPI/color compliance")


def check_pdf(path, report):
    data = Path(path).read_bytes()
    ok = len(data) > 100 and data.startswith(b"%PDF-") and b"%%EOF" in data[-2048:]
    report.add("pdf_integrity", ok, f"{len(data)} bytes; header/EOF only, not fonts/page geometry")


def check_provenance(path, svg_ids, report):
    data = read_json(path)
    if not isinstance(data, dict):
        report.add("provenance_root", False, "must be an object")
        return
    sources, elements, changes = data.get("sources"), data.get("elements"), data.get("changes")
    errors, source_ids = [], set()
    if not isinstance(sources, list) or not sources:
        errors.append("sources must be non-empty")
    else:
        for index, source in enumerate(sources):
            if not isinstance(source, dict) or not source.get("id") or not source.get("path") or not SHA256.fullmatch(source.get("sha256", "")):
                errors.append(f"sources[{index}] incomplete")
            else:
                source_ids.add(source["id"])
    report.add("provenance_sources", not errors, errors or f"{len(source_ids)} sources")
    element_errors = []
    if not isinstance(elements, list) or not elements:
        element_errors.append("elements must be non-empty")
    else:
        for index, element in enumerate(elements):
            if not isinstance(element, dict) or element.get("svg_id") not in svg_ids:
                element_errors.append(f"elements[{index}] invalid svg_id")
            elif not isinstance(element.get("source_ids"), list) or not element.get("source_ids") or any(s not in source_ids for s in element["source_ids"]):
                element_errors.append(f"elements[{index}] invalid source_ids")
            elif not element.get("locator"):
                element_errors.append(f"elements[{index}] missing locator")
    report.add("provenance_elements", not element_errors, element_errors or f"{len(elements)} traced claims")
    change_errors = []
    if not isinstance(changes, list) or not changes:
        change_errors.append("changes must include initial creation/edit")
    else:
        for index, change in enumerate(changes):
            if not isinstance(change, dict) or not all(key in change for key in ("object_id", "field", "before", "after", "reason")):
                change_errors.append(f"changes[{index}] incomplete")
    report.add("provenance_changes", not change_errors, change_errors or f"{len(changes)} changes")
    report.add("provenance_exports", isinstance(data.get("exports"), list), "exports must be an array")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("case", "result", "spec", "svg", "pdf", "png", "provenance", "report"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    report, svg_ids = Report(), set()
    try:
        check_contract(args.case, args.result, report)
    except (OSError, json.JSONDecodeError) as exc:
        report.add("contract_readable", False, str(exc))
    try:
        svg_ids = check_pathway(args.spec, args.svg, report)
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError, json.JSONDecodeError) as exc:
        report.add("pathway_readable", False, str(exc))
    for function, path in ((check_pdf, args.pdf), (check_png, args.png)):
        try:
            function(path, report)
        except OSError as exc:
            report.add(path.suffix[1:] + "_readable", False, str(exc))
    try:
        check_provenance(args.provenance, svg_ids, report)
    except (OSError, json.JSONDecodeError) as exc:
        report.add("provenance_readable", False, str(exc))
    payload = {"status": "pass" if report.ok else "fail", "checks": report.checks,
               "scope": "structural/semantic geometry/basic export checks; primary-source biological review still required"}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if report.ok else 2


if __name__ == "__main__":
    sys.exit(main())
