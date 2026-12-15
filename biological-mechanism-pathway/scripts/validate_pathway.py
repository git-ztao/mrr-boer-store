#!/usr/bin/env python3
"""Validate biological pathway semantics, compartments, provenance, and exports."""
import argparse
import json
import math
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from validate_common import (SHA256, check_contract, check_export_records, check_pdf,
                             check_png, read_json)

DIRECTED = {"activation", "inhibition", "phosphorylation", "ubiquitination", "modification", "recruitment", "transport"}


class Report:
    def __init__(self):
        self.checks = []

    def add(self, name, ok, detail):
        self.checks.append({"name": name, "status": "pass" if ok else "fail", "detail": detail})

    @property
    def ok(self):
        return all(item["status"] == "pass" for item in self.checks)


def local(element):
    return element.tag.rsplit("}", 1)[-1]


def geometry(element):
    try:
        return tuple(float(element.get("data-" + key)) for key in ("x", "y", "width", "height"))
    except (TypeError, ValueError):
        return None


def polyline_points(element):
    try:
        return [tuple(float(value) for value in point.split(","))
                for point in element.get("points", "").split()]
    except ValueError:
        return []


def check_svg(svg_path, report):
    """Validate editable SVG when a source-preserving edit has no builder spec."""
    root = ET.parse(svg_path).getroot()
    elements = list(root.iter())
    all_ids = [element.get("id") for element in elements if element.get("id")]
    by_id = {element.get("id"): element for element in elements if element.get("id")}
    images = [element for element in elements if local(element) == "image"]
    texts = [element for element in elements if local(element) == "text"]
    external = [value for element in elements for key, value in element.attrib.items()
                if key.rsplit("}", 1)[-1] == "href" and not value.startswith("#")]
    missing_evidence = [element.get("id", "(no id)") for element in elements
                        if "data-evidence" in element.attrib and not element.get("data-evidence", "").strip()]
    report.add("svg_root", local(root) == "svg", f"root={local(root)}")
    report.add("svg_editable_vector", bool(texts) and not images,
               f"{len(texts)} text elements; {len(images)} raster images")
    report.add("svg_unique_ids", len(all_ids) == len(by_id),
               "all IDs unique" if len(all_ids) == len(by_id) else "duplicate SVG IDs")
    report.add("svg_self_contained", not external, "no external hrefs" if not external else str(external))
    report.add("svg_evidence_attributes", not missing_evidence,
               "all evidence attributes non-empty" if not missing_evidence else str(missing_evidence))
    return set(by_id)


def check_pathway(spec_path, svg_path, report):
    spec = read_json(spec_path)
    if not isinstance(spec, dict):
        raise ValueError("pathway spec must be an object")
    root = ET.parse(svg_path).getroot()
    elements = list(root.iter())
    all_ids = [element.get("id") for element in elements if element.get("id")]
    by_id = {element.get("id"): element for element in elements if element.get("id")}
    required = {"compartment-" + str(item.get("id", "")) for item in spec.get("compartments", [])}
    required |= {"node-" + str(item.get("id", "")) for item in spec.get("nodes", [])}
    required |= {"edge-" + str(item.get("id", "")) for item in spec.get("edges", [])}
    images = [element for element in elements if local(element) == "image"]
    texts = [element for element in elements if local(element) == "text"]
    external = [value for element in elements for key, value in element.attrib.items()
                if key.rsplit("}", 1)[-1] == "href" and not value.startswith("#")]
    report.add("svg_editable_vector", bool(texts) and not images,
               f"{len(texts)} text elements; {len(images)} raster images")
    report.add("svg_unique_ids", len(all_ids) == len(by_id),
               "all IDs unique" if len(all_ids) == len(by_id) else "duplicate SVG IDs")
    report.add("svg_self_contained", not external, "no external hrefs" if not external else str(external))
    errors, compartments = [], {}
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
        if not element.get("data-evidence") or not any(local(child) == "text" for child in element.iter()):
            errors.append(f"node {item['id']} lacks evidence or editable label")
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

    edge_errors, expected_legend = [], set()
    node_compartments = {item.get("id"): item.get("compartment") for item in spec.get("nodes", [])}
    for item in spec.get("edges", []):
        element = by_id.get("edge-" + item.get("id", ""))
        if element is None:
            edge_errors.append(f"missing edge {item.get('id')}")
            continue
        relation = item.get("relation")
        default_direction = "undirected" if relation == "binding" else ("unknown" if relation == "unknown" else "source_to_target")
        direction = item.get("direction", default_direction)
        uncertain = item.get("uncertain", False)
        expected_legend.add((relation, direction, uncertain))
        if element.get("data-source") != item.get("source") or element.get("data-target") != item.get("target"):
            edge_errors.append(f"edge {item['id']} endpoints differ")
        if element.get("data-relation") != relation or element.get("data-direction") != direction:
            edge_errors.append(f"edge {item['id']} relation/direction differs")
        if element.get("data-uncertain") != str(uncertain).lower() or not element.get("data-evidence"):
            edge_errors.append(f"edge {item['id']} uncertainty/evidence differs")
        crosses = item.get("crosses_compartment", False)
        if element.get("data-crosses-compartment") != str(crosses).lower():
            edge_errors.append(f"edge {item['id']} cross-compartment flag differs")
        if crosses and (relation != "transport" or node_compartments.get(item.get("source")) == node_compartments.get(item.get("target"))):
            edge_errors.append(f"edge {item['id']} invalid cross-compartment transport")
        if relation in DIRECTED and direction != "source_to_target":
            edge_errors.append(f"edge {item['id']} directed relation has invalid direction")
        if relation == "binding" and direction != "undirected":
            edge_errors.append(f"edge {item['id']} binding must be undirected")
        polylines = [child for child in element if local(child) == "polyline"]
        if len(polylines) != 1 or len(polyline_points(polylines[0])) < 2:
            edge_errors.append(f"edge {item['id']} needs one non-degenerate connector")
            continue
        rendered = polyline_points(polylines[0])
        if any(math.dist(rendered[index], rendered[index + 1]) < 1e-7 for index in range(len(rendered) - 1)):
            edge_errors.append(f"edge {item['id']} has a zero-length segment")
        try:
            semantic = [tuple(point) for point in json.loads(element.get("data-points", ""))]
            if len(semantic) != len(rendered) or any(math.dist(a, b) > .001 for a, b in zip(semantic, rendered)):
                edge_errors.append(f"edge {item['id']} semantic/rendered points differ")
        except (ValueError, TypeError, json.JSONDecodeError):
            edge_errors.append(f"edge {item['id']} has invalid data-points")
        endpoints = [child.get("data-endpoint") for child in element if child.get("data-endpoint")]
        should_point = direction == "source_to_target" and relation != "binding"
        expected_endpoint = "bar" if relation == "inhibition" and should_point else ("arrow" if should_point else None)
        if expected_endpoint and endpoints != [expected_endpoint]:
            edge_errors.append(f"edge {item['id']} requires exactly one {expected_endpoint} endpoint")
        if not should_point and endpoints:
            edge_errors.append(f"edge {item['id']} has an unsupported directed endpoint")
    actual_legend = {(element.get("data-relation"), element.get("data-direction"), element.get("data-uncertain") == "true")
                     for element in elements if element.get("id", "").startswith("legend-relation-")}
    if actual_legend != expected_legend:
        edge_errors.append(f"legend relation set differs: expected {sorted(expected_legend)}, got {sorted(actual_legend)}")
    report.add("edge_semantics_and_legend", not edge_errors, edge_errors or f"{len(spec.get('edges', []))} edges checked")
    return set(by_id), required


