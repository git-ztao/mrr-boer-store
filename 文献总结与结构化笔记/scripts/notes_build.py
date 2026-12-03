#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""notes_build.py — 文献总结与结构化笔记构建（对得上 / 留得住 / 找得回 / 用得上）。

把带 kind 与 anchor 的章节笔记整理为：论文卡片（研究问题/数据/方法条件/主要发现/局限，逐项带锚点）、
知识点（概念/变量/方法/结论，含检索别名）、可回查的笔记清单，以及机器可判定与需人工确认分开的核验结果。

只依赖 Python 3 标准库。不改写笔记内容，不补造锚点、别名或论文元数据；无法判断项写入 uncertainty。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

FALLBACK_RULES: Dict[str, Any] = {
    "version": "1.0",
    "paper_card_fields": [
        {"key": "research_question", "label": "研究问题", "kinds": ["research_question", "question", "objective", "aim", "problem"]},
        {"key": "data", "label": "数据", "kinds": ["data", "dataset", "corpus", "sample", "material", "measurement"]},
        {"key": "method_conditions", "label": "方法条件", "kinds": ["method", "condition", "assumption", "setting", "precondition", "premise", "protocol", "parameter"]},
        {"key": "main_findings", "label": "主要发现", "kinds": ["finding", "result", "conclusion", "contribution", "effect"]},
        {"key": "limitations", "label": "局限", "kinds": ["limitation", "caveat", "future_work", "constraint", "boundary"]},
    ],
    "knowledge_point_kinds": {
        "concept": ["concept", "definition", "term", "notion"],
        "variable": ["variable", "measure", "metric", "indicator"],
        "method": ["method", "algorithm", "model", "procedure", "technique"],
        "conclusion": ["conclusion", "finding", "result", "claim"],
    },
    "anchor_patterns": [
        "^(?:p|page)[:\\-]?\\d+(?:[-\\u2013]\\d+)?$",
        "^(?:sec|section)[:\\-][\\w.\\-]+(?:#\\d+)?$",
        "^(?:Table|Fig(?:ure)?|图|表)\\s*\\d+[a-zA-Z]?(?:\\([\\w.\\-]+\\))?$",
        "^§?\\s*[\\w.\\-]+(?:#\\d+)?$",
    ],
    "alias_quoted_regex": "\"([^\"]{1,60})\"|“([^”]{1,60})”|《([^》]{1,60})》|`([^`]{1,60})`",
    "alias_abbrev_regex": "\\b[A-Z]{2,10}\\b",
}


def _load_rules(path: str | None) -> Dict[str, Any]:
    rules: Dict[str, Any] = dict(FALLBACK_RULES)
    if path:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            rules.update(data)
    return rules


def _load_payload(arg: str) -> Dict[str, Any]:
    p = Path(arg)
    try:
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))
    except OSError:
        pass
    return json.loads(arg)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _kind_maps(rules: Dict[str, Any]) -> Tuple[Dict[str, str], Dict[str, str], Dict[str, str]]:
    card_map: Dict[str, str] = {}
    labels: Dict[str, str] = {}
    kp_map: Dict[str, str] = {}
    for field in rules.get("paper_card_fields", []):
        if not isinstance(field, dict):
            continue
        key = str(field.get("key") or "")
        if not key:
            continue
        labels[key] = str(field.get("label") or key)
        for kind in field.get("kinds", []):
            card_map[str(kind).lower()] = key
    for kp_type, kinds in (rules.get("knowledge_point_kinds") or {}).items():
        for kind in kinds or []:
            kp_map[str(kind).lower()] = str(kp_type)
    return card_map, kp_map, labels


def _aliases_from(note: Dict[str, Any], text: str, rules: Dict[str, Any]) -> List[str]:
    collected: List[str] = []
    raw = note.get("aliases")
    if isinstance(raw, list):
        collected.extend(str(x) for x in raw if str(x).strip())
    elif isinstance(raw, str):
        collected.extend(x.strip() for x in re.split(r"[,，;；]", raw) if x.strip())
    for match in re.finditer(str(rules.get("alias_quoted_regex", "")), text):
        value = next((g for g in match.groups() if g), None)
        if value:
            collected.append(value)
    collected.extend(m.group(0) for m in re.finditer(str(rules.get("alias_abbrev_regex", "")), text))
    out: List[str] = []
    seen: set[str] = set()
    for alias in collected:
        alias = alias.strip()
        if alias and alias not in seen:
            seen.add(alias)
            out.append(alias)
    return out


