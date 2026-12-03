#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""kg_build.py — 由两篇独立论文的文本标注构建可回查的文献知识图谱。

四项关注点：抽得准 / 连得对 / 对得齐 / 查得到回得去。

本题输入约束（脚本强制校验）：
- papers 必须是两篇独立论文，DOI/标题/source_hash 不得相同（同篇 JSON 与 Markdown 不算两篇）；
- 根 DOI/title/authors 只属第一篇，禁止套到第二篇；
- 位置必须是组织方 JATS 段落 ID，本包无 PDF 页码，不得把自建页面 1 称作原 PDF 页；
- 行内公式/上下标已线性化，secondary-publisher.xml 留供核对；不提供图像像素、补充附件或底层数据，不推断其中数值；
- 跨篇相同通用方法/材料术语不自动合并为同一实体；仅同篇多格式不构成跨篇证据。

只依赖 Python 3 标准库。不凭常识补全实体、关系或数值；无法确定项写入 uncertainty。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

SCHEMA_REL = Path(__file__).resolve().parent.parent / "resources" / "graph_schema.json"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_surface(text: str) -> str:
    s = re.sub(r"\s+", " ", str(text).strip()).lower()
    return re.sub(r"[，。；;：:、,.!?！？]+$", "", s).strip()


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
        raise FileNotFoundError(f"领域资源 graph_schema.json 不存在: {fp}")
    try:
        schema = json.loads(fp.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"领域资源不是合法 JSON: {exc}") from exc
    for key in ("entity_types", "relation_types", "query_templates", "validation"):
        if key not in schema:
            raise ValueError(f"领域资源缺少 {key}")
    return schema


# ---------- 输入合法性：两篇独立论文、根元数据、文件与位置 ----------

