#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""argument_build.py — 引言与相关工作章节的论证骨架构建。

面向「立得住 / 分得清 / 说得实 / 对得上」，把输入的文献卡片与贡献声明
整理为：带来源的背景要点、按问题/方法/技术路线分组的对照矩阵、由已引
文献缺口推出的研究空白、带证据定位的贡献表述、引用覆盖检查。

设计原则（防编造）：
  1. 所有实质性文字只能逐字来自输入字段；脚本只添加固定结构模板与字段名。
  2. 不生成「近年来受到广泛关注」式空转铺垫；命中即标注并写入 uncertainty。
  3. 缺口→贡献的语义对应、转述准确性、引用是否真正关键均由人工确认，
     机器只判定字段存在性与覆盖计数。
  4. 无法判断的项一律进入 uncertainty，不猜测、不补值。

仅使用 Python 3 标准库。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

WORK_FIELDS = ("id", "authors", "year", "title", "venue", "problem", "method",
               "data", "evaluation", "limitation", "quote_locator")
YEAR_RE = re.compile(r"(1[89]\d{2}|20\d{2}|21\d{2})")


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _dedup(seq: Iterable[str]) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for item in seq:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _norm(value: str) -> str:
    return re.sub(r"\s+", "", value).lower()


def _year_of(value: Any) -> Optional[int]:
    match = YEAR_RE.search(_text(value))
    return int(match.group(1)) if match else None


def _has_filler(text: str, cfg: Dict[str, Any]) -> List[str]:
    low = text.lower()
    return [p for p in cfg.get("banned_filler_phrases", []) if p.lower() in low]


def _tokens(text: str) -> set[str]:
    """中文按整段与三字滑窗切分，英文按词切分；只用于候选重叠，不作为语义判定。"""
    tokens: set[str] = set()
    for run in re.findall(r"[\u4e00-\u9fff]{2,}", text):
        tokens.add(run)
        for i in range(len(run) - 2):
            tokens.add(run[i:i + 3])
    for word in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", text):
        tokens.add(word.lower())
    return tokens


def _match_terms(work: Dict[str, Any], view: str, cfg: Dict[str, Any]) -> List[str]:
    spec = cfg.get("grouping", {}).get(view, {})
    fields = spec.get("fields", [])
    haystack = " ".join(_text(work.get(f)) for f in fields).lower()
    matched: List[str] = []
    for kw in spec.get("keywords", []):
        if _text(kw).lower() in haystack:
            matched.append(_text(kw))
    return matched


def _source_of(work: Dict[str, Any], field: str) -> Dict[str, Any]:
    return {
        "work_id": _text(work.get("id")) or "(未给出 id)",
        "year": _year_of(work.get("year")),
        "field": field,
        "locator": _text(work.get("quote_locator")) or None,
        "quote": _text(work.get(field)),
    }


def _compact_work(work: Dict[str, Any]) -> Dict[str, Any]:
    return {field: _text(work.get(field)) for field in WORK_FIELDS}


def _load_payload(raw: str) -> Dict[str, Any]:
    path = Path(raw)
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("输入顶层必须是 JSON 对象")
    return data


def build_background(works: List[Dict[str, Any]], topic: str,
                     cfg: Dict[str, Any], uncertainty: List[str]) -> List[Dict[str, Any]]:
    points: List[Dict[str, Any]] = []
    if topic:
        points.append({
            "point": "主题（来自输入 topic，未扩展）：" + topic,
            "sources": [],
            "basis": "input.topic",
            "verification": "机器可判定（输入存在）；主题表述需人工确认",
            "filler_detected": _has_filler(topic, cfg),
        })

    grouped: Dict[str, Dict[str, Any]] = {}
    for work in works:
        problem = _text(work.get("problem"))
        wid = _text(work.get("id")) or "(未给出 id)"
        if not problem:
            uncertainty.append(f"工作 {wid} 缺 problem 字段，无法生成带来源的背景要点")
            continue
        key = _norm(problem)
        item = grouped.setdefault(key, {
            "point": "已引文献关注的问题：" + problem,
            "sources": [],
            "basis": "verbatim_from_input.problem",
            "verification": "机器可判定（来源存在）；问题转述需人工确认",
            "filler_detected": _has_filler(problem, cfg),
        })
        item["sources"].append(_source_of(work, "problem"))
        if not _text(work.get("quote_locator")):
            uncertainty.append(f"工作 {wid} 缺 quote_locator，背景要点无法回查原文")
        if item["filler_detected"]:
            uncertainty.append(f"工作 {wid} 的 problem 命中空转铺垫用语，需作者改写为具体问题")

    for point in grouped.values():
        # 研究脉络只按输入年份排序，不补写因果或历史叙事。
        sourced = point["sources"]
        point["lineage_by_year"] = [
            {"work_id": s["work_id"], "year": s["year"], "locator": s["locator"]}
            for s in sorted(sourced, key=lambda s: (s["year"] is None, s["year"] or 0))
        ]
        points.append(point)
    return points