def check_provenance(path, svg_ids, required_ids, svg_path, pdf_path, png_path, report):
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
            elif source["id"] in source_ids:
                errors.append(f"sources[{index}] duplicates {source['id']}")
            else:
                source_ids.add(source["id"])
    report.add("provenance_sources", not errors, errors or f"{len(source_ids)} sources")
    element_errors, traced_ids = [], set()
    if not isinstance(elements, list) or not elements:
        element_errors.append("elements must be non-empty")
    else:
        for index, element in enumerate(elements):
            if not isinstance(element, dict) or element.get("svg_id") not in svg_ids:
                element_errors.append(f"elements[{index}] invalid svg_id")
                continue
            traced_ids.add(element["svg_id"])
            if not isinstance(element.get("source_ids"), list) or not element.get("source_ids") or any(s not in source_ids for s in element["source_ids"]):
                element_errors.append(f"elements[{index}] invalid source_ids")
            elif not element.get("locator"):
                element_errors.append(f"elements[{index}] missing locator")
    missing = sorted(required_ids - traced_ids)
    if missing:
        element_errors.append("required objects lack provenance: " + ", ".join(missing))
    report.add("provenance_elements", not element_errors, element_errors or f"{len(elements)} traced claims")
    change_errors = []
    if not isinstance(changes, list) or not changes:
        change_errors.append("changes must include initial creation/edit")
    else:
        for index, change in enumerate(changes):
            if not isinstance(change, dict) or not all(key in change for key in ("object_id", "field", "before", "after", "reason")):
                change_errors.append(f"changes[{index}] incomplete")
    report.add("provenance_changes", not change_errors, change_errors or f"{len(changes)} changes")
    check_export_records(data, svg_path, pdf_path, png_path, report.add)


def result_status(path):
    result = read_json(path)
    status = result.get("status") if isinstance(result, dict) else None
    if isinstance(status, dict):
        status = status.get("status", status.get("state"))
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("case", "result", "svg", "pdf", "png", "provenance", "report"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--spec", type=Path, help="builder spec; omit for a source-preserving edit without one")
    args = parser.parse_args()
    report, svg_ids, required_ids = Report(), set(), set()
    try:
        check_contract(args.case, args.result, report.add)
    except (OSError, json.JSONDecodeError) as exc:
        report.add("contract_readable", False, str(exc))
    try:
        if args.spec:
            svg_ids, required_ids = check_pathway(args.spec, args.svg, report)
        else:
            svg_ids = check_svg(args.svg, report)
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError, json.JSONDecodeError) as exc:
        report.add("pathway_readable", False, str(exc))
    for function, path in ((check_pdf, args.pdf), (check_png, args.png)):
        try:
            function(path, report.add)
        except (OSError, struct.error, IndexError) as exc:
            report.add(path.suffix[1:] + "_readable", False, str(exc))
    try:
        check_provenance(args.provenance, svg_ids, required_ids, args.svg, args.pdf, args.png, report)
    except (OSError, json.JSONDecodeError) as exc:
        report.add("provenance_readable", False, str(exc))
    try:
        complete = result_status(args.result) == "complete"
        report.add("honest_complete_status", not complete or report.ok,
                   "complete requires every automated check to pass" if complete else "status is not complete")
    except (OSError, json.JSONDecodeError) as exc:
        report.add("status_recheck", False, str(exc))
    payload = {"status": "pass" if report.ok else "fail", "checks": report.checks,
               "scope": "structural/semantic/contract/current-source export checks; primary-source, visual, font, DPI and color review still required"}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if report.ok else 2


if __name__ == "__main__":
    sys.exit(main())
