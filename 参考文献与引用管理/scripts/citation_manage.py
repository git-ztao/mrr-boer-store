#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""citation_manage.py — 引用定位编号同步、可解释去重与参考文献格式渲染。

聚焦「挂得对 / 编得顺 / 收得净 / 对得上」。去重判据按优先级：
DOI 完全相同 > 标题归一+年份+首作者相同 > 题名互译 + preprint_of 指向。
仅凭同名作者绝不合并。所有无法判定的项写入 uncertainty，不伪造元数据。
仅依赖标准库。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

SUPPORTED_STYLES = {"gbt7714-2015", "apa7"}
REQUIRED_FIELDS = ["authors", "title", "year", "venue", "doi", "type"]
PREPRINT_TYPES = {"preprint", "arxiv", "working paper", "working_paper", "预印本"}

TYPE_CODE = {
    "journal": "[J]", "article": "[J]", "期刊": "[J]",
    "book": "[M]", "专著": "[M]", "chapter": "[M]",
    "conference": "[C]", "thesis": "[D]", "dissertation": "[D]",
    "preprint": "[EB/OL]", "arxiv": "[EB/OL]",
    "report": "[R]", "standard": "[S]", "patent": "[P]",
}
DOI_PREFIXES = (
    "https://doi.org/", "http://doi.org/", "https://dx.doi.org/",
    "http://dx.doi.org/", "doi:",
)


