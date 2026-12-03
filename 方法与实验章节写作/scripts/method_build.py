#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""method_build.py — 方法与实验章节写作骨架构建（防编造守卫）。

把输入的事实卡（带 source 定位）、步骤、数据集、对照实验与限制，整理为：
六节草稿、逐项可追溯的参数表、source 映射、无来源数值清单、复现清单、
具体失效场景限制。所有实质数值与描述只能来自输入，缺失处显式标注。

防编造核心：扫描输入文本中的数值，与带合法 source 的事实数值比对，
凡无来源支撑的数值一律进入 unverifiable_values，绝不写入为确定事实。

仅使用 Python 3 标准库。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

SECTION_ORDER = ("method_steps", "experiment_setup", "parameters", "datasets",
                 "baselines", "reproducibility")


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _is_list(value: Any) -> bool:
    return isinstance(value, list)


def _load_payload(raw: str) -> Dict[str, Any]:
    path = Path(raw)
    data = json.loads(path.read_text(encoding="utf-8") if path.is_file() else raw)
    if not isinstance(data, dict):
        raise ValueError("输入顶层必须是 JSON 对象")
    return data


def _load_config(path: Optional[str]) -> Dict[str, Any]:
    if path:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    return json.loads((Path(__file__).resolve().parent.parent / "resources" / "method_fields.json")
                      .read_text(encoding="utf-8"))


def _valid_source(source: Any, pattern: str) -> bool:
    value = _text(source)
    return bool(value) and bool(re.match(pattern, value))


def _walk_leaves(node: Any, path: str, cfg: Dict[str, Any], out: List[Tuple[str, Any]]) -> None:
    """递归收集叶子值，跳过定位符与结构性键，避免把元数据当数值断言。"""
    excluded = set(cfg.get("exclude_keys", []))
    if isinstance(node, dict):
        for key, value in node.items():
            if key in excluded:
                continue
            _walk_leaves(value, f"{path}.{key}", cfg, out)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            _walk_leaves(value, f"{path}[{i}]", cfg, out)
    elif isinstance(node, (str, int, float)) and not isinstance(node, bool):
        out.append((path, node))


def _normalise_number(token: str) -> str:
    core = token.rstrip("%")
    try:
        return str(float(core))
    except ValueError:
        return token.lower()


def _numbers(text: str, pattern: str) -> set[str]:
    return {_normalise_number(m.group(0)) for m in re.finditer(pattern, text)}


def _source_backed_numbers(payload: Dict[str, Any], cfg: Dict[str, Any]) -> set[str]:
    """只有带合法 source 的结构化取值才支撑数值。

    自由文本字段（步骤 action、限制 scenario 等）即使自带 source 也不能自证数值：
    否则任何“为段落顺畅补出的数”都会因同一行有 locator 而蒙混过关。
    """
    pattern = cfg.get("number_pattern", r"\d+(?:\.\d+)?")
    source_pattern = cfg.get("source_locator_pattern", r"^[^:\s]+:[0-9]+$")
    free_text = set(cfg.get("free_text_fields", [])) | set(cfg.get("exclude_keys", []))
    backed: set[str] = set()
    for root in ("facts", "steps", "datasets", "baselines", "limits"):
        items = payload.get(root, [])
        if not _is_list(items):
            continue
        for item in items:
            if not isinstance(item, dict) or not _valid_source(item.get("source"), source_pattern):
                continue
            leaves: List[Tuple[str, Any]] = []
            _walk_leaves(item, root, cfg, leaves)
            for path, value in leaves:
                if path.split(".")[-1].split("[")[0] in free_text:
                    continue
                backed |= _numbers(str(value), pattern)
    return backed