def _validate_anchor(anchor: str, known_refs: set[str], rules: Dict[str, Any]) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "present": bool(anchor), "format_valid": False, "mode": "missing",
        "section_ref": None, "section_resolvable": None,
    }
    if not anchor:
        return result
    value = anchor.strip()
    result["format_valid"] = any(
        re.search(str(pattern), value, flags=re.I) for pattern in rules.get("anchor_patterns", [])
    )
    if value in known_refs:
        result.update({"mode": "section", "section_ref": value, "section_resolvable": True})
        return result
    match = re.match(r"^(?:sec|section)[:\-]\s*(.+)$", value, flags=re.I)
    if match:
        ref = re.sub(r"#\d+$", "", match.group(1).strip())
        result.update({"mode": "section", "section_ref": ref, "section_resolvable": ref in known_refs})
        return result
    match = re.match(r"^§?\s*([0-9]+(?:\.[0-9]+)*)(?:#\d+)?$", value)
    if match:
        ref = match.group(1)
        result.update({"mode": "section", "section_ref": ref, "section_resolvable": ref in known_refs})
        return result
    if re.match(r"^(?:p|page)[:\-]?\d+", value, flags=re.I):
        result["mode"] = "page"
    elif re.search(r"(?:Table|Fig(?:ure)?|图|表)\s*\d+", value, flags=re.I):
        result["mode"] = "figure_or_table"
    else:
        result["mode"] = "free_text"
    return result


def _unc(check: str, reason: str, section_id: str | None = None,
         note_id: str | None = None, detail: Any = None) -> Dict[str, Any]:
    item: Dict[str, Any] = {"check": check, "reason": reason}
    if section_id is not None:
        item["section_id"] = section_id
    if note_id is not None:
        item["note_id"] = note_id
    if detail is not None:
        item["detail"] = detail
    return item


