#!/usr/bin/env python3
"""Build/adapt an editable PPTX from a validated deck spec using python-pptx."""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import sys
from pathlib import Path

from validate_deck import is_int, validate


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def resolve_asset(spec_dir, value):
    path = Path(value)
    return path if path.is_absolute() else spec_dir / path


def select_layout(prs, value):
    if is_int(value):
        if value >= len(prs.slide_layouts):
            raise ValueError(f"layout index {value} is out of range")
        return prs.slide_layouts[value]
    for layout in prs.slide_layouts:
        if layout.name == value:
            return layout
    raise ValueError(f"layout named {value!r} not found; available: {[x.name for x in prs.slide_layouts]}")


def body_shape(slide):
    try:
        from pptx.enum.shapes import PP_PLACEHOLDER
        excluded = {PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.SUBTITLE,
                    PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.SLIDE_NUMBER}
        for shape in slide.placeholders:
            if shape.placeholder_format.type not in excluded and shape.has_text_frame:
                return shape
    except (ImportError, AttributeError):
        pass
    return None


def set_text(shape, slide_spec, Inches, Pt):
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    claim = frame.paragraphs[0]
    claim.text = slide_spec["claim"]["text"]
    claim.font.bold = True
    claim.font.size = Pt(18)
    for bullet in slide_spec.get("bullets", []):
        paragraph = frame.add_paragraph()
        paragraph.text = bullet["text"]
        paragraph.level = 0
        paragraph.font.size = Pt(16)
    return frame


def set_notes(slide, text):
    notes = slide.notes_slide
    frame = getattr(notes, "notes_text_frame", None)
    if frame is not None:
        frame.text = text
        return "notes_text_frame"
    for shape in notes.placeholders:
        if shape.has_text_frame and "body" in str(shape.placeholder_format.type).lower():
            shape.text_frame.text = text
            return "notes_body_placeholder"
    raise ValueError("native notes body is unavailable in this python-pptx/runtime")


def evidence_rows(spec):
    for slide in spec["slides"]:
        base = [slide["number"], slide["id"]]
        claim = slide["claim"]
        yield base + ["claim", slide["id"] + ":claim", claim["text"], ";".join(claim["source_refs"]), "", ""]
        for bullet in slide.get("bullets", []):
            yield base + ["bullet", bullet["id"], bullet["text"], ";".join(bullet["source_refs"]), "", ""]
        for figure in slide.get("figures", []):
            yield base + ["figure", figure["id"], figure["asset_path"], ";".join(figure["source_refs"]), figure.get("paper_locator", ""), figure.get("transformation", figure.get("crop", ""))]
        for j, citation in enumerate(slide.get("citations", []), 1):
            yield base + ["citation", f'{slide["id"]}:citation:{j}', citation["text"], ";".join(citation["source_refs"]), "", ""]
        for j, limitation in enumerate(slide.get("limitations", []), 1):
            yield base + ["limitation", f'{slide["id"]}:limitation:{j}', limitation["text"], ";".join(limitation["source_refs"]), "", ""]
        notes = slide["notes"]
        yield base + ["notes", slide["id"] + ":notes", notes["text"], ";".join(notes["source_refs"]), "", ""]