def find_unverifiable_values(payload: Dict[str, Any], cfg: Dict[str, Any],
                             uncertainty: List[str]) -> List[Dict[str, Any]]:
    pattern = cfg.get("number_pattern", r"\d+(?:\.\d+)?")
    backed = _source_backed_numbers(payload, cfg)
    entries: List[Tuple[str, Any]] = []
    free_text = set(cfg.get("free_text_fields", [])) | set(cfg.get("exclude_keys", []))
    structured_declared = set(cfg.get("declared_structured_roots", ["datasets", "baselines"]))
    # 稿件正文是“为段落顺畅补出数值”最可能出现的位置，单独纳入扫描
    for text_key in ("text", "manuscript_text", "draft_text"):
        if isinstance(payload.get(text_key), str) and payload[text_key].strip():
            entries.append((text_key, payload[text_key]))
    for root in cfg.get("scan_roots", ["facts", "steps", "datasets", "baselines", "limits"]):
        if root not in payload:
            continue
        buf: List[Tuple[str, Any]] = []
        _walk_leaves(payload[root], root, cfg, buf)
        for path, value in buf:
            leaf = path.split(".")[-1].split("[")[0]
            # 数据集/对照的结构化字段（size/version/seed/split 等）是显式声明，
            # 不是自由文本里为段落顺畅补出的数值；其可追溯性另行记录，不进入防编造清单。
            if root in structured_declared and leaf not in free_text:
                continue
            entries.append((path, value))

    hits: Dict[str, Dict[str, Any]] = {}
    for path, value in entries:
        text = str(value)
        for match in re.finditer(pattern, text):
            token = match.group(0)
            key = _normalise_number(token)
            if key in backed:
                continue
            item = hits.setdefault(key, {"value": token, "occurrences": [],
                                         "reason": "输入文本中出现但无合法 source 支撑"})
            start = max(0, match.start() - 24)
            end = min(len(text), match.end() + 24)
            item["occurrences"].append({
                "path": path,
                "value": token,
                "excerpt": text[start:end],
            })
    result = sorted(hits.values(), key=lambda d: (len(d["occurrences"]), d["value"]), reverse=True)
    if result:
        uncertainty.append(f"发现 {len(result)} 个无 source 支撑的数值，已列入 unverifiable_values，禁止写入章节草稿作为事实")
    return result


def _parse_order(value: Any) -> Tuple[bool, int, str]:
    text = _text(value)
    try:
        return (True, int(text), text)
    except (TypeError, ValueError):
        return (False, 10 ** 9, text)


def _sorted_steps(steps: List[Dict[str, Any]], uncertainty: List[str]) -> List[Dict[str, Any]]:
    parsed = []
    for i, step in enumerate(steps):
        ok, number, text = _parse_order(step.get("order"))
        if not ok:
            uncertainty.append(f"steps[{i}].order 不是整数，已按原顺序置于末尾：{text or '(空)'}")
        parsed.append((ok, number, i, step))
    parsed.sort(key=lambda item: (item[0], item[1], item[2]))
    return [item[3] for item in parsed]


def _fact_line(fact: Dict[str, Any], with_source: bool, source_pattern: str) -> str:
    name = _text(fact.get("name")) or "(未给出名称)"
    value = _text(fact.get("value")) or "(未给出取值)"
    unit = _text(fact.get("unit"))
    scope = _text(fact.get("scope")) or "(未给出 scope)"
    line = f"{name} = {value}{(' ' + unit) if unit else ''}（scope: {scope}"
    if with_source:
        source = _text(fact.get("source")) or "(未提供 source)"
        line += f"；source: {source}"
    return line + "）"