def validate_papers(payload: Dict[str, Any], schema: Dict[str, Any],
                    uncertain: List[str], changes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    v = schema["validation"]
    raw = payload.get("papers")
    if not isinstance(raw, list) or len(raw) < int(v.get("min_papers", 2)):
        raise ValueError(f"papers 至少需要 {v.get('min_papers', 2)} 篇独立论文")
    papers: List[Dict[str, Any]] = []
    for i, p in enumerate(raw):
        if not isinstance(p, dict):
            raise ValueError(f"papers[{i}] 必须是对象")
        doi, title = p.get("doi"), p.get("title")
        if not doi or not title:
            raise ValueError(f"papers[{i}] 缺少 doi 或 title")
        authors = p.get("authors")
        if not isinstance(authors, list) or not authors:
            uncertain.append(f"papers[{i}]  authors 缺失，作者链路无法核对")
        sh = p.get("source_hash")
        if not sh:
            uncertain.append(f"papers[{i}] 缺少 source_hash，无法确认来源独立性")
        lic = p.get("license")
        if not lic:
            uncertain.append(f"papers[{i}] 未声明 license，可再分发性需人工确认")
        elif lic not in v.get("redistributable_licenses", []):
            uncertain.append(f"papers[{i}] 许可证 {lic} 不在可再分发白名单，需人工确认")
        papers.append({
            "paper_id": p.get("paper_id") or ("primary" if i == 0 else "secondary"),
            "index": i, "doi": doi, "title": title, "authors": authors,
            "source_hash": sh, "license": lic,
        })

    if len({p["doi"] for p in papers}) != len(papers):
        raise ValueError("papers 的 DOI 重复，疑似同一篇论文，不得当作两篇")
    hashes = [p["source_hash"] for p in papers if p["source_hash"]]
    if len(hashes) >= 2 and len(set(hashes)) != len(hashes):
        raise ValueError("papers 的 source_hash 相同，疑似同一篇论文的不同文件格式，不得当作两篇独立论文")
    if len({p["title"] for p in papers}) != len(papers):
        raise ValueError("papers 的 title 重复，疑似同一篇论文")

    root = {k: payload[k] for k in ("doi", "title", "authors") if payload.get(k)}
    if root:
        first, second = papers[0], papers[1]
        match_first = all(first.get(k) == val for k, val in root.items())
        match_second = all(second.get(k) == val for k, val in root.items())
        if match_second and not match_first:
            raise ValueError("根 DOI/title/authors 与第二篇一致，违反『根元数据只属第一篇』")
        if not match_first:
            uncertain.append("根 DOI/title/authors 与 papers[0] 不一致；已以 papers[0] 为准，未套用到第二篇")
        changes.append({"action": "root_metadata_binding", "by": "kg_build.py",
                        "detail": "根 DOI/title/authors 仅绑定到 primary 论文，未传播到 secondary"})
    return papers


def validate_corpus(payload: Dict[str, Any], papers: List[Dict[str, Any]],
                    schema: Dict[str, Any], uncertain: List[str]) -> None:
    v = schema["validation"]

    files = payload.get("files") or []
    names: Set[str] = set()
    for item in files:
        if isinstance(item, str):
            names.add(item)
        elif isinstance(item, dict):
            names.add(str(item.get("path") or item.get("name") or ""))
    missing = [f for f in v.get("expected_files", []) if f not in names]
    if missing:
        uncertain.append("输入未列出/提供材料文件：" + "、".join(missing) +
                         "；secondary-publisher.xml 留供核对线性化公式，未据此推断图像或底层数据")

    manifest = payload.get("manifest") or payload.get("corpus_manifest")
    entries = manifest.get("papers") if isinstance(manifest, dict) else manifest
    if not entries:
        uncertain.append("未提供 corpus-manifest.json 内容，无法按 DOI 交叉核对作者/来源哈希/许可证")
    else:
        for p in papers:
            entry = None
            for e in entries:
                if isinstance(e, dict) and e.get("doi") == p["doi"]:
                    entry = e
                    break
            if not entry:
                uncertain.append(f"corpus-manifest.json 缺少 DOI {p['doi']} 的条目")
                continue
            for field in v.get("required_manifest_fields", []):
                if not entry.get(field):
                    uncertain.append(f"corpus-manifest.json 中 {p['doi']} 缺少 {field}")
                elif entry.get(field) != p.get(field):
                    uncertain.append(f"corpus-manifest.json 与 papers 的 {field} 不一致（DOI {p['doi']}）")

    dump = json.dumps({"entities": payload.get("entities"), "relations": payload.get("relations")},
                      ensure_ascii=False)
    if payload.get("formula_linearized") or any(m in dump for m in v.get("formula_markers", [])):
        uncertain.append("正文行内公式/上下标被线性化，secondary-publisher.xml 留供核对；不提供图像像素、"
                         "补充附件、底层临床或实验数据，不推断其中数值")
    present_excluded = [k for k in v.get("excluded_data_keys", []) if k in payload]
    if present_excluded:
        uncertain.append("输入含 " + "、".join(present_excluded) + " 字段，本包不使用，亦不推断其中数值")


def check_locator(locator: Any, jats_id: Any, label: str, schema: Dict[str, Any],
                  uncertain: List[str]) -> Dict[str, Any]:
    v = schema["validation"]
    info: Dict[str, Any] = {"value": locator, "jats_id": jats_id, "kind": None}
    cand = jats_id or locator
    if not cand:
        uncertain.append(f"{label}: 缺少位置，无法指向组织方 JATS 段落 ID")
        info["kind"] = "missing"
        return info
    if jats_id:
        info["kind"] = "jats"
    elif re.match(str(v.get("jats_locator_pattern", "")), str(cand)):
        info["kind"] = "jats"
    elif re.search(str(v.get("page_locator_pattern", "")), str(cand)):
        uncertain.append(f"{label}: 位置『{cand}』是 PDF 页码形式；本包无 PDF 页码，"
                         "不得把自建页面 1 称作原 PDF 页，须改用 JATS 段落 ID")
        info["kind"] = "page_invalid"
    else:
        uncertain.append(f"{label}: 位置『{cand}』非组织方 JATS 段落 ID")
        info["kind"] = "unrecognised"
    return info


# ---------- 对齐：同篇合并、跨篇不合并 ----------

def alias_target(attr: Any) -> Optional[str]:
    if isinstance(attr, dict):
        for k in ("alias_of", "abbreviation_of", "canonical_of", "same_as"):
            if attr.get(k):
                return str(attr[k])
    if isinstance(attr, str) and any(k in attr for k in ("别名", "缩写", "alias", "abbrev", "aka")):
        m = re.search(r"(?:alias of|abbreviation of|缩写为|别名|aka)\s*[:：]?\s*([\w\u4e00-\u9fff\-]+)", attr, re.I)
        if m:
            return m.group(1)
    return None


def align_entities(records: List[Dict[str, Any]], papers: List[Dict[str, Any]],
                   schema: Dict[str, Any], uncertain: List[str]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, str], Dict[Tuple[str, str], List[str]]]:
    paper_ids = [p["paper_id"] for p in papers]
    exact: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for r in records:
        exact.setdefault((r["paper_id"], r["norm"]), []).append(r)

    rec_cid: Dict[int, str] = {}
    for (pid, norm), items in exact.items():
        etype = items[0]["type"]
        base = _sha(f"{pid}|{etype}|{norm}")[:10]
        cid = f"{pid}:{etype}:{base}"
        explicit = {r.get("canonical_id") for r in items if r.get("canonical_id")}
        if explicit:
            if len(explicit) == 1:
                cid = str(next(iter(explicit)))
            else:
                uncertain.append(f"{pid}/{norm}: 同一表面给出多个 canonical_id，未自动合并，需人工确认")
        for r in items:
            rec_cid[r["index"]] = cid

    by_surface: Dict[Tuple[str, str], List[str]] = {}
    for (pid, norm), items in exact.items():
        cids = {rec_cid[r["index"]] for r in items}
        by_surface[(pid, norm)] = sorted(cids)

    alignments: List[Dict[str, Any]] = []
    explicit_merge_cids: Set[str] = set()
    # 显式别名：仅在同篇内合并；跨篇一律拒绝
    for r in records:
        target = r.get("alias_target")
        if not target:
            continue
        tnorm = normalize_surface(target)
        candidates = by_surface.get((r["paper_id"], tnorm), [])
        if not candidates:
            cross = [pid for pid in paper_ids if by_surface.get((pid, tnorm))]
            if cross:
                alignments.append({"action": "not_merged", "reason": "cross_paper_alias_refused",
                                   "surface": r["surface"], "alias_target": target,
                                   "paper_ids": [r["paper_id"]] + cross})
                uncertain.append(f"{r['surface']} 的别名目标 {target} 位于其他论文；跨篇不合并，需人工确认")
            else:
                uncertain.append(f"{r['surface']} 的 alias_of 目标 {target} 不存在，未合并")
            continue
        if len(candidates) > 1:
            uncertain.append(f"{r['surface']} 的别名目标 {target} 在同篇内不唯一，未合并")
            continue
        from_cid = rec_cid[r["index"]]
        to_cid = candidates[0]
        if from_cid == to_cid:
            continue
        for idx in [i for i, c in rec_cid.items() if c == from_cid]:
            rec_cid[idx] = to_cid
        for key, cids in list(by_surface.items()):
            new = sorted({to_cid if c == from_cid else c for c in cids})
            by_surface[key] = new
        evidence = r.get("merge_evidence") or []
        if not evidence:
            uncertain.append(f"{r['surface']} → {target} 为别名合并但缺少原文依据，需人工确认")
        alignments.append({"action": "merge", "canonical_id": to_cid,
                           "surfaces": [r["surface"], target], "paper_id": r["paper_id"],
                           "merge_evidence": evidence, "basis": "explicit_alias"})
        explicit_merge_cids.add(to_cid)

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for r in records:
        grouped.setdefault(rec_cid[r["index"]], []).append(r)

    nodes: List[Dict[str, Any]] = []
    for cid, items in sorted(grouped.items()):
        rep = items[0]
        aliases = []
        for it in items:
            if it["surface"] not in aliases:
                aliases.append(it["surface"])
        merge_evidence: List[Any] = []
        for it in items:
            for ev in it.get("merge_evidence") or []:
                if ev not in merge_evidence:
                    merge_evidence.append(ev)
        if len(items) > 1 and not merge_evidence:
            merge_evidence = ["normalized_surface_equal_within_same_paper"]
        nodes.append({
            "canonical_id": cid,
            "aliases": aliases,
            "merge_evidence": merge_evidence,
            "locator": rep["locator"],
            "quote": rep.get("quote"),
            "paper_id": rep["paper_id"],
            "type": rep["type"],
            "source_type": rep.get("source_type"),
            "attribution": rep.get("attribution"),
            "surface": rep["surface"],
            "input_indices": [it["index"] for it in items],
        })
        if len(items) > 1 and cid not in explicit_merge_cids:
            alignments.append({"action": "merge", "canonical_id": cid, "surfaces": aliases,
                               "paper_id": rep["paper_id"], "merge_evidence": merge_evidence,
                               "basis": "normalized_surface_equal_within_same_paper"})

    # 同篇疑似别名但无依据：不合并，记 undecidable
    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            a, b = records[i], records[j]
            if a["paper_id"] != b["paper_id"] or rec_cid[a["index"]] == rec_cid[b["index"]]:
                continue
            x, y = a["norm"], b["norm"]
            similar = (x in y or y in x) and min(len(x), len(y)) >= 2
            if similar:
                alignments.append({"action": "not_merged", "reason": "alias_undecidable",
                                   "surfaces": [a["surface"], b["surface"]],
                                   "paper_id": a["paper_id"]})
                uncertain.append(f"同篇术语 {a['surface']} / {b['surface']} 形似但无别名依据，未合并，需人工确认")

    # 跨篇同名：绝不合并为同一物理样品/模型实例/数据集/实验条件（按规范表面去重）
    seen_collisions: Set[str] = set()
    for (pid, norm), items in exact.items():
        others = [p for p in paper_ids if p != pid and (p, norm) in exact]
        if others and norm not in seen_collisions:
            seen_collisions.add(norm)
            alignments.append({"action": "not_merged", "reason": "cross_paper_name_collision",
                               "surface": items[0]["surface"],
                               "paper_ids": sorted([pid] + others)})
            uncertain.append(f"跨篇同名术语 {items[0]['surface']}：相同通用方法/材料术语不代表两篇使用了"
                             "相同物理样品、模型实例、数据集或实验条件，未合并，需人工确认")

    by_id: Dict[str, str] = {}
    for r in records:
        cid = rec_cid[r["index"]]
        for key in (str(r.get("id") or ""), str(r["index"]), r["surface"]):
            if key:
                by_id.setdefault(key, cid)
    return nodes, alignments, by_id, by_surface


