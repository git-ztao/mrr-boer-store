#!/usr/bin/env python3
"""Generate reusable synthetic paper/PPTX fixtures; never official case content."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Inches
import pptx
import PIL


def put_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate(root):
    root.mkdir(parents=True, exist_ok=True)
    source = root / "synthetic-paper.md"
    source.write_text(
        "# Synthetic proxy study\n\n"
        "This generated fixture is not scientific evidence and is not an official case.\n\n"
        "## Methods\nSynthetic process S was compared with control C under fixed condition X.\n\n"
        "## Results\nThe synthetic proxy index changed from 10 to 12 arbitrary units under condition X. "
        "No uncertainty or generalization is implied.\n\n"
        "## Limitations\nThe values exist only to test source mapping and editable slide construction.\n\n"
        "Figure S1: Synthetic bars showing control C=10 and process S=12 arbitrary units under condition X.\n",
        encoding="utf-8", newline="\n")
    figure = root / "figure-S1.png"
    image = Image.new("RGB", (800, 450), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((80, 45, 750, 380), outline=(30, 40, 60), width=3)
    draw.rectangle((210, 210, 340, 380), fill=(90, 130, 180))
    draw.rectangle((500, 170, 630, 380), fill=(180, 120, 70))
    draw.text((90, 15), "SYNTHETIC Figure S1; arbitrary units; condition X", fill=(0, 0, 0))
    draw.text((230, 190), "C=10", fill=(0, 0, 0))
    draw.text((520, 150), "S=12", fill=(0, 0, 0))
    image.save(figure)

    template = root / "synthetic-template.pptx"
    target = Presentation()
    target.slide_width = Inches(13.333333)
    target.slide_height = Inches(7.5)
    target.slide_layouts[1].name = "Synthetic Academic Content"
    target.save(template)

    starting = root / "synthetic-start.pptx"
    source_deck = Presentation(template)
    for number, title in enumerate(("Synthetic question and method", "Synthetic proxy result"), 1):
        slide = source_deck.slides.add_slide(source_deck.slide_layouts[1])
        slide.shapes.title.text = title
        slide.placeholders[1].text = ("Synthetic process S and control C under condition X"
                                      if number == 1 else "Synthetic proxy index: C=10, S=12 arbitrary units")
        slide.notes_slide.notes_text_frame.text = f"Synthetic transition and qualification for slide {number}."
        if number == 2:
            picture = slide.shapes.add_picture(str(figure), Inches(8), Inches(3), width=Inches(4))
            picture.name = "Synthetic Figure S1"
            picture._element.nvPicPr.cNvPr.set("descr", "Synthetic Figure S1; no real data")
    source_deck.save(starting)

    build_plan = {
        "template": str(template.resolve()), "min_font_pt": 16, "on_overflow": "fail",
        "allow_fallback": False,
        "slides": [
            {"layout": "Synthetic Academic Content", "title": "Synthetic process S is compared with control C",
             "body": ["Fixed synthetic condition X", "No real-world conclusion is supported"],
             "notes": "Introduce the generated comparison; do not present it as research evidence.",
             "evidence_ids": ["P1"]},
            {"layout": "Synthetic Academic Content", "title": "Synthetic proxy values are C=10 and S=12",
             "body": ["Arbitrary units under condition X"], "body_box_inches": [0.7, 1.5, 5.8, 3.8],
             "images": [{"path": str(figure.resolve()), "box_inches": [7.2, 1.5, 5.2, 3.4],
                         "name": "Evidence Figure S1", "alt_text": "Synthetic Figure S1; arbitrary units"}],
             "notes": "State the synthetic values exactly and stop at the fixture boundary.",
             "evidence_ids": ["P2", "F1"]},
        ],
    }
    put_json(root / "build-plan.json", build_plan)
    put_json(root / "edits.json", {"operations": [
        {"op": "replace_text", "slide": 1, "shape": "Title 1",
         "text": "Synthetic comparison under condition X", "reason": "Synthetic local-edit smoke test",
         "source_ids": ["P1"]},
        {"op": "set_notes", "slide": 1, "text": "Synthetic revised note with unchanged scope.",
         "reason": "Synthetic notes smoke test", "source_ids": ["P1"]},
    ]})
    put_json(root / "adapt-plan.json", {
        "default_layout": "Synthetic Academic Content", "resize_geometry": True,
        "slides": [{"slide": number, "evidence_ids": ["P1"] if number == 1 else ["P2", "F1"],
                    "placeholders": [{"shape": "Title 1", "placeholder": "title"},
                                     {"shape": "Content Placeholder 2", "placeholder": "body:1",
                                      "clear_formatting": True}],
                    "fit_text": [{"shape": "Content Placeholder 2", "max_pt": 20, "min_pt": 16,
                                  "on_overflow": "fail"}]}
                   for number in (1, 2)]
    })

    deck = {
        "case_id": "synthetic-only-not-official",
        "sources": [{"id": "S1", "path": source.name, "sha256": sha256(source), "locators": {
            "P1": {"section": "Methods", "excerpt": "Synthetic process S was compared with control C under fixed condition X."},
            "P2": {"section": "Results", "excerpt": "The synthetic proxy index changed from 10 to 12 arbitrary units under condition X."},
            "P3": {"section": "Limitations", "excerpt": "The values exist only to test source mapping and editable slide construction."},
            "F1": {"figure": "S1", "excerpt": "Figure S1: Synthetic bars showing control C=10 and process S=12 arbitrary units under condition X."},
        }}],
        "paper": {"title": "Synthetic proxy study", "citation": "Synthetic proxy study. Generated fixture only.",
                  "source_refs": ["P1"]},
        "audience": {"background": "Synthetic interface testers", "needs": "Exercise editable evidence-mapped output"},
        "duration_minutes": 3, "slide_count": 2,
        "slides": [
            {"id": "s1", "number": 1, "title": "Synthetic comparison under condition X",
             "purpose": "Define the generated comparison and scope",
             "claim": {"text": "Synthetic process S is compared with control C under fixed condition X.",
                       "source_refs": ["P1"]}, "layout": "Synthetic Academic Content", "source_refs": ["P1"],
             "body_box": {"x": 0.7, "y": 1.5, "width": 11.8, "height": 3.8},
             "bullets": [{"id": "s1-b1", "text": "The fixture supports no real-world conclusion.",
                          "source_refs": ["P3"]}], "figures": [],
             "citations": [{"text": "Synthetic proxy study, Methods and Limitations", "source_refs": ["P1", "P3"]}],
             "notes": {"text": "Transition from the generated setup to its bounded proxy values; emphasize fixture status.",
                       "source_refs": ["P1", "P3"]},
             "limitations": [{"text": "Generated interface material only.", "source_refs": ["P3"]}], "seconds": 60},
            {"id": "s2", "number": 2, "title": "Synthetic proxy values remain bounded to condition X",
             "purpose": "Exercise a source-linked picture and exact values",
             "claim": {"text": "Synthetic proxy values are C=10 and S=12 arbitrary units under condition X.",
                       "source_refs": ["P2"]}, "layout": "Synthetic Academic Content", "source_refs": ["P2"],
             "body_box": {"x": 0.7, "y": 1.5, "width": 5.7, "height": 3.8},
             "bullets": [{"id": "s2-b1", "text": "No uncertainty or broader effect is reported.",
                          "source_refs": ["P3"]}],
             "figures": [{"id": "s2-f1", "asset_path": figure.name, "kind": "schematic",
                          "label": "Synthetic Figure S1", "caption": "Generated bars for C=10 and S=12 arbitrary units",
                          "attribution": "Generated synthetic fixture; not measured data", "source_refs": ["S1", "F1"],
                          "paper_locator": "F1", "x": 7.2, "y": 1.5, "width": 4.8, "height": 2.7,
                          "crop": {}, "transformation": "Proportional contain only"}],
             "citations": [{"text": "Synthetic proxy study, Results and Figure S1", "source_refs": ["P2", "F1"]}],
             "notes": {"text": "Read C=10 and S=12 exactly, then state that the values are arbitrary and synthetic.",
                       "source_refs": ["P2", "F1", "P3"]},
             "limitations": [{"text": "No scientific inference is available.", "source_refs": ["P3"]}], "seconds": 60},
        ],
        "references": [{"id": "R1", "full_citation": "Synthetic proxy study. Generated fixture only.",
                        "source_refs": ["S1"]}], "uncertainties": [], "changes": [],
    }
    put_json(root / "deck.json", deck)
    case = {"case_id": "synthetic-only-not-official", "output_contract": {"properties": {
        "main_result": {"type": "object"}, "evidence": {"type": "array"}}}}
    put_json(root / "case.json", case)
    (root / "task.md").write_text(
        "# Synthetic interface task\n\nBuild two editable slides from the generated fixture. "
        "This is not an official task or prepared answer.\n", encoding="utf-8", newline="\n")
    put_json(root / "observation-context.json", {
        "case_id": case["case_id"], "paper_sha256": sha256(source),
        "template_sha256": sha256(template), "starting_deck_sha256": sha256(starting),
        "python_pptx": pptx.__version__, "Pillow": PIL.__version__, "purpose": "synthetic interface test"})
    return {"root": str(root), "files": len(list(root.iterdir())), "python_pptx": pptx.__version__,
            "Pillow": PIL.__version__}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(generate(args.output), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