def build_parameter_table(facts: List[Dict[str, Any]], cfg: Dict[str, Any],
                          uncertainty: List[str]) -> List[Dict[str, Any]]:
    pattern = cfg.get("source_locator_pattern", r"^[^:\s]+:[0-9]+$")
    rows: List[Dict[str, Any]] = []
    for i, fact in enumerate(facts):
        source = _text(fact.get("source")) or None
        valid = _valid_source(source, pattern)
        if not source:
            uncertainty.append(f"facts[{i}] ({_text(fact.get('name')) or '未命名'}) 缺 source，无法追溯")
        elif not valid:
            uncertainty.append(f"facts[{i}] 的 source 格式不符合 file:line：{source}")
        rows.append({
            "name": _text(fact.get("name")),
            "value": _text(fact.get("value")),
            "unit": _text(fact.get("unit")) or None,
            "scope": _text(fact.get("scope")),
            "source": source,
            "traceable": valid,
            "verification": "机器可判定（source 格式）；取值与配置/日志的一致性需人工确认",
        })
    return rows


def build_traceability(facts: List[Dict[str, Any]], steps: List[Dict[str, Any]],
                       datasets: List[Dict[str, Any]], baselines: List[Dict[str, Any]],
                       cfg: Dict[str, Any], uncertainty: List[str]) -> List[Dict[str, Any]]:
    pattern = cfg.get("source_locator_pattern", r"^[^:\s]+:[0-9]+$")
    rows: List[Dict[str, Any]] = []
    for i, fact in enumerate(facts):
        source = _text(fact.get("source")) or None
        rows.append({"kind": "parameter", "ref": f"facts[{i}]", "name": _text(fact.get("name")),
                     "source": source, "traceable": _valid_source(source, pattern)})
    for i, step in enumerate(steps):
        source = _text(step.get("source")) or None
        if not source:
            uncertainty.append(f"steps[{i}] (order={_text(step.get('order'))}) 未提供 source，步骤到材料的可追溯性需人工确认")
        rows.append({"kind": "step", "ref": f"steps[{i}]", "order": _text(step.get("order")),
                     "source": source, "traceable": _valid_source(source, pattern),
                     "note": "步骤默认无 source 字段；未提供时不猜测出处" if not source else None})
    for root, items in (("datasets", datasets), ("baselines", baselines)):
        for i, item in enumerate(items):
            source = _text(item.get("source")) or None
            if source:
                rows.append({"kind": root[:-1], "ref": f"{root}[{i}]",
                             "name": _text(item.get("name")), "source": source,
                             "traceable": _valid_source(source, pattern)})
    return rows


def build_reproducibility_checklist(facts: List[Dict[str, Any]], cfg: Dict[str, Any],
                                    uncertainty: List[str]) -> List[Dict[str, Any]]:
    pattern = cfg.get("source_locator_pattern", r"^[^:\s]+:[0-9]+$")
    checklist: List[Dict[str, Any]] = []
    for item in cfg.get("reproducibility_items", []):
        keywords = [str(k).lower() for k in item.get("match_keywords", [])]
        evidence: List[Dict[str, Any]] = []
        for fact in facts:
            name = _text(fact.get("name")).lower()
            if any(kw in name for kw in keywords):
                evidence.append({"name": _text(fact.get("name")),
                                 "value": _text(fact.get("value")),
                                 "source": _text(fact.get("source")) or None,
                                 "traceable": _valid_source(fact.get("source"), pattern)})
        covered = bool(evidence)
        if not covered:
            uncertainty.append(f"复现清单缺项：{item.get('label')}（输入 facts 中未命中关键词），需作者补充")
        checklist.append({
            "key": item.get("key"),
            "label": item.get("label"),
            "covered": covered,
            "evidence": evidence,
            "verification": "机器可判定（关键词命中与 source 格式）；内容充分性需人工确认",
        })
    return checklist