def build(payload: Dict[str, Any], rules: Dict[str, Any]) -> Dict[str, Any]:
    sections = payload.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ValueError("需要非空 sections 数组（每项含 id/title/notes）")

    card_map, kp_map, labels = _kind_maps(rules)
    uncertainty: List[Dict[str, Any]] = []
    paper_meta = payload.get("paper_meta") if isinstance(payload.get("paper_meta"), dict) else {}

    known_refs: set[str] = set()
    for sec in sections:
        if not isinstance(sec, dict):
            continue
        if sec.get("id") is not None:
            known_refs.add(str(sec["id"]).strip())
        if sec.get("title") is not None:
            known_refs.add(str(sec["title"]).strip())

    card: Dict[str, Any] = {}
    for field in rules.get("paper_card_fields", []):
        if isinstance(field, dict) and field.get("key"):
            card[str(field["key"])] = {
                "label": labels.get(str(field["key"]), str(field["key"])),
                "items": [], "anchors": [], "complete": False,
            }
    notes_out: List[Dict[str, Any]] = []
    knowledge_points: List[Dict[str, Any]] = []
    anchor_info: List[Dict[str, Any]] = []

    section_ids: List[str] = []
    section_titles: List[str] = []

    for sec_index, sec in enumerate(sections, start=1):
        if not isinstance(sec, dict):
            uncertainty.append(_unc("sections_shape", "章节实体不是对象，已跳过", detail=sec_index))
            continue
        sid = str(sec.get("id") or sec.get("section_id") or f"s{sec_index}")
        title = str(sec.get("title") or "")
        section_ids.append(sid)
        section_titles.append(title)
        raw_notes = sec.get("notes")
        if not isinstance(raw_notes, list) or not raw_notes:
            uncertainty.append(_unc("section_notes_present", "章节没有笔记，无法形成骨架", section_id=sid))
            continue
        for note_index, note in enumerate(raw_notes, start=1):
            if not isinstance(note, dict):
                uncertainty.append(_unc("note_shape", "笔记实体不是对象，已跳过", section_id=sid))
                continue
            nid = str(note.get("id") or f"n-{sid}-{note_index}")
            text = str(note.get("text") or "")
            kind = str(note.get("kind") or "").strip().lower()
            anchor = str(note.get("anchor") or "").strip()

            if not text:
                uncertainty.append(_unc("note_text_present", "笔记正文为空", section_id=sid, note_id=nid))
            if not kind:
                uncertainty.append(_unc("note_kind_present", "笔记缺少 kind，无法归类", section_id=sid, note_id=nid))
            av = _validate_anchor(anchor, known_refs, rules)
            if not av["present"]:
                uncertainty.append(_unc("anchor_present", "笔记缺少锚点，无法回查", section_id=sid, note_id=nid))
            elif not av["format_valid"]:
                uncertainty.append(_unc("anchor_format_valid", "锚点不符合可识别格式", section_id=sid,
                                        note_id=nid, detail=anchor))
            if av["mode"] == "section" and av["section_resolvable"] is False:
                uncertainty.append(_unc("anchor_section_resolvable", "锚点引用的章节标识不在输入章节中",
                                        section_id=sid, note_id=nid, detail=av.get("section_ref")))

            card_key = card_map.get(kind)
            kp_type = kp_map.get(kind)
            if card_key is None and kp_type is None:
                uncertainty.append(_unc("kind_classified", "未知 kind，未归入论文卡片或知识点",
                                        section_id=sid, note_id=nid, detail=kind))

            item = {
                "note_id": nid, "text": text, "anchor": anchor,
                "section_id": sid, "section_title": title, "kind": kind,
            }
            if card_key and card_key in card:
                card[card_key]["items"].append(item)
                if anchor:
                    card[card_key]["anchors"].append({"note_id": nid, "anchor": anchor, "section_id": sid})
            if card_key or kp_type:
                knowledge_points.append({
                    "id": f"kp-{len(knowledge_points) + 1:03d}",
                    "type": kp_type or "other",
                    "text": text,
                    "kind": kind,
                    "anchor": anchor,
                    "section_id": sid,
                    "section_title": title,
                    "source_note_id": nid,
                    "card_field": card_key,
                    "aliases": _aliases_from(note, text, rules),
                })

            notes_out.append({
                "id": nid,
                "section_id": sid,
                "section_title": title,
                "text": text,
                "anchor": anchor,
                "kind": kind,
                "text_sha256": _sha(text),
                "anchor_mode": av["mode"],
                "anchor_format_valid": av["format_valid"],
                "anchor_section_resolvable": av["section_resolvable"],
                "category": card_key or kp_type or "unclassified",
            })
            anchor_info.append(av)

    for key in card:
        card[key]["complete"] = bool(card[key]["items"])
        if not card[key]["complete"]:
            uncertainty.append(_unc("field_completeness", f"论文卡片字段“{card[key]['label']}”无对应笔记，需人工补充",
                                    detail=key))

    meta_keys = ("title", "authors", "year", "venue", "abstract", "doi")
    card["meta"] = {key: paper_meta[key] for key in meta_keys if key in paper_meta}

    order = paper_meta.get("section_order")
    order_ok = True
    if isinstance(order, list) and order:
        wanted = [str(x).strip() for x in order]
        order_ok = wanted == section_ids or wanted == section_titles
        if not order_ok:
            uncertainty.append(_unc("section_order_consistent", "paper_meta.section_order 与输入章节顺序不一致",
                                    detail={"given": wanted, "sections": section_ids}))

    anchors_present = all(info["present"] for info in anchor_info)
    anchors_format = all(info["format_valid"] for info in anchor_info)
    section_refs = [info for info in anchor_info if info["mode"] == "section"]
    anchors_section_ok = all(info["section_resolvable"] for info in section_refs)
    fields_complete = all(card[key]["complete"] for key in card if key != "meta")
    kinds_ok = all(n["category"] != "unclassified" for n in notes_out)
    texts_ok = all(n["text"].strip() for n in notes_out)

    machine_decidable = [
        {"check": "sections_nonempty", "ok": bool(sections)},
        {"check": "notes_nonempty", "ok": bool(notes_out)},
        {"check": "all_note_texts_present", "ok": texts_ok},
        {"check": "all_fields_complete", "ok": fields_complete},
        {"check": "all_anchors_present", "ok": anchors_present},
        {"check": "all_anchors_format_valid", "ok": anchors_format},
        {"check": "all_anchors_section_resolvable", "ok": anchors_section_ok, "applicable": bool(section_refs)},
        {"check": "section_order_consistent", "ok": order_ok, "applicable": isinstance(order, list) and bool(order)},
        {"check": "all_kinds_classified", "ok": kinds_ok},
    ]
    needs_human = [
        {"check": "anchor_actual_location",
         "reason": "锚点只能校验格式与章节标识，实际页码/段落/图表位置需对照原文确认"},
        {"check": "finding_preconditions",
         "reason": "结论成立的前提条件是否完整保留需人工回查原文"},
        {"check": "summary_faithfulness",
         "reason": "笔记是否忠实于论文自身章节与论证顺序需人工确认"},
        {"check": "alias_usability",
         "reason": "别名由原文引文与缩写抽取，是否足以支撑检索需人工确认"},
    ]

    verification: Dict[str, Any] = {
        "field_completeness": {key: card[key]["complete"] for key in card if key != "meta"},
        "anchor_checks": {
            "total": len(anchor_info),
            "present": sum(1 for info in anchor_info if info["present"]),
            "format_valid": sum(1 for info in anchor_info if info["format_valid"]),
            "section_ref_count": len(section_refs),
            "section_resolvable": sum(1 for info in section_refs if info["section_resolvable"]),
            "needs_human_modes": sorted({info["mode"] for info in anchor_info if info["mode"] in ("page", "figure_or_table", "free_text")}),
        },
        "machine_decidable": machine_decidable,
        "needs_human": needs_human,
        "summary": {
            "sections": len(sections),
            "notes": len(notes_out),
            "knowledge_points": len(knowledge_points),
            "uncertainty_count": len(uncertainty),
        },
    }

    status = "success" if not uncertainty else "partial"
    sources = payload.get("sources") if isinstance(payload.get("sources"), list) else []
    items = [{
        "claim": note["text"],
        "source_id": note["section_id"],
        "paragraph_id": note["id"],
        "location": {"anchor": note["anchor"], "section_title": note["section_title"]},
        "quote": note["text"],
        "status": "needs_review" if note["category"] == "unclassified" or not note["anchor"] else "ok",
    } for note in notes_out]
    return {
        "case_id": str(payload.get("case_id") or "unknown"),
        "status": status,
        "paper_card": card,
        "knowledge_points": knowledge_points,
        "notes": notes_out,
        "verification": verification,
        "sources": sources,
        "changes": [{"action": "notes_build", "by": "notes_build.py"}],
        "uncertainty": uncertainty,
        "items": items,
        "sections_checked": len(sections),
        "notes_checked": len(notes_out),
    }


