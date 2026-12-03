#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""translation_align.py — 科研文献翻译的段落对齐、术语执行与关系核验。

两种模式（默认 auto 自动判定，也可 --mode 指定）：
  align    段落级双语对照 + 术语表执行 + 数字/单位/引文/公式号/否定与限定核验
  glossary 从源文抽取候选术语骨架（译名一律留空，待人工确认后锁定）

只依赖 Python 3 标准库。不编造译文；无法判断项写入 uncertainty。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

FALLBACK_RULES: Dict[str, Any] = {
    "version": "1.0",
    "expected_roles": ["title", "abstract", "body", "caption", "conclusion"],
    "number_regex": r"(?<![\w.])\d+(?:[.,]\d+)*",
    "citation_regex": r"\[\s*\d+(?:\s*[,\-–;]\s*\d+)*\s*\]|\((?:19|20)\d{2}[a-z]?\)",
    "formula_regex": r"(?:Eq\.?|Equation|公式|式)\s*\(?\s*(\d{1,3})\s*\)?|\(\s*(\d{1,3})\s*\)",
    "unit_regex": r"(\d+(?:[.,]\d+)*)\s*([A-Za-zμ°℃²³/]+|[\u4e00-\u9fff]+)",
    "unit_whitelist_en": [
        "kg", "g", "mg", "m", "cm", "mm", "km", "s", "ms", "min", "h", "n", "j", "w", "kw",
        "hz", "khz", "mhz", "ghz", "v", "a", "ma", "pa", "kpa", "mpa", "db", "nm", "um", "mol",
        "ml", "l", "kb", "mb", "gb", "tb", "k", "c", "f", "r", "ppm", "rpm", "dpi",
    ],
    "unit_whitelist_zh": [
        "千克", "克", "毫克", "米", "厘米", "毫米", "公里", "秒", "毫秒", "分钟", "小时",
        "牛", "焦耳", "瓦", "千瓦", "赫兹", "伏", "安", "开尔文", "摄氏度", "百分比",
        "倍", "次", "个", "条", "篇", "项", "年", "月", "日",
    ],
    "negation_zh": ["没有", "并非", "不能", "不会", "不可", "无需", "未", "无", "不"],
    "negation_en": ["no", "not", "never", "without", "neither", "nor", "hardly", "cannot", "none", "fail", "fails", "failed"],
    "qualifier_zh": ["仅", "只", "部分", "可能", "显著", "除非", "尽管", "虽然", "然而", "但是", "当", "若"],
    "qualifier_en": ["only", "merely", "partially", "may", "might", "significantly", "unless", "although", "though", "however", "but", "whereas", "when", "if"],
    "stopwords": ["the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "of", "in", "on", "to", "a", "an"],
    "max_candidates": 40,
}

CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def _has_cjk(text: str) -> bool:
    return bool(CJK_RE.search(text))


def _load_rules(path: str | None) -> Dict[str, Any]:
    rules = dict(FALLBACK_RULES)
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


def _ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _norm_num(token: str) -> str:
    t = token.strip().lower()
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)
    return t.replace(" ", "")


def _numbers(text: str, pattern: str) -> Counter:
    return Counter(_norm_num(m.group(0)) for m in re.finditer(pattern, text))


def _citations(text: str, pattern: str) -> Counter:
    return Counter(re.sub(r"\s+", "", m.group(0)) for m in re.finditer(pattern, text))


def _formula_numbers(text: str, pattern: str) -> Counter:
    return Counter((m.group(1) or m.group(2) or "") for m in re.finditer(pattern, text))


def _units(text: str, rules: Dict[str, Any]) -> Counter:
    en = {str(u).lower() for u in rules.get("unit_whitelist_en", [])}
    zh = {str(u) for u in rules.get("unit_whitelist_zh", [])}
    found: Counter = Counter()
    for m in re.finditer(str(rules.get("unit_regex", "")), text):
        unit = m.group(2)
        low = unit.lower()
        if low in en:
            found[low] += 1
        elif unit in zh:
            found[unit] += 1
    return found


def _markers(text: str, zh_list: List[str], en_list: List[str]) -> Counter:
    found: Counter = Counter()
    for word in zh_list:
        n = text.count(word)
        if n:
            found[word] += n
    for word in en_list:
        pattern = r"(?<![A-Za-z])" + re.escape(word) + r"(?![A-Za-z])"
        n = len(re.findall(pattern, text, flags=re.I))
        if n:
            found[word.lower()] += n
    return found