def build_edges(records: List[Dict[str, Any]], nodes: List[Dict[str, Any]], by_id: Dict[str, str],
                by_surface: Dict[Tuple[str, str], List[str]], papers: List[Dict[str, Any]],
                payload: Dict[str, Any], schema: Dict[str, Any],
                uncertain: List[str]) -> List[Dict[str, Any]]:
    rel_ids = {str(r["id"]) for r in schema["relation_types"]}
    rel_meta = {str(r["id"]): r for r in schema["relation_types"]}
    node_by_cid = {n["canonical_id"]: n for n in nodes}
    paper_ids = [p["paper_id"] for p in papers]

    def resolve(ref: Any, hint: Any) -> Optional[str]:
        ref_s = str(ref)
        norm = normalize_surface(ref_s)
        # 有 paper_id 时优先按篇内表面解析，避免跨篇同名被全局 id 映射误命中
        if hint:
            cands = by_surface.get((str(hint), norm), [])
            if len(cands) == 1:
                return cands[0]
            if len(cands) > 1:
                return None
        if ref_s in by_id:
            return by_id[ref_s]
        cands: List[str] = []
        for pid in paper_ids:
            cands.extend(by_surface.get((pid, norm), []))
        return cands[0] if len(cands) == 1 else None

    raw = payload.get("relations", [])
    if not isinstance(raw, list):
        raise ValueError("relations 必须是数组")

    edges: List[Dict[str, Any]] = []
    for i, r in enumerate(raw):
        if not isinstance(r, dict):
            uncertain.append(f"relations[{i}] 不是对象，未生成边")
            continue
        label = f"relations[{i}]"
        rtype = str(r.get("type") or "")
        if rtype not in rel_ids:
            uncertain.append(f"{label}: 关系类型 {rtype} 不在五类白名单，已保留并按 undecidable 处理")
        direction = r.get("direction") or "unspecified"
        allowed = rel_meta.get(rtype, {}).get("allowed_directions", [])
        if allowed and "any" not in allowed and direction not in allowed:
            uncertain.append(f"{label}: 方向 {direction} 与 {rtype} 的约定方向 {allowed} 不一致，需人工确认")

        condition = r.get("condition") or []
        if isinstance(condition, str):
            condition = [condition]
        if not isinstance(condition, list):
            condition = [str(condition)]

        raw_ev = r.get("evidence") or []
        if isinstance(raw_ev, (str, dict)):
            raw_ev = [raw_ev]
        evidence: List[Dict[str, Any]] = []
        for j, ev in enumerate(raw_ev):
            if isinstance(ev, str):
                item = {"text": ev, "locator": None, "kind": "unspecified"}
            elif isinstance(ev, dict):
                item = dict(ev)
            else:
                uncertain.append(f"{label}.evidence[{j}] 不是字符串或对象")
                continue
            item["_loc"] = check_locator(item.get("locator"), item.get("jats_id"),
                                         f"{label}.evidence[{j}]", schema, uncertain)
            evidence.append(item)

        src_ref = r.get("source") or r.get("subject") or r.get("from")
        tgt_ref = r.get("target") or r.get("object") or r.get("to")
        if not src_ref or not tgt_ref:
            uncertain.append(f"{label}: 缺少 source/target 端点，未生成边（不猜测端点）")
            continue
        hint = r.get("paper_id")
        src = resolve(src_ref, hint)
        tgt = resolve(tgt_ref, hint)
        if not src or not tgt:
            uncertain.append(f"{label}: 端点 {src_ref}/{tgt_ref} 无法唯一解析（同名冲突或缺 paper_id），未生成边")
            continue
        src_node, tgt_node = node_by_cid[src], node_by_cid[tgt]

        kinds = {str(e.get("kind", "")) for e in evidence}
        if rel_meta.get(rtype, {}).get("non_evidential"):
            strength = "weak"
        elif not evidence:
            strength = "undecidable"
        elif kinds & {"review", "paraphrase", "speculation", "inference", "推测", "综述", "转述"}:
            strength = "indirect"
        elif "direct" in kinds and any(e["_loc"]["kind"] == "jats" for e in evidence):
            strength = "direct"
        else:
            strength = "undecidable"

        cross = src_node["paper_id"] != tgt_node["paper_id"]
        if cross:
            explicit = any(
                e.get("cross_paper") is True or
                (isinstance(e.get("paper_ids"), list) and
                 {src_node["paper_id"], tgt_node["paper_id"]}.issubset(set(e["paper_ids"])))
                for e in evidence
            )
            if not explicit:
                strength = "undecidable"
                uncertain.append(f"{label}: 跨篇关系 {src_ref}→{tgt_ref} 缺少同时覆盖两篇的原文证据；"
                                 "仅同篇多种文件格式不构成跨篇证据")

        if rtype == "supports" and strength != "direct":
            uncertain.append(f"{label}: supports 关系证据为 {strength}，综述转述/推测不作为直接支持证据")

        locator = None
        for e in evidence:
            if e["_loc"]["kind"] == "jats":
                locator = e["_loc"].get("jats_id") or e["_loc"].get("value")
                break
        clean_ev = [{k: v for k, v in e.items() if k != "_loc"} for e in evidence]
        for e, ce in zip(evidence, clean_ev):
            ce["locator_kind"] = e["_loc"]["kind"]

        edges.append({
            "edge_id": f"E-{i:03d}",
            "source": src, "target": tgt,
            "source_surface": src_node["surface"], "target_surface": tgt_node["surface"],
            "type": rtype, "direction": direction, "condition": condition,
            "evidence": clean_ev, "locator": locator,
            "evidence_strength": strength,
            "non_evidential": bool(rel_meta.get(rtype, {}).get("non_evidential")),
            "paper_id": src_node["paper_id"],
            "cross_paper": cross,
        })
    return edges


