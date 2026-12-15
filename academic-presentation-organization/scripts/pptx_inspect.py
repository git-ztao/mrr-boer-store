#!/usr/bin/env python3
"""Inspect an existing PPTX template or starting deck without modifying it.

Reports slide size, master/layout names, placeholders, slide shapes with stable IDs,
geometry, text, media/chart/table presence, and notes. Uses only python-pptx.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
from pathlib import Path

try:
    from pptx import Presentation
    from pptx.util import Emu
except Exception as exc:  # pragma: no cover - dependency is part of the PPT skills
    Presentation = None
    Emu = None
    IMPORT_ERROR = str(exc)
else:
    IMPORT_ERROR = None


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def inches(value) -> float | None:
    if value is None:
        return None
    try:
        return round(float(Emu(int(value)).inches), 4)
    except Exception:
        return None


def enum_name(value) -> str | None:
    if value is None:
        return None
    return getattr(value, "name", None) or str(value).rsplit(".", 1)[-1]


def box(shape) -> dict:
    return {"left_in": inches(getattr(shape, "left", None)), "top_in": inches(getattr(shape, "top", None)),
            "width_in": inches(getattr(shape, "width", None)), "height_in": inches(getattr(shape, "height", None))}


def safe_text(text: str | None, limit: int = 400) -> str | None:
    if text is None:
        return None
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def placeholder_info(shape) -> dict | None:
    try:
        if not shape.is_placeholder:
            return None
        fmt = shape.placeholder_format
        return {"idx": getattr(fmt, "idx", None), "type": enum_name(getattr(fmt, "type", None)),
                "name": getattr(fmt, "name", None) or getattr(shape, "name", None)}
    except Exception:
        return None


def alt_text(shape) -> str | None:
    try:
        element = getattr(shape, "_element", None)
        if element is None:
            return None
        for node in element.iter():
            if str(getattr(node, "tag", "")).rsplit("}", 1)[-1] == "cNvPr":
                value = node.get("descr")
                return safe_text(value, 300) if value else None
    except Exception:
        return None
    return None


def shape_record(shape, depth: int = 0) -> dict:
    record = {"id": getattr(shape, "shape_id", None), "name": getattr(shape, "name", None),
              "type": enum_name(getattr(shape, "shape_type", None)), "box": box(shape)}
    description = alt_text(shape)
    if description:
        record["alt_text"] = description
    ph = placeholder_info(shape)
    if ph:
        record["placeholder"] = ph
    if getattr(shape, "has_text_frame", False):
        text = getattr(shape.text_frame, "text", "")
        if text:
            record["text"] = safe_text(text)
            record["paragraphs"] = len(shape.text_frame.paragraphs)
    if getattr(shape, "has_table", False):
        record["table"] = {"rows": len(shape.table.rows), "columns": len(shape.table.columns)}
        cells = []
        for row in shape.table.rows:
            cells.append([safe_text(cell.text, 160) or "" for cell in row.cells])
        record["table"]["cells_preview"] = cells[:4]
    if getattr(shape, "has_chart", False):
        try:
            chart = shape.chart
            record["chart"] = {"type": enum_name(getattr(chart, "chart_type", None)),
                               "has_legend": bool(chart.has_legend)}
        except Exception:
            record["chart"] = {"present": True}
    if getattr(shape, "shape_type", None) is not None and enum_name(shape.shape_type) == "PICTURE":
        try:
            record["picture"] = {"ext": shape.image.ext, "pixel_size": list(shape.image.size)}
        except Exception:
            record["picture"] = {"present": True}
    if hasattr(shape, "shapes"):
        try:
            children = list(shape.shapes)
            record["group_child_count"] = len(children)
            if depth < 3:
                record["children"] = [shape_record(child, depth + 1) for child in children]
        except Exception:
            pass
    return record


def inspect_layouts(prs) -> list[dict]:
    masters = []
    global_index = 0
    for master_index, master in enumerate(prs.slide_masters):
        layouts = []
        for layout_index, layout in enumerate(master.slide_layouts):
            placeholders = []
            for shape in layout.placeholders:
                item = {"idx": getattr(shape.placeholder_format, "idx", None),
                        "type": enum_name(getattr(shape.placeholder_format, "type", None)),
                        "name": shape.name, **box(shape)}
                placeholders.append(item)
            layouts.append({"index": layout_index, "global_index": global_index,
                            "name": layout.name,
                            "part": str(getattr(layout.part, "partname", "")),
                            "placeholders": placeholders,
                            "shape_count": len(layout.shapes)})
            global_index += 1
        masters.append({"index": master_index,
                        "part": str(getattr(master.part, "partname", "")),
                        "layout_count": len(layouts), "layouts": layouts})
    return masters


def inspect_presentation(path: Path) -> dict:
    if Presentation is None:
        raise RuntimeError("python-pptx is not importable: " + str(IMPORT_ERROR))
    if not path.is_file():
        raise FileNotFoundError(f"PPTX file does not exist: {path}")
    prs = Presentation(str(path))
    layout_lookup = {}
    for master in inspect_layouts(prs):
        for layout in master["layouts"]:
            layout_lookup[layout["part"].lstrip("/")] = {
                "master_index": master["index"], "layout_index": layout["index"],
                "global_index": layout["global_index"]}
    slides = []
    for index, slide in enumerate(prs.slides, 1):
        shapes = [shape_record(shape) for shape in slide.shapes]
        notes_present = False
        notes_preview = None
        try:
            if slide.has_notes_slide:
                notes_text = slide.notes_slide.notes_text_frame.text
                notes_present = bool(notes_text.strip())
                notes_preview = safe_text(notes_text, 300)
        except Exception:
            pass
        layout_part = str(getattr(slide.slide_layout.part, "partname", ""))
        record = {"index": index, "layout_name": slide.slide_layout.name,
                  "layout_part": layout_part,
                  "master_part": str(getattr(slide.slide_layout.slide_master.part, "partname", "")),
                  "shape_count": len(shapes), "shapes": shapes,
                  "has_notes": notes_present, "notes_preview": notes_preview}
        record.update(layout_lookup.get(layout_part.lstrip("/"), {}))
        slides.append(record)
    return {
        "schema_version": "1.1", "status": "ok",
        "source": {"path": str(path), "sha256": sha256(path), "bytes": path.stat().st_size},
        "slide_size": {"width_in": inches(prs.slide_width), "height_in": inches(prs.slide_height),
                       "aspect_ratio": round(prs.slide_width / prs.slide_height, 6) if prs.slide_height else None},
        "slide_count": len(slides), "layout_catalog": inspect_layouts(prs), "slides": slides,
        "guidance": [
            "For build/adapt, select layouts by exact unique name or zero-based global_index (masters in presentation order).",
            "For edit/adapt selectors, use shape id first and shape name when unique; IDs are stable within the file. Group children are listed recursively up to depth 3 when supported by the engine.",
            "For adapt, match source title/body/picture roles to target placeholder types/idx and geometry rather than names alone.",
            "This inventory is structural and does not certify text fit, rendered similarity, or scientific content.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx", type=Path)
    parser.add_argument("--json", type=Path, dest="json_path", help="optional JSON inventory output")
    parser.add_argument("--slides", help="optional 1-based comma-separated slide indices to print in detail")
    parser.add_argument("--full", action="store_true", help="include placeholder types in the stdout layout summary")
    args = parser.parse_args(argv)
    report = None
    try:
        report = inspect_presentation(args.pptx)
        if args.slides:
            selected = {int(value.strip()) for value in args.slides.split(",") if value.strip()}
            report["slides"] = [slide for slide in report["slides"] if slide["index"] in selected]
            report["selected_slides"] = sorted(selected)
        if args.json_path:
            atomic_json(args.json_path, report)
        summary = {key: report[key] for key in ("schema_version", "status", "source", "slide_size", "slide_count")}
        layout_summary = []
        for master in report["layout_catalog"]:
            for layout in master["layouts"]:
                item = {"master_index": master["index"], "index": layout["index"],
                        "global_index": layout["global_index"], "name": layout["name"],
                        "placeholder_count": len(layout["placeholders"])}
                if args.full:
                    item["placeholders"] = [{"idx": p.get("idx"), "type": p.get("type"),
                                             "name": p.get("name")} for p in layout["placeholders"]]
                layout_summary.append(item)
        summary["layouts"] = layout_summary
        summary["slides"] = [{k: slide.get(k) for k in
                              ("index", "layout_name", "layout_index", "global_index", "shape_count", "has_notes")}
                             for slide in report["slides"]]
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        if args.json_path:
            try:
                atomic_json(args.json_path, {"status": "failed", "error": str(exc)})
            except OSError:
                pass
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
