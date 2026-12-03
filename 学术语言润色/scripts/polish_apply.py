#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""polish_apply.py — 学术文本逐处润色与语义保持校验。

聚焦「改得对 / 说得像 / 没改坏 / 讲得清」四项。按用户给出的 edits 在文本中
逐字定位并替换；定位失败或多重匹配时写入 uncertainty，绝不静默跳过。
数字、单位、引用编号、图表指向、否定词与限定词强度在改前改后逐一比对，
机器可判定项全部写入 verification。仅依赖标准库。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

DEFAULT_CHANGE_TYPES = {
    "grammar", "syntax", "collocation", "punctuation", "wording",
    "terminology", "tone", "clarity", "other",
}
DEFAULT_STYLES = {"journal", "thesis", "fund", "rebuttal", "abstract"}

NUMBER_RE = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?![\w.])")
_UNIT_WORDS = [
    "mol/L", "°C", "μg", "μm", "mg", "mL", "kg", "km", "mm", "cm", "ms",
    "nm", "Hz", "kPa", "Pa", "dB", "mol", "min", "%", "K", "g", "m", "s",
    "L", "V", "W", "J", "N", "h",
]
UNIT_RE = re.compile(
    r"(?<![\w.])\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\s*("
    + "|".join(re.escape(u) for u in sorted(_UNIT_WORDS, key=len, reverse=True))
    + r")(?![A-Za-z])"
)
CITATION_PATTERNS = [
    re.compile(r"\[\s*\d+(?:\s*[,，;；\-–]\s*\d+)*\s*\]"),
    re.compile(r"\(\s*(?:19|20)\d{2}[a-z]?\s*\)"),
    re.compile(r"\b[A-Z][A-Za-z\-]+(?:\s+et\s+al\.?)?[,，]?\s*(?:19|20)\d{2}[a-z]?\b"),
]
FIGURE_TABLE_PATTERNS = [
    re.compile(r"([图表])\s*(\d+(?:\.\d+)?[A-Za-z]?)"),
    re.compile(r"\b(Fig(?:ure)?|Tab(?:le)?)\.?\s*(\d+(?:\.\d+)?[A-Za-z]?)\b", re.I),
]
NEGATION_WORDS = [
    "没有", "并非", "不能", "无法", "不会", "并不", "不", "未", "无", "非",
    "no", "not", "never", "none", "neither", "nor", "cannot", "without",
]
HEDGE_WORDS = [
    "一定程度上", "倾向于", "可能", "或许", "似乎", "部分", "相对", "较",
    "suggested", "suggests", "suggest", "relatively", "partially", "somewhat",
    "possibly", "perhaps", "appears", "likely", "might", "could", "tends",
    "tend", "seems", "may",
]
BOOSTER_WORDS = [
    "significantly", "significant", "demonstrates", "demonstrate", "definitely",
    "absolutely", "confirmed", "proven", "proves", "prove", "always", "clearly",
    "entirely", "显著", "明显", "确实", "证实", "证明", "必然", "完全", "绝对",
    "所有", "均",
]
_QUAL_TOKENS = sorted(
    {(w.lower() if w.isascii() else w) for w in NEGATION_WORDS + HEDGE_WORDS + BOOSTER_WORDS},
    key=len, reverse=True,
)
QUAL_RE = re.compile(
    "|".join(
        (r"\b" + re.escape(t) + r"\b") if t.isascii() else re.escape(t)
        for t in _QUAL_TOKENS
    ),
    re.I,
)
_KIND_ALIAS = {"图": "fig", "figure": "fig", "fig": "fig", "表": "tab", "table": "tab", "tab": "tab"}


