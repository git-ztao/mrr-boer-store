#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pdf_parse.py — 科研 PDF 版面解析（多栏顺序 / 章节层级 / 表格结构 / 公式候选）。

聚焦「提得全、排得对、拆得清、核得回」四项，不解释图表与公式的科学含义。
只依赖标准库；可选使用 PyMuPDF / pdfplumber / pdftotext，缺失时优雅降级为纯文本解析。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

HEADING_PATTERNS = [
    (re.compile(r"^\s*(\d+(?:\.\d+){0,3})[\s、.]+(\S.{0,80})$"), "decimal"),
    (re.compile(r"^\s*第[一二三四五六七八九十百]+[章节篇]\s*(.{0,80})$"), "chinese"),
    (re.compile(r"^\s*(Abstract|摘要|Introduction|Methods?|Results?|Discussion|Conclusion|References|致谢|附录)\b\s*(.{0,60})$", re.I), "named"),
    (re.compile(r"^\s*[A-Z][A-Z\s\-]{5,}$"), "upper"),
]
GREEK = "αβγδεζηθικλμνξοπρστυφχψωΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ"
MATH_HINT = re.compile(r"(=|\\sum|\\int|\\frac|\^|_|\+|≤|≥|≠|≈|±|√|∑|∫)")
CITE_HINT = re.compile(r"\[\s*\d+(?:\s*[,;-]\s*\d+)*\s*\]|\(\d{4}\)")


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def _read_text_file(path: Path) -> List[Dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    pages = []
    for i, part in enumerate(text.split("\f"), start=1):
        pages.append({"page": i, "lines": [ln for ln in part.splitlines()]})
    return pages


def _try_fitz(path: Path) -> List[Dict[str, Any]] | None:
    try:
        import fitz  # type: ignore
    except ImportError:
        return None
    try:
        doc = fitz.open(str(path))
    except Exception:
        return None
    pages = []
    for i, page in enumerate(doc, start=1):
        blocks = []
        for b in page.get_text("blocks"):
            x0, y0, x1, y1, txt, _bno, _bty = b[:7]
            for ln in str(txt).splitlines():
                blocks.append({"text": ln, "bbox": [float(x0), float(y0), float(x1), float(y1)]})
        pages.append({"page": i, "blocks": blocks, "width": float(page.rect.width), "height": float(page.rect.height)})
    doc.close()
    return pages or None


def _try_pdftotext_layout(path: Path) -> List[Dict[str, Any]] | None:
    exe = shutil.which("pdftotext")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "-layout", str(path), "-"], capture_output=True, text=True, timeout=60)
        if out.returncode != 0:
            return None
        pages = []
        for i, part in enumerate(out.stdout.split("\f"), start=1):
            blocks = []
            for ln in part.splitlines():
                lead = len(ln) - len(ln.lstrip(" "))
                blocks.append({"text": ln.strip(), "bbox": [float(lead * 5), 0.0, float(len(ln) * 5), 0.0]})
            pages.append({"page": i, "blocks": blocks, "width": 600.0, "height": 800.0})
        return pages or None
    except (OSError, subprocess.SubprocessError):
        return None


