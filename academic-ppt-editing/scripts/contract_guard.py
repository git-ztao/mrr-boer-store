#!/usr/bin/env python3
"""Scaffold and validate case result.json files using only the stdlib.

The original case is authoritative. Contract fields are never renamed or discarded.
This validator checks structure and artifact existence, not scientific correctness.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Iterable


STANDARD_LIST_FIELDS = ("sources", "uncertainty", "change_records")
VALID_STATUSES = {"complete", "partial", "failed"}
CONTRACT_META = {"description", "title", "type", "required", "additionalProperties", "$schema", "version"}
JSON_TYPES = {"string", "object", "array", "number", "integer", "boolean", "null"}


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _finite_json_number(value):
    raise InputError(f"Non-finite JSON number is not allowed: {value}")


class InputError(ValueError):
    """Raised for unreadable or structurally invalid JSON input."""


def load_json(path: str | Path) -> Any:
    source = Path(path)
    try:
        with source.open("r", encoding="utf-8-sig") as handle:
            return json.load(handle, object_pairs_hook=_unique_json_object,
                             parse_constant=_finite_json_number)
    except (OSError, UnicodeError, json.JSONDecodeError, InputError) as exc:
        raise InputError(f"Cannot read JSON {source}: {exc}") from exc


def atomic_write_json(path: str | Path, value: Any) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()


def case_identifier(case: dict[str, Any]) -> Any:
    for key in ("case_id", "id"):
        value = case.get(key)
        if isinstance(value, (str, int)) and not isinstance(value, bool) and str(value):
            return value
    raise InputError("The case has no non-empty scalar case_id (or fallback id).")


def parse_contract(case: dict[str, Any]) -> Any:
    contract = case.get("output_contract")
    if isinstance(contract, str):
        try:
            return json.loads(contract, object_pairs_hook=_unique_json_object,
                              parse_constant=_finite_json_number)
        except (json.JSONDecodeError, InputError) as exc:
            raise InputError(f"output_contract is not valid embedded JSON: {exc}") from exc
    return contract


def _field_names(items: Any) -> list[str]:
    if isinstance(items, dict):
        return [str(key) for key in items]
    if isinstance(items, list):
        names: list[str] = []
        for item in items:
            if isinstance(item, str):
                names.append(item)
            elif isinstance(item, dict):
                for key in ("name", "field", "key"):
                    if isinstance(item.get(key), str) and item[key]:
                        names.append(item[key])
                        break
                else:
                    raise InputError(f"Contract field entry lacks name/field/key: {item!r}")
            else:
                raise InputError(f"Unsupported contract field entry: {item!r}")
        return names
    raise InputError("Contract fields must be a mapping or list.")


def contract_field_names(case: dict[str, Any]) -> list[str]:
    """Return all declared fields for common mapping/list/JSON-Schema forms."""
    contract = parse_contract(case)
    if contract is None:
        return []
    if isinstance(contract, list):
        names = _field_names(contract)
    elif isinstance(contract, dict):
        if "fields" in contract:
            names = _field_names(contract["fields"])
        elif isinstance(contract.get("properties"), dict):
            names = [str(key) for key in contract["properties"]]
            required = contract.get("required", [])
            if isinstance(required, list):
                names.extend(str(key) for key in required if str(key) not in names)
        else:
            # A direct field->specification mapping, or schema metadata + required.
            names = [str(key) for key in contract if key not in CONTRACT_META]
            required = contract.get("required", [])
            if isinstance(required, list):
                names.extend(str(key) for key in required if str(key) not in names)
    else:
        raise InputError("output_contract must be a mapping, list, JSON string, or null.")
    if len(names) != len(set(names)):
        raise InputError("output_contract declares duplicate field names.")
    return names


def contract_field_types(case: dict[str, Any]) -> dict[str, Any]:
    """Return declared JSON types without discarding custom contract shapes."""
    contract = parse_contract(case)
    descriptors: dict[str, Any] = {}
    if isinstance(contract, list):
        for item in contract:
            if isinstance(item, dict):
                name = next((item.get(key) for key in ("name", "field", "key") if item.get(key)), None)
                if name:
                    descriptors[str(name)] = item.get("type")
    elif isinstance(contract, dict):
        fields = contract.get("fields")
        if isinstance(fields, dict):
            descriptors.update(fields)
        elif isinstance(fields, list):
            for item in fields:
                if isinstance(item, dict):
                    name = next((item.get(key) for key in ("name", "field", "key") if item.get(key)), None)
                    if name:
                        descriptors[str(name)] = item.get("type")
        elif isinstance(contract.get("properties"), dict):
            descriptors.update(contract["properties"])
        else:
            descriptors.update({key: value for key, value in contract.items() if key not in CONTRACT_META})
    result = {}
    for name, descriptor in descriptors.items():
        declared = descriptor if isinstance(descriptor, (str, list)) else descriptor.get("type") if isinstance(descriptor, dict) else None
        if isinstance(declared, str) or (isinstance(declared, list) and all(isinstance(x, str) for x in declared)):
            result[str(name)] = declared
    return result


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "string": return isinstance(value, str)
    if expected == "object": return isinstance(value, dict)
    if expected == "array": return isinstance(value, list)
    if expected == "boolean": return isinstance(value, bool)
    if expected == "integer": return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number": return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null": return value is None
    return True


def _declared_choices(types: dict[str, Any], name: str) -> list[str] | None:
    declared = types.get(name)
    if isinstance(declared, str):
        choices = [declared]
    elif isinstance(declared, list):
        choices = [item for item in declared if isinstance(item, str)]
    else:
        return None
    choices = [choice for choice in choices if choice in JSON_TYPES]
    return choices or None


def _compatible(choices: list[str] | None, value: Any) -> bool:
    return choices is None or any(_matches_type(value, choice) for choice in choices)


def scaffold_result(case: dict[str, Any]) -> dict[str, Any]:
    fields = contract_field_names(case)
    types = contract_field_types(case)
    result: dict[str, Any] = {name: None for name in fields}
    result["case_id"] = case_identifier(case)
    status_choices = _declared_choices(types, "status")
    if result.get("status") is None and _compatible(status_choices, "partial"):
        result["status"] = "partial"
    for name in STANDARD_LIST_FIELDS:
        if name not in result:
            result[name] = []
        elif result[name] is None and _compatible(_declared_choices(types, name), []):
            result[name] = []
    if "artifacts" not in result:
        result["artifacts"] = []
    elif result["artifacts"] is None and _compatible(_declared_choices(types, "artifacts"), []):
        result["artifacts"] = []
    limitation_choices = _declared_choices(types, "limitations")
    default_limitations = ["Initialization only; inspect actual inputs and update this record."]
    if "limitations" not in result or (result["limitations"] is None and _compatible(limitation_choices, default_limitations)):
        result["limitations"] = default_limitations
    if result.get("main_result") is None:
        result.setdefault("main_result", None)
    if "uncertainty" not in result:
        result["uncertainty"] = ["Run initialized; no case result has been produced yet."]
    elif result["uncertainty"] is None and _compatible(_declared_choices(types, "uncertainty"), []):
        result["uncertainty"] = ["Run initialized; no case result has been produced yet."]
    if "uncertainties" not in result:
        result["uncertainties"] = ["Run initialized; no case result has been produced yet."]
    elif result["uncertainties"] is None and _compatible(_declared_choices(types, "uncertainties"), []):
        result["uncertainties"] = ["Run initialized; no case result has been produced yet."]
    return result


def _artifact_paths(value: Any, in_list: bool = False) -> Iterable[tuple[dict[str, Any] | None, str]]:
    if isinstance(value, str) and value.strip():
        if in_list or "/" in value or "\\" in value or "." in value:
            yield None, value
    elif isinstance(value, dict):
        path = value.get("path")
        if isinstance(path, str) and path:
            yield value, path
        for child in value.values():
            yield from _artifact_paths(child)
    elif isinstance(value, list):
        for child in value:
            yield from _artifact_paths(child, True)


def _resolve_artifact(root: Path, raw_path: str) -> Path:
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"Artifact path escapes output root: {raw_path}") from exc
    return resolved


def validate_result(
    case: dict[str, Any], result: Any, output_root: str | Path
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(result, dict):
        return {"ok": False, "errors": ["result.json must contain a JSON object."], "warnings": []}

    try:
        expected_id = case_identifier(case)
        if result.get("case_id") != expected_id:
            errors.append(f"case_id mismatch: expected {expected_id!r}, got {result.get('case_id')!r}.")
    except InputError as exc:
        errors.append(str(exc))

    try:
        fields = contract_field_names(case)
        if not fields and parse_contract(case) is None:
            warnings.append("The case has no output_contract; only standard metadata was checked.")
        for name in fields:
            if name not in result:
                errors.append(f"Missing original output_contract field: {name}")
        for name, declared in contract_field_types(case).items():
            if name not in result or result[name] is None:
                continue  # Null is an intentional unfinished partial scaffold value.
            choices = [declared] if isinstance(declared, str) else declared
            known = [choice for choice in choices if choice in {"string", "object", "array", "number", "integer", "boolean", "null"}]
            if known and not any(_matches_type(result[name], choice) for choice in known):
                errors.append(f"Field {name} does not match declared type {' or '.join(known)}.")
    except InputError as exc:
        errors.append(str(exc))
        fields = []

    status = result.get("status")
    if status not in VALID_STATUSES:
        errors.append(f"status must be one of {sorted(VALID_STATUSES)}, got {status!r}.")
    try:
        types = contract_field_types(case)
    except InputError:
        types = {}
    for name in STANDARD_LIST_FIELDS:
        if name in result and result[name] is not None:
            choices = _declared_choices(types, name)
            if choices is not None and "array" not in choices and isinstance(result[name], (str, int, float, dict, bool)):
                continue  # The original contract explicitly declares a non-array type.
            if not isinstance(result[name], list):
                errors.append(f"{name} must be an array; use an empty array when none exists.")
    if "limitations" in result and result["limitations"] is not None:
        choices = _declared_choices(types, "limitations")
        if not (choices is not None and "array" not in choices) and not isinstance(result["limitations"], list):
            errors.append("limitations must be an array when present.")

    if status == "complete":
        for name in fields:
            if name in result and (result[name] is None or result[name] == ""):
                errors.append(f"Complete result has unresolved contract field: {name}")
        if not result.get("sources"):
            errors.append("Complete result must identify actual sources.")
        if result.get("main_result") in (None, ""):
            errors.append("Complete result must identify main_result.")
        if result.get("uncertainty") and not result.get("limitations"):
            warnings.append("Complete result has uncertainty entries but no explicit limitations array.")

    root = Path(output_root).resolve()
    if not root.is_dir():
        errors.append(f"Output root is not a directory: {root}")
    artifacts = result.get("artifacts", [])
    if not isinstance(artifacts, (dict, list)):
        errors.append("artifacts must be an object or array when present.")
    else:
        for record, raw_path in _artifact_paths(artifacts):
            try:
                artifact = _resolve_artifact(root, raw_path)
                if not artifact.is_file():
                    errors.append(f"Artifact does not exist as a file: {raw_path}")
                    continue
                expected_hash = record.get("sha256") if isinstance(record, dict) else None
                if expected_hash is not None:
                    if not isinstance(expected_hash, str) or len(expected_hash) != 64:
                        errors.append(f"Invalid sha256 metadata for artifact: {raw_path}")
                    else:
                        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
                        if digest.lower() != expected_hash.lower():
                            errors.append(f"Artifact sha256 mismatch: {raw_path}")
            except (OSError, ValueError) as exc:
                errors.append(str(exc))

    if status == "complete" and not artifacts:
        errors.append("Complete result must declare final artifacts.")
    return {"ok": not errors, "errors": errors, "warnings": warnings}


def _print_report(report: dict[str, Any]) -> None:
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    scaffold = subparsers.add_parser("scaffold", help="Write an honest partial result scaffold.")
    scaffold.add_argument("--case", required=True)
    scaffold.add_argument("--result", required=True)
    validate = subparsers.add_parser("validate", help="Validate a result and its final artifacts.")
    validate.add_argument("--case", required=True)
    validate.add_argument("--result", required=True)
    validate.add_argument("--output-root", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        case = load_json(args.case)
        if not isinstance(case, dict):
            raise InputError("case.json must contain a JSON object.")
        if args.command == "scaffold":
            if Path(args.result).exists():
                raise InputError(f"Refusing to overwrite existing result: {args.result}")
            atomic_write_json(args.result, scaffold_result(case))
            _print_report({"ok": True, "result": args.result, "status": "partial"})
            return 0
        result = load_json(args.result)
        report = validate_result(case, result, args.output_root)
        _print_report(report)
        return 0 if report["ok"] else 1
    except InputError as exc:
        _print_report({"ok": False, "errors": [str(exc)], "warnings": []})
        return 2


if __name__ == "__main__":
    sys.exit(main())