def _compare_pairs(works: List[Dict[str, Any]], cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    pairs: List[Dict[str, Any]] = []
    axes: List[str] = cfg.get("comparison_axes", [])
    for i in range(len(works)):
        for j in range(i + 1, len(works)):
            a, b = works[i], works[j]
            axis_result: Dict[str, Any] = {}
            for axis in axes:
                av, bv = _text(a.get(axis)), _text(b.get(axis))
                axis_result[axis] = {
                    "relation": "same" if _norm(av) == _norm(bv) else "different",
                    "a": av,
                    "b": bv,
                    "a_locator": _text(a.get("quote_locator")) or None,
                    "b_locator": _text(b.get("quote_locator")) or None,
                }
            pairs.append({
                "work_a": a.get("id"),
                "work_b": b.get("id"),
                "axes": axis_result,
                "interpretation": "需人工确认：脚本只并列原文，不判定优劣或贡献先后",
                "verification": "机器可判定（字段逐字比对）",
            })
    return pairs


def build_related_work(works: List[Dict[str, Any]], cfg: Dict[str, Any],
                       uncertainty: List[str]) -> Dict[str, Any]:
    views: Dict[str, Any] = {}
    for view in ("by_problem", "by_method", "by_technical_route"):
        groups: Dict[str, Dict[str, Any]] = {}
        matched_any = False
        for work in works:
            terms = _match_terms(work, view, cfg)
            if terms:
                matched_any = True
            key = terms[0] if terms else "未归类"
            group = groups.setdefault(key, {
                "dimension": key,
                "matched_terms": [],
                "works": [],
            })
            group["matched_terms"] = _dedup(group["matched_terms"] + terms)
            group["works"].append(_compact_work(work))
        if not matched_any and works:
            uncertainty.append(f"相关工作的 {view} 维度关键词均未命中，分组为「未归类」，需人工确认")
        ordered = sorted(groups.values(), key=lambda g: (g["dimension"] == "未归类", g["dimension"]))
        for group in ordered:
            group["within_group_comparison"] = _compare_pairs(group["works"], cfg)
            group["verification"] = "机器可判定（逐字并列）；结论与适用条件需人工核对原文"
        views[view] = {
            "group_by": view,
            "fields": cfg.get("grouping", {}).get(view, {}).get("fields", []),
            "groups": ordered,
        }
    return views


def build_gaps(works: List[Dict[str, Any]], contributions: List[Dict[str, Any]],
               cfg: Dict[str, Any], uncertainty: List[str]) -> List[Dict[str, Any]]:
    grouped: Dict[str, Dict[str, Any]] = {}
    for work in works:
        limitation = _text(work.get("limitation"))
        wid = _text(work.get("id")) or "(未给出 id)"
        if not limitation:
            uncertainty.append(f"工作 {wid} 缺 limitation，无法由该文献推出研究空白")
            continue
        key = _norm(limitation)
        gap = grouped.setdefault(key, {
            "statement": limitation,
            "derived_from": [],
            "source_fields": ["limitation"],
        })
        gap["derived_from"].append(_source_of(work, "limitation"))

    gaps: List[Dict[str, Any]] = []
    for index, gap in enumerate(grouped.values(), start=1):
        gap_tokens = _tokens(gap["statement"])
        candidates: List[Dict[str, Any]] = []
        for i, contribution in enumerate(contributions):
            text = _text(contribution.get("text"))
            overlap = sorted(gap_tokens & _tokens(text))
            if overlap:
                candidates.append({
                    "contribution_index": i,
                    "text": text,
                    "evidence_locator": _text(contribution.get("evidence_locator")) or None,
                    "overlap_terms": overlap,
                    "mapping_basis": "字面词项重叠（非语义断定）",
                    "verification": "需人工确认",
                })
        if not candidates:
            uncertainty.append(f"空白 G{index} 未找到词项重叠的贡献表述，本文如何填补需作者补充")
        gaps.append({
            "gap_id": f"G{index}",
            "statement": gap["statement"],
            "derived_from": gap["derived_from"],
            "source_fields": gap["source_fields"],
            "filled_by_candidates": candidates,
            "mapping_status": "candidates_only_human_confirm" if candidates else "unmapped",
            "verification": "机器可判定（缺口逐字来自已引文献）；填补关系需人工确认",
        })
    if not gaps:
        uncertainty.append("输入无可用 limitation，未生成任何由文献缺口推出的研究空白")
    return gaps


def build_contributions(contributions: List[Dict[str, Any]],
                        cfg: Dict[str, Any], uncertainty: List[str]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    markers = [str(m) for m in cfg.get("assertion_markers", [])]
    hints = [str(h) for h in cfg.get("locator_hints", [])]
    for i, contribution in enumerate(contributions):
        text = _text(contribution.get("text"))
        locator = _text(contribution.get("evidence_locator"))
        found_markers = [m for m in markers if m.lower() in text.lower()]
        locator_ok = any(h.lower() in locator.lower() for h in hints) if locator else False
        if not text:
            uncertainty.append(f"贡献 {i} 缺 text，无法核对")
        if not locator:
            uncertainty.append(f"贡献 {i} 缺 evidence_locator，断言无法定位证据")
        elif not locator_ok:
            uncertainty.append(f"贡献 {i} 的 evidence_locator 不含可识别定位标记，需人工确认格式")
        if found_markers and not locator:
            uncertainty.append(f"贡献 {i} 含断言性措辞但无证据定位，须补证据或明确标注为作者判断")
        out.append({
            "index": i,
            "text": text,
            "evidence_locator": locator or None,
            "assertion_markers": found_markers,
            "claim_type": "assertive" if found_markers else "descriptive",
            "locator_format_check": "recognized" if locator_ok else "unrecognized_or_missing",
            "verifiability": ("locator_present_human_confirm" if locator_ok
                              else "unsupported_missing_or_bad_locator"),
            "author_judgement_note": ("含断言性措辞；若无证据定位须标注为作者判断"
                                      if found_markers else "无断言性措辞标记"),
            "verification": "机器可判定（定位格式）；与实际方法/图表/实验的对应需人工确认",
        })
    return out


def build_citation_coverage(works: List[Dict[str, Any]], background: List[Dict[str, Any]],
                            gaps: List[Dict[str, Any]], cfg: Dict[str, Any],
                            uncertainty: List[str]) -> Dict[str, Any]:
    cited_ids: set[str] = set()
    for point in background:
        for source in point.get("sources", []):
            cited_ids.add(_text(source.get("work_id")))
    for gap in gaps:
        for source in gap.get("derived_from", []):
            cited_ids.add(_text(source.get("work_id")))

    years = [(work, _year_of(work.get("year"))) for work in works]
    valid_years = [y for _w, y in years if y is not None]
    if not valid_years:
        uncertainty.append("输入工作均无有效年份，无法机器判定近期工作覆盖")
        cutoff = None
    else:
        window = int(cfg.get("coverage", {}).get("recent_window_years", 5))
        cutoff = max(valid_years) - window
    recent = [w.get("id") for w, y in years if y is not None and cutoff is not None and y >= cutoff]
    key = [w.get("id") for w in works if _text(w.get("id")) in cited_ids]
    representative = [w.get("id") for w in works if _text(w.get("venue"))]
    uncited = [_text(w.get("id")) for w in works if _text(w.get("id")) not in cited_ids]
    if uncited:
        uncertainty.append("以下工作未在背景或缺口中被引用：" + "、".join(uncited))

    coverage = cfg.get("coverage", {})
    return {
        "key_works": _dedup([_text(i) for i in key]),
        "representative_works_candidates": _dedup([_text(i) for i in representative]),
        "recent_works": _dedup([_text(i) for i in recent]),
        "uncited_works": _dedup(uncited),
        "counts": {
            "works_total": len(works),
            "key": len(set(key)),
            "representative_candidates": len(set(representative)),
            "recent": len(set(recent)),
            "uncited": len(set(uncited)),
        },
        "criteria": {
            "key": coverage.get("key_definition", ""),
            "representative": coverage.get("representative_definition", ""),
            "recent": f"年份 ≥ {cutoff}" if cutoff is not None else "不可判定",
        },
        "checks": [
            {"check": "每篇工作至少在背景或缺口中被引用一次", "pass": not uncited,
             "verification": "机器可判定"},
            {"check": "至少有一篇近期工作（相对输入最大年份）", "pass": bool(recent),
             "verification": "机器可判定"},
            {"check": "关键/代表作是否真正关键、是否覆盖本方向核心文献", "pass": None,
             "verification": "需人工确认（依赖领域判断）"},
        ],
    }


def build_evidence_items(background: List[Dict[str, Any]], gaps: List[Dict[str, Any]],
                         contributions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """带证据条目：claim / source_id / paragraph_id / location / quote / status。"""
    items: List[Dict[str, Any]] = []
    for i, point in enumerate(background):
        for source in point.get("sources", []):
            items.append({
                "claim": point["point"],
                "source_id": source.get("work_id"),
                "paragraph_id": f"background[{i}]",
                "location": source.get("locator"),
                "quote": source.get("quote"),
                "status": "evidence_present" if source.get("locator") and source.get("quote")
                          else "needs_human_confirm",
            })
        if not point.get("sources"):
            items.append({
                "claim": point["point"],
                "source_id": "input.topic",
                "paragraph_id": f"background[{i}]",
                "location": None,
                "quote": point["point"],
                "status": "input_only",
            })
    for i, gap in enumerate(gaps):
        for source in gap.get("derived_from", []):
            items.append({
                "claim": gap["statement"],
                "source_id": source.get("work_id"),
                "paragraph_id": f"gaps[{i}]",
                "location": source.get("locator"),
                "quote": source.get("quote"),
                "status": "evidence_present" if source.get("locator") and source.get("quote")
                          else "needs_human_confirm",
            })
    for contribution in contributions:
        locator = contribution.get("evidence_locator")
        items.append({
            "claim": contribution["text"],
            "source_id": locator,
            "paragraph_id": f"contributions[{contribution['index']}]",
            "location": locator,
            "quote": contribution["text"],
            "status": "locator_present_human_confirm" if locator else "unverified",
        })
    return items


def assemble(payload: Dict[str, Any], cfg: Dict[str, Any]) -> Dict[str, Any]:
    uncertainty: List[str] = []
    raw_works = payload.get("works", [])
    raw_contributions = payload.get("contributions", [])
    if not isinstance(raw_works, list):
        raise ValueError("works 必须是数组")
    if not isinstance(raw_contributions, list):
        raise ValueError("contributions 必须是数组")
    works = [w for w in raw_works if isinstance(w, dict)]
    if len(works) != len(raw_works):
        uncertainty.append("works 中存在非对象元素，已忽略")
    contributions = [c for c in raw_contributions if isinstance(c, dict)]
    if len(contributions) != len(raw_contributions):
        uncertainty.append("contributions 中存在非对象元素，已忽略")

    required = cfg.get("required_work_fields", [])
    for work in works:
        wid = _text(work.get("id")) or "(未给出 id)"
        missing = [f for f in required if not _text(work.get(f))]
        if missing:
            uncertainty.append(f"工作 {wid} 缺字段：" + "、".join(missing))
    for i, contribution in enumerate(contributions):
        missing = [f for f in cfg.get("required_contribution_fields", []) if not _text(contribution.get(f))]
        if missing:
            uncertainty.append(f"贡献 {i} 缺字段：" + "、".join(missing))

    topic = _text(payload.get("topic"))
    background = build_background(works, topic, cfg, uncertainty)
    related_work = build_related_work(works, cfg, uncertainty)
    gaps = build_gaps(works, contributions, cfg, uncertainty)
    contribution_rows = build_contributions(contributions, cfg, uncertainty)
    coverage = build_citation_coverage(works, background, gaps, cfg, uncertainty)

    filler_hits = _dedup(
        [p for point in background for p in point.get("filler_detected", [])]
        + [p for work in works for p in _has_filler(" ".join(_text(work.get(f)) for f in WORK_FIELDS), cfg)]
    )
    verification = {
        "works_count": len(works),
        "contributions_count": len(contributions),
        "background_points_with_sources": all(bool(p.get("sources")) or p.get("basis") == "input.topic"
                                              for p in background),
        "all_gaps_have_derived_from": all(bool(g.get("derived_from")) for g in gaps),
        "all_contributions_have_locator": all(bool(c.get("evidence_locator")) for c in contribution_rows),
        "banned_filler_phrases_found": filler_hits,
        "uncited_works_count": len(coverage["uncited_works"]),
        "machine_check_only": True,
        "semantic_accuracy": "需人工确认：脚本不判断转述是否忠实、结论是否成立",
    }
    if filler_hits:
        uncertainty.append("输入文本含空转铺垫用语，已禁止作为背景结论：" + "、".join(filler_hits))

    passed = (verification["background_points_with_sources"]
              and verification["all_gaps_have_derived_from"]
              and verification["all_contributions_have_locator"]
              and not filler_hits)
    if not works and not contributions:
        status = "blocked"
        uncertainty.append("输入无 works 与 contributions，无法生成论证骨架")
    else:
        status = "success" if passed and not uncertainty else "partial"

    changes = [
        {"action": "load_input", "by": "argument_build.py",
         "result": f"读取 {len(works)} 篇工作、{len(contributions)} 条贡献，未联网补造文献"},
        {"action": "group_related_work", "by": "argument_build.py",
         "result": "按 argument_fields.json 关键词分组，未命中归为「未归类」"},
        {"action": "derive_gaps", "by": "argument_build.py",
         "result": "缺口逐字取自已引文献 limitation；填补关系仅为词项重叠候选"},
        {"action": "check_coverage", "by": "argument_build.py",
         "result": "仅按输入年份与引用出现计数，代表作需人工确认"},
    ]
    items = build_evidence_items(background, gaps, contribution_rows)
    return {
        "topic": topic,
        "background": background,
        "related_work": related_work,
        "gaps": gaps,
        "contributions": contribution_rows,
        "citation_coverage": coverage,
        "verification": verification,
        "status": status,
        "sources": [{"id": _text(w.get("id")), "quote_locator": _text(w.get("quote_locator")) or None}
                    for w in works],
        "uncertainty": _dedup(uncertainty),
        "changes": changes,
        "change_records": changes,
        "artifacts": [],
        "validation": {
            "local_checks": [
                {"name": "背景要点带来源", "pass": verification["background_points_with_sources"]},
                {"name": "缺口带来源字段", "pass": verification["all_gaps_have_derived_from"]},
                {"name": "贡献带证据定位", "pass": verification["all_contributions_have_locator"]},
                {"name": "无空转铺垫", "pass": not filler_hits},
            ],
            "note": "本地检查结论，不是官方分数；转述准确性与引用实质需人工确认",
        },
        "items": items,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="引言与相关工作的论证骨架构建（防编造）")
    parser.add_argument("--input", required=True, help="输入 JSON 路径或内联 JSON 字符串")
    parser.add_argument("--out", required=True, help="输出 JSON 路径")
    parser.add_argument("--config", default=None, help="可选：argument_fields.json 路径")
    args = parser.parse_args(argv)
    try:
        payload = _load_payload(args.input)
        if args.config:
            cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
        else:
            cfg = json.loads((Path(__file__).resolve().parent.parent / "resources" / "argument_fields.json")
                             .read_text(encoding="utf-8"))
        result = assemble(payload, cfg)
        out = Path(args.out)
        result["artifacts"] = [out.name]
        result["changes"].append({"action": "write_output", "by": "argument_build.py",
                                  "result": f"写入 {out}"})
        result["change_records"] = result["changes"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "out": str(out),
            "status": result["status"],
            "background_points": len(result["background"]),
            "related_work_views": len(result["related_work"]),
            "gaps": len(result["gaps"]),
            "uncertainty": len(result["uncertainty"]),
        }, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI 需要输出可读错误
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