def build_limitations(limits: List[Any], cfg: Dict[str, Any],
                      uncertainty: List[str]) -> List[Dict[str, Any]]:
    fields = cfg.get("limit_scenario_fields", [])
    markers = [str(m) for m in cfg.get("limit_concrete_markers", [])]
    out: List[Dict[str, Any]] = []
    for i, limit in enumerate(limits):
        if isinstance(limit, dict):
            scenario = next((_text(limit.get(f)) for f in fields if _text(limit.get(f))), "")
            source = _text(limit.get("source")) or None
        else:
            scenario, source = _text(limit), None
        concrete = any(m.lower() in scenario.lower() for m in markers)
        if not scenario:
            uncertainty.append(f"limits[{i}] 未给出失效场景描述，需作者补充")
        elif not concrete:
            uncertainty.append(f"limits[{i}] 未指向具体失效场景（缺条件/触发语句），需人工确认")
        if not source:
            uncertainty.append(f"limits[{i}] 未提供 source，限制条件的材料依据需人工确认")
        out.append({
            "index": i,
            "failure_scenario": scenario,
            "source": source,
            "concrete_failure_scenario": concrete,
            "basis": "verbatim_from_input.limits",
            "verification": "需人工确认：失效场景是否真实、是否在输入材料中有依据",
        })
    return out


