#!/usr/bin/env python3
"""Validate page-level evidence maps without judging the underlying science."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


ALLOWED_CLAIM_STATUS = {
    "directly_stated",
    "faithfully_paraphrased",
    "computed_from_supplied_data",
    "uncertain",
}
LOGISTICAL_ROLES = {"title", "agenda", "section", "section_divider"}


def validate_specialized(
    path: str | Path,
    slide_count: int | None = None,
    seconds: int | None = None,
    qa_path: str | Path | None = None,
) -> dict[str, Any]:
    """Check an editing evidence map; unused args keep a shared test interface."""
    del seconds, qa_path
    errors: list[str] = []
    warnings: list[str] = ["Source structure does not prove that a claim is faithfully supported."]
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return {"ok": False, "errors": [f"Cannot read evidence map: {exc}"], "warnings": warnings}
    if not isinstance(data, dict) or not isinstance(data.get("pages"), list):
        return {"ok": False, "errors": ["Evidence map must be an object with a pages array."], "warnings": warnings}
    pages = data["pages"]
    if slide_count is not None and len(pages) != slide_count:
        errors.append(f"Page count mismatch: expected {slide_count}, got {len(pages)}.")

    page_ids: set[str] = set()
    claim_ids: set[str] = set()
    for index, page in enumerate(pages, 1):
        prefix = f"pages[{index}]"
        if not isinstance(page, dict):
            errors.append(f"{prefix} must be an object.")
            continue
        page_id = page.get("page_id")
        if not isinstance(page_id, str) or not page_id:
            errors.append(f"{prefix}.page_id must be a non-empty string.")
        elif page_id in page_ids:
            errors.append(f"Duplicate page_id: {page_id}")
        else:
            page_ids.add(page_id)
        if page.get("slide_number") != index:
            errors.append(f"{prefix}.slide_number must be contiguous 1-based value {index}.")
        claims = page.get("claims")
        if not isinstance(claims, list):
            errors.append(f"{prefix}.claims must be an array.")
            continue
        local_claims: set[str] = set()
        role = page.get("role")
        if not claims and role not in LOGISTICAL_ROLES:
            errors.append(f"{prefix} has no claims and is not a declared logistical page.")
        for claim_index, claim in enumerate(claims):
            cprefix = f"{prefix}.claims[{claim_index}]"
            if not isinstance(claim, dict):
                errors.append(f"{cprefix} must be an object.")
                continue
            claim_id = claim.get("claim_id")
            if not isinstance(claim_id, str) or not claim_id:
                errors.append(f"{cprefix}.claim_id must be a non-empty string.")
                continue
            if claim_id in claim_ids:
                errors.append(f"Duplicate claim_id: {claim_id}")
            claim_ids.add(claim_id)
            local_claims.add(claim_id)
            if not isinstance(claim.get("text"), str) or not claim.get("text", "").strip():
                errors.append(f"{cprefix}.text must be non-empty.")
            if claim.get("status") not in ALLOWED_CLAIM_STATUS:
                errors.append(f"{cprefix}.status is not supported: {claim.get('status')!r}")
            sources = claim.get("sources")
            if not isinstance(sources, list) or not sources:
                errors.append(f"{cprefix}.sources must contain actual locators.")
                continue
            for source_index, source in enumerate(sources):
                sprefix = f"{cprefix}.sources[{source_index}]"
                if not isinstance(source, dict):
                    errors.append(f"{sprefix} must be an object.")
                    continue
                for key in ("source_id", "path", "locator"):
                    if not isinstance(source.get(key), str) or not source.get(key, "").strip():
                        errors.append(f"{sprefix}.{key} must be a non-empty actual value.")
        objects = page.get("objects", [])
        if not isinstance(objects, list):
            errors.append(f"{prefix}.objects must be an array when present.")
        else:
            for object_index, obj in enumerate(objects):
                if not isinstance(obj, dict):
                    errors.append(f"{prefix}.objects[{object_index}] must be an object.")
                    continue
                for referenced in obj.get("claim_ids", []):
                    if referenced not in local_claims:
                        errors.append(f"{prefix} object references unknown local claim_id: {referenced}")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "page_count": len(pages)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_map")
    parser.add_argument("--page-count", type=int)
    args = parser.parse_args(argv)
    report = validate_specialized(args.evidence_map, slide_count=args.page_count)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
