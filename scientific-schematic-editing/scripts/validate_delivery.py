#!/usr/bin/env python3
"""Validate schematic contract, SVG semantics, provenance, and export integrity."""
import argparse
import json
import math
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from validate_common import (SHA256, check_contract, check_export_records, check_pdf,
                             check_png, read_json)


class Report:
    def __init__(self):
        self.checks = []

    def check(self, name, ok, detail):
        self.checks.append({"name": name, "status": "pass" if ok else "fail", "detail": detail})

    @property
    def ok(self):
        return all(c["status"] == "pass" for c in self.checks)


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


def validate_svg(path, report):
    root = ET.parse(path).getroot()
    all_ids = [el.get("id") for el in root.iter() if el.get("id")]
    ids = set(all_ids)
    texts = [el for el in root.iter() if local(el) == "text"]
    images = [el for el in root.iter() if local(el) == "image"]
    report.check("svg_root", local(root) == "svg", f"root={local(root)}")
    report.check("svg_editable_text", bool(texts), f"{len(texts)} text elements")
    report.check("svg_no_raster_substitute", not images, f"{len(images)} embedded image elements")
    report.check("svg_stable_ids", len(ids) >= 2, f"{len(ids)} unique IDs")
    report.check("svg_unique_ids", len(ids) == len(all_ids),
                 "all IDs unique" if len(ids) == len(all_ids) else "duplicate SVG IDs found")
    missing_evidence = [el.get("id", "(no id)") for el in root.iter()
                        if "data-evidence" in el.attrib and not el.get("data-evidence", "").strip()]
    report.check("svg_evidence_attributes", not missing_evidence,
                 "all evidence attributes non-empty" if not missing_evidence else str(missing_evidence))
    external = []
    for el in root.iter():
        for key, value in el.attrib.items():
            if key.rsplit("}", 1)[-1] == "href" and not value.startswith("#"):
                external.append(value)
    report.check("svg_self_contained", not external, "no external hrefs" if not external else str(external))
    return ids


def validate_spec(spec_path, svg_path, report):
    spec = read_json(spec_path)
    if not isinstance(spec, dict):
        report.check("spec_root", False, "spec must be an object")
        return set()
    root = ET.parse(svg_path).getroot()
    by_id = {element.get("id"): element for element in root.iter() if element.get("id")}
    errors, required = [], set()
    for prefix, collection in (("group", "groups"), ("node", "nodes")):
        for item in spec.get(collection, []):
            object_id = prefix + "-" + str(item.get("id", ""))
            required.add(object_id)
            element = by_id.get(object_id)
            if element is None:
                errors.append(f"missing {object_id}")
                continue
            expected = tuple(float(item[key]) for key in ("x", "y", "width", "height"))
            if geometry(element) != expected:
                errors.append(f"{object_id} geometry differs")
            if (prefix == "node" or item.get("evidence")) and not element.get("data-evidence"):
                errors.append(f"{object_id} lacks evidence")
            if (prefix == "node" or item.get("label")) and not any(local(child) == "text" for child in element.iter()):
                errors.append(f"{object_id} lacks editable label")
    directed = {"directed", "causal", "sequence"}
    for item in spec.get("edges", []):
        object_id = "edge-" + str(item.get("id", ""))
        required.add(object_id)
        element = by_id.get(object_id)
        if element is None:
            errors.append(f"missing {object_id}")
            continue
        kind = item.get("kind", "directed")
        if element.get("data-source") != item.get("source") or element.get("data-target") != item.get("target"):
            errors.append(f"{object_id} endpoints differ")
        if element.get("data-relation") != kind or not element.get("data-evidence"):
            errors.append(f"{object_id} relation/evidence differs")
        polylines = [child for child in element if local(child) == "polyline"]
        if len(polylines) != 1 or len(polyline_points(polylines[0])) < 2:
            errors.append(f"{object_id} needs one non-degenerate polyline")
            continue
        rendered = polyline_points(polylines[0])
        if any(math.dist(rendered[index], rendered[index + 1]) < 1e-7 for index in range(len(rendered) - 1)):
            errors.append(f"{object_id} contains zero-length segment")
        try:
            semantic = json.loads(element.get("data-points", ""))
            semantic = [tuple(point) for point in semantic]
            if len(semantic) != len(rendered) or any(math.dist(a, b) > .001 for a, b in zip(semantic, rendered)):
                errors.append(f"{object_id} semantic/rendered points differ")
        except (ValueError, TypeError, json.JSONDecodeError):
            errors.append(f"{object_id} has invalid data-points")
        endpoints = [child.get("data-endpoint") for child in element if child.get("data-endpoint")]
        expected_endpoint = "bar" if kind == "inhibition" else ("arrow" if kind in directed else None)
        if expected_endpoint and endpoints != [expected_endpoint]:
            errors.append(f"{object_id} requires exactly one {expected_endpoint}")
        if not expected_endpoint and endpoints:
            errors.append(f"{object_id} has an unsupported directed endpoint")
    report.check("spec_svg_agreement", not errors, errors or "spec IDs, geometry, edges, and endpoints agree")
    return required