def build_chapter_sections(facts: List[Dict[str, Any]], steps: List[Dict[str, Any]],
                           datasets: List[Dict[str, Any]], baselines: List[Dict[str, Any]],
                           limits: List[Dict[str, Any]], checklist: List[Dict[str, Any]],
                           cfg: Dict[str, Any], uncertainty: List[str]) -> List[Dict[str, Any]]:
    pattern = cfg.get("source_locator_pattern", r"^[^:\s]+:[0-9]+$")
    titles = cfg.get("section_titles", {})
    sections: List[Dict[str, Any]] = []

    def section(key: str, paragraphs: List[str], sources: List[str], needs_review: bool) -> None:
        sections.append({
            "key": key,
            "title": titles.get(key, key),
            "paragraphs": paragraphs,
            "sources": sorted({s for s in sources if s}),
            "needs_human_review": needs_review,
            "draft_only": True,
        })

    required_steps = cfg.get("required_step_fields", [])
    paragraphs: List[str] = []
    step_sources: List[str] = []
    for i, step in enumerate(steps):
        missing = [f for f in required_steps if not _text(step.get(f))]
        if missing:
            uncertainty.append(f"steps[{i}] 缺字段：" + "、".join(missing))
        order = _text(step.get("order")) or "(未提供序号)"
        inputs = _text(step.get("input")) or "（输入未提供 input）"
        action = _text(step.get("action")) or "（输入未提供 action）"
        output = _text(step.get("output")) or "（输入未提供 output）"
        condition = _text(step.get("condition"))
        line = f"步骤 {order}：以「{inputs}」为输入，执行「{action}」，得到「{output}」。"
        if condition:
            line += f" 条件：{condition}。"
        paragraphs.append(line)
        src = _text(step.get("source"))
        step_sources.append(src)
        if src:
            paragraphs[-1] += f"（材料定位：{src}）"
    if not paragraphs:
        paragraphs.append("（输入未提供 steps，方法步骤需作者补充）")
        uncertainty.append("输入未提供 steps，方法步骤一节为空")
    section("method_steps", paragraphs, step_sources, True)

    scope_keywords = [str(k).lower() for k in cfg.get("experiment_scope_keywords", [])]
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for fact in facts:
        scope = _text(fact.get("scope")) or "(未给出 scope)"
        groups.setdefault(scope, []).append(fact)
    experiment_scopes = [s for s in groups if any(kw in s.lower() for kw in scope_keywords)]
    paragraphs = []
    sources = []
    for scope in experiment_scopes:
        lines = [_fact_line(f, False, pattern) for f in groups[scope]]
        paragraphs.append(f"实验设置（scope={scope}）：" + "；".join(lines) + "。")
        sources += [_text(f.get("source")) for f in groups[scope]]
    if not paragraphs:
        paragraphs.append("（输入未提供属于实验/训练/评测 scope 的事实，实验设置需作者补充）")
        uncertainty.append("实验设置一节缺少可判定事实，需作者补充")
    section("experiment_setup", paragraphs, sources, True)

    paragraphs, sources = [], []
    for scope, group in groups.items():
        lines = [_fact_line(f, True, pattern) for f in group]
        paragraphs.append(f"参数与来源（scope={scope}）：" + "；".join(lines) + "。")
        sources += [_text(f.get("source")) for f in group]
    if not paragraphs:
        paragraphs.append("（输入未提供 facts，参数与来源一节为空）")
        uncertainty.append("输入未提供 facts，参数与来源一节为空")
    section("parameters", paragraphs, sources, True)

    required_ds = cfg.get("required_dataset_fields", [])
    paragraphs, sources = [], []
    for i, dataset in enumerate(datasets):
        missing = [f for f in required_ds if not _text(dataset.get(f))]
        if missing:
            uncertainty.append(f"datasets[{i}] 缺字段：" + "、".join(missing))
        name = _text(dataset.get("name")) or "(未给出名称)"
        line = (f"数据集 {name}：版本 {_text(dataset.get('version')) or '（未提供）'}，"
                f"规模 {_text(dataset.get('size')) or '（未提供）'}，"
                f"划分 {_text(dataset.get('split')) or '（未提供）'}，"
                f"随机种子 {_text(dataset.get('seed')) or '（未提供）'}。")
        src = _text(dataset.get("source"))
        if src:
            line += f"（材料定位：{src}）"
            sources.append(src)
        else:
            line += "（未提供 source，版本与划分需核对）"
            uncertainty.append(f"datasets[{i}] 未提供 source，版本与划分需人工核对")
        paragraphs.append(line)
    if not paragraphs:
        paragraphs.append("（输入未提供 datasets，数据集与划分一节为空）")
        uncertainty.append("输入未提供 datasets，数据集与划分一节为空")
    section("datasets", paragraphs, sources, True)

    required_bl = cfg.get("required_baseline_fields", [])
    paragraphs, sources = [], []
    for i, baseline in enumerate(baselines):
        missing = [f for f in required_bl if not _text(baseline.get(f))]
        if missing:
            uncertainty.append(f"baselines[{i}] 缺字段：" + "、".join(missing))
        line = (f"对照方法 {_text(baseline.get('name')) or '(未给出名称)'}："
                f"版本 {_text(baseline.get('version')) or '（未提供）'}，"
                f"预算 {_text(baseline.get('budget')) or '（未提供）'}。")
        src = _text(baseline.get("source"))
        if src:
            line += f"（材料定位：{src}）"
            sources.append(src)
        paragraphs.append(line)
    if not paragraphs:
        paragraphs.append("（输入未提供 baselines，对照实验一节为空）")
        uncertainty.append("输入未提供 baselines，对照实验一节为空")
    section("baselines", paragraphs, sources, True)

    paragraphs, sources = [], []
    for item in checklist:
        evidence = "；".join(f"{e['name']}@{e['source'] or '(无 source)'}" for e in item["evidence"])
        paragraphs.append(f"复现项 {item['label']}：{'已覆盖' if item['covered'] else '未覆盖'}；证据：{evidence or '无'}。")
        sources += [e["source"] for e in item["evidence"]]
    for limit in limits:
        line = f"限制：{limit['failure_scenario'] or '（未提供失效场景）'}"
        if limit.get("source"):
            line += f"（材料定位：{limit['source']}）"
            sources.append(limit["source"])
        if not limit["concrete_failure_scenario"]:
            line += "（未指向具体失效场景，需人工确认）"
        paragraphs.append(line + "。")
    if not limits:
        paragraphs.append("（输入未提供 limits，限制条件需作者补充）")
    section("reproducibility", paragraphs, sources, True)
    return sections


