#!/usr/bin/env python3
"""Validate slide-level narrative and evidence mapping (Python stdlib only)."""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import math
import re
import sys
from pathlib import Path

FIGURE_KINDS = {"experimental_data", "observational_data", "table", "equation", "schematic", "prior_work", "other"}


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def norm(value):
    return " ".join(str(value).split()).casefold()


def is_number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def validate_box(value, path):
    errors = []
    if not isinstance(value, dict):
        return [f"{path}: object with x/y/width/height inches required"]
    for key in ("x", "y", "width", "height"):
        number = value.get(key)
        if not is_number(number) or (key in {"width", "height"} and number <= 0) or (key in {"x", "y"} and number < 0):
            errors.append(f"{path}.{key}: finite nonnegative position and positive size required")
    return errors


def load_json(path):
    def no_constant(value):
        raise ValueError(f"non-finite JSON number {value!r} is not allowed")

    def no_duplicates(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key {key!r}")
            result[key] = value
        return result

    return json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=no_constant,
                      object_pairs_hook=no_duplicates)


def validate(spec, assets_root=None, spec_dir=None):
    errors, warnings = [], []
    if not isinstance(spec, dict):
        return ["root: expected object"], warnings
    if not isinstance(spec.get("case_id"), str) or not spec.get("case_id", "").strip():
        errors.append("case_id: required nonempty string")
    sources = spec.get("sources", [])
    if not isinstance(sources, list) or not sources:
        errors.append("sources: nonempty list required")
        sources = []
    source_ids, locator_ids = set(), set()
    for i, source in enumerate(sources):
        path = f"sources[{i}]"
        if not isinstance(source, dict):
            errors.append(f"{path}: object required")
            continue
        sid = source.get("id")
        if not isinstance(sid, str) or not sid:
            errors.append(f"{path}.id: required")
        elif sid in source_ids:
            errors.append(f"{path}.id: duplicate {sid}")
        else:
            source_ids.add(sid)
        if "sha256" in source and not re.fullmatch(r"[0-9a-f]{64}", str(source["sha256"])):
            errors.append(f"{path}.sha256: expected lowercase SHA-256")
        if not str(source.get("path", "")).strip():
            errors.append(f"{path}.path: actual source path required")
        elif assets_root is not None:
            source_path = Path(source["path"])
            if not source_path.is_absolute():
                source_path = Path(assets_root) / source_path
            if not source_path.is_file():
                errors.append(f"{path}.path: source file not found: {source_path}")
            elif source.get("sha256"):
                observed = hashlib.sha256(source_path.read_bytes()).hexdigest()
                if observed != source["sha256"]:
                    errors.append(f"{path}.sha256: does not match actual source file")
        locators = source.get("locators", {})
        if not isinstance(locators, dict):
            errors.append(f"{path}.locators: object required")
            continue
        for lid, locator in locators.items():
            if lid in locator_ids:
                errors.append(f"{path}.locators.{lid}: duplicate")
            locator_ids.add(lid)
            if not isinstance(locator, dict) or not any(k in locator for k in ("page", "section", "figure", "table", "equation", "data", "paragraph", "object")):
                warnings.append(f"{path}.locators.{lid}: precise paper/data locator recommended")
            if isinstance(locator, dict) and not str(locator.get("excerpt", "")).strip():
                warnings.append(f"{path}.locators.{lid}: supporting excerpt recommended")
    valid_refs = source_ids | locator_ids

    def refs(item, path, required=True):
        values = item.get("source_refs", []) if isinstance(item, dict) else []
        if required and (not isinstance(values, list) or not values):
            errors.append(f"{path}.source_refs: nonempty list required")
            return
        if not isinstance(values, list):
            errors.append(f"{path}.source_refs: list required")
            return
        for ref in values:
            if not isinstance(ref, str) or not ref:
                errors.append(f"{path}.source_refs: entries must be nonempty strings")
            elif ref not in valid_refs:
                errors.append(f"{path}.source_refs: unknown {ref!r}")

    paper = spec.get("paper")
    if not isinstance(paper, dict):
        errors.append("paper: object required")
        paper = {}
    if not str(paper.get("title", "")).strip() or not str(paper.get("citation", "")).strip():
        errors.append("paper: title and faithful citation required")
    refs(paper, "paper")
    audience = spec.get("audience")
    if not isinstance(audience, dict) or not str(audience.get("background", "")).strip() or not str(audience.get("needs", "")).strip():
        errors.append("audience: background and needs required")
    duration = spec.get("duration_minutes")
    if not is_number(duration) or duration <= 0:
        errors.append("duration_minutes: positive finite number required")
    slide_count = spec.get("slide_count")
    if not is_int(slide_count) or slide_count <= 0:
        errors.append("slide_count: positive integer required")

    uncertainties = spec.get("uncertainties", [])
    if not isinstance(uncertainties, list):
        errors.append("uncertainties: list required")
        uncertainties = []
    uncertainty_ids = set()
    for i, item in enumerate(uncertainties):
        if not isinstance(item, dict) or not item.get("id"):
            errors.append(f"uncertainties[{i}]: object with id required")
            continue
        if item["id"] in uncertainty_ids:
            errors.append(f"uncertainties[{i}].id: duplicate")
        uncertainty_ids.add(item["id"])
        if not str(item.get("description", "")).strip() or not str(item.get("impact", "")).strip():
            errors.append(f"uncertainties[{i}]: description and impact required")

    references = spec.get("references", [])
    if not isinstance(references, list) or not references:
        errors.append("references: at least one full faithful reference required")
        references = []
    reference_ids = set()
    for i, ref in enumerate(references):
        if not isinstance(ref, dict) or not ref.get("id") or not str(ref.get("full_citation", "")).strip():
            errors.append(f"references[{i}]: id and full_citation required")
            continue
        if ref["id"] in reference_ids:
            errors.append(f"references[{i}].id: duplicate")
        reference_ids.add(ref["id"])
        refs(ref, f"references[{i}]")
    if paper.get("citation") and not any(norm(ref.get("full_citation", "")) == norm(paper["citation"])
                                        for ref in references if isinstance(ref, dict)):
        warnings.append("references: add a full reference exactly matching paper.citation")

    slides = spec.get("slides", [])
    if not isinstance(slides, list):
        errors.append("slides: list required")
        slides = []
    if is_int(slide_count) and len(slides) != slide_count:
        errors.append(f"slides: expected exactly {slide_count}, found {len(slides)}")
    slide_ids, numbers, source_slides, element_ids = set(), [], [], set()
    seconds_total = 0
    for i, slide in enumerate(slides):
        path = f"slides[{i}]"
        if not isinstance(slide, dict):
            errors.append(f"{path}: object required")
            continue
        sid = slide.get("id")
        if not isinstance(sid, str) or not sid:
            errors.append(f"{path}.id: required")
        elif sid in slide_ids:
            errors.append(f"{path}.id: duplicate {sid}")
        else:
            slide_ids.add(sid)
        number = slide.get("number")
        if not is_int(number):
            errors.append(f"{path}.number: integer required")
        else:
            numbers.append(number)
        if not str(slide.get("title", "")).strip() or not str(slide.get("purpose", "")).strip():
            errors.append(f"{path}: title and purpose required")
        claim = slide.get("claim")
        if not isinstance(claim, dict) or not str(claim.get("text", "")).strip():
            errors.append(f"{path}.claim: object with text required")
        else:
            refs(claim, f"{path}.claim")
        refs(slide, path)
        layout = slide.get("layout")
        if not ((isinstance(layout, str) and layout.strip()) or is_int(layout) and layout >= 0):
            errors.append(f"{path}.layout: actual layout name or nonnegative index required")
        for box_name in ("body_box", "citation_box"):
            if box_name in slide:
                errors.extend(validate_box(slide[box_name], f"{path}.{box_name}"))
        if "source_slide" in slide:
            if not is_int(slide["source_slide"]) or slide["source_slide"] <= 0:
                errors.append(f"{path}.source_slide: positive one-based integer required")
            else:
                source_slides.append(slide["source_slide"])
        if "seconds" in slide:
            seconds = slide["seconds"]
            if not is_number(seconds) or seconds <= 0:
                errors.append(f"{path}.seconds: positive finite number required")
            else:
                seconds_total += seconds
        else:
            warnings.append(f"{path}.seconds: add rehearsal timing for this slide")
        visible = [slide.get("title", ""), claim.get("text", "") if isinstance(claim, dict) else ""]
        bullets = slide.get("bullets", [])
        if not isinstance(bullets, list):
            errors.append(f"{path}.bullets: list required")
            bullets = []
        for j, bullet in enumerate(bullets):
            bpath = f"{path}.bullets[{j}]"
            if not isinstance(bullet, dict) or not bullet.get("id") or not str(bullet.get("text", "")).strip():
                errors.append(f"{bpath}: id and text required")
                continue
            if bullet["id"] in element_ids:
                errors.append(f"{bpath}.id: duplicate element ID")
            element_ids.add(bullet["id"])
            refs(bullet, bpath)
            visible.append(bullet["text"])
        figures = slide.get("figures", [])
        if not isinstance(figures, list):
            errors.append(f"{path}.figures: list required")
            figures = []
        for j, figure in enumerate(figures):
            fpath = f"{path}.figures[{j}]"
            if not isinstance(figure, dict):
                errors.append(f"{fpath}: object required")
                continue
            if not figure.get("id"):
                errors.append(f"{fpath}.id: required")
            elif figure["id"] in element_ids:
                errors.append(f"{fpath}.id: duplicate element ID")
            else:
                element_ids.add(figure["id"])
            if not str(figure.get("asset_path", "")).strip():
                errors.append(f"{fpath}.asset_path: real source asset required")
            if figure.get("kind") not in FIGURE_KINDS:
                errors.append(f"{fpath}.kind: invalid")
            if not str(figure.get("label", "")).strip() or not str(figure.get("caption", "")).strip() or not str(figure.get("attribution", "")).strip():
                errors.append(f"{fpath}: original label, caption, and attribution required")
            refs(figure, fpath)
            locator = figure.get("paper_locator")
            if locator not in locator_ids:
                errors.append(f"{fpath}.paper_locator: precise declared locator required")
            figure_refs = figure.get("source_refs", [])
            if not isinstance(figure_refs, list) or locator not in figure_refs:
                errors.append(f"{fpath}.paper_locator: must also appear in source_refs")
            for key in ("x", "y", "width", "height"):
                value = figure.get(key)
                if (not is_number(value) or (key in {"width", "height"} and value <= 0)
                        or (key in {"x", "y"} and value < 0)):
                    errors.append(f"{fpath}.{key}: finite nonnegative position and positive size in inches required")
            crop = figure.get("crop", {})
            if not isinstance(crop, dict):
                errors.append(f"{fpath}.crop: object required")
            else:
                for side in ("left", "right", "top", "bottom"):
                    if side in crop and (not is_number(crop[side]) or not 0 <= crop[side] < 1):
                        errors.append(f"{fpath}: crop {side} must be in [0,1) as a finite number")
                if is_number(crop.get("left", 0)) and is_number(crop.get("right", 0)) and crop.get("left", 0) + crop.get("right", 0) >= 1:
                    errors.append(f"{fpath}.crop: left + right must be less than 1")
                if is_number(crop.get("top", 0)) and is_number(crop.get("bottom", 0)) and crop.get("top", 0) + crop.get("bottom", 0) >= 1:
                    errors.append(f"{fpath}.crop: top + bottom must be less than 1")
                if crop and not str(figure.get("transformation", "")).strip():
                    warnings.append(f"{fpath}.transformation: describe the crop and preserved context")
            if assets_root is not None and figure.get("asset_path"):
                asset = Path(figure["asset_path"])
                if not asset.is_absolute():
                    asset = Path(assets_root) / asset
                if not asset.is_file():
                    errors.append(f"{fpath}.asset_path: file not found: {asset}")
        citations = slide.get("citations", [])
        if not isinstance(citations, list) or not citations:
            errors.append(f"{path}.citations: nonempty faithful citation list required")
            citations = []
        for j, citation in enumerate(citations):
            cpath = f"{path}.citations[{j}]"
            if not isinstance(citation, dict) or not str(citation.get("text", "")).strip():
                errors.append(f"{cpath}: text required")
            else:
                refs(citation, cpath)
                visible.append(citation["text"])
        notes = slide.get("notes")
        if not isinstance(notes, dict) or not str(notes.get("text", "")).strip():
            errors.append(f"{path}.notes: native speaker notes text and sources required")
        else:
            refs(notes, f"{path}.notes")
            notes_norm = norm(notes["text"])
            visible_norm = norm(" ".join(visible))
            if notes_norm == visible_norm:
                warnings.append(f"{path}.notes: exactly duplicates visible text; add transitions/conditions/backup")
            elif any(notes_norm and notes_norm == norm(text) for text in visible):
                warnings.append(f"{path}.notes: duplicates one visible element; add speaking guidance instead")
            elif notes_norm and visible_norm and difflib.SequenceMatcher(None, notes_norm, visible_norm).ratio() >= 0.88:
                warnings.append(f"{path}.notes: high visible-text similarity; revise for transition/emphasis/qualification")
        limitations = slide.get("limitations", [])
        if not isinstance(limitations, list):
            errors.append(f"{path}.limitations: list required")
            limitations = []
        for j, limitation in enumerate(limitations):
            lpath = f"{path}.limitations[{j}]"
            if not isinstance(limitation, dict) or not str(limitation.get("text", "")).strip():
                errors.append(f"{lpath}: text required")
            else:
                refs(limitation, lpath)
    if numbers != list(range(1, len(slides) + 1)):
        errors.append("slides.number: must be contiguous and ordered from 1")
    if source_slides:
        if len(source_slides) != len(slides):
            errors.append("source_slide: either every slide is mapped for adaptation or none")
        if len(source_slides) != len(set(source_slides)):
            errors.append("source_slide: one-to-one mapping required; duplicates found")
    dropped = spec.get("dropped_source_slides", [])
    dropped_slides = []
    if not isinstance(dropped, list):
        errors.append("dropped_source_slides: list required")
        dropped = []
    else:
        for i, item in enumerate(dropped):
            dpath = f"dropped_source_slides[{i}]"
            if not isinstance(item, dict):
                errors.append(f"{dpath}: object with source_slide and reason required")
                continue
            value = item.get("source_slide")
            if not is_int(value) or value <= 0:
                errors.append(f"{dpath}.source_slide: positive one-based integer required")
            elif value in dropped_slides:
                errors.append(f"{dpath}.source_slide: duplicate dropped source slide {value}")
            else:
                dropped_slides.append(value)
            if not str(item.get("reason", "")).strip():
                errors.append(f"{dpath}.reason: explicit reason required for dropping a source slide")
    if dropped_slides and not source_slides:
        errors.append("dropped_source_slides: only valid when every kept slide maps source_slide for starting-deck adaptation")
    if dropped_slides:
        overlap = sorted(set(dropped_slides) & set(source_slides))
        if overlap:
            errors.append(f"dropped_source_slides: source slides {overlap} cannot also be adapted")
        if is_int(slide_count) and any(x > slide_count + len(dropped_slides)
                                       for x in list(source_slides) + dropped_slides):
            errors.append("source_slide: exceeds fixed slide count plus dropped_source_slides")
    elif is_int(slide_count) and any(x > slide_count for x in source_slides):
        errors.append("source_slide: exceeds fixed slide count")
    if isinstance(duration, (int, float)) and not isinstance(duration, bool) and math.isfinite(duration) and seconds_total > duration * 60:
        errors.append("slides.seconds: allocated time exceeds duration_minutes")
    elif seconds_total == 0:
        warnings.append("slides.seconds: add rehearsal timing for every slide")
    changes = spec.get("changes", [])
    if not isinstance(changes, list):
        errors.append("changes: list required")
    else:
        change_ids = set()
        allowed = {"claim", "evidence", "citation", "figure", "notes", "layout", "template", "export", "repair"}
        for i, change in enumerate(changes):
            path = f"changes[{i}]"
            if not isinstance(change, dict) or not change.get("id"):
                errors.append(f"{path}: object with id required")
                continue
            if change["id"] in change_ids:
                errors.append(f"{path}.id: duplicate")
            change_ids.add(change["id"])
            if change.get("kind") not in allowed:
                errors.append(f"{path}.kind: invalid")
            if not str(change.get("reason", "")).strip() or "before" not in change or "after" not in change:
                errors.append(f"{path}: before, after and reason required")
            if change.get("kind") in {"claim", "evidence", "citation", "figure", "notes"}:
                refs(change, path)
    return errors, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--assets-root", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        spec = load_json(args.spec)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"valid": False, "errors": [f"input: {exc}"], "warnings": []}, ensure_ascii=False, indent=2))
        return 2
    errors, warnings = validate(spec, args.assets_root, args.spec.parent)
    text = json.dumps({"valid": not errors, "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
