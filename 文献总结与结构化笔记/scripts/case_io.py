#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""case_io.py —统一的赛题输入发现、输出契约写出与结果自检工具。

本文件按题复制，核心函数保持一致；各题仅在 DEFAULT_CONTRACT 上体现字段差异。
不依赖任何第三方库。失败时返回非零退出码并输出可读原因。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

HONESTY_FIELDS = ("status", "sources", "uncertainty", "changes", "change_records", "artifacts", "validation")

# 各题替换为 resources/contract.json 中的字段定义；此处为兜底。
# 与平台实际输出契约对齐：status 取 success/partial/blocked，变更字段为 change_records。
DEFAULT_CONTRACT: Dict[str, Dict[str, Any]] = {
    "case_id": {"type": "string", "required": True, "description": "用例标识，原样保留"},
    "status": {"type": "string", "required": True, "description": "success / partial / blocked，宁可降级不得高报"},
    "sources": {"type": "array", "required": True, "description": "输入文件、source ID、段落 ID 与位置"},
    "uncertainty": {"type": "array", "required": True, "description": "缺失、歧义、冲突、未核验的具体范围"},
    "changes": {"type": "array", "required": True, "description": "变更记录别名，与 change_records 同步"},
    "change_records": {"type": "array", "required": True, "description": "每步动作、工具与真实结果"},
    "artifacts": {"type": "array", "required": True, "description": "实际写入 /app/output 的相对路径"},
    "validation": {"type": "object", "required": True, "description": "本地检查结论，不是官方分数"},
    "items": {"type": "array", "required": True, "description": "带证据的条目，每项含 claim/source_id/paragraph_id/location/quote/status"},
}

TEXT_EXT = {
    ".txt", ".md", ".json", ".jsonl", ".csv", ".tsv", ".xml", ".yaml", ".yml",
    ".tex", ".bib", ".py", ".log", ".ris", ".enw", ".html", ".htm", ".jats",
}


def load_case(path: str | Path) -> Dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"case.json 不存在: {p}")
    try:
        with p.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ValueError(f"case.json 不是合法 JSON ({p}): {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"case.json 顶层必须是对象，实际为 {type(data).__name__}")
    return data


def get_case_id(case: Dict[str, Any]) -> str:
    for key in ("case_id", "id", "caseId", "case_id_str", "example_id"):
        if key in case and case[key] not in (None, ""):
            return str(case[key])
    return "unknown"


def _deep_find_contract(node: Any) -> Dict[str, Any] | None:
    if isinstance(node, dict):
        for key in ("output_contract", "outputContract", "output_schema", "outputs"):
            val = node.get(key)
            if isinstance(val, dict) and val:
                return val
        for val in node.values():
            found = _deep_find_contract(val)
            if found is not None:
                return found
    elif isinstance(node, list):
        for val in node:
            found = _deep_find_contract(val)
            if found is not None:
                return found
    return None


def get_output_contract(case: Dict[str, Any], fallback_path: str | Path | None = None) -> Dict[str, Dict[str, Any]]:
    raw = _deep_find_contract(case)
    if raw is None and fallback_path:
        fp = Path(fallback_path)
        if fp.is_file():
            try:
                with fp.open("r", encoding="utf-8") as fh:
                    obj = json.load(fh)
                raw = obj.get("fields") if isinstance(obj, dict) else None
            except (json.JSONDecodeError, OSError):
                raw = None
    result: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw, dict):
        for name, spec in raw.items():
            if isinstance(spec, dict):
                result[name] = spec
            elif isinstance(spec, str):
                result[name] = {"type": spec, "required": True}
            else:
                result[name] = {"type": "any", "required": True}
    # 契约字段与诚实性字段合并；诚实性字段始终必需。
    for name, spec in DEFAULT_CONTRACT.items():
        if name in result:
            result[name]["required"] = True
        else:
            result[name] = dict(spec)
    return result


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _role_from_name(name: str) -> str:
    low = name.lower()
    if "task" in low or "题面" in name:
        return "task"
    if "case" in low:
        return "case"
    if any(k in low for k in ("config", "设置", "参数")):
        return "config"
    if any(k in low for k in ("log", "日志")):
        return "log"
    if any(k in low for k in ("bib", "ref", "文献")):
        return "reference"
    if any(k in low for k in ("pdf", "paper", "论文", "material", "材料")):
        return "material"
    return "auxiliary"