def _count_term(term: str, text: str) -> int:
    if _has_cjk(term):
        return text.count(term)
    pattern = r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])"
    return len(re.findall(pattern, text, flags=re.I))


def _term_present(term: str, text: str) -> bool:
    return _count_term(term, text) > 0


def _parse_glossary(raw: Any) -> Tuple[List[Dict[str, str]], List[str]]:
    terms: List[Dict[str, str]] = []
    skipped: List[str] = []
    if isinstance(raw, dict):
        for key, value in raw.items():
            if isinstance(value, str):
                terms.append({"term": str(key), "translation": value})
            elif isinstance(value, dict):
                tr = value.get("translation") or value.get("target") or value.get("target_term") or ""
                terms.append({"term": str(key), "translation": str(tr)})
            else:
                skipped.append(str(key))
    elif isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                skipped.append(str(item)[:80])
                continue
            term = item.get("term") or item.get("source") or item.get("source_term")
            tr = item.get("translation") or item.get("target") or item.get("target_term") or ""
            if term:
                terms.append({"term": str(term), "translation": str(tr)})
            else:
                skipped.append("缺少 term 字段的条目")
    elif raw is not None:
        skipped.append("glossary 类型无法识别: " + type(raw).__name__)
    valid = [t for t in terms if t["term"].strip() and t["translation"].strip()]
    for t in terms:
        if t["term"].strip() and not t["translation"].strip():
            skipped.append(t["term"])
    return valid, skipped


def _unc(sid: str, check: str, reason: str, detail: Any = None) -> Dict[str, Any]:
    item: Dict[str, Any] = {"segment_id": sid, "check": check, "reason": reason}
    if detail is not None:
        item["detail"] = detail
    return item


