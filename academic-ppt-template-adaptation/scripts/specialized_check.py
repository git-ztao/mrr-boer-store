#!/usr/bin/env python3
"""Validate whole-deck per-slide adaptation/deviation record coverage."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


STATUSES = {"pass", "repaired", "partial", "uninspected"}


def validate_specialized(
    path: str | Path,
    slide_count: int | None = None,
    seconds: int | None = None,
    qa_path: str | Path | None = None,
) -> dict[str, Any]:
    """Check deviation records; unused args keep a shared test interface."""
    del seconds, qa_path
    errors: list[str] = []
    warnings: list[str] = ["A complete deviation record does not certify visual or scientific fidelity."]
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return {"ok": False, "errors": [f"Cannot read deviation records: {exc}"], "warnings": warnings}
    if not isinstance(data, dict) or not isinstance(data.get("slides"), list):
        return {"ok": False, "errors": ["Deviation file must be an object with a slides array."], "warnings": warnings}
    slides = data["slides"]
    if slide_count is None:
        errors.append("Supply --slide-count from the audited final PPTX.")
    elif slide_count < 0:
        errors.append("--slide-count must be nonnegative.")
    elif len(slides) != slide_count:
        errors.append(f"Deviation coverage mismatch: expected {slide_count}, got {len(slides)}.")

    seen_parts: set[str] = set()
    for index, slide in enumerate(slides, 1):
        prefix = f"slides[{index}]"
        if not isinstance(slide, dict):
            errors.append(f"{prefix} must be an object.")
            continue
        if slide.get("slide_number") != index:
            errors.append(f"{prefix}.slide_number must be contiguous 1-based value {index}.")
        source_slide = slide.get("source_slide")
        if not isinstance(source_slide, str) or not source_slide:
            errors.append(f"{prefix}.source_slide must identify the actual source part/page.")
        elif source_slide in seen_parts:
            errors.append(f"Duplicate source_slide record: {source_slide}")
        else:
            seen_parts.add(source_slide)
        if not isinstance(slide.get("target_layout"), str) or not slide.get("target_layout", "").strip():
            errors.append(f"{prefix}.target_layout must identify the actual target layout.")
        for field in ("static_findings", "render_findings", "content_changes", "intentional_exceptions"):
            if not isinstance(slide.get(field), list):
                errors.append(f"{prefix}.{field} must be an array; use [] when none exists.")
        status = slide.get("status")
        if status not in STATUSES:
            errors.append(f"{prefix}.status must be one of {sorted(STATUSES)}.")
        preview = slide.get("preview")
        if status in {"pass", "repaired"} and (not isinstance(preview, str) or not preview.strip()):
            errors.append(f"{prefix}.preview is required for pass/repaired status.")
        if status in {"partial", "uninspected"}:
            warnings.append(f"{prefix} remains {status}; final result must not claim complete visual inspection.")
            if status == "partial" and not slide.get("render_findings") and not slide.get("static_findings"):
                errors.append(f"{prefix} partial status requires a recorded finding.")
        if not isinstance(slide.get("repair"), str):
            errors.append(f"{prefix}.repair must be a string; use 'none' when no repair was needed.")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "slide_count": len(slides)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layout_deviations")
    parser.add_argument("--slide-count", type=int, required=True)
    args = parser.parse_args(argv)
    report = validate_specialized(args.layout_deviations, slide_count=args.slide_count)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