def discover_materials(
    case: Dict[str, Any],
    input_dir: str | Path | None = None,
    work_dir: str | Path | None = None,
) -> List[Dict[str, Any]]:
    """发现输入材料并给出可核验指纹。不打开未知二进制内容，仅记录元数据。"""
    seen: set[str] = set()
    found: List[Dict[str, Any]] = []

    def add(p: Path, role: str | None = None) -> None:
        try:
            rp = p.resolve()
        except OSError:
            return
        key = str(rp)
        if key in seen or not rp.is_file():
            return
        # 跳过本 Skill 自身产物，避免把输出当输入
        if "/app/output" in key or "/skills/" in key:
            return
        seen.add(key)
        found.append({
            "path": str(rp),
            "role": role or _role_from_name(rp.name),
            "ext": rp.suffix.lower(),
            "size_bytes": rp.stat().st_size,
            "sha256": _sha256(rp),
        })

    roots = []
    if input_dir:
        roots.append(Path(input_dir))
    if work_dir:
        roots.append(Path(work_dir))
    for root in roots:
        if not root.is_dir():
            continue
        for dirpath, _dirnames, filenames in os.walk(root):
            # 限制深度与忽略目录，避免扫到无关大文件
            _dirnames[:] = [d for d in _dirnames if d not in {"node_modules", ".git", "__pycache__", "output"}]
            for fn in filenames:
                p = Path(dirpath) / fn
                if p.suffix.lower() in TEXT_EXT or p.suffix.lower() in {".pdf", ".docx", ".xlsx"}:
                    add(p)

    # case.json 内嵌的内联材料：记录文本摘要，不伪造文件路径
    def walk(node: Any, key_hint: str = "") -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, k)
        elif isinstance(node, list):
            for v in node:
                walk(v, key_hint)
        elif isinstance(node, str) and len(node.strip()) > 0:
            low = key_hint.lower()
            if any(t in low for t in ("text", "content", "abstract", "body", "paragraph", "材料", "正文")):
                found.append({
                    "path": None,
                    "role": "inline:" + key_hint,
                    "ext": ".inline",
                    "size_bytes": len(node.encode("utf-8")),
                    "sha256": hashlib.sha256(node.encode("utf-8")).hexdigest(),
                    "preview": node[:200],
                })

    walk(case)
    return found


def _default_for(spec: Dict[str, Any]) -> Any:
    t = str(spec.get("type", "any")).lower()
    if "array" in t or "list" in t:
        return []
    if "object" in t or "dict" in t:
        return {}
    if "string" in t or "str" in t:
        return ""
    if "number" in t or "integer" in t or "int" in t or "float" in t:
        return 0
    if "boolean" in t or "bool" in t:
        return False
    return None