def _check_segment(
    sid: str,
    source: str,
    translation_text: str,
    rules: Dict[str, Any],
    glossary: List[Dict[str, str]],
    text_norm: str | None,
    uncertainty: List[Dict[str, Any]],
) -> Dict[str, Any]:
    checks: Dict[str, Any] = {}

    if not translation_text.strip():
        uncertainty.append(_unc(sid, "translation_present", "段落缺少译文，无法核对"))

    src_nums = _numbers(source, str(rules["number_regex"]))
    tgt_nums = _numbers(translation_text, str(rules["number_regex"]))
    lost_nums = src_nums - tgt_nums
    added_nums = tgt_nums - src_nums
    checks["numbers"] = {
        "source": dict(src_nums), "translation": dict(tgt_nums),
        "lost": dict(lost_nums), "added": dict(added_nums),
        "ok": not lost_nums and not added_nums,
    }
    if lost_nums or added_nums:
        uncertainty.append(_unc(sid, "numbers_preserved", "数字在译文中不一致，需人工核对",
                                {"lost": dict(lost_nums), "added": dict(added_nums)}))

    src_units = _units(source, rules)
    tgt_units = _units(translation_text, rules)
    lost_units = src_units - tgt_units
    checks["units"] = {
        "source": dict(src_units), "translation": dict(tgt_units),
        "lost": dict(lost_units), "ok": not lost_units,
    }
    if lost_units:
        uncertainty.append(_unc(sid, "units_preserved", "源文数字单位在译文中未识别到，需人工核对",
                                {"lost": dict(lost_units)}))

    src_cites = _citations(source, str(rules["citation_regex"]))
    tgt_cites = _citations(translation_text, str(rules["citation_regex"]))
    checks["citations"] = {
        "source": dict(src_cites), "translation": dict(tgt_cites),
        "ok": src_cites == tgt_cites,
    }
    if src_cites != tgt_cites:
        uncertainty.append(_unc(sid, "citation_markers_preserved", "文献编号标记不一致，需人工核对",
                                {"source": dict(src_cites), "translation": dict(tgt_cites)}))

    src_form = _formula_numbers(source, str(rules["formula_regex"]))
    tgt_form = _formula_numbers(translation_text, str(rules["formula_regex"]))
    checks["formula_numbers"] = {
        "source": dict(src_form), "translation": dict(tgt_form), "ok": src_form == tgt_form,
    }
    if src_form != tgt_form:
        uncertainty.append(_unc(sid, "formula_numbers_preserved", "公式编号不一致，需人工核对",
                                {"source": dict(src_form), "translation": dict(tgt_form)}))

    # 跨语言不做词形一一比对，只比对“是否出现否定/限定”，词形清单供人工回查。
    src_neg = set(_markers(source, list(rules.get("negation_zh", [])), list(rules.get("negation_en", []))))
    tgt_neg = set(_markers(translation_text, list(rules.get("negation_zh", [])), list(rules.get("negation_en", []))))
    neg_lost = bool(src_neg) and not tgt_neg
    neg_added = bool(tgt_neg) and not src_neg
    checks["negation"] = {
        "source_present": bool(src_neg), "translation_present": bool(tgt_neg),
        "source_markers": sorted(src_neg), "translation_markers": sorted(tgt_neg),
        "lost": neg_lost, "added": neg_added, "ok": not (neg_lost or neg_added),
    }
    if neg_lost or neg_added:
        uncertainty.append(_unc(sid, "negation_markers_preserved",
                                "源文与译文的否定出现情况不一致，需人工核对否定范围",
                                {"source_markers": sorted(src_neg), "translation_markers": sorted(tgt_neg)}))

    src_qual = set(_markers(source, list(rules.get("qualifier_zh", [])), list(rules.get("qualifier_en", []))))
    tgt_qual = set(_markers(translation_text, list(rules.get("qualifier_zh", [])), list(rules.get("qualifier_en", []))))
    qual_lost = bool(src_qual) and not tgt_qual
    qual_added = bool(tgt_qual) and not src_qual
    checks["qualifiers"] = {
        "source_present": bool(src_qual), "translation_present": bool(tgt_qual),
        "source_markers": sorted(src_qual), "translation_markers": sorted(tgt_qual),
        "lost": qual_lost, "added": qual_added, "ok": not (qual_lost or qual_added),
    }
    if qual_lost or qual_added:
        uncertainty.append(_unc(sid, "qualifier_markers_preserved",
                                "源文与译文的限定/让步出现情况不一致，需人工核对指代与因果让步关系",
                                {"source_markers": sorted(src_qual), "translation_markers": sorted(tgt_qual)}))

    term_hits: List[Dict[str, Any]] = []
    for item in glossary:
        count = _count_term(item["term"], source)
        if not count:
            continue
        present = _term_present(item["translation"], translation_text)
        term_hits.append({
            "term": item["term"], "expected_translation": item["translation"],
            "source_occurrences": count, "expected_translation_present": present,
        })
        if not present:
            uncertainty.append(_unc(sid, "glossary_execution",
                                    "术语在源文出现但译文中未找到约定译名，需人工核对",
                                    {"term": item["term"], "expected": item["translation"]}))
    checks["glossary"] = term_hits

    if text_norm is not None:
        if _ws(source) not in text_norm:
            uncertainty.append(_unc(sid, "source_in_text", "该段原文未在全文字段中逐字找到，需核对段落完整性"))

    return checks