def _norm_doi(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    t = value.strip().lower()
    for prefix in DOI_PREFIXES:
        if t.startswith(prefix):
            t = t[len(prefix):]
            break
    return re.sub(r"\s+", "", t)


def _norm_title(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    t = value.strip().lower()
    t = re.sub(r"[^\w]+", " ", t, flags=re.UNICODE)
    return re.sub(r"\s+", "", t)


def _authors_list(value: Any) -> List[str]:
    if isinstance(value, str):
        return [p.strip() for p in re.split(r"[,;；&和]", value) if p.strip()]
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return []


def _surname(value: Any) -> str:
    authors = _authors_list(value)
    if not authors:
        return ""
    first = authors[0]
    if "," in first:
        first = first.split(",")[0].strip()
    else:
        tokens = first.split()
        if len(tokens) > 1:
            # "Smith J" / "张 三"：第二项是首字母或单字，首项为姓；"John Smith"：末项为姓。
            first = tokens[0] if len(tokens[1]) <= 2 else tokens[-1]
    return re.sub(r"[^\w]", "", first, flags=re.UNICODE).lower()


def _year(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        m = re.search(r"(?:19|20)\d{2}", value)
        return int(m.group(0)) if m else None
    return None


def _has_cjk(value: Any) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", str(value or "")))


def _has_latin(value: Any) -> bool:
    return bool(re.search(r"[A-Za-z]{2,}", str(value or "")))


def _parse_input(raw: str) -> Dict[str, Any]:
    src = raw.strip()
    data = json.loads(src) if src.startswith("{") else json.loads(Path(src).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("输入顶层必须是 JSON 对象")
    return data


def _translation_pairs(payload: Dict[str, Any], config: Dict[str, Any]) -> Set[frozenset]:
    raw = payload.get("translation_map", config.get("translation_map"))
    pairs: Set[frozenset] = set()
    if isinstance(raw, dict):
        for a, b in raw.items():
            na, nb = _norm_title(a), _norm_title(b if isinstance(b, str) else "")
            if na and nb:
                pairs.add(frozenset((na, nb)))
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                na, nb = _norm_title(item[0]), _norm_title(item[1])
                if na and nb:
                    pairs.add(frozenset((na, nb)))
            elif isinstance(item, dict):
                na = _norm_title(item.get("zh") or item.get("cn") or item.get("a"))
                nb = _norm_title(item.get("en") or item.get("b"))
                if na and nb:
                    pairs.add(frozenset((na, nb)))
    return pairs


class UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _preprint_link(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    ids = {str(r.get("id")) for r in (a, b) if str(r.get("id") or "")}
    titles = {_norm_title(r.get("title")) for r in (a, b)} - {""}
    dois = {_norm_doi(r.get("doi")) for r in (a, b)} - {""}

    def points(pointer: Any, other: Dict[str, Any]) -> bool:
        p = str(pointer or "").strip()
        if not p:
            return False
        if p in ids:
            return True
        nt = _norm_title(p)
        if nt and nt in titles and nt == _norm_title(other.get("title")):
            return True
        nd = _norm_doi(p)
        return bool(nd and nd in dois and nd == _norm_doi(other.get("doi")))

    return points(a.get("preprint_of"), b) or points(b.get("preprint_of"), a)


def _match_reason(a: Dict[str, Any], b: Dict[str, Any], pairs: Set[frozenset]) -> Optional[str]:
    da, db = _norm_doi(a.get("doi")), _norm_doi(b.get("doi"))
    if da and da == db:
        return "doi_exact"
    ta, tb = _norm_title(a.get("title")), _norm_title(b.get("title"))
    ya, yb = _year(a.get("year")), _year(b.get("year"))
    sa, sb = _surname(a.get("authors")), _surname(b.get("authors"))
    if ta and ta == tb and ya is not None and ya == yb and sa and sa == sb:
        return "title_year_first_author"
    if _preprint_link(a, b) and ta and tb:
        translated = frozenset((ta, tb)) in pairs
        cross_language = (_has_cjk(a.get("title")) and _has_latin(b.get("title"))) or \
                         (_has_cjk(b.get("title")) and _has_latin(a.get("title")))
        if ta == tb or translated or cross_language:
            return "translation_and_preprint"
    return None


def _normalise_record(ref: Dict[str, Any], index: int) -> Dict[str, Any]:
    return {
        "id": str(ref.get("id") or f"ref-{index}"),
        "authors": _authors_list(ref.get("authors")),
        "title": str(ref.get("title") or "").strip(),
        "year": _year(ref.get("year")),
        "venue": str(ref.get("venue") or "").strip(),
        "doi": str(ref.get("doi") or "").strip(),
        "doi_norm": _norm_doi(ref.get("doi")),
        "type": str(ref.get("type") or "").strip(),
        "preprint_of": str(ref.get("preprint_of") or "").strip() or None,
        "_index": index,
    }


def _score(rec: Dict[str, Any]) -> Tuple[int, int, int]:
    published = 0 if rec["type"].lower() in PREPRINT_TYPES else 1
    has_doi = 1 if rec["doi_norm"] else 0
    completeness = sum(
        1 for f in REQUIRED_FIELDS if rec.get(f) not in (None, "", [], {})
    )
    return (published, has_doi, completeness)


def _choose(group: List[Dict[str, Any]]) -> Dict[str, Any]:
    return min(group, key=lambda r: (
        -_score(r)[0], -_score(r)[1], -_score(r)[2], r["_index"]
    ))


def _conflicts(group: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for field in ("title", "year", "doi_norm", "venue", "authors"):
        values = {json.dumps(r.get(field), ensure_ascii=False, sort_keys=True) for r in group}
        if len(values) > 1:
            out.append({
                "field": field,
                "values": [{"id": r["id"], "value": r.get(field)} for r in group],
            })
    return out


def _dedup(records: List[Dict[str, Any]], pairs: Set[frozenset], uncertainty: List[str]):
    uf = UnionFind(len(records))
    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            if _match_reason(records[i], records[j], pairs):
                uf.union(i, j)
            elif _preprint_link(records[i], records[j]):
                uncertainty.append(
                    f"preprint_of 指向成立但题名互译关系无法自动判定，未合并："
                    f"{records[i]['id']} <-> {records[j]['id']}，需人工确认"
                )

    reasons_by_root: Dict[int, Set[str]] = {}
    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            reason = _match_reason(records[i], records[j], pairs)
            if reason:
                reasons_by_root.setdefault(uf.find(i), set()).add(reason)

    groups: Dict[int, List[Dict[str, Any]]] = {}
    for idx, rec in enumerate(records):
        groups.setdefault(uf.find(idx), []).append(rec)
    ordered = sorted(groups.values(), key=lambda g: min(r["_index"] for r in g))
    return ordered, reasons_by_root


def _parse_mark_numbers(mark: str) -> List[int]:
    text = str(mark or "")
    nums = [int(m.group(0)) for m in re.finditer(r"\d+", text)]
    for m in re.finditer(r"(\d+)\s*[-–]\s*(\d+)", text):
        lo, hi = int(m.group(1)), int(m.group(2))
        if lo < hi <= lo + 20:
            nums.extend(range(lo, hi + 1))
    return sorted(set(nums))


def _render_gbt(entry: Dict[str, Any], number: int) -> str:
    authors = ", ".join(entry["authors"]) if entry["authors"] else "［缺失作者］"
    year = entry["year"] if entry["year"] is not None else "［缺失年份］"
    title = entry["title"] or "［缺失题名］"
    venue = entry["venue"] or "［缺失出处］"
    doi = entry["doi_norm"] or "［缺失DOI］"
    code = TYPE_CODE.get(entry["type"].lower(), "[Z]")
    return f"[{number}] {authors}. {title}{code}. {venue}, {year}. DOI:{doi}."


def _render_apa(entry: Dict[str, Any]) -> str:
    authors = entry["authors"] or ["［缺失作者］"]
    if len(authors) == 1:
        who = authors[0]
    elif len(authors) == 2:
        who = authors[0] + " & " + authors[1]
    else:
        who = ", ".join(authors[:-1]) + ", & " + authors[-1]
    year = entry["year"] if entry["year"] is not None else "［缺失年份］"
    title = entry["title"] or "［缺失题名］"
    venue = entry["venue"] or "［缺失出处］"
    tail = f" https://doi.org/{entry['doi_norm']}" if entry["doi_norm"] else ""
    return f"{who} ({year}). {title}. {venue}.{tail}"


def _apa_mark(entry: Dict[str, Any]) -> str:
    author = entry["authors"][0] if entry["authors"] else "?"
    year = entry["year"] if entry["year"] is not None else "?"
    return f"({author}, {year})"


def manage(payload: Dict[str, Any], config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    config = config or {}
    uncertainty: List[str] = []
    raw_refs = payload.get("references")
    raw_cites = payload.get("citations")
    if not isinstance(raw_refs, list):
        raise ValueError("字段 references 必须是数组")
    if not isinstance(raw_cites, list):
        raise ValueError("字段 citations 必须是数组")

    style = payload.get("style", config.get("style", "gbt7714-2015"))
    if style not in SUPPORTED_STYLES:
        uncertainty.append(
            f"style={style!r} 不在支持集合 {sorted(SUPPORTED_STYLES)}，已按 gbt7714-2015 渲染，需人工确认"
        )
        style = "gbt7714-2015"

    records = [
        _normalise_record(r if isinstance(r, dict) else {}, i)
        for i, r in enumerate(raw_refs, start=1)
    ]
    pairs = _translation_pairs(payload, config)
    ordered_groups, reasons_by_root = _dedup(records, pairs, uncertainty)

    references: List[Dict[str, Any]] = []
    canonical_ids: List[str] = []
    dedup_log: List[Dict[str, Any]] = []
    id_to_canonical: Dict[str, str] = {}

    for group in ordered_groups:
        chosen = _choose(group)
        root = min(records.index(m) for m in group)
        basis = sorted(reasons_by_root.get(root, set()))
        cid = chosen["id"]
        canonical_ids.append(cid)
        for member in group:
            id_to_canonical[str(member["id"])] = cid
        entry = {k: v for k, v in chosen.items() if k != "_index"}
        entry["canonical_id"] = cid
        entry["merge_basis"] = basis
        entry["merged_ids"] = [r["id"] for r in group]
        entry["merged_count"] = len(group)
        entry["is_canonical"] = True
        references.append(entry)
        dedup_log.append({
            "canonical_id": cid,
            "merged_ids": [r["id"] for r in group],
            "merge_basis": basis,
            "selected_reason": (
                f"prefer_non_preprint={_score(chosen)[0]}, "
                f"prefer_doi={_score(chosen)[1]}, "
                f"field_completeness={_score(chosen)[2]}, "
                "tie_break=earliest_input_order"
            ),
            "conflicts": _conflicts(group) if len(group) > 1 else [],
        })

    by_id = {e["canonical_id"]: e for e in references}
    old_to_ref: Dict[str, str] = {}
    for i, rec in enumerate(records, start=1):
        old_to_ref[str(i)] = id_to_canonical[rec["id"]]
    for rec in records:
        if str(rec["id"]):
            old_to_ref[str(rec["id"])] = id_to_canonical[rec["id"]]

    body_marks: List[Dict[str, Any]] = []
    citation_map: Dict[str, str] = {}
    new_number: Dict[str, int] = {}
    order: List[str] = []
    orphan_marks: List[Dict[str, Any]] = []
    unresolved_olds: List[str] = []

    def assign(cid: str) -> int:
        if cid not in new_number:
            new_number[cid] = len(new_number) + 1
            order.append(cid)
        return new_number[cid]

    for idx, cite in enumerate(raw_cites, start=1):
        cite = cite if isinstance(cite, dict) else {}
        mark = str(cite.get("mark") or "")
        context = str(cite.get("context") or "")
        if not context.strip():
            uncertainty.append(f"第 {idx} 条引用 context 为空，无法判断“挂得对”，需人工补充")

        resolved: List[str] = []
        if style == "gbt7714-2015":
            for num in _parse_mark_numbers(mark):
                key = str(num)
                if key in old_to_ref:
                    resolved.append(old_to_ref[key])
                    citation_map[key] = str(assign(old_to_ref[key]))
                else:
                    unresolved_olds.append(key)
            if resolved:
                new_mark = "[" + ",".join(
                    str(n) for n in sorted({new_number[c] for c in resolved})
                ) + "]"
            else:
                new_mark = f"[?{mark}]"
        else:
            for rec in records:
                surname = _surname(rec.get("authors"))
                yr = _year(rec.get("year"))
                if surname and surname in mark.lower() and yr is not None and str(yr) in mark:
                    resolved.append(id_to_canonical[rec["id"]])
            resolved = list(dict.fromkeys(resolved))
            if len(resolved) > 1:
                uncertainty.append(f"引用 {mark!r} 匹配到多条文献，已取首条，需人工确认")
                resolved = resolved[:1]
            if resolved:
                new_mark = "; ".join(_apa_mark(by_id[c]) for c in resolved)
                citation_map[mark] = new_mark
            else:
                unresolved_olds.append(mark)
                new_mark = "(?UNRESOLVED?)"

        if not resolved:
            orphan_marks.append({"order": idx, "old_mark": mark, "unresolved": [mark]})
            uncertainty.append(
                f"引用 {mark!r} 无法映射到任何参考文献（order={idx}），保留原标记，需人工确认"
            )
        body_marks.append({
            "order": idx,
            "old_mark": mark,
            "mark": new_mark,
            "context": context,
            "context_preserved": bool(context.strip()),
            "canonical_ids": list(dict.fromkeys(resolved)),
            "unresolved": not bool(resolved),
        })

    for cid in canonical_ids:
        assign(cid)
    bibliography_lines = [
        _render_gbt(by_id[cid], number) if style == "gbt7714-2015" else _render_apa(by_id[cid])
        for number, cid in enumerate(order, start=1)
    ]

    uncited = [cid for cid in canonical_ids if cid not in new_number]
    if uncited:
        uncertainty.append(
            f"以下条目未被正文引用，已追加至文末以保持编号连续，需人工确认是否应删除：{uncited}"
        )

    missing: List[Dict[str, Any]] = []
    for entry in references:
        gaps = [f for f in REQUIRED_FIELDS if entry.get(f) in (None, "", [], {})]
        if gaps:
            missing.append({"id": entry["canonical_id"], "missing": gaps})
            uncertainty.append(
                f"参考文献 {entry['canonical_id']} 缺少必填字段 {gaps}，渲染使用显式缺失标记，需人工补齐"
            )

    dois: Dict[str, List[str]] = {}
    for entry in references:
        if entry["doi_norm"]:
            dois.setdefault(entry["doi_norm"], []).append(entry["canonical_id"])
    dup_dois = {d: ids for d, ids in dois.items() if len(ids) > 1}
    if dup_dois:
        uncertainty.append(f"去重后仍存在重复 DOI：{dup_dois}，需人工确认")

    numbering_cont = sorted(new_number.values()) == list(range(1, len(references) + 1))
    author_only_merge = any(
        "same_author_name_only" in entry["merge_basis"] or "fuzzy_title_only" in entry["merge_basis"]
        for entry in references
    )
    verification = {
        "no_orphan_citations": not orphan_marks,
        "orphan_marks": orphan_marks,
        "unresolved_old_numbers": sorted(set(unresolved_olds)),
        "numbering_continuous": numbering_cont,
        "numbers_assigned": len(new_number),
        "doi_unique": not dup_dois,
        "duplicate_dois": dup_dois,
        "field_completeness": not missing,
        "incomplete_records": missing,
        "uncited_references": uncited,
        "no_author_only_merge": not author_only_merge,
        "style": style,
        "ok": bool(
            not orphan_marks and numbering_cont and not dup_dois
            and not missing and not author_only_merge
        ),
    }
    uncertainty.append(
        "引用是否插在真正需要来源支撑的位置、文献是否真实存在、元数据是否准确、"
        "论断与文献主题结论是否匹配，均无法由本 Skill 机器核验，需人工逐条确认"
    )

    return {
        "status": "success" if not uncertainty else "partial",
        "references": references,
        "citation_map": citation_map,
        "body_marks": body_marks,
        "bibliography": "\n".join(bibliography_lines),
        "verification": verification,
        "dedup_log": dedup_log,
        "uncertainty": uncertainty,
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="参考文献与引用管理：去重、编号同步、格式渲染与一致性核验")
    ap.add_argument("--input", required=True, help="输入 JSON 文件路径或 JSON 字符串")
    ap.add_argument("--out", required=True, help="输出 JSON 路径")
    ap.add_argument("--config", default=None, help="可选：resources/dedup_rules.json 路径")
    args = ap.parse_args(argv)
    try:
        payload = _parse_input(args.input)
        config: Dict[str, Any] = {}
        if args.config:
            config = json.loads(Path(args.config).read_text(encoding="utf-8"))
        result = manage(payload, config)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "out": str(out),
            "references": len(result["references"]),
            "body_marks": len(result["body_marks"]),
            "verification_ok": result["verification"]["ok"],
            "uncertainty_count": len(result["uncertainty"]),
        }, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI 需要输出可读错误
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
