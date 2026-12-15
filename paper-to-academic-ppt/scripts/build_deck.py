#!/usr/bin/env python3
"""Build/adapt editable PPTX with explicit text fit and deterministic geometry."""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import sys
from pathlib import Path

from text_layout import fit_paragraphs, paragraph_height
from validate_deck import is_int, load_json, validate

EMU_PER_INCH = 914400
PT_PER_INCH = 72.0
MANAGED_PREFIXES = ("Evidence Figure ", "Caption ", "Citations ")


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def resolve_asset(spec_dir, value):
    path = Path(value)
    return path if path.is_absolute() else spec_dir / path


def all_layouts(prs):
    """Flatten layouts across every master in presentation order."""
    return [layout for master in prs.slide_masters for layout in master.slide_layouts]


def select_layout(prs, value):
    layouts = all_layouts(prs)
    if is_int(value):
        if value < 0 or value >= len(layouts):
            raise ValueError(f"layout index {value} is out of range; available: {[x.name for x in layouts]}")
        return layouts[value]
    matches = [layout for layout in layouts if layout.name == value]
    if len(matches) > 1:
        raise ValueError(f"layout name {value!r} is ambiguous; use its zero-based global index")
    if not matches:
        raise ValueError(f"layout named {value!r} not found; available: {[x.name for x in layouts]}")
    return matches[0]


def body_shape(slide):
    try:
        from pptx.enum.shapes import PP_PLACEHOLDER
        excluded = {PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.SUBTITLE,
                    PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.SLIDE_NUMBER,
                    PP_PLACEHOLDER.PICTURE, PP_PLACEHOLDER.CHART, PP_PLACEHOLDER.TABLE,
                    PP_PLACEHOLDER.MEDIA_CLIP}
        for shape in slide.placeholders:
            if shape.placeholder_format.type not in excluded and shape.has_text_frame:
                return shape
    except (ImportError, AttributeError):
        pass
    return None


def rect(left, top, width, height):
    return tuple(float(value) / EMU_PER_INCH for value in (left, top, width, height))


def overlaps(a, b, gap=0.0):
    return (a[0] < b[0] + b[2] + gap and a[0] + a[2] + gap > b[0]
            and a[1] < b[1] + b[3] + gap and a[1] + a[3] + gap > b[1])


def apply_box(shape, box, Inches):
    shape.left, shape.top = Inches(box[0]), Inches(box[1])
    shape.width, shape.height = Inches(box[2]), Inches(box[3])


def usable_points(shape):
    frame = shape.text_frame
    width = (shape.width - frame.margin_left - frame.margin_right) / 12700.0
    height = (shape.height - frame.margin_top - frame.margin_bottom) / 12700.0
    return width, height


def configure_frame(shape):
    from pptx.enum.text import MSO_AUTO_SIZE
    frame = shape.text_frame
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.NONE
    return frame


def _bullet_mode(paragraph, enabled):
    from pptx.oxml.xmlchemy import OxmlElement
    ppr = paragraph._p.get_or_add_pPr()
    for tag in ("buNone", "buChar", "buAutoNum"):
        for child in list(ppr.findall("{http://schemas.openxmlformats.org/drawingml/2006/main}" + tag)):
            ppr.remove(child)
    node = OxmlElement("a:buChar" if enabled else "a:buNone")
    if enabled:
        node.set("char", "•")
    ppr.append(node)


def set_title(shape, slide_spec, Pt):
    frame = configure_frame(shape)
    frame.clear()
    paragraph = frame.paragraphs[0]
    paragraph.text = slide_spec["title"]
    paragraph.space_after = Pt(0)
    width, height = usable_points(shape)
    size = fit_paragraphs([{"text": slide_spec["title"], "base": 28, "min": 20,
                            "bold": True, "space_after": 0}], width, height)[0]
    paragraph.font.size = Pt(size)
    paragraph.font.bold = True
    return size