def validate_provenance(path, svg_ids, required_ids, svg_path, pdf_path, png_path, report):
    provenance = read_json(path)
    if not isinstance(provenance, dict):
        report.check("provenance_root", False, "must be an object")
        return
    sources, elements, changes = provenance.get("sources"), provenance.get("elements"), provenance.get("changes")
    source_ids, source_errors = set(), []
    if not isinstance(sources, list) or not sources:
        source_errors.append("sources must be a non-empty array")
    else:
        for index, source in enumerate(sources):
            if not isinstance(source, dict):
                source_errors.append(f"sources[{index}] not an object")
                continue
            sid = source.get("id")
            if not isinstance(sid, str) or not sid:
                source_errors.append(f"sources[{index}] missing id")
            elif sid in source_ids:
                source_errors.append(f"duplicate source id {sid}")
            else:
                source_ids.add(sid)
            if not isinstance(source.get("path"), str) or not SHA256.fullmatch(source.get("sha256", "")):
                source_errors.append(f"sources[{index}] needs path and SHA-256")
    report.check("provenance_sources", not source_errors, source_errors or f"{len(source_ids)} sources")

    element_errors, traced_ids = [], set()
    if not isinstance(elements, list) or not elements:
        element_errors.append("elements must be a non-empty array")
    else:
        for index, element in enumerate(elements):
            if not isinstance(element, dict):
                element_errors.append(f"elements[{index}] not an object")
                continue
            if element.get("svg_id") not in svg_ids:
                element_errors.append(f"elements[{index}] svg_id absent from SVG")
            else:
                traced_ids.add(element["svg_id"])
            refs = element.get("source_ids")
            if not isinstance(refs, list) or not refs or any(ref not in source_ids for ref in refs):
                element_errors.append(f"elements[{index}] invalid source_ids")
            if not isinstance(element.get("locator"), str) or not element.get("locator"):
                element_errors.append(f"elements[{index}] missing locator")
    missing_trace = sorted(required_ids - traced_ids)
    if missing_trace:
        element_errors.append("required spec objects lack provenance: " + ", ".join(missing_trace))
    report.check("provenance_elements", not element_errors, element_errors or f"{len(elements)} traced elements")

    change_errors = []
    if not isinstance(changes, list) or not changes:
        change_errors.append("changes must record at least initial creation/edit")
    else:
        for index, change in enumerate(changes):
            if not isinstance(change, dict) or not all(k in change for k in ("object_id", "field", "before", "after", "reason")):
                change_errors.append(f"changes[{index}] incomplete")
    report.check("provenance_changes", not change_errors, change_errors or f"{len(changes)} changes")
    check_export_records(provenance, svg_path, pdf_path, png_path, report.check)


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
    parser.add_argument("--spec", type=Path, help="builder spec, when used; verifies required-object provenance")
    args = parser.parse_args()
    report, svg_ids, required_ids = Report(), set(), set()
    try:
        check_contract(args.case, args.result, report.check)
    except (OSError, json.JSONDecodeError) as exc:
        report.check("contract_readable", False, str(exc))
    try:
        svg_ids = validate_svg(args.svg, report)
        if args.spec:
            required_ids = validate_spec(args.spec, args.svg, report)
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError, json.JSONDecodeError) as exc:
        report.check("svg_spec_readable", False, str(exc))
    for function, path in ((check_png, args.png), (check_pdf, args.pdf)):
        try:
            function(path, report.check)
        except (OSError, struct.error, IndexError) as exc:
            report.check(path.suffix[1:] + "_readable", False, str(exc))
    try:
        validate_provenance(args.provenance, svg_ids, required_ids, args.svg, args.pdf, args.png, report)
    except (OSError, json.JSONDecodeError) as exc:
        report.check("provenance_readable", False, str(exc))
    try:
        complete = result_status(args.result) == "complete"
        report.check("honest_complete_status", not complete or report.ok,
                     "complete status requires every automated check to pass" if complete else "status is not complete")
    except (OSError, json.JSONDecodeError) as exc:
        report.check("status_recheck", False, str(exc))
    payload = {"status": "pass" if report.ok else "fail", "checks": report.checks,
               "scope": "structural/contract/current-source export checks; scientific, visual, font, DPI and color review still required"}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if report.ok else 2


if __name__ == "__main__":
    sys.exit(main())