def _counts(items: List[str]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for item in items:
        out[item] = out.get(item, 0) + 1
    return dict(sorted(out.items()))


def _numbers(text: str) -> Dict[str, int]:
    return _counts(NUMBER_RE.findall(text))


def _units(text: str) -> Dict[str, int]:
    return _counts(m.group(1) for m in UNIT_RE.finditer(text))


def _citations(text: str) -> Dict[str, int]:
    out: List[str] = []
    for pat in CITATION_PATTERNS:
        out.extend(re.sub(r"\s+", "", m.group(0)) for m in pat.finditer(text))
    return _counts(out)


def _figure_table_refs(text: str) -> Dict[str, int]:
    out: List[str] = []
    for pat in FIGURE_TABLE_PATTERNS:
        for m in pat.finditer(text):
            kind = _KIND_ALIAS.get(m.group(1).lower(), m.group(1).lower())
            out.append(f"{kind}:{m.group(2)}")
    return _counts(out)


def _negation_qualifiers(text: str) -> Dict[str, int]:
    out: List[str] = []
    for m in QUAL_RE.finditer(text):
        token = m.group(0)
        out.append(token.lower() if token.isascii() else token)
    return _counts(out)


EXTRACTORS = {
    "numbers": _numbers,
    "units": _units,
    "citation_marks": _citations,
    "figure_table_refs": _figure_table_refs,
    "negation_qualifiers": _negation_qualifiers,
}


def _parse_input(raw: str) -> Dict[str, Any]:
    src = raw.strip()
    if src.startswith("{"):
        data = json.loads(src)
    else:
        data = json.loads(Path(src).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("输入顶层必须是 JSON 对象")
    return data


def _load_config(path: str | None, uncertainty: List[str]) -> Tuple[set, set]:
    types = set(DEFAULT_CHANGE_TYPES)
    styles = set(DEFAULT_STYLES)
    if not path:
        return types, styles
    try:
        cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        uncertainty.append(f"无法读取 --config，使用内置默认值: {exc}")
        return types, styles
    if isinstance(cfg.get("change_types"), dict):
        types = set(cfg["change_types"].keys())
    if isinstance(cfg.get("styles"), list):
        styles = set(str(s) for s in cfg["styles"])
    return types, styles


def _find_all(text: str, needle: str) -> List[int]:
    if not needle:
        return []
    starts: List[int] = []
    pos = text.find(needle)
    while pos != -1:
        starts.append(pos)
        pos = text.find(needle, pos + 1)
    return starts


def polish(payload: Dict[str, Any], config_path: str | None = None) -> Dict[str, Any]:
    uncertainty: List[str] = []
    text = payload.get("text")
    if not isinstance(text, str):
        raise ValueError("字段 text 必须是字符串（完整文本）")
    edits = payload.get("edits")
    if not isinstance(edits, list):
        raise ValueError("字段 edits 必须是数组")

    style = payload.get("style")
    allowed_types, allowed_styles = _load_config(config_path, uncertainty)
    if style is not None and style not in allowed_styles:
        uncertainty.append(f"style={style!r} 不在允许集合 {sorted(allowed_styles)}，语域按默认处理，需人工确认")
        style = None

    glossary = payload.get("glossary")
    if glossary is None:
        glossary = {}
    if not isinstance(glossary, dict):
        uncertainty.append("glossary 不是对象，已忽略术语一致性检查")
        glossary = {}
    else:
        glossary = {str(k): str(v) for k, v in glossary.items() if isinstance(v, str)}

    before = text
    working = text
    changes: List[Dict[str, Any]] = []
    well_formed = True

    for idx, edit in enumerate(edits, start=1):
        if not isinstance(edit, dict):
            well_formed = False
            uncertainty.append(f"第 {idx} 条 edit 不是对象，已跳过")
            continue
        eid = str(edit.get("id", f"edit-{idx}"))
        original = edit.get("original")
        revised = edit.get("revised")
        etype = edit.get("type")
        reason = edit.get("reason")
        if (
            not isinstance(original, str) or not original
            or not isinstance(revised, str) or not revised
            or original == revised
            or not isinstance(etype, str) or not etype.strip()
            or not isinstance(reason, str) or not reason.strip()
        ):
            well_formed = False
            uncertainty.append(f"edit {eid} 字段不完整或 revised 与 original 相同，已跳过")
            continue
        if etype not in allowed_types:
            uncertainty.append(
                f"edit {eid} 的 type={etype!r} 不在 change_types 标签集合中，需人工确认该修改类型"
            )

        hits_input = _find_all(before, original)
        hits = _find_all(working, original)
        if len(hits) == 0:
            uncertainty.append(
                f"edit {eid} 定位失败：original={original!r} 在当前文本中 0 次命中，未做替换，需人工确认"
            )
            continue
        if len(hits) > 1:
            uncertainty.append(
                f"edit {eid} 多重匹配：original={original!r} 在当前文本中命中 {len(hits)} 处，"
                "无法唯一确定位置，未做替换，需人工指定"
            )
            continue

        start = hits[0]
        end = start + len(original)
        working = working[:start] + revised + working[end:]
        changes.append({
            "id": eid,
            "original": original,
            "revised": revised,
            "type": etype,
            "reason": reason,
            "position": {
                "start": start,
                "end": end,
                "offset_basis": "working_text_at_application_step",
                "step": idx,
                "note": "区间为应用该条 edit 时的工作文本字符下标 [start,end)",
            },
            "occurrences_in_input_text": len(hits_input),
        })

    after = working

    verification: Dict[str, Any] = {}
    all_invariants = True
    for name, extractor in EXTRACTORS.items():
        b = extractor(before)
        a = extractor(after)
        consistent = (b == a)
        all_invariants = all_invariants and consistent
        verification[name] = {"before": b, "after": a, "consistent": consistent}
        if not consistent:
            uncertainty.append(
                f"[{name}] 改前改后不一致：before={json.dumps(b, ensure_ascii=False)} "
                f"after={json.dumps(a, ensure_ascii=False)}，可能违反“没改坏”，需人工确认"
            )

    term_residue: Dict[str, int] = {}
    for variant, canonical in glossary.items():
        n = len(_find_all(after, variant))
        if n:
            term_residue[variant] = n
            uncertainty.append(
                f"术语一致性：非规范写法 {variant!r} 在改后文本中仍出现 {n} 次"
                f"（规范写法 {canonical!r}），需人工确认"
            )
    term_ok = not term_residue
    verification["terminology_consistency"] = {
        "glossary_size": len(glossary),
        "residue": term_residue,
        "consistent": term_ok,
    }

    verification["edits_well_formed"] = well_formed
    if not well_formed:
        uncertainty.append("存在字段不完整或无效的 edit，已跳过该项，需人工补全后重跑")

    complete_records = all(
        {"original", "revised", "type", "reason", "position"}.issubset(c.keys())
        and isinstance(c.get("position"), dict)
        and {"start", "end"}.issubset(c["position"].keys())
        for c in changes
    )
    verification["change_records_complete"] = complete_records

    verification["all_semantic_invariants_hold"] = all_invariants
    verification["ok"] = bool(all_invariants and term_ok and well_formed and complete_records)
    verification["counts"] = {
        "edits_total": len(edits),
        "edits_applied": len(changes),
        "edits_unresolved": len(edits) - len(changes),
        "source_characters": len(before),
        "polished_characters": len(after),
    }

    uncertainty.append(
        "语义等价（原意、限定强度、结论强弱）无法完全机器判定，需人工逐条对照 changes 与上下文确认；"
        "中文数字/序数亦需人工核对"
    )
    if style:
        uncertainty.append(f"目标文体语域 style={style!r} 是否匹配需人工通读确认")

    status = "success" if not uncertainty else "partial"
    return {
        "status": status,
        "polished_text": after,
        "changes": changes,
        "change_records": changes,
        "verification": verification,
        "uncertainty": uncertainty,
    }


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="学术语言润色：逐处应用 edits 并校验语义保持")
    ap.add_argument("--input", required=True, help="输入 JSON 文件路径或 JSON 字符串")
    ap.add_argument("--out", required=True, help="输出 JSON 路径")
    ap.add_argument("--config", default=None, help="可选：resources/change_types.json 路径")
    args = ap.parse_args(argv)
    try:
        payload = _parse_input(args.input)
        result = polish(payload, args.config)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "out": str(out),
            "edits_applied": result["verification"]["counts"]["edits_applied"],
            "edits_unresolved": result["verification"]["counts"]["edits_unresolved"],
            "invariants_hold": result["verification"]["all_semantic_invariants_hold"],
            "uncertainty_count": len(result["uncertainty"]),
        }, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI 需要输出可读错误
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