def run_align(payload: Dict[str, Any], rules: Dict[str, Any]) -> Dict[str, Any]:
    segments = payload.get("segments")
    if not isinstance(segments, list) or not segments:
        raise ValueError("align 模式需要非空 segments 数组（每项含 id/source/translation）")

    uncertainty: List[Dict[str, Any]] = []
    glossary, skipped = _parse_glossary(payload.get("glossary"))
    for term in skipped:
        uncertainty.append({"segment_id": None, "check": "glossary_entry",
                            "reason": "术语条目缺少可用译名，无法执行一致性检查", "detail": term})

    raw_text = payload.get("text")
    text_norm = _ws(str(raw_text)) if isinstance(raw_text, str) and raw_text.strip() else None

    bilingual: List[Dict[str, Any]] = []
    for index, seg in enumerate(segments, start=1):
        if not isinstance(seg, dict):
            uncertainty.append(_unc(f"#{index}", "segment_shape", "段落实体不是对象，已跳过"))
            continue
        sid = str(seg.get("id") or seg.get("segment_id") or f"s{index}")
        source = str(seg.get("source") or seg.get("source_text") or "")
        translation_text = str(seg.get("translation") or seg.get("target") or "")
        role = str(seg.get("role") or seg.get("section") or "")
        checks = _check_segment(sid, source, translation_text, rules, glossary, text_norm, uncertainty)
        bilingual.append({
            "id": sid,
            "role": role,
            "page": seg.get("page"),
            "source": source,
            "translation": translation_text,
            "source_quote": source[:300],
            "source_sha256": _sha(source),
            "translation_sha256": _sha(translation_text),
            "checks": checks,
        })

    ids = [b["id"] for b in bilingual]
    dupes = [key for key, cnt in Counter(ids).items() if cnt > 1]
    if dupes:
        uncertainty.append({"segment_id": None, "check": "segment_ids_unique",
                            "reason": "段号重复，不满足一一对应", "detail": dupes})

    tails = []
    for sid in ids:
        m = re.search(r"(\d+)$", sid)
        if m:
            tails.append(int(m.group(1)))
    contiguous = len(tails) >= 2 and len(set(tails)) == len(tails) and sorted(tails) == list(range(min(tails), min(tails) + len(tails)))
    if tails and not contiguous:
        uncertainty.append({"segment_id": None, "check": "segment_id_sequence",
                            "reason": "段号尾数不连续，可能有漏段或重复段", "detail": tails})

    roles_seen = sorted({b["role"] for b in bilingual if b["role"]})
    missing_roles = [r for r in rules.get("expected_roles", []) if r not in roles_seen]

    term_results: List[Dict[str, Any]] = []
    for item in glossary:
        hits = []
        for b in bilingual:
            for hit in b["checks"]["glossary"]:
                if hit["term"] == item["term"]:
                    hits.append({"segment_id": b["id"], "expected_translation_present": hit["expected_translation_present"]})
        if hits:
            ok = all(h["expected_translation_present"] for h in hits)
            status = "consistent" if ok else "inconsistent"
        else:
            ok = None
            status = "not_applicable"
        term_results.append({
            "term": item["term"], "expected_translation": item["translation"],
            "segment_hits": hits, "status": status, "consistent": ok,
        })

    check_flags = {
        "numbers": all(b["checks"]["numbers"]["ok"] for b in bilingual),
        "units": all(b["checks"]["units"]["ok"] for b in bilingual),
        "citations": all(b["checks"]["citations"]["ok"] for b in bilingual),
        "formula_numbers": all(b["checks"]["formula_numbers"]["ok"] for b in bilingual),
        "negation": all(b["checks"]["negation"]["ok"] for b in bilingual),
        "qualifiers": all(b["checks"]["qualifiers"]["ok"] for b in bilingual),
        "glossary": all(t["consistent"] is not False for t in term_results),
        "translations_present": all(b["translation"].strip() for b in bilingual),
        "source_in_text": text_norm is None or all(_ws(b["source"]) in text_norm for b in bilingual),
    }

    verification: Dict[str, Any] = {
        "machine_decidable": [
            {"check": "segment_ids_unique", "ok": not dupes, "detail": dupes},
            {"check": "segment_id_sequence_contiguous", "ok": contiguous, "applicable": bool(tails), "detail": tails},
            {"check": "every_segment_has_translation", "ok": check_flags["translations_present"]},
            {"check": "numbers_preserved", "ok": check_flags["numbers"]},
            {"check": "units_preserved", "ok": check_flags["units"]},
            {"check": "citation_markers_preserved", "ok": check_flags["citations"]},
            {"check": "formula_numbers_preserved", "ok": check_flags["formula_numbers"]},
            {"check": "negation_markers_preserved", "ok": check_flags["negation"]},
            {"check": "qualifier_markers_preserved", "ok": check_flags["qualifiers"]},
            {"check": "glossary_expected_translation_present", "ok": check_flags["glossary"]},
            {"check": "segment_source_found_in_text", "ok": check_flags["source_in_text"], "applicable": text_norm is not None},
        ],
        "needs_human": [
            {"check": "terminology_and_reference", "reason": "指代、因果让步与否定范围只做词形比对，语义需人工回查原文"},
            {"check": "translation_faithfulness", "reason": "脚本不评价译文流畅度与学术准确性"},
            {"check": "paragraph_completeness", "reason": "仅凭输入段号与 text 不能证明无漏段，需对照原文逐段确认", "missing_roles": missing_roles},
        ],
        "summary": {
            "segments": len(bilingual), "glossary_terms": len(glossary),
            "glossary_terms_applied": sum(1 for t in term_results if t["status"] != "not_applicable"),
            "uncertainty_count": len(uncertainty),
        },
    }

    status = "success" if not uncertainty else "partial"
    sources = payload.get("sources") if isinstance(payload.get("sources"), list) else []
    items: List[Dict[str, Any]] = []
    for b in bilingual:
        needs_review = any(
            (isinstance(value, dict) and value.get("ok") is False)
            or (isinstance(value, list) and any(
                isinstance(entry, dict) and entry.get("expected_translation_present") is False
                for entry in value))
            for value in b["checks"].values()
        )
        items.append({
            "claim": b["translation"],
            "source_id": b["id"],
            "paragraph_id": b["id"],
            "location": {"role": b["role"], "page": b["page"]},
            "quote": b["source_quote"],
            "status": "needs_review" if needs_review else "ok",
        })
    return {
        "case_id": str(payload.get("case_id") or "unknown"),
        "mode": "align",
        "status": status,
        "bilingual": bilingual,
        "glossary_execution": {
            "terms": term_results,
            "skipped_terms": skipped,
            "rules_version": str(rules.get("version", "1.0")),
        },
        "verification": verification,
        "sources": sources,
        "changes": [{"action": "translation_align", "mode": "align", "by": "translation_align.py"}],
        "uncertainty": uncertainty,
        "items": items,
        "segments_checked": len(bilingual),
        "terms_checked": len(glossary),
    }