def normalise_input(payload: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """把多种输入形态归一为 pages[].blocks[]。返回 (pages, warnings)。"""
    notes: List[str] = []
    if "pages" in payload and isinstance(payload["pages"], list):
        pages = []
        for i, pg in enumerate(payload["pages"], start=1):
            if isinstance(pg, str):
                pages.append({"page": i, "blocks": [{"text": ln, "bbox": None} for ln in pg.splitlines()]})
            elif isinstance(pg, dict):
                blocks = pg.get("blocks")
                if blocks is None:
                    blocks = [{"text": ln, "bbox": None} for ln in str(pg.get("text", "")).splitlines()]
                pages.append({
                    "page": int(pg.get("page", i)),
                    "blocks": [{"text": str(b.get("text", "")), "bbox": b.get("bbox")} if isinstance(b, dict)
                               else {"text": str(b), "bbox": None} for b in blocks],
                    "width": float(pg.get("width", 600.0)),
                    "height": float(pg.get("height", 800.0)),
                })
        return pages, notes

    if payload.get("text"):
        return [{"page": 1, "blocks": [{"text": ln, "bbox": None} for ln in str(payload["text"]).splitlines()],
                 "width": 600.0, "height": 800.0}], notes

    for key in ("pdf_path", "text_file", "file", "material_path"):
        fp = payload.get(key)
        if fp:
            p = Path(fp)
            if not p.is_file():
                notes.append(f"文件不存在: {p}")
                continue
            if p.suffix.lower() == ".pdf":
                for extractor in (_try_fitz, _try_pdftotext_layout):
                    pages = extractor(p)
                    if pages:
                        notes.append(f"使用 {extractor.__name__} 提取")
                        return pages, notes
                notes.append("PDF 提取器均不可用，未能解析 PDF，请提供已提取文本")
                return [], notes
            return _read_text_file(p), notes
    return [], notes + ["未发现可用输入（pages/text/pdf_path/text_file/material_path）"]


def detect_repeating_lines(pages: List[Dict[str, Any]]) -> Dict[str, str]:
    """跨页高频且靠近页首/页尾的短行判为页眉页脚；按文本哈希归类。"""
    counts: Dict[Tuple[str, str], int] = {}
    total = len(pages)
    out: Dict[str, str] = {}
    if total >= 2:
        for pg in pages:
            blocks = pg.get("blocks", [])
            h = pg.get("height", 800.0)
            height = h if h > 0 else 800.0
            for idx, b in enumerate(blocks):
                txt = b.get("text", "").strip()
                if not txt or len(txt) > 90:
                    continue
                y = (b.get("bbox") or [0, idx * 14, 0, 0])[1]
                pos = "head" if y < height * 0.12 else "tail" if y > height * 0.88 else None
                if pos is None:
                    continue
                key = (pos, re.sub(r"\d+", "#", txt))
                counts[key] = counts.get(key, 0) + 1
        for (pos, norm), cnt in counts.items():
            if cnt / total >= 0.6:
                out[norm] = pos
    # 单页兜底：明确的版权行 / 页码行在页首页尾也可判为页眉页脚
    if total < 2:
        for pg in pages:
            h = pg.get("height", 800.0) or 800.0
            for b in pg.get("blocks", []):
                txt = str(b.get("text", "")).strip()
                y = (b.get("bbox") or [0, 0, 0, 0])[1]
                if not txt or len(txt) > 90:
                    continue
                pos = "head" if y < h * 0.12 else "tail" if y > h * 0.88 else None
                if pos and re.match(r"^(©|\(c\)|copyright|page\s*\d+|\d+\s*/\s*\d+|第\s*\d+\s*页)", txt, re.I):
                    out[re.sub(r"\d+", "#", txt)] = pos
    return out


def reading_order(blocks: List[Dict[str, Any]], width: float) -> List[Dict[str, Any]]:
    """双栏启发式：先定位跨栏块作为分隔带，带内先左栏后右栏。"""
    usable = [b for b in blocks if b.get("bbox") and b["text"].strip()]
    if len(usable) < 6:
        return list(blocks)
    mid = width / 2.0
    has_left = any((b["bbox"][2] <= mid * 1.08) for b in usable)
    has_right = any((b["bbox"][0] >= mid * 0.92) for b in usable)
    if not (has_left and has_right):
        return sorted(blocks, key=lambda b: ((b.get("bbox") or [0, 0, 0, 0])[1], (b.get("bbox") or [0, 0, 0, 0])[0]))

    full = [b for b in usable if b["bbox"][0] < mid * 0.8 and b["bbox"][2] > mid * 1.2]
    if not full:
        full = [b for b in usable if abs((b["bbox"][0] + b["bbox"][2]) / 2 - mid) < width * 0.06]
    boundaries = sorted([b["bbox"][1] for b in full])
    bands: List[List[Dict[str, Any]]] = [[] for _ in range(len(boundaries) + 1)]
    for b in usable:
        if b in full:
            continue
        y = b["bbox"][1]
        k = sum(1 for by in boundaries if y > by)
        bands[k].append(b)

    ordered: List[Dict[str, Any]] = []
    for k, band in enumerate(bands):
        left = sorted([b for b in band if (b["bbox"][0] + b["bbox"][2]) / 2 <= mid], key=lambda b: b["bbox"][1])
        right = sorted([b for b in band if (b["bbox"][0] + b["bbox"][2]) / 2 > mid], key=lambda b: b["bbox"][1])
        ordered.extend(left)
        ordered.extend(right)
        if k < len(boundaries):
            ordered.extend([b for b in full if abs(b["bbox"][1] - boundaries[k]) < 1e-6])
    # 无坐标块（如图片题注占位）追加到末尾并记录不确定性
    ordered.extend([b for b in blocks if b not in usable])
    return ordered


def classify_block(text: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    stripped = text.strip()
    level = None
    for pat, kind in HEADING_PATTERNS:
        m = pat.match(stripped)
        if m:
            level = 1 if kind in ("named", "upper") else min(4, len(m.group(1).split(".")) + 1) if kind == "decimal" else 1
            return {"type": "heading", "level": level, "text": stripped, "heading_pattern": kind}
    if re.match(r"^\s*(Table|Fig(?:ure)?\.?)\s*\d+", stripped, re.I):
        return {"type": "caption", "text": stripped}
    if re.match(r"^\s*\[\s*\d+\s*\]", stripped) or re.match(r"^\s*\d+\.\s", stripped):
        if len(stripped) < 400 and CITE_HINT.search(stripped):
            return {"type": "reference", "text": stripped}
    if stripped.count("|") >= 2 or re.match(r"^[\s\S]{0,80}\s{2,}[\s\S]{0,80}\s{2,}", stripped):
        return {"type": "table_candidate", "text": stripped}
    if MATH_HINT.search(stripped) and (
        any(g in stripped for g in GREEK)
        or re.search(r"\w+\s*=\s*[\w\(]", stripped)
        or re.search(r"[\^_]\s*\d", stripped)
    ):
        return {"type": "formula_candidate", "text": stripped}
    if CITE_HINT.search(stripped) and len(stripped) > 40:
        return {"type": "body_with_citation", "text": stripped}
    return {"type": "body", "text": stripped}


def parse_table(lines: List[str]) -> Dict[str, Any]:
    rows = []
    for ln in lines:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")] if "|" in ln else re.split(r"\s{2,}", ln.strip())
        rows.append(cells)
    width = max((len(r) for r in rows), default=0)
    rows = [r + [""] * (width - len(r)) for r in rows]
    sep = "| " + " | ".join(["---"] * width) + " |"
    md = ["| " + " | ".join(rows[0]) + " |", sep] if rows else []
    md += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return {"type": "table", "row_count": len(rows), "col_count": width,
            "cells": rows, "markdown": "\n".join(md)}


def parse(payload: Dict[str, Any], cfg: Dict[str, Any]) -> Dict[str, Any]:
    pages, notes = normalise_input(payload)
    repeats = detect_repeating_lines(pages)
    blocks: List[Dict[str, Any]] = []
    tables: List[Dict[str, Any]] = []
    headings: List[Dict[str, Any]] = []
    formulas: List[Dict[str, Any]] = []
    uncertain: List[str] = []
    all_chars = 0
    kept_chars = 0

    for pg in pages:
        pno = pg["page"]
        width = pg.get("width", 600.0)
        ordered = reading_order(pg.get("blocks", []), width)
        tbl_buf: List[int] = []
        for idx, b in enumerate(ordered):
            text = str(b.get("text", ""))
            if not text.strip():
                continue
            all_chars += len(text.strip())
            norm = re.sub(r"\d+", "#", text.strip())
            if norm in repeats:
                kept_chars += len(text.strip())
                blocks.append({"block_id": f"p{pno}-b{idx:03d}", "page": pno, "order": idx,
                               "type": "header_footer", "position": repeats[norm], "text": text.strip(),
                               "bbox": b.get("bbox"), "text_sha256": _sha(text.strip()), "in_body": False})
                continue
            info = classify_block(text, cfg)
            bid = f"p{pno}-b{idx:03d}"
            block = {"block_id": bid, "page": pno, "order": idx, "bbox": b.get("bbox"),
                     "text_sha256": _sha(text.strip()), "in_body": True,
                     "quote": text.strip()[:500], **info}
            blocks.append(block)
            kept_chars += len(text.strip())
            if info["type"] == "heading":
                headings.append({"block_id": bid, "page": pno, "level": info["level"], "text": info["text"]})
            if info["type"] == "formula_candidate":
                num = re.findall(r"\(\s*(\d+)\s*\)\s*$", text.strip())
                formulas.append({"block_id": bid, "page": pno, "raw": text.strip(),
                                 "number": num[0] if num else None,
                                 "note": "按结构元素记录，未解释科学含义"})
            if info["type"] == "table_candidate":
                tbl_buf.append(len(blocks) - 1)
            elif tbl_buf:
                rows = [blocks[i]["text"] for i in tbl_buf]
                tbl = parse_table(rows)
                tbl.update({"page": pno, "block_ids": [blocks[i]["block_id"] for i in tbl_buf]})
                tables.append(tbl)
                for i in tbl_buf:
                    blocks[i]["type"] = "table_row"
                    blocks[i]["table_index"] = len(tables) - 1
                tbl_buf = []
        if tbl_buf:
            rows = [blocks[i]["text"] for i in tbl_buf]
            tbl = parse_table(rows)
            tbl.update({"page": pno, "block_ids": [blocks[i]["block_id"] for i in tbl_buf]})
            tables.append(tbl)
            for i in tbl_buf:
                blocks[i]["type"] = "table_row"
                blocks[i]["table_index"] = len(tables) - 1

    coverage = round(kept_chars / all_chars, 4) if all_chars else 0.0
    if coverage < 0.98:
        uncertain.append(f"字符覆盖率 {coverage:.2%}，存在未纳入块的文本，需人工核对")
    if not pages:
        uncertain.extend(notes)

    body = "\n".join(b["text"] for b in blocks if b.get("in_body"))
    return {
        "pages": len(pages),
        "blocks": blocks,
        "headings": headings,
        "tables": tables,
        "formula_candidates": formulas,
        "body_text": body,
        "verification": {
            "char_coverage": coverage,
            "header_footer_excluded": sum(1 for b in blocks if not b.get("in_body")),
            "every_block_has_anchor": all("page" in b and "block_id" in b for b in blocks),
            "every_table_has_cell_grid": all("cells" in t for t in tables),
            "notes": notes,
        },
        "uncertainty": uncertain,
    }


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="科研 PDF 版面解析")
    ap.add_argument("--input", required=True, help="输入 JSON：pages/text/pdf_path 等")
    ap.add_argument("--out", required=True, help="输出 JSON 路径")
    ap.add_argument("--config", default=None, help="可选配置 JSON")
    args = ap.parse_args(argv)
    try:
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        cfg: Dict[str, Any] = {}
        if args.config:
            cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
        result = parse(payload, cfg)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"out": str(out), "pages": result["pages"], "blocks": len(result["blocks"]),
                          "coverage": result["verification"]["char_coverage"]}, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
