#!/usr/bin/env python3
"""Check case identity, common output_contract fields, and real preview files."""
from __future__ import annotations

import argparse
import json
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

CONTRACT_META = {"description", "title", "type", "required", "additionalProperties", "$schema", "version"}


def expected_fields(contract):
    """Return (field names, unsupported-shape errors) for common contract encodings."""
    if contract is None:
        return [], []
    if isinstance(contract, list):
        names = []
        for item in contract:
            if isinstance(item, str):
                names.append(item)
            elif isinstance(item, dict) and isinstance(item.get("name", item.get("key")), str):
                names.append(item.get("name", item.get("key")))
            else:
                return [], ["output_contract list contains an unsupported field descriptor"]
        return names, []
    if not isinstance(contract, dict):
        return [], ["output_contract: unsupported non-object shape; manual field check required"]
    if "fields" in contract:
        return expected_fields(contract["fields"])
    if isinstance(contract.get("properties"), dict):
        return list(contract["properties"]), []
    if isinstance(contract.get("required"), list) and set(contract).issubset(CONTRACT_META):
        return list(contract["required"]), []
    keys = [k for k in contract if k not in CONTRACT_META]
    if keys and all(isinstance(contract[k], (dict, str)) for k in keys):
        return keys, []
    if not keys and isinstance(contract.get("required"), list):
        return list(contract["required"]), []
    return [], ["output_contract: unrecognized shape; manually verify every original field"]


def nested(record, key):
    if key in record:
        return record[key]
    provenance = record.get("provenance")
    return provenance.get(key) if isinstance(provenance, dict) else None


def check_artifacts(output_dir, kind):
    errors = []
    files = []
    for path in output_dir.rglob("*"):
        if path.is_symlink():
            errors.append(f"artifact: symlink not allowed: {path.relative_to(output_dir)}")
        elif path.is_file():
            files.append(path)
            if path.stat().st_size == 0:
                errors.append(f"artifact: empty file: {path.relative_to(output_dir)}")
    by_ext = {ext: [p for p in files if p.suffix.lower() == ext] for ext in (".svg", ".pdf", ".png", ".pptx")}
    for path in by_ext[".pdf"]:
        if path.read_bytes()[:5] != b"%PDF-":
            errors.append(f"artifact: invalid PDF signature: {path.name}")
    for path in by_ext[".png"]:
        data = path.read_bytes()[:24]
        if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 24:
            errors.append(f"artifact: invalid PNG signature: {path.name}")
        else:
            width, height = struct.unpack(">II", data[16:24])
            if width == 0 or height == 0:
                errors.append(f"artifact: zero PNG dimension: {path.name}")
    for path in by_ext[".svg"]:
        try:
            root = ET.parse(path).getroot()
            if not root.tag.endswith("svg"):
                errors.append(f"artifact: not an SVG root: {path.name}")
            elif not any(el.tag.endswith("text") for el in root.iter()):
                errors.append(f"artifact: SVG has no editable text: {path.name}")
        except (ET.ParseError, OSError) as exc:
            errors.append(f"artifact: invalid SVG {path.name}: {exc}")
    for path in by_ext[".pptx"]:
        try:
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())
                if "ppt/presentation.xml" not in names or "[Content_Types].xml" not in names:
                    errors.append(f"artifact: incomplete PPTX package: {path.name}")
        except (zipfile.BadZipFile, OSError) as exc:
            errors.append(f"artifact: invalid PPTX {path.name}: {exc}")
    required = (".svg", ".pdf", ".png") if kind == "diagram" else (".pptx", ".pdf", ".png")
    return errors, by_ext, required


def check(case, output_dir, kind):
    errors, warnings = [], []
    result_path = output_dir / "result.json"
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
        if not isinstance(result, dict):
            raise ValueError("result root must be an object")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        return [f"result.json: {exc}"], warnings
    case_id = case.get("case_id") if isinstance(case, dict) else None
    if not isinstance(case_id, str) or not case_id:
        errors.append("case.json: top-level case_id must be a nonempty string")
    elif result.get("case_id") != case_id:
        errors.append("result.json: case_id does not exactly match case.json")
    fields, contract_errors = expected_fields(case.get("output_contract") if isinstance(case, dict) else None)
    errors.extend(contract_errors)
    for field in fields:
        if field not in result:
            errors.append(f"result.json: missing original output_contract field {field!r}")
    status = result.get("status")
    if status not in {"complete", "partial", "failed"}:
        errors.append("result.json: status must be complete, partial, or failed")
    if nested(result, "sources") is None:
        errors.append("result.json: sources record required")
    if nested(result, "uncertainties") is None and nested(result, "uncertainty") is None:
        errors.append("result.json: uncertainties record required")
    if nested(result, "changes") is None and nested(result, "change_records") is None:
        errors.append("result.json: changes record required")
    artifact_errors, by_ext, required = check_artifacts(output_dir, kind)
    errors.extend(artifact_errors)
    if status == "complete":
        for ext in required:
            if not by_ext[ext]:
                errors.append(f"complete result: at least one {ext} artifact required")
        sources = nested(result, "sources")
        if not sources:
            errors.append("complete result: sources cannot be empty")
        if result.get("uncertainties") or result.get("uncertainty"):
            warnings.append("complete result has uncertainties; confirm they do not block completion")
    elif status in {"partial", "failed"}:
        uncertainty = nested(result, "uncertainties")
        if uncertainty is None:
            uncertainty = nested(result, "uncertainty")
        if not uncertainty:
            errors.append(f"{status} result: explain limits in uncertainties")
    return errors, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--kind", choices=("diagram", "deck"), default="diagram")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        case = json.loads(args.case.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [f"case: {exc}"], "warnings": []}, ensure_ascii=False, indent=2))
        return 2
    errors, warnings = check(case, args.output_dir, args.kind)
    report = {"valid": not errors, "errors": errors, "warnings": warnings, "scientific_correctness": "not_certified_by_this_checker"}
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
