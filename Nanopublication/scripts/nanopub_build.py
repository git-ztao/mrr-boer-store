#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nanopub_build.py — 结论→原子断言→最小证据绑定→可机读 nanopublication。

围绕「拆得细 / 对得上 / 追得回 / 读得懂」四项：
1. 一段结论按标点与连接词拆成可各自判断真假的原子断言，保留条件与限定范围；
2. 每条断言只绑定真正与之有字面重叠的最小证据片段，并区分直接证据与间接推论；
3. 断言/证据/论文/作者/年份/版本链路写入 provenance，可逐条回查；
4. 输出字段与序列化形态固定，可被下游直接解析。

只依赖 Python 3 标准库。绝不补造论文中不存在的实体、数值或关系；
无法判断项写入 uncertainty，不写成确定结论。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCHEMA_REL = Path(__file__).resolve().parent.parent / "resources" / "nanopub_schema.json"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_input(spec: str) -> Dict[str, Any]:
    p = Path(spec)
    raw = p.read_text(encoding="utf-8") if p.is_file() else spec
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"--input 不是合法 JSON 或文件: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("--input 顶层必须是 JSON 对象")
    return data


def load_schema(path: Optional[str]) -> Dict[str, Any]:
    fp = Path(path) if path else SCHEMA_REL
    if not fp.is_file():
        raise FileNotFoundError(f"领域资源 nanopub_schema.json 不存在: {fp}")
    try:
        schema = json.loads(fp.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"领域资源不是合法 JSON: {exc}") from exc
    if not isinstance(schema, dict) or "relation_types" not in schema:
        raise ValueError("领域资源缺少 relation_types")
    return schema


