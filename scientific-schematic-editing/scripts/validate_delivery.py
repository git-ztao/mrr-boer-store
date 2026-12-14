#!/usr/bin/env python3
"""Validate schematic delivery structure, provenance, and basic export integrity."""
import argparse
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")


class Report:
    def __init__(self):
        self.checks = []

    def check(self, name, ok, detail):
        self.checks.append({"name": name, "status": "pass" if ok else "fail", "detail": detail})

    @property
    def ok(self):
        return all(c["status"] == "pass" for c in self.checks)


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def contract_fields(contract):
    if contract is None:
        return []
    if isinstance(contract, list):
        fields = []
        for item in contract:
            if isinstance(item, str):
                fields.append(item)
            elif isinstance(item, dict) and isinstance(item.get("name", item.get("field")), str):
                fields.append(item.get("name", item.get("field")))
        return fields
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            return list(contract["properties"])
        if isinstance(contract.get("fields"), list):
            return contract_fields(contract["fields"])
        return list(contract)
    return []


def validate_contract(case_path, result_path, report):
    case, result = load_json(case_path), load_json(result_path)
    if not isinstance(case, dict) or not isinstance(result, dict):
        report.check("json_roots", False, "case and result must be JSON objects")
        return
    report.check("case_id", result.get("case_id") == case.get("case_id"),
                 f"expected {case.get('case_id')!r}, got {result.get('case_id')!r}")
    fields = contract_fields(case.get("output_contract"))
    missing = [field for field in fields if field not in result]
    report.check("output_contract_fields", not missing,
                 "all fields present" if not missing else "missing: " + ", ".join(missing))
    status = result.get("status")
    if isinstance(status, dict):
        status = status.get("status", status.get("state"))
    report.check("honest_complete_status", status != "complete" or report.ok,
                 "complete status requires preceding checks to pass" if status == "complete" else f"status={status!r}")


def validate_svg(path, report):
    root = ET.parse(path).getroot()
    ids = {el.get("id") for el in root.iter() if el.get("id")}
    texts = [el for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "text"]
    images = [el for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "image"]
    report.check("svg_editable_text", bool(texts), f"{len(texts)} text elements")
    report.check("svg_no_raster_substitute", not images, f"{len(images)} embedded image elements")
    report.check("svg_stable_ids", len(ids) >= 2, f"{len(ids)} unique IDs")
    missing_evidence = []
    for el in root.iter():
        if "data-evidence" in el.attrib and not el.get("data-evidence", "").strip():
            missing_evidence.append(el.get("id", "(no id)"))
    report.check("svg_evidence_attributes", not missing_evidence,
                 "all evidence attributes non-empty" if not missing_evidence else str(missing_evidence))
    external = []
    for el in root.iter():
        for key, value in el.attrib.items():
            if key.rsplit("}", 1)[-1] == "href" and not value.startswith("#"):
                external.append(value)
    report.check("svg_self_contained", not external, "no external hrefs" if not external else str(external))
    return ids


def validate_png(path, report):
    data = Path(path).read_bytes()
    ok = len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    width = height = 0
    if ok:
        width, height = struct.unpack(">II", data[16:24])
        ok = width > 0 and height > 0
    report.check("png_integrity", ok, f"{width}x{height}; signature/IHDR checked, not DPI or color compliance")


def validate_pdf(path, report):
    data = Path(path).read_bytes()
    ok = len(data) > 100 and data.startswith(b"%PDF-") and b"%%EOF" in data[-2048:]
    report.check("pdf_integrity", ok, f"{len(data)} bytes; header/EOF checked, not font embedding or page geometry")


def validate_provenance(path, svg_ids, report):
    provenance = load_json(path)
    if not isinstance(provenance, dict):
        report.check("provenance_root", False, "must be an object")
        return
    sources = provenance.get("sources")
    elements = provenance.get("elements")
    changes = provenance.get("changes")
    source_ids = set()
    source_errors = []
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

    element_errors = []
    if not isinstance(elements, list) or not elements:
        element_errors.append("elements must be a non-empty array")
    else:
        for index, element in enumerate(elements):
            if not isinstance(element, dict):
                element_errors.append(f"elements[{index}] not an object")
                continue
            if element.get("svg_id") not in svg_ids:
                element_errors.append(f"elements[{index}] svg_id absent from SVG")
            refs = element.get("source_ids")
            if not isinstance(refs, list) or not refs or any(ref not in source_ids for ref in refs):
                element_errors.append(f"elements[{index}] invalid source_ids")
            if not isinstance(element.get("locator"), str) or not element.get("locator"):
                element_errors.append(f"elements[{index}] missing locator")
    report.check("provenance_elements", not element_errors, element_errors or f"{len(elements)} traced elements")

    change_errors = []
    if not isinstance(changes, list) or not changes:
        change_errors.append("changes must record at least initial creation/edit")
    else:
        for index, change in enumerate(changes):
            if not isinstance(change, dict) or not all(k in change for k in ("object_id", "field", "before", "after", "reason")):
                change_errors.append(f"changes[{index}] incomplete")
    report.check("provenance_changes", not change_errors, change_errors or f"{len(changes)} changes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("case", "result", "svg", "pdf", "png", "provenance", "report"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    report = Report()
    svg_ids = set()
    try:
        validate_contract(args.case, args.result, report)
    except (OSError, json.JSONDecodeError) as exc:
        report.check("contract_readable", False, str(exc))
    try:
        svg_ids = validate_svg(args.svg, report)
    except (OSError, ET.ParseError) as exc:
        report.check("svg_parse", False, str(exc))
    for function, path in ((validate_png, args.png), (validate_pdf, args.pdf)):
        try:
            function(path, report)
        except OSError as exc:
            report.check(path.suffix[1:] + "_readable", False, str(exc))
    try:
        validate_provenance(args.provenance, svg_ids, report)
    except (OSError, json.JSONDecodeError) as exc:
        report.check("provenance_readable", False, str(exc))
    payload = {"status": "pass" if report.ok else "fail", "checks": report.checks,
               "scope": "structural/basic export checks only; scientific and visual review still required"}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if report.ok else 2


if __name__ == "__main__":
    sys.exit(main())