# ---------- 查询：结果子图 + 支撑证据 + 不可判定关系 ----------

def make_subgraph(node_ids: Set[str], edges: List[Dict[str, Any]],
                  nodes: List[Dict[str, Any]]) -> Dict[str, Any]:
    ids = set(node_ids)
    sub_edges = [e for e in edges if e["source"] in ids and e["target"] in ids]
    sub_nodes = [n for n in nodes if n["canonical_id"] in ids]
    evidence = [{"edge_id": e["edge_id"], "text": ev.get("text"),
                 "locator": ev.get("jats_id") or ev.get("locator"),
                 "kind": ev.get("kind"), "locator_kind": ev.get("locator_kind")}
                for e in sub_edges for ev in e["evidence"]]
    undecidable = [{"edge_id": e["edge_id"], "reason": f"证据强度 {e['evidence_strength']}，不能直接采信"}
                   for e in sub_edges if e["evidence_strength"] != "direct"]
    return {"nodes": sub_nodes, "edges": sub_edges, "evidence": evidence, "undecidable": undecidable}


def run_queries(payload: Dict[str, Any], nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]],
                by_id: Dict[str, str], by_surface: Dict[Tuple[str, str], List[str]],
                papers: List[Dict[str, Any]], schema: Dict[str, Any],
                uncertain: List[str]) -> List[Dict[str, Any]]:
    v = schema["validation"]
    queries = payload.get("queries", [])
    if not isinstance(queries, list) or len(queries) < int(v.get("min_queries", 3)):
        raise ValueError(f"queries 至少需要 {v.get('min_queries', 3)} 条真实查询")
    templates = {str(t["id"]): t for t in schema["query_templates"]}
    node_by_cid = {n["canonical_id"]: n for n in nodes}
    adj: Dict[str, List[Tuple[str, Dict[str, Any]]]] = {}
    for n in nodes:
        adj[n["canonical_id"]] = []
    for e in edges:
        adj.setdefault(e["source"], []).append((e["target"], e))
        adj.setdefault(e["target"], []).append((e["source"], e))

    def resolve(ref: Any, hint: Any) -> Optional[str]:
        ref_s = str(ref)
        norm = normalize_surface(ref_s)
        if hint:
            cands = by_surface.get((str(hint), norm), [])
            if len(cands) == 1:
                return cands[0]
            if len(cands) > 1:
                return None
        if ref_s in by_id:
            return by_id[ref_s]
        cands: List[str] = []
        for p in papers:
            cands.extend(by_surface.get((p["paper_id"], norm), []))
        return cands[0] if len(cands) == 1 else None

    results: List[Dict[str, Any]] = []
    for i, q in enumerate(queries):
        if not isinstance(q, dict):
            uncertain.append(f"queries[{i}] 不是对象，已跳过")
            continue
        qid = str(q.get("id") or f"Q-{i + 1:02d}")
        template = str(q.get("template") or "")
        params = q.get("params") if isinstance(q.get("params"), dict) else {}
        if template not in templates:
            uncertain.append(f"{qid}: 未知查询模板 {template}，已跳过")
            continue
        missing = [p for p in templates[template].get("required_params", []) if p not in params]
        if missing:
            uncertain.append(f"{qid}: 缺少参数 {missing}，已跳过")
            continue
        hint = params.get("paper_id")
        selected: Set[str] = set()
        undec: List[Dict[str, Any]] = []

        if template == "neighbors":
            start = resolve(params["node"], hint)
            if not start:
                uncertain.append(f"{qid}: 节点无法唯一解析，查询无结果")
            else:
                selected.add(start)
                for nb, _e in adj.get(start, []):
                    selected.add(nb)
        elif template == "path":
            s = resolve(params["from"], hint)
            t = resolve(params["to"], hint)
            if not s or not t:
                uncertain.append(f"{qid}: 路径端点无法唯一解析，查询无结果")
            else:
                prev = {s: None}
                queue = deque([s])
                while queue and t not in prev:
                    cur = queue.popleft()
                    for nb, _e in adj.get(cur, []):
                        if nb not in prev:
                            prev[nb] = cur
                            queue.append(nb)
                if t in prev:
                    node = t
                    while node is not None:
                        selected.add(node)
                        node = prev[node]
                else:
                    undec.append({"reason": "两实体间不存在由已抽取边构成的路径"})
        elif template == "support_chain":
            start = resolve(params["node"], hint)
            if not start:
                uncertain.append(f"{qid}: 节点无法唯一解析，查询无结果")
            else:
                selected.add(start)
                queue = deque([start])
                while queue:
                    cur = queue.popleft()
                    for e in edges:
                        if e["type"] == "supports" and e["target"] == cur and e["source"] not in selected:
                            selected.add(e["source"])
                            queue.append(e["source"])
        elif template == "cross_paper_compare":
            norm = normalize_surface(params["surface"])
            matches = []
            for (pid, sn), cids in by_surface.items():
                if sn == norm:
                    matches.extend(cids)
            selected.update(matches)
            pid_set = {node_by_cid[c]["paper_id"] for c in matches if c in node_by_cid}
            if len(pid_set) >= 2:
                undec.append({"reason": "跨篇同名术语不自动合并；相同通用术语不代表相同物理样品/模型实例/数据集/实验条件"})
        elif template == "subgraph_by_type":
            want = str(params["type"])
            selected.update(n["canonical_id"] for n in nodes if n["type"] == want)
            if not selected:
                undec.append({"reason": f"未抽取到类型为 {want} 的节点"})

        subgraph = make_subgraph(selected, edges, nodes)
        subgraph["undecidable"].extend(undec)
        results.append({
            "query_id": qid,
            "template": template,
            "params": params,
            "result_subgraph": {"nodes": subgraph["nodes"], "edges": subgraph["edges"]},
            "evidence": subgraph["evidence"],
            "undecidable": subgraph["undecidable"],
        })
    return results