def _finalize(result: Dict[str, Any]) -> Dict[str, Any]:
    """按平台契约同步诚实性字段；不写入 /app/output 时不虚报 artifacts。"""
    changes = result.get("changes") if isinstance(result.get("changes"), list) else []
    result["changes"] = changes
    result["change_records"] = changes
    if not isinstance(result.get("artifacts"), list):
        result["artifacts"] = []
    verification = result.get("verification") if isinstance(result.get("verification"), dict) else {}
    if not isinstance(result.get("validation"), dict):
        result["validation"] = {
            "local_checks": verification.get("machine_decidable", []),
            "note": "本地检查结论，不是官方分数",
        }
    if not isinstance(result.get("items"), list):
        result["items"] = []
    return result


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="文献总结与结构化笔记：论文卡片、知识点、锚点核验")
    ap.add_argument("--input", required=True, help="输入 JSON 路径或内联 JSON 字符串")
    ap.add_argument("--out", required=True, help="输出 JSON 路径")
    ap.add_argument("--rules", default=None, help="可选：note_fields.json 路径")
    args = ap.parse_args(argv)
    try:
        payload = _load_payload(args.input)
        if not isinstance(payload, dict):
            raise ValueError("输入顶层必须是 JSON 对象")
        rules = _load_rules(args.rules)
        result = _finalize(build(payload, rules))
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "out": str(out), "status": result["status"],
            "notes": len(result["notes"]), "knowledge_points": len(result["knowledge_points"]),
            "uncertainty_count": len(result["uncertainty"]),
        }, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI 需输出可读错误
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
