#!/usr/bin/env python3
"""Validate narrative plan count/time arithmetic, claims, and optional Q&A links."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


EVIDENCE_STRENGTH = {"direct", "limited", "indirect", "speculative", "uncertain", "not_applicable"}
LOGISTICAL_ROLES = {"title", "agenda", "section_divider"}


def _load(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def _valid_locator(value: Any) -> bool:
    return isinstance(value, dict) and all(
        isinstance(value.get(key), str) and value[key].strip() for key in ("source_id", "path", "locator")
    )


def validate_specialized(
    path: str | Path,
    slide_count: int | None = None,
    seconds: int | None = None,
    qa_path: str | Path | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = ["Plan structure and timing do not certify scientific fidelity or audience fit."]
    try:
        data = _load(path)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return {"ok": False, "errors": [f"Cannot read narrative plan: {exc}"], "warnings": warnings}
    if not isinstance(data, dict) or not isinstance(data.get("pages"), list):
        return {"ok": False, "errors": ["Narrative plan must be an object with a pages array."], "warnings": warnings}
    brief = data.get("brief", {})
    if not isinstance(brief, dict):
        errors.append("brief must be an object.")
        brief = {}
    pages = data["pages"]
    expected_count = slide_count if slide_count is not None else brief.get("slide_count")
    expected_seconds = seconds if seconds is not None else brief.get("duration_seconds")
    if not isinstance(expected_count, int) or isinstance(expected_count, bool) or expected_count < 0:
        errors.append("Expected slide_count must be a nonnegative integer or supplied by --slides.")
    elif len(pages) != expected_count:
        errors.append(f"Slide count mismatch: expected {expected_count}, got {len(pages)}.")
    if not isinstance(expected_seconds, int) or isinstance(expected_seconds, bool) or expected_seconds < 0:
        errors.append("Expected duration_seconds must be a nonnegative integer or supplied by --seconds.")

    page_ids: set[str] = set()
    referenced_questions: set[str] = set()
    total_seconds = 0
    for index, page in enumerate(pages, 1):
        prefix = f"pages[{index}]"
        if not isinstance(page, dict):
            errors.append(f"{prefix} must be an object.")
            continue
        page_id = page.get("page_id")
        if not isinstance(page_id, str) or not page_id:
            errors.append(f"{prefix}.page_id must be non-empty.")
        elif page_id in page_ids:
            errors.append(f"Duplicate page_id: {page_id}")
        else:
            page_ids.add(page_id)
        if page.get("slide_number") != index:
            errors.append(f"{prefix}.slide_number must be contiguous 1-based value {index}.")
        if not isinstance(page.get("primary_claim"), str) or not page.get("primary_claim", "").strip():
            errors.append(f"{prefix}.primary_claim must be non-empty and singular by authoring rule.")
        role = page.get("role")
        if not isinstance(role, str) or not role:
            errors.append(f"{prefix}.role must be non-empty.")
        if not isinstance(page.get("notes"), str) or not page.get("notes", "").strip():
            errors.append(f"{prefix}.notes must be non-empty.")
        if index < len(pages) and (not isinstance(page.get("transition"), str) or not page.get("transition", "").strip()):
            errors.append(f"{prefix}.transition is required before a following page.")
        page_seconds = page.get("seconds")
        if not isinstance(page_seconds, int) or isinstance(page_seconds, bool) or page_seconds < 0:
            errors.append(f"{prefix}.seconds must be a nonnegative integer.")
        else:
            total_seconds += page_seconds
        strength = page.get("evidence_strength")
        if strength not in EVIDENCE_STRENGTH:
            errors.append(f"{prefix}.evidence_strength is unsupported: {strength!r}")
        locators = page.get("source_locators")
        if role not in LOGISTICAL_ROLES:
            if not isinstance(locators, list) or not locators:
                errors.append(f"{prefix}.source_locators is required for substantive pages.")
            elif not all(_valid_locator(item) for item in locators):
                errors.append(f"{prefix}.source_locators must each contain source_id, path, and locator.")
        question_ids = page.get("question_ids", [])
        if not isinstance(question_ids, list) or not all(isinstance(q, str) and q for q in question_ids):
            errors.append(f"{prefix}.question_ids must be an array of non-empty strings.")
        else:
            referenced_questions.update(question_ids)
    if isinstance(expected_seconds, int) and not isinstance(expected_seconds, bool) and total_seconds != expected_seconds:
        errors.append(f"Time budget mismatch: expected {expected_seconds}, sum is {total_seconds}.")

    if qa_path is not None:
        try:
            qa = _load(qa_path)
            questions = qa.get("questions") if isinstance(qa, dict) else None
            if not isinstance(questions, list):
                errors.append("Q&A map must be an object with a questions array.")
                questions = []
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            errors.append(f"Cannot read Q&A map: {exc}")
            questions = []
        known_questions: set[str] = set()
        for index, question in enumerate(questions):
            prefix = f"questions[{index}]"
            if not isinstance(question, dict):
                errors.append(f"{prefix} must be an object.")
                continue
            qid = question.get("question_id")
            if not isinstance(qid, str) or not qid:
                errors.append(f"{prefix}.question_id must be non-empty.")
                continue
            if qid in known_questions:
                errors.append(f"Duplicate question_id: {qid}")
            known_questions.add(qid)
            if not isinstance(question.get("question"), str) or not question.get("question", "").strip():
                errors.append(f"{prefix}.question must be non-empty.")
            if not isinstance(question.get("bounded_answer_points"), list) or not question["bounded_answer_points"]:
                errors.append(f"{prefix}.bounded_answer_points must be non-empty.")
            locators = question.get("source_locators")
            if not isinstance(locators, list) or not locators or not all(_valid_locator(item) for item in locators):
                errors.append(f"{prefix}.source_locators must contain actual locators.")
            for field in ("main_page_ids", "backup_page_ids"):
                links = question.get(field, [])
                if not isinstance(links, list) or any(link not in page_ids for link in links):
                    errors.append(f"{prefix}.{field} references an unknown page_id.")
        for qid in sorted(referenced_questions - known_questions):
            errors.append(f"Plan references missing Q&A question_id: {qid}")
    elif referenced_questions:
        warnings.append("Q&A IDs are present but no --qa sidecar was supplied for cross-reference validation.")
    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "slide_count": len(pages),
        "total_seconds": total_seconds,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("narrative_plan")
    parser.add_argument("--slides", type=int)
    parser.add_argument("--seconds", type=int)
    parser.add_argument("--qa")
    args = parser.parse_args(argv)
    report = validate_specialized(args.narrative_plan, args.slides, args.seconds, args.qa)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