def build_evidence_items(parameter_table: List[Dict[str, Any]], steps: List[Dict[str, Any]],
                         cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """带证据条目：claim / source_id / paragraph_id / location / quote / status。"""
    pattern = cfg.get("source_locator_pattern", r"^[^:\s]+:[0-9]+$")
    items: List[Dict[str, Any]] = []
    for i, row in enumerate(parameter_table):
        items.append({
            "claim": f"{row['name']} = {row['value']}",
            "source_id": row["name"],
            "paragraph_id": f"parameter_table[{i}]",
            "location": row["source"],
            "quote": row["value"],
            "status": "traceable" if row["traceable"] else "unverified",
        })
    for i, step in enumerate(steps):
        action = _text(step.get("action"))
        source = _text(step.get("source")) or None
        items.append({
            "claim": action,
            "source_id": f"step:{_text(step.get('order'))}",
            "paragraph_id": f"method_steps[{i}]",
            "location": source,
            "quote": action,
            "status": "traceable" if _valid_source(source, pattern) else "needs_human_confirm",
        })
    return items


def assemble(payload: Dict[str, Any], cfg: Dict[str, Any]) -> Dict[str, Any]:
    uncertainty: List[str] = []
    collections: Dict[str, List[Any]] = {}
    for name in ("facts", "steps", "datasets", "baselines", "limits"):
        value = payload.get(name, [])
        if not _is_list(value):
            raise ValueError(f"{name} 必须是数组")
        collections[name] = [v for v in value if isinstance(v, dict) or name == "limits"]
        if len(collections[name]) != len(value):
            uncertainty.append(f"{name} 中存在非对象元素，已忽略")

    facts, steps = collections["facts"], collections["steps"]
    datasets, baselines, limits = collections["datasets"], collections["baselines"], collections["limits"]
    required = cfg.get("required_fact_fields", [])
    for i, fact in enumerate(facts):
        missing = [f for f in required if not _text(fact.get(f))]
        if missing:
            uncertainty.append(f"facts[{i}] 缺字段：" + "、".join(missing))

    pattern = cfg.get("source_locator_pattern", r"^[^:\s]+:[0-9]+$")
    unverifiable = find_unverifiable_values(payload, cfg, uncertainty)
    parameter_table = build_parameter_table(facts, cfg, uncertainty)
    ordered_steps = _sorted_steps(steps, uncertainty)
    checklist = build_reproducibility_checklist(facts, cfg, uncertainty)
    limitation_rows = build_limitations(limits, cfg, uncertainty)
    traceability = build_traceability(facts, ordered_steps, datasets, baselines, cfg, uncertainty)
    sections = build_chapter_sections(facts, ordered_steps, datasets, baselines,
                                      limitation_rows, checklist, cfg, uncertainty)

    # 无来源数值若出现在输入原文中，草稿逐段显式加警示，禁止被当作事实引用。
    for section in sections:
        annotated: List[str] = []
        for paragraph in section["paragraphs"]:
            bad = sorted({row["value"] for row in unverifiable
                          if re.search(re.escape(row["value"]), paragraph)})
            if bad:
                paragraph += "（含无来源数值：" + "、".join(bad) + "，禁止作为事实使用，详见 unverifiable_values）"
            annotated.append(paragraph)
        section["paragraphs"] = annotated

    section_text = "\n".join(p for s in sections for p in s["paragraphs"])
    unbacked_in_draft = sorted({u["value"] for u in unverifiable
                                if re.search(re.escape(u["value"]), section_text)})

    verification = {
        "all_facts_have_source": all(_valid_source(f.get("source"), pattern) for f in facts),
        "all_steps_have_required_fields": all(
            all(_text(s.get(f)) for f in cfg.get("required_step_fields", [])) for s in steps),
        "all_datasets_have_required_fields": all(
            all(_text(s.get(f)) for f in cfg.get("required_dataset_fields", [])) for s in datasets),
        "all_baselines_have_required_fields": all(
            all(_text(s.get(f)) for f in cfg.get("required_baseline_fields", [])) for s in baselines),
        "unbacked_number_count": len(unverifiable),
        "draft_numbers_without_source": unbacked_in_draft,
        "reproducibility_items_covered": sum(1 for c in checklist if c["covered"]),
        "reproducibility_items_total": len(checklist),
        "machine_check_only": True,
        "semantic_accuracy": "需人工确认：草稿只拼接输入事实，不验证其与真实实验的一致性",
    }
    passed = (verification["all_facts_have_source"]
              and verification["all_steps_have_required_fields"]
              and verification["all_datasets_have_required_fields"]
              and verification["all_baselines_have_required_fields"]
              and not unverifiable
              and not unbacked_in_draft
              and verification["reproducibility_items_covered"] == verification["reproducibility_items_total"])
    if not facts and not steps:
        status = "blocked"
        uncertainty.append("输入无 facts 与 steps，无法生成章节草稿")
    else:
        status = "success" if passed and not uncertainty else "partial"

    changes = [
        {"action": "load_input", "by": "method_build.py",
         "result": f"读取 {len(facts)} 条事实、{len(steps)} 个步骤，未补造数值"},
        {"action": "scan_numbers", "by": "method_build.py",
         "result": f"扫描输入数值，无来源数值 {len(unverifiable)} 个"},
        {"action": "draft_sections", "by": "method_build.py",
         "result": f"生成 {len(sections)} 节草稿，缺字段写（未提供）并写入 uncertainty"},
        {"action": "check_reproducibility", "by": "method_build.py",
         "result": f"复现五项覆盖 {verification['reproducibility_items_covered']}/{verification['reproducibility_items_total']}"},
    ]
    sources = [{"kind": "fact", "name": _text(f.get("name")), "source": _text(f.get("source")) or None}
               for f in facts]
    sources += [{"kind": k, "source": _text(item.get("source")) or None}
                for k, group in (("step", steps), ("dataset", datasets), ("baseline", baselines))
                for item in group if _text(item.get("source"))]
    return {
        "chapter_sections": sections,
        "parameter_table": parameter_table,
        "traceability": traceability,
        "unverifiable_values": unverifiable,
        "reproducibility_checklist": checklist,
        "limitations": limitation_rows,
        "verification": verification,
        "status": status,
        "sources": sources,
        "uncertainty": uncertainty,
        "changes": changes,
        "change_records": changes,
        "artifacts": [],
        "validation": {
            "local_checks": [
                {"name": "事实均有 source", "pass": verification["all_facts_have_source"]},
                {"name": "无来源数值为空", "pass": not unverifiable},
                {"name": "草稿无无来源数值", "pass": not unbacked_in_draft},
                {"name": "复现五项全覆盖",
                 "pass": verification["reproducibility_items_covered"] == verification["reproducibility_items_total"]},
            ],
            "note": "本地检查结论，不是官方分数；材料一致性与复现充分性需人工确认",
        },
        "items": build_evidence_items(parameter_table, ordered_steps, cfg),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="方法与实验章节写作骨架构建（防编造守卫）")
    parser.add_argument("--input", required=True, help="输入 JSON 路径或内联 JSON 字符串")
    parser.add_argument("--out", required=True, help="输出 JSON 路径")
    parser.add_argument("--config", default=None, help="可选：method_fields.json 路径")
    args = parser.parse_args(argv)
    try:
        payload = _load_payload(args.input)
        cfg = _load_config(args.config)
        result = assemble(payload, cfg)
        out = Path(args.out)
        result["artifacts"] = [out.name]
        result["changes"].append({"action": "write_output", "by": "method_build.py",
                                  "result": f"写入 {out}"})
        result["change_records"] = result["changes"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "out": str(out),
            "status": result["status"],
            "sections": len(result["chapter_sections"]),
            "parameters": len(result["parameter_table"]),
            "unverifiable_values": len(result["unverifiable_values"]),
            "uncertainty": len(result["uncertainty"]),
        }, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI 需要输出可读错误
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