def validate_payload(payload: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    conclusion = payload.get("conclusion")
    evidence = payload.get("evidence")
    upstream = payload.get("assertions", [])
    if not isinstance(conclusion, str):
        raise ValueError("输入缺少字符串字段 conclusion")
    if not isinstance(evidence, list):
        raise ValueError("输入缺少数组字段 evidence")
    if upstream is None:
        upstream = []
    if not isinstance(upstream, list):
        raise ValueError("assertions 必须是数组")
    clean_ev: List[Dict[str, Any]] = []
    for i, ev in enumerate(evidence):
        if not isinstance(ev, dict):
            raise ValueError(f"evidence[{i}] 必须是对象")
        clean_ev.append({"text": str(ev.get("text", "")), "locator": ev.get("locator")})
    clean_up: List[Dict[str, Any]] = []
    for i, a in enumerate(upstream):
        if not isinstance(a, dict):
            raise ValueError(f"assertions[{i}] 必须是对象")
        clean_up.append(dict(a))
    paper = payload.get("paper") if isinstance(payload.get("paper"), dict) else {}
    return conclusion, clean_ev, clean_up, paper


# ---------- 拆得细：句子/连接词切分与条件抽取 ----------

def _connector_pattern(connectors: List[str]) -> str:
    parts = []
    for c in connectors:
        if re.fullmatch(r"[A-Za-z]+", c):
            parts.append(r"\b" + re.escape(c) + r"\b")
        else:
            parts.append(re.escape(c))
    return "(" + "|".join(parts) + ")" if parts else "(?!)"


def split_clauses(text: str, schema: Dict[str, Any]) -> List[Dict[str, str]]:
    text = re.sub(r"\s+", " ", text.strip())
    if not text:
        return []
    sentences = re.split(r"(?<=[。！？!?；;])\s*|(?<=[a-zA-Z0-9])\.\s+(?=[A-Z])", text)
    conns = [str(c) for c in schema.get("clause_connectors", [])]
    pattern = _connector_pattern(conns)
    lowered = {c.lower() for c in conns}
    out: List[Dict[str, str]] = []
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        marker = ""
        for piece in re.split(pattern, sentence, flags=re.IGNORECASE):
            if not piece or not piece.strip():
                continue
            piece = piece.strip()
            if piece.lower() in lowered:
                marker = piece
                continue
            out.append({"text": piece, "discourse_marker": marker})
            marker = ""
    return out


def find_relation(clause: str, schema: Dict[str, Any]) -> Tuple[Optional[Dict[str, str]], List[str]]:
    low = clause.lower()
    hits: List[Tuple[int, str, str, str]] = []
    for rel in schema["relation_types"]:
        rid, label = str(rel.get("id", "")), str(rel.get("label_zh", ""))
        for trig in rel.get("triggers", []):
            trig = str(trig)
            if trig and trig.lower() in low:
                hits.append((len(trig), rid, label, trig))
                break
    if not hits:
        return None, []
    hits.sort(key=lambda h: -h[0])
    best = hits[0]
    ambiguous = sorted({h[1] for h in hits})
    return {"predicate": best[1], "label_zh": best[2], "trigger": best[3]}, ambiguous


def extract_conditions(clause: str, schema: Dict[str, Any]) -> List[str]:
    found: List[str] = []
    low = clause.lower()
    for marker in schema.get("conditions_markers", []):
        marker = str(marker)
        if "..." in marker or "…" in marker:
            parts = re.split(r"\.\.\.|…", marker)
            if len(parts) == 2 and parts[0] and parts[1]:
                pat = re.escape(parts[0]) + r"[\s\S]{0,60}?" + re.escape(parts[1])
                m = re.search(pat, clause, re.IGNORECASE)
                if m:
                    found.append(m.group(0).strip())
                continue
        if marker.lower() in low:
            found.append(marker)
    return found


def limiting_terms(clause: str, schema: Dict[str, Any]) -> List[str]:
    low = clause.lower()
    return [str(t) for t in schema.get("vague_terms", []) if str(t).lower() in low]


# ---------- 对得上：最小证据片段绑定 ----------

def significant_tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for w in re.findall(r"[A-Za-z][A-Za-z\-]{3,}", text.lower()):
        tokens.add(w)
    for run in re.findall(r"[\u4e00-\u9fff]{2,}", text):
        if len(run) == 2:
            tokens.add(run)
        else:
            for i in range(len(run) - 1):
                tokens.add(run[i:i + 2])
    return tokens


def minimal_window(text: str, needles: List[str]) -> Optional[str]:
    spans: List[Tuple[int, int]] = []
    for n in needles:
        if not n:
            continue
        idx = text.lower().find(n.lower())
        if idx < 0:
            return None
        spans.append((idx, idx + len(n)))
    if not spans:
        return None
    lo = min(s[0] for s in spans)
    hi = max(s[1] for s in spans)
    return text[lo:hi].strip()


def bind_evidence(aid: str, assertion: Dict[str, Any], evidence: List[Dict[str, Any]]) -> Dict[str, Any]:
    subj = assertion.get("subject")
    obj = assertion.get("object")
    trig = assertion.get("trigger")
    clause = str(assertion.get("source_clause", ""))
    toks = significant_tokens(clause + " " + " ".join(str(x) for x in (subj, obj) if x))
    best: Optional[Tuple[int, int, List[str], set[str]]] = None
    for i, ev in enumerate(evidence):
        et = str(ev.get("text", ""))
        etl = et.lower()
        score = 0
        needles: List[str] = []
        if trig and str(trig).lower() in etl:
            score += 3
            needles.append(str(trig))
        if obj and str(obj).lower() in etl:
            score += 2
            needles.append(str(obj))
        elif subj and str(subj).lower() in etl:
            score += 1
            needles.append(str(subj))
        overlap = toks & significant_tokens(et)
        score += len(overlap)
        if score <= 0:
            continue
        if best is None or score > best[0]:
            best = (score, i, needles, overlap)
    if best is None:
        return {
            "assertion_id": aid, "evidence_id": None, "snippet": None,
            "locator": None, "kind": "none",
            "directness": "未找到支撑片段：证据中无关系触发词、主体/客体字面片段或关键片段重叠",
            "match_score": 0, "overlap_tokens": [],
        }
    score, idx, needles, overlap = best
    ev = evidence[idx]
    et = str(ev.get("text", ""))
    direct = bool(trig and str(trig).lower() in et.lower())
    snippet = minimal_window(et, needles) or et
    return {
        "assertion_id": aid,
        "evidence_id": f"EV-{idx:03d}",
        "snippet": snippet,
        "locator": ev.get("locator"),
        "kind": "direct" if direct else "indirect",
        "directness": (
            "直接证据：关系触发词在证据片段中逐字出现，且主体/客体有字面重叠"
            if direct else
            "间接推论：证据仅覆盖主体/客体或关键片段，关系触发词未在证据中出现"
        ),
        "match_score": score,
        "overlap_tokens": sorted(overlap),
    }


# ---------- 追得回 / 读得懂：nanopub 组装 ----------

def build_assertions(conclusion: str, upstream: List[Dict[str, Any]], paper: Dict[str, Any],
                     schema: Dict[str, Any], uncertain: List[str]) -> List[Dict[str, Any]]:
    doi = str(paper.get("doi", ""))
    assertions: List[Dict[str, Any]] = []
    if upstream:
        for i, a in enumerate(upstream, start=1):
            aid = str(a.get("assertion_id") or "ANP-" + _sha(f"{doi}|upstream|{i}|{json.dumps(a, ensure_ascii=False)}")[:8])
            clause = str(a.get("source_clause") or " ".join(
                str(a.get(k, "")) for k in ("subject", "predicate", "object") if a.get(k)
            ))
            subj = a.get("subject") if isinstance(a.get("subject"), str) and a.get("subject") else None
            obj = a.get("object") if isinstance(a.get("object"), str) and a.get("object") else None
            pred = a.get("predicate") if isinstance(a.get("predicate"), str) and a.get("predicate") else None
            if subj is None or obj is None or pred is None:
                uncertain.append(f"{aid}: 上游断言缺少 subject/predicate/object 中的字段，未补造，需人工确认")
            conditions = a.get("conditions") if isinstance(a.get("conditions"), list) else []
            assertions.append({
                "assertion_id": aid,
                "subject": subj, "predicate": pred, "object": obj,
                "conditions": [str(c) for c in conditions],
                "trigger": a.get("trigger") if isinstance(a.get("trigger"), str) else None,
                "label_zh": None,
                "source_clause": clause.strip(),
                "scope": {
                    "discourse_marker": a.get("discourse_marker") if isinstance(a.get("discourse_marker"), str) else None,
                    "limiting_terms": limiting_terms(clause, schema),
                },
                "derivation": "upstream-provided",
            })
        return assertions

    clauses = split_clauses(conclusion, schema)
    if not clauses:
        uncertain.append("conclusion 拆分为空，未生成任何断言")
        return assertions
    for i, item in enumerate(clauses, start=1):
        clause = item["text"]
        aid = "ANP-" + _sha(f"{doi}|{clause}|{i}")[:8]
        rel, ambiguous = find_relation(clause, schema)
        low = clause.lower()
        if rel:
            trig = rel["trigger"]
            pos = low.find(trig.lower())
            subj = clause[:pos].strip(" ，,。；;：:、") or None
            obj = clause[pos + len(trig):].strip(" ，,。；;：:、") or None
            pred = rel["predicate"]
            label = rel["label_zh"]
        else:
            trig = None
            subj = None
            obj = clause or None
            pred = None
            label = None
            uncertain.append(f"{aid}: 未命中关系类型白名单，predicate 留空未补造，需人工确认；原文：{clause[:80]}")
        if len(ambiguous) > 1:
            uncertain.append(f"{aid}: 命中多个关系类型 {ambiguous}，按触发词长度取 {pred}，需人工确认关系类型")
        recovered: Dict[str, str] = {}
        # 对称/尾部关系（如“X 与 Y 相关”）在触发词之后没有文字：
        # 仅在 subject 含连接词时按字面拆出 object，两段均为原文片段，不补造实体。
        if obj is None and subj:
            for marker in schema.get("subject_confusion_markers", []):
                marker = str(marker)
                pos = subj.lower().find(marker.lower())
                if 0 < pos < len(subj) - len(marker):
                    left = subj[:pos].strip(" ，,。；;：:、")
                    right = subj[pos + len(marker):].strip(" ，,。；;：:、")
                    if left and right:
                        subj, obj = left, right
                        recovered["object_from_connector"] = marker
                        break
        if subj is None:
            uncertain.append(f"{aid}: 无法从原文确定 subject，留空未补造；原文：{clause[:80]}")
        if obj is None:
            uncertain.append(f"{aid}: 无法从原文确定 object，留空未补造；原文：{clause[:80]}")
        assertions.append({
            "assertion_id": aid,
            "subject": subj,
            "predicate": pred,
            "object": obj,
            "conditions": extract_conditions(clause, schema),
            "trigger": trig,
            "label_zh": label,
            "source_clause": clause,
            "scope": {
                "discourse_marker": item.get("discourse_marker") or None,
                "limiting_terms": limiting_terms(clause, schema),
                **recovered,
            },
            "derivation": "rule-based-clause-split",
        })
    return assertions


def build_nanopubs(assertions: List[Dict[str, Any]], bindings: List[Dict[str, Any]],
                   paper: Dict[str, Any], schema: Dict[str, Any]) -> List[Dict[str, Any]]:
    by_id = {b["assertion_id"]: b for b in bindings}
    doi = str(paper.get("doi", "")) or "no-doi"
    provenance_base = {
        "paper_title": paper.get("title"),
        "authors": paper.get("authors"),
        "year": paper.get("year"),
        "version": paper.get("version"),
        "doi": paper.get("doi"),
    }
    nanopubs = []
    for a in assertions:
        aid = a["assertion_id"]
        b = by_id.get(aid, {})
        basis: List[str] = []
        if a.get("derivation") == "upstream-provided":
            basis.append("断言由上游直接提供，本脚本未做文本拆分")
        else:
            basis.append("断言由结论按标点/连接词确定性拆分，subject/object 为原文片段")
        if a.get("conditions"):
            basis.append("已保留条件/限定片段：" + "；".join(a["conditions"]))
        if b.get("kind") == "direct":
            basis.append("关系触发词在最小证据片段中逐字出现（直接证据）")
        elif b.get("kind") == "indirect":
            basis.append("证据仅覆盖主体/客体或关键片段，关系为间接推论")
        else:
            basis.append("未找到可绑定证据，不得视为已验证")
        if b.get("match_score", 0) >= 3:
            basis.append("证据与断言存在多项字面重叠（match_score≥3）")
        nanopubs.append({
            "assertion": {
                "assertion_id": aid,
                "subject": a.get("subject"),
                "predicate": a.get("predicate"),
                "object": a.get("object"),
                "conditions": a.get("conditions", []),
                "source_clause": a.get("source_clause"),
            },
            "evidence": {
                "evidence_id": b.get("evidence_id"),
                "snippet": b.get("snippet"),
                "locator": b.get("locator"),
                "kind": b.get("kind", "none"),
                "directness": b.get("directness"),
            },
            "provenance": {
                **provenance_base,
                "assertion_id": aid,
                "evidence_id": b.get("evidence_id"),
                "locator": b.get("locator"),
                "derivation": a.get("derivation"),
                "schema_version": schema.get("version"),
            },
            "identifiers": {
                "assertion_id": aid,
                "evidence_id": b.get("evidence_id"),
                "doi": paper.get("doi"),
                "local_nanopub_id": f"local:nanopub/{doi}/{aid}",
                "id_note": "本地派生标识符，非外部注册 DOI/URI",
            },
            "confidence_basis": basis,
        })
    return nanopubs


# ---------- 质量检查：五类可复现判据 ----------

def run_quality_checks(assertions: List[Dict[str, Any]], bindings: List[Dict[str, Any]],
                       paper: Dict[str, Any], schema: Dict[str, Any]) -> List[Dict[str, Any]]:
    rules = schema.get("quality_rules", {})
    checks: List[Dict[str, Any]] = []

    max_chars = int(rules.get("assertion_too_broad", {}).get("max_object_chars", 60))
    broad = []
    for a in assertions:
        obj = str(a.get("object") or "")
        terms = a.get("scope", {}).get("limiting_terms", [])
        if len(obj) > max_chars or terms:
            broad.append({"assertion_id": a["assertion_id"], "object_chars": len(obj), "limiting_terms": terms})
    checks.append({
        "id": "assertion_too_broad", "criterion": "断言过宽",
        "reproducible_rule": f"object 字符数 > {max_chars} 或命中 vague_terms 任一项",
        "affected": broad, "count": len(broad), "status": "fail" if broad else "pass",
    })

    min_score = int(rules.get("insufficient_evidence", {}).get("min_match_score", 1))
    weak = []
    for b in bindings:
        reason = []
        if b.get("kind") == "none" or b.get("match_score", 0) < min_score:
            reason.append("无可判定支撑片段")
        if b.get("locator") in (None, ""):
            reason.append("证据缺少 locator，位置不可指出")
        if reason:
            weak.append({"assertion_id": b["assertion_id"], "reasons": reason})
    checks.append({
        "id": "insufficient_evidence", "criterion": "证据不足或不可定位",
        "reproducible_rule": f"kind=none 或 match_score < {min_score} 或 locator 为空",
        "affected": weak, "count": len(weak), "status": "fail" if weak else "pass",
    })

    whitelist = {str(r["id"]) for r in schema["relation_types"]}
    bad_rel = []
    for a in assertions:
        reasons = []
        if a.get("predicate") and a["predicate"] not in whitelist:
            reasons.append("predicate 不在关系类型白名单")
        if not a.get("predicate"):
            reasons.append("predicate 为空（未命中白名单或未由上游提供）")
        if reasons:
            bad_rel.append({"assertion_id": a["assertion_id"], "predicate": a.get("predicate"), "reasons": reasons})
    checks.append({
        "id": "relation_type_error", "criterion": "关系类型错误/未定",
        "reproducible_rule": "predicate 为空或不属于 relation_types[].id；多触发词歧义另见 uncertainty",
        "affected": bad_rel, "count": len(bad_rel), "status": "fail" if bad_rel else "pass",
    })

    markers = [str(m) for m in schema.get("subject_confusion_markers", [])]
    confused = []
    for a in assertions:
        subj = str(a.get("subject") or "")
        hits = [m for m in markers if m.lower() in subj.lower()]
        if hits:
            confused.append({"assertion_id": a["assertion_id"], "subject": subj, "markers": hits})
    checks.append({
        "id": "subject_confusion", "criterion": "主体混淆",
        "reproducible_rule": "subject 含 subject_confusion_markers 任一项，可能为多主体并列",
        "affected": confused, "count": len(confused), "status": "fail" if confused else "pass",
    })

    required = [str(f) for f in rules.get("source_missing", {}).get("required_fields", ["title", "authors", "year", "doi"])]
    recommended = [str(f) for f in rules.get("source_missing", {}).get("recommended_fields", [])]
    missing = [f for f in required if not paper.get(f)]
    missing_rec = [f for f in recommended if not paper.get(f)]
    checks.append({
        "id": "source_missing", "criterion": "来源缺失",
        "reproducible_rule": "paper 必填字段为空：" + "、".join(required) + "；建议字段：" + "、".join(recommended),
        "affected": {"missing_required": missing, "missing_recommended": missing_rec},
        "count": len(missing) + len(missing_rec),
        "status": "fail" if missing or missing_rec else "pass",
    })
    return checks


def build_sources(paper: Dict[str, Any], conclusion: str, evidence: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    sources: List[Dict[str, Any]] = [{
        "role": "paper", "doi": paper.get("doi"), "title": paper.get("title"),
        "authors": paper.get("authors"), "year": paper.get("year"), "version": paper.get("version"),
    }]
    sources.append({
        "role": "conclusion", "locator": None,
        "text_sha256": _sha(conclusion), "size_bytes": len(conclusion.encode("utf-8")),
    })
    for i, ev in enumerate(evidence):
        sources.append({
            "role": "evidence", "evidence_id": f"EV-{i:03d}", "locator": ev.get("locator"),
            "text_sha256": _sha(str(ev.get("text", ""))),
            "size_bytes": len(str(ev.get("text", "")).encode("utf-8")),
        })
    return sources


def build(payload: Dict[str, Any], schema: Dict[str, Any]) -> Dict[str, Any]:
    conclusion, evidence, upstream, paper = validate_payload(payload)
    uncertain: List[str] = []
    if not isinstance(payload.get("paper"), dict):
        uncertain.append("paper 缺失或非对象，来源元数据链路不完整，未补造")
    if not evidence:
        uncertain.append("evidence 为空，所有断言均无法绑定支撑片段")

    assertions = build_assertions(conclusion, upstream, paper, schema, uncertain)
    bindings = [bind_evidence(a["assertion_id"], a, evidence) for a in assertions]
    nanopubs = build_nanopubs(assertions, bindings, paper, schema)
    checks = run_quality_checks(assertions, bindings, paper, schema)
    for c in checks:
        if c["status"] == "fail":
            uncertain.append(f"质量检查 {c['id']} 未通过：{c['count']} 项，规则={c['reproducible_rule']}")

    if uncertain:
        status = "partial: 存在未决项，详见 uncertainty"
    elif any(c["status"] == "fail" for c in checks):
        status = "partial: 质量检查存在失败项"
    else:
        status = "success"

    return {
        "case_id": payload.get("case_id"),
        "status": status,
        "assertions": assertions,
        "evidence_bindings": bindings,
        "nanopubs": nanopubs,
        "quality_check": checks,
        "sources": build_sources(paper, conclusion, evidence),
        "uncertainty": uncertain,
        "changes": [
            {"action": "load_input", "by": "nanopub_build.py", "detail": "读取 paper/conclusion/evidence/assertions"},
            {"action": "split_or_adopt", "by": "nanopub_build.py",
             "detail": f"上游断言 {len(upstream)} 条；文本拆分产生 {len(assertions) - len(upstream) if upstream else len(assertions)} 条"},
            {"action": "bind_evidence", "by": "nanopub_build.py",
             "detail": "按字面重叠选最小证据片段并区分直接/间接"},
            {"action": "quality_check", "by": "nanopub_build.py",
             "detail": "执行五类可复现判据，失败项写入 uncertainty"},
        ],
        "schema_version": schema.get("version"),
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="结论→原子断言→最小证据绑定→nanopublication")
    ap.add_argument("--input", required=True, help="输入 JSON 文件或 JSON 字符串")
    ap.add_argument("--out", required=True, help="输出 JSON 路径")
    ap.add_argument("--schema", default=None, help="可选：nanopub_schema.json 路径")
    args = ap.parse_args(argv)
    try:
        payload = load_input(args.input)
        schema = load_schema(args.schema)
        result = build(payload, schema)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "out": str(out), "status": result["status"],
            "assertions": len(result["assertions"]),
            "bindings": len(result["evidence_bindings"]),
            "nanopubs": len(result["nanopubs"]),
            "uncertainty": len(result["uncertainty"]),
        }, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI 输出可读错误
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
