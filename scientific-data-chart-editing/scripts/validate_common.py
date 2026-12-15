"""Shared, standard-library contract and real file-structure validation helpers."""
import hashlib
import json
import re
import struct
import zlib
from pathlib import Path

SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
TYPE_NAMES = {
    "string": str, "object": dict, "array": list, "boolean": bool,
    "number": (int, float), "integer": int, "null": type(None),
}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _declaration_type(declaration):
    if declaration is None:
        return []
    if isinstance(declaration, dict):
        if "type" in declaration:
            return _declaration_type(declaration["type"])
        for key in ("example", "default", "value"):
            if key in declaration:
                value = declaration[key]
                if isinstance(value, bool):
                    return ["boolean"]
                if isinstance(value, int):
                    return ["integer"]
                if isinstance(value, float):
                    return ["number"]
                if isinstance(value, str):
                    return ["string"]
                if isinstance(value, list):
                    return ["array"]
                if isinstance(value, dict):
                    return ["object"]
                if value is None:
                    return ["null"]
        return []
    if isinstance(declaration, list):
        if declaration and all(isinstance(item, str) and item in TYPE_NAMES for item in declaration):
            return sorted(set(declaration))
        return ["array"]
    if isinstance(declaration, str) and declaration in TYPE_NAMES:
        return [declaration]
    if isinstance(declaration, bool):
        return ["boolean"]
    if isinstance(declaration, int):
        return ["integer"]
    if isinstance(declaration, float):
        return ["number"]
    if isinstance(declaration, str):
        return ["string"]
    if isinstance(declaration, list):
        return ["array"]
    if isinstance(declaration, dict):
        return ["object"]
    return []


def contract_requirements(contract):
    """Return (field, allowed JSON type names) for every declared top-level field."""
    if contract is None:
        return []
    requirements = []
    if isinstance(contract, list):
        for item in contract:
            if isinstance(item, str):
                requirements.append((item, []))
            elif isinstance(item, dict):
                name = item.get("name", item.get("field"))
                if isinstance(name, str):
                    requirements.append((name, _declaration_type(item)))
    elif isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            for name, declaration in contract["properties"].items():
                requirements.append((name, _declaration_type(declaration)))
        elif isinstance(contract.get("fields"), list):
            requirements = contract_requirements(contract["fields"])
        else:
            for name, declaration in contract.items():
                requirements.append((name, _declaration_type(declaration)))
    return requirements


def value_matches_type(value, allowed):
    if not allowed:
        return True
    for name in allowed:
        expected = TYPE_NAMES.get(name)
        if expected is None:
            continue
        if name in {"number", "integer"} and isinstance(value, bool):
            continue
        if isinstance(value, expected):
            if name != "integer" or isinstance(value, int):
                return True
    return False


def check_contract(case_path, result_path, add):
    case, result = read_json(case_path), read_json(result_path)
    if not isinstance(case, dict) or not isinstance(result, dict):
        add("json_roots", False, "case and result must be JSON objects")
        return
    add("case_id", result.get("case_id") == case.get("case_id"),
        f"expected {case.get('case_id')!r}, got {result.get('case_id')!r}")
    requirements = contract_requirements(case.get("output_contract"))
    missing = [field for field, _ in requirements if field not in result]
    add("output_contract_fields", not missing,
        "all declared fields present" if not missing else "missing: " + ", ".join(missing))
    wrong = []
    for field, allowed in requirements:
        if field in result and not value_matches_type(result[field], allowed):
            wrong.append(f"{field}: expected {'/'.join(allowed)}, got {type(result[field]).__name__}")
    add("output_contract_types", not wrong, "declared JSON types match" if not wrong else "; ".join(wrong))
    status = result.get("status")
    if isinstance(status, dict):
        status = status.get("status", status.get("state"))
    add("status_value", status in {"complete", "partial", "failed"},
        f"status={status!r}; expected complete/partial/failed")


