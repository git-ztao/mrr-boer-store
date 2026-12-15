#!/usr/bin/env python3
"""Check case identity, typed output-contract fields, provenance, and diagram previews."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

CONTRACT_META = {
    "description", "title", "type", "required", "additionalProperties",
    "$schema", "version",
}
JSON_TYPES = {"string", "object", "array", "number", "integer", "boolean", "null"}


def _object_without_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _reject_nonfinite(value):
    raise ValueError(f"non-finite JSON number {value!r} is not allowed")


def load_json(path):
    """Load strict UTF-8 JSON, rejecting duplicates and NaN/Infinity."""
    return json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=_object_without_duplicate_keys,
        parse_constant=_reject_nonfinite,
    )


def _fields_from_names(names):
    fields, errors = {}, []
    for name in names:
        if not isinstance(name, str) or not name.strip():
            return {}, ["output_contract required/field names must be nonempty strings"]
        if name in fields:
            errors.append(f"output_contract: duplicate field {name!r}")
        fields[name] = {}
    return fields, errors


def contract_fields(contract):
    """Return (field-name to descriptor mapping, unsupported-shape errors)."""
    if contract is None:
        return {}, []
    if isinstance(contract, list):
        fields, errors = {}, []
        for item in contract:
            if isinstance(item, str) and item.strip():
                name, descriptor = item, {}
            elif isinstance(item, dict):
                name = item.get("name", item.get("key"))
                if not isinstance(name, str) or not name.strip():
                    return {}, ["output_contract list contains an unsupported field descriptor"]
                descriptor = item
            else:
                return {}, ["output_contract list contains an unsupported field descriptor"]
            if name in fields:
                errors.append(f"output_contract: duplicate field {name!r}")
            fields[name] = descriptor
        return fields, errors
    if not isinstance(contract, dict):
        return {}, ["output_contract: unsupported non-object shape; manual field check required"]
    if "fields" in contract:
        return contract_fields(contract["fields"])
    if isinstance(contract.get("properties"), dict):
        return dict(contract["properties"]), []
    if isinstance(contract.get("required"), list) and set(contract).issubset(CONTRACT_META):
        return _fields_from_names(contract["required"])
    keys = [key for key in contract if key not in CONTRACT_META]
    if keys and all(isinstance(contract[key], (dict, str)) for key in keys):
        return {key: contract[key] for key in keys}, []
    if not keys and isinstance(contract.get("required"), list):
        return _fields_from_names(contract["required"])
    return {}, ["output_contract: unrecognized shape; manually verify every original field"]


def expected_fields(contract):
    """Return (field names, unsupported-shape errors) for common contract encodings."""
    fields, errors = contract_fields(contract)
    return list(fields), errors


def nested(record, key):
    if key in record:
        return record[key]
    provenance = record.get("provenance")
    return provenance.get(key) if isinstance(provenance, dict) else None


def _matches_json_type(value, expected):
    if expected == "string":
        return isinstance(value, str)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "number":
        return (isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(value))
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def _check_declared_type(result, field, descriptor):
    declared = descriptor if isinstance(descriptor, str) else descriptor.get("type") if isinstance(descriptor, dict) else None
    if isinstance(declared, str):
        choices = [declared]
    elif isinstance(declared, list) and all(isinstance(item, str) for item in declared):
        choices = declared
    else:
        return None
    known = [choice for choice in choices if choice in JSON_TYPES]
    if known and not any(_matches_json_type(result[field], choice) for choice in known):
        return (f"result.json: field {field!r} does not match declared type "
                f"{' or '.join(known)}")
    return None


def _relative(path, output_dir):
    try:
        return str(path.relative_to(output_dir))
    except ValueError:
        return str(path)


def check_artifacts(output_dir, kind):
    """Check physical files and basic container signatures, not visual quality."""
    errors, files = [], []
    by_ext = {ext: [] for ext in (".svg", ".pdf", ".png", ".pptx")}
    required = (".svg", ".pdf", ".png") if kind == "diagram" else (".pptx", ".pdf", ".png")
    try:
        candidates = list(output_dir.rglob("*"))
    except OSError as exc:
        return [f"artifact: cannot scan output directory: {exc}"], by_ext, required
    for path in candidates:
        relative = _relative(path, output_dir)
        try:
            if path.is_symlink():
                errors.append(f"artifact: symlink not allowed: {relative}")
            elif path.is_file():
                files.append(path)
                if path.stat().st_size == 0:
                    errors.append(f"artifact: empty file: {relative}")
        except OSError as exc:
            errors.append(f"artifact: cannot inspect {relative}: {exc}")
    for ext in by_ext:
        by_ext[ext] = [path for path in files if path.suffix.lower() == ext]
    for path in by_ext[".pdf"]:
        try:
            with path.open("rb") as handle:
                header = handle.read(5)
            if header != b"%PDF-":
                errors.append(f"artifact: invalid PDF signature: {_relative(path, output_dir)}")
        except OSError as exc:
            errors.append(f"artifact: cannot read PDF {_relative(path, output_dir)}: {exc}")
    for path in by_ext[".png"]:
        try:
            with path.open("rb") as handle:
                data = handle.read(24)
        except OSError as exc:
            errors.append(f"artifact: cannot read PNG {_relative(path, output_dir)}: {exc}")
            continue
        relative = _relative(path, output_dir)
        if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
            errors.append(f"artifact: invalid PNG signature: {relative}")
            continue
        if data[12:16] != b"IHDR":
            errors.append(f"artifact: PNG missing IHDR header: {relative}")
            continue
        width, height = struct.unpack(">II", data[16:24])
        if width == 0 or height == 0:
            errors.append(f"artifact: zero PNG dimension: {relative}")
    for path in by_ext[".svg"]:
        try:
            root = ET.parse(path).getroot()
            if not root.tag.endswith("svg"):
                errors.append(f"artifact: not an SVG root: {_relative(path, output_dir)}")
            elif not any(element.tag.endswith("text") for element in root.iter()):
                errors.append(f"artifact: SVG has no editable text: {_relative(path, output_dir)}")
        except (ET.ParseError, OSError) as exc:
            errors.append(f"artifact: invalid SVG {_relative(path, output_dir)}: {exc}")
    for path in by_ext[".pptx"]:
        try:
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())
                if "ppt/presentation.xml" not in names or "[Content_Types].xml" not in names:
                    errors.append(f"artifact: incomplete PPTX package: {_relative(path, output_dir)}")
        except (zipfile.BadZipFile, OSError) as exc:
            errors.append(f"artifact: invalid PPTX {_relative(path, output_dir)}: {exc}")
    return errors, by_ext, required


def check_current_export(output_dir):
    """Verify that declared previews and inspection belong to the current editable source."""
    errors = []
    try:
        log = load_json(output_dir / "render-log.json")
        if not isinstance(log, dict):
            raise ValueError("render log root must be an object")
        source = log.get("source", {})
        artifacts = log.get("artifacts", [])
        if not isinstance(artifacts, list):
            raise ValueError("render log artifacts must be a list")

        def resolve(raw):
            if not isinstance(raw, str) or not raw:
                raise ValueError("render log path must be a nonempty string")
            path = Path(raw)
            path = path if path.is_absolute() else output_dir / path
            path = path.resolve()
            try:
                path.relative_to(output_dir.resolve())
            except ValueError:
                raise ValueError(f"render log path escapes output directory: {raw}")
            return path

        source_path = resolve(source.get("path"))
        if not source_path.is_file():
            errors.append("current export: editable source is missing")
        elif source.get("sha256") != hashlib.sha256(source_path.read_bytes()).hexdigest():
            errors.append("current export: editable source hash is stale")
        kinds = set()
        for record in artifacts:
            if not isinstance(record, dict):
                errors.append("current export: artifact record must be an object")
                continue
            path = resolve(record.get("path"))
            kind = record.get("kind", path.suffix.lower().lstrip("."))
            kinds.add(kind)
            if not path.is_file():
                errors.append(f"current export: missing {kind} artifact {record.get('path')!r}")
            elif record.get("sha256") != hashlib.sha256(path.read_bytes()).hexdigest():
                errors.append(f"current export: stale {kind} artifact {record.get('path')!r}")
        if not {"pdf", "png"}.issubset(kinds):
            errors.append("current export: render log must include current PDF and PNG artifacts")
        inspection = log.get("visual_inspection", {})
        if (not isinstance(inspection, dict) or inspection.get("status") != "reviewed"
                or not str(inspection.get("reviewer", "")).strip()):
            errors.append("current export: attributed visual_inspection.status=reviewed is required")
        elif inspection.get("defects"):
            errors.append("current export: unresolved visual-inspection defects remain")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        errors.append(f"current export: {exc}")
    return errors


def check(case, output_dir, kind, require_current_export=False):
    errors, warnings = [], []
    output_dir = Path(output_dir)
    result_path = output_dir / "result.json"
    try:
        result = load_json(result_path)
        if not isinstance(result, dict):
            raise ValueError("result root must be an object")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        return [f"result.json: {exc}"], warnings
    case_id = case.get("case_id") if isinstance(case, dict) else None
    if not isinstance(case_id, str) or not case_id.strip():
        errors.append("case.json: top-level case_id must be a nonempty string")
    elif result.get("case_id") != case_id:
        errors.append("result.json: case_id does not exactly match case.json")
    fields, contract_errors = contract_fields(case.get("output_contract") if isinstance(case, dict) else None)
    errors.extend(contract_errors)
    for field, descriptor in fields.items():
        if field not in result:
            errors.append(f"result.json: missing original output_contract field {field!r}")
        else:
            type_error = _check_declared_type(result, field, descriptor)
            if type_error:
                errors.append(type_error)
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
        if not nested(result, "sources"):
            errors.append("complete result: sources cannot be empty")
        if nested(result, "uncertainties") or nested(result, "uncertainty"):
            warnings.append("complete result has uncertainties; confirm they do not block completion")
    elif status in {"partial", "failed"}:
        uncertainty = nested(result, "uncertainties")
        if uncertainty is None:
            uncertainty = nested(result, "uncertainty")
        if not uncertainty:
            errors.append(f"{status} result: explain limits in uncertainties")
    if status == "complete" and require_current_export:
        errors.extend(check_current_export(output_dir))
    return errors, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--kind", choices=("diagram", "deck"), default="diagram")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--require-current-export", action="store_true", help="Require current source/PDF/PNG hashes and attributed visual review in render-log.json for complete results.")
    args = parser.parse_args(argv)
    try:
        case = load_json(args.case)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"valid": False, "errors": [f"case: {exc}"], "warnings": []}, ensure_ascii=False, indent=2))
        return 2
    errors, warnings = check(case, args.output_dir, args.kind, args.require_current_export)
    report = {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "scientific_correctness": "not_certified_by_this_checker",
        "visual_quality": "not_certified_by_this_checker",
    }
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.report:
        try:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"error: cannot write report: {exc}", file=sys.stderr)
            return 2
    print(text, end="")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