def set_text(shape, slide_spec, Pt):
    frame = configure_frame(shape)
    frame.clear()
    bullets = slide_spec.get("bullets", [])
    items = [{"text": slide_spec["claim"]["text"], "base": 18, "min": 16, "bold": True, "space_after": 7}]
    items += [{"text": bullet["text"], "base": 16, "min": 14, "space_after": 5} for bullet in bullets]
    width, height = usable_points(shape)
    sizes = fit_paragraphs(items, width, height)
    claim = frame.paragraphs[0]
    claim.text = slide_spec["claim"]["text"]
    claim.font.bold = True
    claim.font.size = Pt(sizes[0])
    claim.space_after = Pt(7)
    claim.line_spacing = 1.08
    _bullet_mode(claim, False)
    for bullet, size in zip(bullets, sizes[1:]):
        paragraph = frame.add_paragraph()
        paragraph.text = bullet["text"]
        paragraph.level = 0
        paragraph.font.size = Pt(size)
        paragraph.space_after = Pt(5)
        paragraph.line_spacing = 1.08
        _bullet_mode(paragraph, True)
    return sizes


def set_single_text(shape, text, base, minimum, Pt, bold=False):
    frame = configure_frame(shape)
    frame.clear()
    paragraph = frame.paragraphs[0]
    paragraph.text = text
    paragraph.space_after = Pt(0)
    width, height = usable_points(shape)
    size = fit_paragraphs([{"text": text, "base": base, "min": minimum,
                            "bold": bold, "space_after": 0}], width, height)[0]
    paragraph.font.size = Pt(size)
    paragraph.font.bold = bold
    return size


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


def remove_managed(slide):
    for shape in list(slide.shapes):
        if shape.name.startswith(MANAGED_PREFIXES):
            element = shape._element
            element.getparent().remove(element)


def adaptation_output_positions(spec):
    """Map one-based source slide numbers to actual output order after explicit drops."""
    kept = sorted(slide["source_slide"] for slide in spec["slides"])
    return {source_slide: position for position, source_slide in enumerate(kept, 1)}


def evidence_rows(spec):
    adaptation = bool(spec["slides"]) and "source_slide" in spec["slides"][0]
    positions = adaptation_output_positions(spec) if adaptation else {}
    for slide in spec["slides"]:
        # Adaptation preserves physical source-slide order; report the actual output
        # position (after any explicitly dropped source slides), not plan authoring order.
        output_number = positions[slide["source_slide"]] if adaptation else slide["number"]
        base = [output_number, slide["id"]]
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


def _inside_canvas(box, prs, label):
    width, height = prs.slide_width / EMU_PER_INCH, prs.slide_height / EMU_PER_INCH
    if box[0] < 0 or box[1] < 0 or box[0] + box[2] > width + 1e-6 or box[1] + box[3] > height + 1e-6:
        raise ValueError(f"{label} extends outside the slide: {box}")


def caption_box_for(figure):
    """Allocate enough deterministic height for the complete caption at >=8 pt."""
    text = f'{figure["label"]}: {figure["caption"]} | {figure["attribution"]}'
    usable_width = max(1.0, figure["width"] - 0.20) * PT_PER_INCH
    content = paragraph_height(text, usable_width, 8, space_after=0)
    height = max(0.46, (content + 7.2) / PT_PER_INCH + 0.04)
    if height > 1.25:
        raise ValueError(f'caption for {figure["id"]} needs more than 1.25 inches; shorten it or widen the figure')
    return (figure["x"], figure["y"] + figure["height"] + 0.03, figure["width"], height)


def route_body(initial, figures):
    """Shrink/move the body around right/left visual columns, never through evidence."""
    box = list(initial)
    for obstacle in figures:
        if not overlaps(box, obstacle):
            continue
        right = box[0] + box[2]
        obstacle_right = obstacle[0] + obstacle[2]
        if obstacle[0] >= box[0] + box[2] * 0.40:
            right = min(right, obstacle[0] - 0.20)
            box[2] = right - box[0]
        elif obstacle_right <= box[0] + box[2] * 0.60:
            new_left = max(box[0], obstacle_right + 0.20)
            box[2] = right - new_left
            box[0] = new_left
        else:
            raise ValueError("figure intersects the central body column; set an explicit body_box or move the figure")
        if box[2] < 2.0:
            raise ValueError("figures leave less than 2 inches for body text; adjust body_box/figure geometry")
    return tuple(box)


