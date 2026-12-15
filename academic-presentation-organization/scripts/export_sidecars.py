#!/usr/bin/env python3
"""Export page-level evidence, timing, and normalized Q&A sidecars from one plan.

The narrative plan is the single source of truth. This script validates its slide
count, timing arithmetic, claim/source structure and Q&A references, then writes
evidence_map.json, timing_summary.json, and (when supplied) qa_map.json plus a
sidecar-report.json. It never invents answers, locators, or scientific claims.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from specialized_check import validate_specialized


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _resolve_qa(plan: dict[str, Any], plan_path: Path, qa_override: str | Path | None) -> Path | None:
    if qa_override:
        return Path(qa_override)
    reference = plan.get("qa_path")
    if not isinstance(reference, str) or not reference.strip():
        return None
    path = Path(reference)
    if not path.is_absolute():
        path = plan_path.parent / path
    return path


def _image_record(image: Any) -> dict[str, Any]:
    if not isinstance(image, dict):
        return {"invalid_image_record": True}
    keys = ("path", "name", "fit", "box_inches", "sha256", "placeholder", "source_id")
    return {key: image[key] for key in keys if key in image}


def export_sidecars(plan_path: str | Path, out_dir: str | Path,
                    qa_path: str | Path | None = None) -> dict[str, Any]:
    plan_path = Path(plan_path).resolve()
    out_dir = Path(out_dir)
    if not plan_path.is_file():
        raise ValueError(f"narrative plan not found: {plan_path}")
    try:
        plan = load_json(plan_path)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read narrative plan: {exc}") from None
    if not isinstance(plan, dict) or not isinstance(plan.get("pages"), list):
        raise ValueError("narrative plan must be an object with a pages array")

    resolved_qa = _resolve_qa(plan, plan_path, qa_path)
    qa_exists = bool(resolved_qa and resolved_qa.is_file())
    referenced_questions = sorted({
        qid for page in plan["pages"] if isinstance(page, dict)
        for qid in page.get("question_ids", []) if isinstance(qid, str) and qid
    })
    if referenced_questions and not qa_exists:
        raise ValueError("narrative plan references Q&A IDs but no Q&A sidecar exists; supply --qa or plan.qa_path")
    validation = validate_specialized(plan_path, qa_path=resolved_qa if qa_exists else None)
    if not validation["ok"]:
        raise ValueError("narrative plan validation failed: " + "; ".join(validation["errors"]))

    qa = None
    if qa_exists:
        try:
            qa = load_json(resolved_qa)
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read Q&A map: {exc}") from None
        if not isinstance(qa, dict) or not isinstance(qa.get("questions"), list):
            raise ValueError("Q&A map must be an object with a questions array")
        if qa.get("case_id") and plan.get("case_id") and qa["case_id"] != plan["case_id"]:
            raise ValueError("Q&A map case_id does not match the narrative plan case_id")

    pages = plan["pages"]
    case_id = plan.get("case_id")
    evidence_pages: list[dict[str, Any]] = []
    timeline: list[dict[str, Any]] = []
    question_pages: dict[str, list[str]] = {}
    cursor = 0
    for page in pages:
        seconds = page["seconds"]
        start, end = cursor, cursor + seconds
        cursor = end
        page_id = page["page_id"]
        for qid in page.get("question_ids", []):
            question_pages.setdefault(qid, []).append(page_id)
        evidence_pages.append({
            "page_id": page_id,
            "slide_number": page["slide_number"],
            "role": page.get("role"),
            "claim": page.get("primary_claim"),
            "evidence_strength": page.get("evidence_strength"),
            "source_locators": page.get("source_locators", []),
            "visual_source_ids": page.get("visual_source_ids", []),
            "visible_support": page.get("visible_support", []),
            "images": [_image_record(image) for image in page.get("images", [])],
            "transition": page.get("transition", ""),
            "question_ids": page.get("question_ids", []),
            "seconds": seconds,
            "speaker_notes": page.get("notes", ""),
        })
        timeline.append({
            "page_id": page_id,
            "slide_number": page["slide_number"],
            "role": page.get("role"),
            "seconds": seconds,
            "start_second": start,
            "end_second": end,
            "cumulative_seconds": end,
        })

    brief = plan.get("brief") if isinstance(plan.get("brief"), dict) else {}
    evidence = {
        "schema_version": "1.0",
        "case_id": case_id,
        "source_plan": {"path": str(plan_path), "sha256": sha256_file(plan_path)},
        "pages": evidence_pages,
    }
    timing = {
        "schema_version": "1.0",
        "case_id": case_id,
        "brief": {
            "audience": brief.get("audience"),
            "goal": brief.get("goal"),
            "duration_seconds": brief.get("duration_seconds"),
            "slide_count": brief.get("slide_count"),
            "assumptions": brief.get("assumptions", []),
        },
        "actual": {
            "slide_count": len(pages),
            "total_seconds": cursor,
            "within_declared_slide_count": brief.get("slide_count") == len(pages),
            "within_declared_duration": brief.get("duration_seconds") == cursor,
        },
        "pages": timeline,
        "warnings": validation.get("warnings", []),
    }

    qa_output = None
    qa_warnings: list[str] = []
    if qa is not None:
        qa_output = json.loads(json.dumps(qa))
        qa_output["schema_version"] = qa.get("schema_version", "1.0")
        qa_output["case_id"] = case_id
        qa_output["derived"] = {
            "source_path": str(resolved_qa),
            "source_sha256": sha256_file(resolved_qa),
            "referenced_by_page_ids": question_pages,
            "note": "referenced_by_page_ids is derived from narrative_plan.json question_ids; answers and locators are copied unchanged from the supplied Q&A map.",
        }
        for question in qa_output.get("questions", []):
            qid = question.get("question_id")
            question["referenced_by_page_ids"] = question_pages.get(qid, [])
            if not question["referenced_by_page_ids"]:
                qa_warnings.append(f"Q&A question {qid!r} is not referenced by any narrative page")
            main_pages = question.get("main_page_ids", [])
            if isinstance(main_pages, list):
                for page_id in question["referenced_by_page_ids"]:
                    if main_pages and page_id not in main_pages and page_id not in question.get("backup_page_ids", []):
                        qa_warnings.append(
                            f"Q&A question {qid!r} is referenced by page {page_id!r} but that page is not in main_page_ids or backup_page_ids"
                        )
        qa_output["derived"]["warnings"] = sorted(set(qa_warnings))

    outputs: dict[str, Any] = {
        "evidence_map.json": evidence,
        "timing_summary.json": timing,
    }
    if qa_output is not None:
        outputs["qa_map.json"] = qa_output

    # Never overwrite a supplied plan or Q&A source.
    target_paths = {name: out_dir / name for name in outputs}
    supplied = [plan_path] + ([resolved_qa] if resolved_qa is not None and qa_exists else [])
    for source in supplied:
        source_resolved = source.resolve()
        for name, target in target_paths.items():
            if source_resolved == target.resolve():
                raise ValueError(f"output {name} would overwrite supplied input {source}; choose another --out-dir")

    written: dict[str, Any] = {}
    for name, payload in outputs.items():
        path = target_paths[name]
        atomic_write_json(path, payload)
        written[name] = {"path": str(path), "sha256": sha256_file(path), "bytes": path.stat().st_size}

    report = {
        "status": "ok",
        "schema_version": "1.0",
        "case_id": case_id,
        "source_plan": {"path": str(plan_path), "sha256": sha256_file(plan_path)},
        "source_qa": ({"path": str(resolved_qa), "sha256": sha256_file(resolved_qa)} if qa_exists else None),
        "outputs": written,
        "counts": {
            "pages": len(pages),
            "total_seconds": cursor,
            "questions": len(qa_output.get("questions", [])) if qa_output else 0,
            "referenced_questions": len(referenced_questions),
        },
        "warnings": sorted(set(validation.get("warnings", []) + qa_warnings)),
        "validation": validation,
        "limitations": [
            "Sidecars reproduce the narrative plan and supplied Q&A map; they do not create evidence, answers, or source locators.",
            "Q&A main/backup page consistency is checked only against page_id links supplied in the plan and Q&A map.",
            "Scientific fidelity, audience fit, and presentation quality still require source review and real slide inspection.",
        ],
    }
    report_path = out_dir / "sidecar-report.json"
    for source in supplied:
        if source.resolve() == report_path.resolve():
            raise ValueError(f"report path would overwrite supplied input {source}")
    atomic_write_json(report_path, report)
    return {"report": report, "report_path": str(report_path), "outputs": written}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path, help="narrative_plan.json")
    parser.add_argument("--out-dir", required=True, type=Path, help="directory for exported sidecars")
    parser.add_argument("--qa", type=Path, default=None, help="optional Q&A map; defaults to plan.qa_path")
    args = parser.parse_args(argv)
    try:
        result = export_sidecars(args.plan, args.out_dir, args.qa)
        report = result["report"]
        print(json.dumps({
            "status": report["status"],
            "report": result["report_path"],
            "outputs": result["outputs"],
            "counts": report["counts"],
            "warnings": report["warnings"],
        }, ensure_ascii=False, indent=2))
        return 0
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