def _extract_candidates(payload: Dict[str, Any], rules: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
    parts: List[Tuple[str, str]] = []
    if isinstance(payload.get("text"), str) and payload["text"].strip():
        parts.append(("text", payload["text"]))
    for index, seg in enumerate(payload.get("segments") or [], start=1):
        if isinstance(seg, dict) and str(seg.get("source") or "").strip():
            parts.append((str(seg.get("id") or f"s{index}"), str(seg.get("source"))))
    if not parts:
        raise ValueError("glossary 模式需要 text 或 segments[].source")

    store: Dict[str, Dict[str, Any]] = {}
    stopwords = {str(w).lower() for w in rules.get("stopwords", [])}

    def add(term: str, kind: str, full_form: str, origin: str, offset: int, part: str) -> None:
        term = term.strip()
        if not term:
            return
        key = term if _has_cjk(term) else term.lower()
        rec = store.get(key)
        if rec is None:
            rec = {"term": term, "source_kind": kind, "full_form": full_form, "positions": []}
            store[key] = rec
        rec["positions"].append({
            "origin": origin, "offset": offset,
            "snippet": part[max(0, offset - 40): offset + len(term) + 40],
        })

    for origin, part in parts:
        for m in re.finditer(r"\b([A-Z][A-Za-z]*(?:\s+[A-Z][A-Za-z]*){0,4})\s*\(([A-Z]{2,8})\)", part):
            add(m.group(2), "parenthetical_abbreviation", m.group(1), origin, m.start(), part)
            add(m.group(1), "full_form", m.group(2), origin, m.start(), part)
        for m in re.finditer(r"\b[A-Z]{2,8}(?:-[A-Z]{2,8})*\b", part):
            add(m.group(0), "uppercase_abbreviation", "", origin, m.start(), part)
        for m in re.finditer(r"\b(?:[A-Z][a-z]+\s+){1,3}[A-Z][a-z]+\b", part):
            add(m.group(0), "title_case_phrase", "", origin, m.start(), part)
        for m in re.finditer(r"[\"“]([^\"”]{2,40})[\"”]|《([^》]{2,40})》", part):
            term = m.group(1) or m.group(2) or ""
            add(term, "quoted_term", "", origin, m.start(), part)

        tokens = re.findall(r"[A-Za-z][A-Za-z\-']*|[\u4e00-\u9fff]+|\d+(?:[.,]\d+)*", part)
        counts: Counter = Counter()
        for n in (2, 3, 4):
            for i in range(len(tokens) - n + 1):
                gram = tokens[i:i + n]
                if all(t.lower() in stopwords for t in gram):
                    continue
                if all(re.fullmatch(r"\d+(?:[.,]\d+)*", t) for t in gram):
                    continue
                counts[" ".join(gram)] += 1
        for gram, count in counts.items():
            if count < 2:
                continue
            for m in re.finditer(re.escape(gram), part):
                add(gram, "repeated_phrase", "", origin, m.start(), part)

    sorted_items = sorted(store.values(), key=lambda r: (-len(r["positions"]), r["term"]))
    limit = int(rules.get("max_candidates", 40))
    return sorted_items[:limit], [origin for origin, _ in parts]


def run_glossary(payload: Dict[str, Any], rules: Dict[str, Any]) -> Dict[str, Any]:
    candidates, origins = _extract_candidates(payload, rules)
    uncertainty: List[Dict[str, Any]] = []
    skeleton: List[Dict[str, Any]] = []
    for rec in candidates:
        skeleton.append({
            "term": rec["term"],
            "full_form": rec["full_form"],
            "translation": "",
            "status": "待人工确认",
            "source_kind": rec["source_kind"],
            "occurrence_count": len(rec["positions"]),
            "positions": rec["positions"][:20],
        })
    if not skeleton:
        uncertainty.append({"segment_id": None, "check": "candidate_extraction",
                            "reason": "未抽取到候选术语，请检查输入是否含缩写/专名/重复词组"})
    else:
        uncertainty.append({
            "segment_id": None, "check": "translation_lock",
            "reason": f"{len(skeleton)} 个候选术语译名留空，必须人工确认后锁定术语表；脚本不编造译名",
        })
    full_forms = [s for s in skeleton if s["full_form"]]
    if full_forms:
        uncertainty.append({"segment_id": None, "check": "abbreviation_full_form",
                            "reason": "缩写与全称对应关系需人工核对", "detail": [s["term"] for s in full_forms]})

    by_kind: Counter = Counter(s["source_kind"] for s in skeleton)
    verification: Dict[str, Any] = {
        "candidate_count": len(skeleton),
        "source_parts": origins,
        "by_source_kind": dict(by_kind),
        "machine_decidable": [
            {"check": "candidate_extraction", "ok": bool(skeleton), "detail": len(skeleton)},
            {"check": "translation_field_empty", "ok": all(s["translation"] == "" for s in skeleton)},
        ],
        "needs_human": [
            {"check": "term_translation", "reason": "译名未自动生成，必须人工填写并确认后锁定"},
            {"check": "term_scope", "reason": "候选词是否属于术语需人工筛选，脚本只按词形与重复度抽取"},
        ],
    }
    status = "partial"
    sources = payload.get("sources") if isinstance(payload.get("sources"), list) else []
    items: List[Dict[str, Any]] = []
    for skeleton_item in skeleton:
        pos = skeleton_item["positions"][0] if skeleton_item["positions"] else {}
        items.append({
            "claim": skeleton_item["term"],
            "source_id": skeleton_item["full_form"] or skeleton_item["term"],
            "paragraph_id": None,
            "location": {"origin": pos.get("origin"), "offset": pos.get("offset")},
            "quote": pos.get("snippet", ""),
            "status": "needs_review",
        })
    return {
        "case_id": str(payload.get("case_id") or "unknown"),
        "mode": "glossary",
        "status": status,
        "bilingual": [],
        "glossary_execution": {
            "terms": [], "skipped_terms": [],
            "candidate_skeleton": skeleton,
            "rules_version": str(rules.get("version", "1.0")),
        },
        "verification": verification,
        "sources": sources,
        "changes": [{"action": "translation_align", "mode": "glossary", "by": "translation_align.py"}],
        "uncertainty": uncertainty,
        "items": items,
        "segments_checked": 0,
        "terms_checked": len(skeleton),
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
    ap = argparse.ArgumentParser(description="科研文献翻译：段落对齐/术语执行核验，或候选术语抽取")
    ap.add_argument("--input", required=True, help="输入 JSON 路径或内联 JSON 字符串")
    ap.add_argument("--out", required=True, help="输出 JSON 路径")
    ap.add_argument("--mode", choices=["auto", "align", "glossary"], default="auto",
                    help="auto（默认）：有 segments 走 align，否则走 glossary")
    ap.add_argument("--rules", default=None, help="可选：translation_rules.json 路径")
    args = ap.parse_args(argv)
    try:
        payload = _load_payload(args.input)
        if not isinstance(payload, dict):
            raise ValueError("输入顶层必须是 JSON 对象")
        rules = _load_rules(args.rules)
        mode = args.mode
        if mode == "auto":
            mode = "align" if isinstance(payload.get("segments"), list) and payload["segments"] else "glossary"
        result = _finalize(run_align(payload, rules) if mode == "align" else run_glossary(payload, rules))
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "out": str(out), "mode": result["mode"], "status": result["status"],
            "uncertainty_count": len(result["uncertainty"]),
        }, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI 需输出可读错误
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