def protected_shapes(slide, exclude, slide_width_in=0.0, slide_height_in=0.0):
    result = []
    excluded_elements = {id(shape._element) for shape in exclude}
    slide_area = slide_width_in * slide_height_in
    for shape in slide.shapes:
        if id(shape._element) in excluded_elements:
            continue
        if shape.has_text_frame and not shape.text.strip() and shape.is_placeholder:
            continue
        box = rect(shape.left, shape.top, shape.width, shape.height)
        # Full-bleed decorative backgrounds / image-only slide canvases are not
        # content obstacles: layering editable text over them is intended.
        if slide_area > 0 and not (shape.has_text_frame and shape.text.strip()):
            if box[2] * box[3] >= 0.80 * slide_area:
                continue
        result.append((shape.name, box))
    return result


def build(args):
    try:
        from pptx import Presentation
        from pptx.parts.image import Image
        from pptx.util import Inches, Pt
    except ImportError as exc:
        raise RuntimeError("python-pptx is not installed in this runtime; validators remain usable, no PPTX was fabricated") from exc
    spec = load_json(args.spec)
    errors, warnings = validate(spec, args.spec.parent, args.spec.parent)
    if errors:
        raise ValueError("invalid deck spec: " + "; ".join(errors))
    if args.starting_deck and args.template:
        raise ValueError("use either --template or --starting-deck, never both")
    source = args.starting_deck or args.template
    if source and Path(source).resolve() == Path(args.output).resolve():
        raise ValueError("output must not overwrite the template/starting deck")
    prs = Presentation(str(source)) if source else Presentation()
    adaptation = bool(args.starting_deck)
    dropped_specs = spec.get("dropped_source_slides", [])
    if not adaptation and dropped_specs:
        raise ValueError("dropped_source_slides is only valid with --starting-deck; new decks are built from the fixed slide plan")
    dropped_map = {item["source_slide"]: item["reason"] for item in dropped_specs}
    dropped_record = []
    layout_records = []
    template_removal = None
    slide_width_in, slide_height_in = prs.slide_width / EMU_PER_INCH, prs.slide_height / EMU_PER_INCH
    output_positions = {}
    if adaptation:
        total_source = len(prs.slides)
        if total_source != spec["slide_count"] + len(dropped_map):
            raise ValueError(
                f"starting deck has {total_source} slides but fixed spec requires "
                f"{spec['slide_count']} kept plus {len(dropped_map)} dropped; no silent deletion/addition")
        kept_sources = {slide.get("source_slide") for slide in spec["slides"]}
        if None in kept_sources or len(kept_sources) != len(spec["slides"]):
            raise ValueError("adaptation requires one-to-one source_slide mapping with unique positive source slides")
        overlap = sorted(kept_sources & set(dropped_map))
        if overlap:
            raise ValueError(f"source slides {overlap} cannot be both adapted and dropped")
        expected = set(range(1, total_source + 1))
        if kept_sources | set(dropped_map) != expected:
            raise ValueError("adaptation requires every source slide to be kept or explicitly dropped; "
                             f"covered={sorted(kept_sources | set(dropped_map))}, source slides=1..{total_source}")
        output_positions = adaptation_output_positions(spec)
        work = [(slide_spec, prs.slides[slide_spec["source_slide"] - 1]) for slide_spec in spec["slides"]]
    else:
        if len(prs.slides):
            if not getattr(args, "remove_template_slides", False):
                raise ValueError("template contains slides; refusing to retain/discard them silently. "
                                 "Use --starting-deck only for a true adaptation task, or pass "
                                 "--remove-template-slides with --template-slide-reason after inspecting samples")
            reason = str(getattr(args, "template_slide_reason", None) or "").strip()
            if not reason:
                raise ValueError("--remove-template-slides requires a nonempty --template-slide-reason")
            removed = len(prs.slides)
            for slide_id in list(prs.slides._sldIdLst):
                prs.part.drop_rel(slide_id.rId)
                prs.slides._sldIdLst.remove(slide_id)
            template_removal = {"removed_template_slides": removed, "reason": reason}
        work = []
        for slide_spec in spec["slides"]:
            layout = select_layout(prs, slide_spec["layout"])
            work.append((slide_spec, prs.slides.add_slide(layout)))
    for slide_spec, slide in work:
        remove_managed(slide)
        title = slide.shapes.title
        title_mode = "layout_placeholder"
        if title is None:
            title = slide.shapes.add_textbox(Inches(0.55), Inches(0.3), prs.slide_width - Inches(1.1), Inches(0.8))
            title.name = f'Evidence Title {slide_spec["id"]}'
            title_mode = "textbox_no_layout_title"
        title_size = set_title(title, slide_spec, Pt)
        shape = body_shape(slide)
        body_mode = "layout_placeholder"
        if shape is None:
            shape = slide.shapes.add_textbox(Inches(0.65), Inches(1.5), Inches(5.8), Inches(4.4))
            body_mode = "textbox_no_layout_body"
        shape.name = f'Evidence Body {slide_spec["id"]}'
        if "body_box" in slide_spec:
            box = slide_spec["body_box"]
            body_box = (box["x"], box["y"], box["width"], box["height"])
        else:
            body_box = rect(shape.left, shape.top, shape.width, shape.height)
        caption_boxes = {figure["id"]: caption_box_for(figure) for figure in slide_spec.get("figures", [])}
        figure_obstacles = []
        for figure in slide_spec.get("figures", []):
            caption_box = caption_boxes[figure["id"]]
            bottom = max(figure["y"] + figure["height"], caption_box[1] + caption_box[3])
            figure_obstacles.append((figure["x"], figure["y"], figure["width"], bottom - figure["y"]))
        body_box = route_body(body_box, figure_obstacles)
        _inside_canvas(body_box, prs, f'body for {slide_spec["id"]}')
        apply_box(shape, body_box, Inches)
        body_sizes = set_text(shape, slide_spec, Pt)
        figure_records = []
        for figure in slide_spec.get("figures", []):
            asset = resolve_asset(args.spec.parent, figure["asset_path"])
            if not asset.is_file():
                raise FileNotFoundError(f"source figure missing: {asset}")
            requested = (figure["x"], figure["y"], figure["width"], figure["height"])
            _inside_canvas(requested, prs, f'figure {figure["id"]}')
            caption_box = caption_boxes[figure["id"]]
            region = (requested[0], requested[1], requested[2], max(requested[3], caption_box[1] + caption_box[3] - requested[1]))
            collisions = [name for name, other in protected_shapes(slide, (title, shape), slide_width_in, slide_height_in) if overlaps(region, other)]
            if collisions:
                raise ValueError(f'figure {figure["id"]} overlaps slide objects {collisions}; adjust figure/body geometry')
            try:
                pixel_w, pixel_h = Image.from_file(str(asset)).size
            except Exception as exc:
                raise ValueError(f"figure {figure['id']} is not a readable image: {asset}: {exc}") from exc
            if pixel_w <= 0 or pixel_h <= 0:
                raise ValueError(f"figure {figure['id']} has invalid image dimensions")
            scale = min(figure["width"] / pixel_w, figure["height"] / pixel_h)
            actual_w, actual_h = pixel_w * scale, pixel_h * scale
            actual_x = figure["x"] + (figure["width"] - actual_w) / 2
            actual_y = figure["y"] + (figure["height"] - actual_h) / 2
            picture = slide.shapes.add_picture(str(asset), Inches(actual_x), Inches(actual_y), Inches(actual_w), Inches(actual_h))
            picture.name = f'Evidence Figure {figure["id"]}: {figure["label"]}'
            picture._element.nvPicPr.cNvPr.set("descr", f'{figure["label"]}: {figure["caption"]} | {figure["attribution"]}')
            crop = figure.get("crop", {})
            for side in ("left", "right", "top", "bottom"):
                if side in crop:
                    setattr(picture, "crop_" + side, crop[side])
            caption_box = caption_boxes[figure["id"]]
            _inside_canvas(caption_box, prs, f'caption for {figure["id"]}')
            caption = slide.shapes.add_textbox(*(Inches(value) for value in caption_box))
            caption.name = f'Caption {figure["id"]}'
            caption_text = f'{figure["label"]}: {figure["caption"]} | {figure["attribution"]}'
            caption_size = set_single_text(caption, caption_text, 9, 8, Pt)
            figure_records.append({"id": figure["id"], "requested_box": requested,
                                   "picture_box": (actual_x, actual_y, actual_w, actual_h),
                                   "caption_box": caption_box, "caption_font_pt": caption_size,
                                   "aspect_ratio_preserved_before_crop": True})
        citation_text = " | ".join(c["text"] for c in slide_spec["citations"])
        if "citation_box" in slide_spec:
            box = slide_spec["citation_box"]
            citation_box = (box["x"], box["y"], box["width"], box["height"])
        else:
            citation_box = (0.55, prs.slide_height / EMU_PER_INCH - 0.55,
                            prs.slide_width / EMU_PER_INCH - 1.1, 0.35)
        _inside_canvas(citation_box, prs, f'citations for {slide_spec["id"]}')
        if overlaps(citation_box, body_box):
            raise ValueError(f"citation box for {slide_spec['id']} overlaps the body; set citation_box/body_box")
        collisions = [name for name, other in protected_shapes(slide, (title, shape), slide_width_in, slide_height_in) if overlaps(citation_box, other)]
        if collisions:
            raise ValueError(f"citation box for {slide_spec['id']} overlaps existing/new objects {collisions}; set citation_box")
        citation = slide.shapes.add_textbox(*(Inches(value) for value in citation_box))
        citation.name = f'Citations {slide_spec["id"]}'
        citation_size = set_single_text(citation, citation_text, 9, 9, Pt)
        notes_mode = set_notes(slide, slide_spec["notes"]["text"])
        layout_records.append({"slide": slide_spec.get("source_slide") if adaptation else slide_spec["number"],
                               "output_slide": output_positions.get(slide_spec.get("source_slide")) if adaptation else slide_spec["number"],
                               "plan_slide": slide_spec["number"], "id": slide_spec["id"],
                               "source_slide": slide_spec.get("source_slide"),
                               "layout": slide.slide_layout.name, "notes_mode": notes_mode,
                               "title_mode": title_mode, "body_mode": body_mode,
                               "title_font_pt": title_size, "body_fonts_pt": body_sizes,
                               "body_box": body_box, "citation_box": citation_box,
                               "citation_font_pt": citation_size, "figures": figure_records})
    if adaptation and dropped_map:
        slide_ids = list(prs.slides._sldIdLst)
        for source_number in sorted(dropped_map):
            slide_id = slide_ids[source_number - 1]
            prs.part.drop_rel(slide_id.rId)
            prs.slides._sldIdLst.remove(slide_id)
        dropped_record = [{"source_slide": number, "reason": dropped_map[number]} for number in sorted(dropped_map)]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(args.output))
    evidence = args.evidence or args.output.with_suffix(".evidence.csv")
    evidence.parent.mkdir(parents=True, exist_ok=True)
    with evidence.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["slide_number", "slide_id", "element_type", "element_id", "text_or_asset", "source_refs", "paper_locator", "transformation"])
        writer.writerows(evidence_rows(spec))
    report = {"status": "built", "output": str(args.output), "evidence": str(evidence),
              "python_pptx_version": importlib.metadata.version("python-pptx"),
              "source_mode": "starting_deck" if adaptation else "template" if args.template else "default",
              "source_sha256": sha256(source) if source else None,
              "template_slides_removed": template_removal,
              "dropped_source_slides": dropped_record,
              "output_sha256": sha256(args.output), "slides": layout_records, "warnings": warnings,
              "rendered": False, "scientific_correctness": "not_certified_by_builder",
              "visual_quality": "requires_actual_renderer_and_inspection"}
    if args.build_report:
        args.build_report.parent.mkdir(parents=True, exist_ok=True)
        args.build_report.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--template", type=Path)
    source.add_argument("--starting-deck", type=Path)
    parser.add_argument("--remove-template-slides", action="store_true",
                        help="Explicitly drop inspected template sample slides before building a new deck.")
    parser.add_argument("--template-slide-reason", help="Required reason when removing template sample slides.")
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--build-report", type=Path)
    args = parser.parse_args(argv)
    try:
        report = build(args)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