def emit_result(
    case: Dict[str, Any],
    payload: Dict[str, Any],
    out_dir: str | Path,
    contract: Dict[str, Dict[str, Any]] | None = None,
) -> Path:
    """写出 /app/output/result.json，自动补齐 case_id 与全部契约字段。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    contract = contract or get_output_contract(case)
    result: Dict[str, Any] = dict(payload)
    result["case_id"] = get_case_id(case)

    for name, spec in contract.items():
        if name == "case_id":
            continue
        if name not in result or result[name] is None:
            result[name] = _default_for(spec)

    # 诚实性字段兜底：宁可降级，不得伪造完成状态
    if not result.get("status"):
        result["status"] = "partial"
    if not result.get("sources"):
        result["sources"] = discover_materials(case, "/input", "/app/work")
    if not isinstance(result.get("uncertainty"), list):
        result["uncertainty"] = [str(result.get("uncertainty"))]
    st = str(result["status"])
    if st not in {"success", "partial", "blocked"} and not st.startswith(("success", "partial", "blocked")):
        result["uncertainty"].append("status 非标准取值，已保留原文但需人工确认")
    if not isinstance(result.get("changes"), list):
        result["changes"] = [str(result.get("changes"))]
    # change_records 与 changes 双向同步，避免两套口径
    if not result.get("change_records") and result.get("changes"):
        result["change_records"] = result["changes"]
    if not result.get("changes") and result.get("change_records"):
        result["changes"] = result["change_records"]
    if not isinstance(result.get("change_records"), list):
        result["change_records"] = [str(result.get("change_records"))]
    if not isinstance(result.get("artifacts"), list):
        result["artifacts"] = []
    if not isinstance(result.get("validation"), dict):
        result["validation"] = {"local_checks": [], "note": "本地检查未执行，不代表官方分数"}
    if not isinstance(result.get("items"), list):
        result["items"] = []

    target = out / "result.json"
    with target.open("w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return target


def check_result(path: str | Path, contract: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    p = Path(path)
    issues: List[str] = []
    if not p.is_file():
        return {"ok": False, "missing_fields": list(contract), "issues": [f"result.json 不存在: {p}"]}
    try:
        with p.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, OSError) as exc:
        return {"ok": False, "missing_fields": list(contract), "issues": [f"result.json 无法解析: {exc}"]}

    missing = [k for k in contract if k not in data or data[k] is None]
    for k in missing:
        issues.append(f"缺失字段: {k}")
    cid = data.get("case_id")
    if cid in (None, "", "unknown"):
        issues.append("case_id 缺失或为 unknown")
    st = str(data.get("status", ""))
    if not st:
        issues.append("status 为空")
    elif not st.startswith(("success", "partial", "blocked")):
        issues.append(f"status 非标准取值: {st}")
    elif st.startswith("success") and data.get("uncertainty"):
        issues.append("status=success 但 uncertainty 非空，状态不诚实")
    for key in ("sources", "uncertainty", "changes", "change_records", "artifacts", "items"):
        if not isinstance(data.get(key), list):
            issues.append(f"{key} 不是数组")
    if not isinstance(data.get("validation"), dict):
        issues.append("validation 不是对象")
    if isinstance(data.get("change_records"), list) and isinstance(data.get("changes"), list):
        if data["change_records"] and data["changes"] and data["change_records"] != data["changes"]:
            issues.append("changes 与 change_records 不一致")
    return {"ok": not issues, "missing_fields": missing, "issues": issues}


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="赛题输入输出契约工具")
    ap.add_argument("--case", default="/input/case.json", help="case.json 路径")
    ap.add_argument("--out", default="/app/output", help="输出目录")
    ap.add_argument("--contract", default=None, help="resources/contract.json 路径")
    ap.add_argument("--check-only", action="store_true", help="仅校验已有 result.json")
    args = ap.parse_args(argv)

    try:
        case = load_case(args.case)
        contract = get_output_contract(case, args.contract)
        if args.check_only:
            report = check_result(Path(args.out) / "result.json", contract)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["ok"] else 2
        materials = discover_materials(case, "/input", "/app/work")
        target = emit_result(case, {
            "status": "partial",
            "uncertainty": ["示例运行未处理真实材料"],
            "changes": [{"action": "initialize", "by": "case_io.py", "result": "ok"}],
            "validation": {"local_checks": [], "note": "示例运行未执行领域校验，非官方分数"},
        }, args.out, contract)
        report = check_result(target, contract)
        print(json.dumps({"result": str(target), "materials_found": len(materials), "check": report},
                         ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 2
    except Exception as exc:  # noqa: BLE001 - CLI 需要输出可读错误
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