def check_png(path, add):
    data = Path(path).read_bytes()
    errors, width, height, physical = [], 0, 0, "no pHYs chunk"
    if len(data) < 8 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        add("png_integrity", False, "bad/truncated PNG signature")
        return
    offset, index, seen_iend, seen_idat = 8, 0, False, False
    while offset + 12 <= len(data) and not seen_iend:
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        end = offset + 12 + length
        if end > len(data):
            errors.append(f"truncated chunk at byte {offset}")
            break
        chunk_type = data[offset + 4:offset + 8]
        payload = data[offset + 8:offset + 8 + length]
        expected_crc = struct.unpack(">I", data[offset + 8 + length:end])[0]
        if zlib.crc32(chunk_type + payload) & 0xffffffff != expected_crc:
            errors.append(f"CRC mismatch in {chunk_type.decode('ascii', 'replace')}")
        if index == 0 and chunk_type != b"IHDR":
            errors.append("first chunk is not IHDR")
        if chunk_type == b"IHDR":
            if length != 13:
                errors.append("IHDR length is not 13")
            else:
                width, height, depth, color_type, compression, filtering, interlace = struct.unpack(">IIBBBBB", payload)
                if width == 0 or height == 0:
                    errors.append("zero PNG dimension")
                valid_depths = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8}, 4: {8, 16}, 6: {8, 16}}
                if color_type not in valid_depths or depth not in valid_depths[color_type]:
                    errors.append("invalid color-type/bit-depth combination")
                if compression != 0 or filtering != 0 or interlace not in {0, 1}:
                    errors.append("unsupported/invalid IHDR method")
        elif chunk_type == b"IDAT":
            seen_idat = True
        elif chunk_type == b"pHYs" and length == 9:
            xppu, yppu, unit = struct.unpack(">IIB", payload)
            physical = f"pHYs {xppu}x{yppu}, unit={unit}"
        elif chunk_type == b"IEND":
            if length != 0:
                errors.append("IEND is not empty")
            seen_iend = True
            if end != len(data):
                errors.append("trailing bytes after IEND")
        offset = end
        index += 1
    if not seen_iend:
        errors.append("missing IEND")
    if not seen_idat:
        errors.append("missing IDAT")
    add("png_integrity", not errors,
        f"{width}x{height}; chunk boundaries/CRC/IEND checked; {physical}" if not errors else "; ".join(errors))


def check_pdf(path, add):
    data = Path(path).read_bytes()
    errors = []
    if len(data) <= 100 or not data.startswith(b"%PDF-"):
        errors.append("missing PDF header or implausibly small file")
    if b"%%EOF" not in data[-2048:]:
        errors.append("missing final EOF marker")
    matches = list(re.finditer(rb"startxref\s+(\d+)\s+%%EOF\s*$", data[-4096:], re.DOTALL))
    if not matches:
        errors.append("missing final startxref/EOF pair")
    else:
        offset = int(matches[-1].group(1))
        if offset <= 0 or offset >= len(data):
            errors.append(f"startxref offset {offset} outside file")
        else:
            target = data[offset:offset + 64].lstrip()
            if not (target.startswith(b"xref") or re.match(rb"\d+\s+\d+\s+obj\b", target)):
                errors.append("startxref does not reference xref table or xref-stream object")
    add("pdf_integrity", not errors,
        f"{len(data)} bytes; header, final startxref target, and EOF checked; fonts/page geometry require renderer tools"
        if not errors else "; ".join(errors))


def check_export_records(data, svg_path, pdf_path, png_path, add):
    exports = data.get("exports") if isinstance(data, dict) else None
    errors = []
    if not isinstance(exports, list) or not exports:
        add("provenance_exports", False, "exports must be a non-empty array of observed render records")
        return
    svg_hash = file_sha256(svg_path)
    for index, record in enumerate(exports):
        if not isinstance(record, dict):
            errors.append(f"exports[{index}] is not an object")
            continue
        for key in ("path", "renderer", "version", "command", "source_sha256", "sha256"):
            if not isinstance(record.get(key), str) or not record.get(key):
                errors.append(f"exports[{index}] missing {key}")
        if isinstance(record.get("source_sha256"), str) and record["source_sha256"].lower() != svg_hash:
            errors.append(f"exports[{index}] was not rendered from current SVG")
    for actual in (Path(pdf_path), Path(png_path)):
        matching = [record for record in exports if isinstance(record, dict) and Path(str(record.get("path", ""))).name == actual.name]
        if len(matching) != 1:
            errors.append(f"expected exactly one export record for {actual.name}, got {len(matching)}")
        elif isinstance(matching[0].get("sha256"), str) and matching[0]["sha256"].lower() != file_sha256(actual):
            errors.append(f"export hash differs for {actual.name}")
    add("provenance_exports", not errors, errors or f"{len(exports)} current-source export records verified")