def build(args):
    try:
        from pptx import Presentation
        from pptx.util import Inches, Pt
    except ImportError as exc:
        raise RuntimeError("python-pptx is not installed in this runtime; validators remain usable, no PPTX was fabricated") from exc
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    errors, warnings = validate(spec, args.spec.parent, args.spec.parent)
    if errors:
        raise ValueError("invalid deck spec: " + "; ".join(errors))
    if args.template and args.starting_deck:
        raise ValueError("use either --template or --starting-deck, never both")
    source = args.starting_deck or args.template
    prs = Presentation(str(source)) if source else Presentation()
    adaptation = bool(args.starting_deck)
    layout_records = []
    if adaptation:
        if len(prs.slides) != spec["slide_count"]:
            raise ValueError(f"starting deck has {len(prs.slides)} slides but fixed spec requires {spec['slide_count']}; no silent deletion/addition")
        expected = set(range(1, len(prs.slides) + 1))
        actual = {slide.get("source_slide") for slide in spec["slides"]}
        if actual != expected:
            raise ValueError("adaptation requires one-to-one source_slide mapping covering every source slide")
        work = [(slide_spec, prs.slides[slide_spec["source_slide"] - 1]) for slide_spec in spec["slides"]]
    else:
        if len(prs.slides):
            raise ValueError("template contains slides; refusing to retain/discard them silently. Use --starting-deck only for a true adaptation task")
        work = []
        for slide_spec in spec["slides"]:
            layout = select_layout(prs, slide_spec["layout"])
            work.append((slide_spec, prs.slides.add_slide(layout)))
    for slide_spec, slide in work:
        title = slide.shapes.title
        if title is None:
            title = slide.shapes.add_textbox(Inches(0.55), Inches(0.3), prs.slide_width - Inches(1.1), Inches(0.8))
        title.text_frame.text = slide_spec["title"]
        title.text_frame.word_wrap = True
        shape = body_shape(slide)
        if shape is None:
            shape = slide.shapes.add_textbox(Inches(0.65), Inches(1.5), Inches(5.8), Inches(4.4))
        if "body_box" in slide_spec:
            box = slide_spec["body_box"]
            shape.left, shape.top = Inches(box["x"]), Inches(box["y"])
            shape.width, shape.height = Inches(box["width"]), Inches(box["height"])
        set_text(shape, slide_spec, Inches, Pt)
        for figure in slide_spec.get("figures", []):
            asset = resolve_asset(args.spec.parent, figure["asset_path"])
            if not asset.is_file():
                raise FileNotFoundError(f"source figure missing: {asset}")
            picture = slide.shapes.add_picture(str(asset), Inches(figure["x"]), Inches(figure["y"]), Inches(figure["width"]), Inches(figure["height"]))
            picture.name = f'Evidence {figure["id"]}: {figure["label"]}'
            crop = figure.get("crop", {})
            if isinstance(crop, dict):
                for side in ("left", "right", "top", "bottom"):
                    if side in crop:
                        value = crop[side]
                        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < 1:
                            raise ValueError(f"figure {figure['id']} crop {side} must be in [0,1)")
                        setattr(picture, "crop_" + side, value)
            caption = slide.shapes.add_textbox(Inches(figure["x"]), Inches(figure["y"] + figure["height"] + 0.03), Inches(figure["width"]), Inches(0.42))
            caption.name = f'Caption {figure["id"]}'
            caption.text_frame.text = f'{figure["label"]}: {figure["caption"]} | {figure["attribution"]}'
            for paragraph in caption.text_frame.paragraphs:
                paragraph.font.size = Pt(8)
        citation_text = " | ".join(c["text"] for c in slide_spec["citations"])
        box = slide.shapes.add_textbox(Inches(0.55), prs.slide_height - Inches(0.55), prs.slide_width - Inches(1.1), Inches(0.35))
        box.name = f'Citations {slide_spec["id"]}'
        box.text_frame.text = citation_text
        for paragraph in box.text_frame.paragraphs:
            paragraph.font.size = Pt(9)
        notes_mode = set_notes(slide, slide_spec["notes"]["text"])
        layout_records.append({"slide": slide_spec["number"], "id": slide_spec["id"],
                               "source_slide": slide_spec.get("source_slide"),
                               "layout": slide.slide_layout.name, "notes_mode": notes_mode})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(args.output))
    evidence = args.evidence or args.output.with_suffix(".evidence.csv")
    with evidence.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["slide_number", "slide_id", "element_type", "element_id", "text_or_asset", "source_refs", "paper_locator", "transformation"])
        writer.writerows(evidence_rows(spec))
    report = {"status": "built", "output": str(args.output), "evidence": str(evidence),
              "python_pptx_version": importlib.metadata.version("python-pptx"),
              "source_mode": "starting_deck" if adaptation else "template" if args.template else "default",
              "source_sha256": sha256(source) if source else None,
              "output_sha256": sha256(args.output), "slides": layout_records, "warnings": warnings,
              "rendered": False, "scientific_correctness": "not_certified_by_builder"}
    if args.build_report:
        args.build_report.parent.mkdir(parents=True, exist_ok=True)
        args.build_report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--template", type=Path)
    source.add_argument("--starting-deck", type=Path)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--build-report", type=Path)
    args = parser.parse_args(argv)
    try:
        report = build(args)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