# ---------- 总装 ----------

def build(payload: Dict[str, Any], schema: Dict[str, Any]) -> Dict[str, Any]:
    uncertain: List[str] = []
    changes: List[Dict[str, Any]] = []
    papers = validate_papers(payload, schema, uncertain, changes)
    validate_corpus(payload, papers, schema, uncertain)

    entity_types = {str(t["id"]) for t in schema["entity_types"]}
    raw_entities = payload.get("entities", [])
    if not isinstance(raw_entities, list):
        raise ValueError("entities 必须是数组")
    paper_ids = {p["paper_id"] for p in papers}
    paper_by_id = {p["paper_id"]: p for p in papers}
    records: List[Dict[str, Any]] = []
    for i, e in enumerate(raw_entities):
        if not isinstance(e, dict):
            raise ValueError(f"entities[{i}] 必须是对象")
        surface = e.get("surface")
        if not isinstance(surface, str) or not surface.strip():
            raise ValueError(f"entities[{i}] 缺少 surface")
        pid = e.get("paper_id")
        if pid not in paper_ids:
            raise ValueError(f"entities[{i}].paper_id 不在 papers 中，无法绑定来源")
        etype = e.get("type")
        if etype not in entity_types:
            uncertain.append(f"entities[{i}] 类型 {etype} 不在六类实体白名单，已标记待人工确认")
        attr = e.get("attribution")
        if isinstance(attr, str) and any(k in attr for k in ("别名", "缩写", "alias", "abbrev", "aka")) and not alias_target(attr):
            uncertain.append(f"entities[{i}] 声明别名但未给出目标，未合并，需人工确认")
        records.append({
            "index": i, "id": e.get("id"), "surface": str(surface), "norm": normalize_surface(surface),
            "type": etype, "source_type": etype, "paper_id": pid,
            "locator": check_locator(e.get("locator"), e.get("jats_id"), f"entities[{i}]", schema, uncertain),
            "quote": e.get("quote"), "attribution": attr,
            "alias_target": alias_target(attr), "canonical_id": e.get("canonical_id"),
            "merge_evidence": e.get("merge_evidence") or [],
        })
        if not e.get("quote"):
            uncertain.append(f"entities[{i}] {surface} 缺少 quote，无法回查原文")

    nodes, alignments, by_id, by_surface = align_entities(records, papers, schema, uncertain)
    edges = build_edges(records, nodes, by_id, by_surface, papers, payload, schema, uncertain)
    query_results = run_queries(payload, nodes, edges, by_id, by_surface, papers, schema, uncertain)

    if payload.get("existing_graph"):
        changes.append({"action": "incremental_update", "by": "kg_build.py",
                        "detail": "已接收 existing_graph；本次只输出新构建结果，未做静默覆盖，差异需人工复核"})
        uncertain.append("提供了 existing_graph，增量合并策略未自动执行，需人工确认后再合并")

    status = "partial: 存在未决项，详见 uncertainty" if uncertain else "success"
    export = {
        "format": "graph-json",
        "schema_version": schema.get("version"),
        "generated_by": "kg_build.py",
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": nodes,
        "edges": edges,
        "metadata": {
            "papers": [{"paper_id": p["paper_id"], "doi": p["doi"], "title": p["title"],
                        "authors": p["authors"], "source_hash": p["source_hash"], "license": p["license"]}
                       for p in papers],
            "position_system": "组织方 JATS 段落 ID；本包无 PDF 页码",
            "no_raw_data": True,
            "note": "跨篇同名术语未自动合并；共现为弱证据，不作为直接证据",
        },
    }
    changes[0:0] = [
        {"action": "validate_corpus", "by": "kg_build.py",
         "detail": "校验两篇独立论文、根元数据归属、manifest/文件清单、JATS 位置与线性化公式说明"},
        {"action": "align_entities", "by": "kg_build.py",
         "detail": "同篇按规范表面与显式别名合并；跨篇同名一律不合并"},
        {"action": "build_edges", "by": "kg_build.py",
         "detail": "按关系白名单、方向、条件与证据强度建边；共现标记为弱证据"},
        {"action": "run_queries", "by": "kg_build.py",
         "detail": f"执行 {len(query_results)} 条查询，输出结果子图、证据与不可判定项"},
    ]
    return {
        "case_id": payload.get("case_id"),
        "status": status,
        "nodes": nodes,
        "edges": edges,
        "alignments": alignments,
        "query_results": query_results,
        "export": export,
        "sources": [{"paper_id": p["paper_id"], "doi": p["doi"], "source_hash": p["source_hash"],
                     "license": p["license"]} for p in papers],
        "uncertainty": uncertain,
        "changes": changes,
        "schema_version": schema.get("version"),
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="两篇独立论文 → 可回查的文献知识图谱")
    ap.add_argument("--input", required=True, help="输入 JSON 文件或 JSON 字符串")
    ap.add_argument("--out", required=True, help="输出 JSON 路径")
    ap.add_argument("--schema", default=None, help="可选：graph_schema.json 路径")
    args = ap.parse_args(argv)
    try:
        payload = load_input(args.input)
        schema = load_schema(args.schema)
        result = build(payload, schema)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"out": str(out), "status": result["status"],
                          "nodes": len(result["nodes"]), "edges": len(result["edges"]),
                          "alignments": len(result["alignments"]),
                          "queries": len(result["query_results"]),
                          "uncertainty": len(result["uncertainty"])}, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
