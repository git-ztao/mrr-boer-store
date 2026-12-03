#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""latex_check.py — LaTeX 源码静态检查与编译日志解析。

面向「编译得通 / 改得对 / 交得可用 / 复现得了」四项关注点：
扫描全部输入文件（不遇第一条错误就停），检查交叉引用、表格列数、数学定界符、
宏包缺失、模板必填项、BibTeX 字段缺失，并解析可选的 compile_log。

只使用 Python 3 标准库。绝不伪造编译状态、版本号或产物；无法判断项进入 uncertainty。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# 内置默认规则（resources/latex_rules.json 存在时以其为准）
# ---------------------------------------------------------------------------

DEFAULT_RULES: Dict[str, Any] = {
    "version": "1.0.embedded",
    "package_dependencies": {
        "graphicx": {"triggers": ["\\includegraphics"]},
        "amsmath": {"triggers": ["\\begin{align}", "\\begin{align*}", "\\eqref", "\\begin{gathered}"]},
        "amssymb": {"triggers": ["\\mathbb", "\\mathfrak", "\\varnothing"]},
        "natbib": {"triggers": ["\\citep", "\\citet", "\\citeauthor", "\\citeyear"]},
        "booktabs": {"triggers": ["\\toprule", "\\midrule", "\\bottomrule"]},
        "multirow": {"triggers": ["\\multirow"]},
        "tabularx": {"triggers": ["\\begin{tabularx}"]},
        "longtable": {"triggers": ["\\begin{longtable}"]},
        "hyperref": {"triggers": ["\\href"]},
        "xeCJK/ctex": {"triggers_cjk": True, "engines": ["xelatex"]},
    },
    "bib_required_fields": {
        "article": ["author", "title", "journal", "year", "volume", "pages"],
        "book": ["author", "title", "publisher", "year"],
        "inproceedings": ["author", "title", "booktitle", "year", "pages"],
        "conference": ["author", "title", "booktitle", "year", "pages"],
        "phdthesis": ["author", "title", "school", "year"],
        "mastersthesis": ["author", "title", "school", "year"],
        "techreport": ["author", "title", "institution", "year"],
        "misc": ["title", "year"],
    },
    "math_environments": [
        "equation", "equation*", "align", "align*", "alignat", "alignat*",
        "gather", "gather*", "multline", "multline*", "eqnarray", "eqnarray*",
        "displaymath", "math", "split", "aligned", "gathered", "cases",
        "matrix", "pmatrix", "bmatrix", "vmatrix", "Vmatrix", "Bmatrix", "smallmatrix",
    ],
    "column_types": ["l", "c", "r", "p", "m", "b", "X", "S"],
    "template_required_example": {
        "name": "example-template",
        "required": ["\\documentclass", "\\begin{document}", "\\end{document}",
                     "\\title", "\\author", "\\maketitle", "\\begin{abstract}"],
    },
    "scope": "静态源码检查 + 编译日志解析；不实际调用 TeX 引擎，不生成 PDF/PNG，不虚构版本号。",
}

REF_CMDS = r"(?:ref|eqref|pageref|autoref|cref|Cref|vref|vpageref|nameref)"
CITE_CMDS = r"(?:cite|citep|citet|citeauthor|citeyear|autocite|textcite|parencite|footcite|nocite)"
STRUCTURAL_ROW_PREFIXES = (
    "\\hline", "\\cline", "\\toprule", "\\midrule", "\\bottomrule",
    "\\caption", "\\label", "\\centering", "\\noalign", "\\specialrule",
)


# ---------------------------------------------------------------------------
# 通用小工具
# ---------------------------------------------------------------------------

def _load_rules(explicit: Optional[str]) -> Tuple[Dict[str, Any], List[str]]:
    """加载规则文件；找不到或解析失败时内建兜底并如实记录。"""
    notes: List[str] = []
    candidates: List[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    candidates.append(Path(__file__).resolve().parent.parent / "resources" / "latex_rules.json")
    for path in candidates:
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    merged = dict(DEFAULT_RULES)
                    merged.update(data)
                    return merged, [f"规则来源: {path}"]
                notes.append(f"规则文件顶层不是对象，已忽略: {path}")
            except (OSError, json.JSONDecodeError) as exc:
                notes.append(f"规则文件读取失败，使用内建规则: {path} ({exc})")
    if explicit:
        notes.append(f"未找到指定规则文件 {explicit}，使用内建规则")
    return dict(DEFAULT_RULES), notes


def _norm_path(path: Any) -> str:
    s = str(path).replace("\\", "/")
    return s.lstrip("./") if s.startswith("./") else s


def _is_tex(path: str) -> bool:
    return path.lower().endswith(".tex")


def _is_bib(path: str) -> bool:
    return path.lower().endswith(".bib")


def _strip_comments(line: str) -> str:
    """去掉未转义的 % 及其后的内容；保留 \\% 等转义。"""
    out: List[str] = []
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "%":
            bs = 0
            k = i - 1
            while k >= 0 and line[k] == "\\":
                bs += 1
                k -= 1
            if bs % 2 == 0:
                break
        out.append(ch)
        i += 1
    return "".join(out)


def _clean_lines(content: str) -> List[str]:
    return [_strip_comments(ln) for ln in content.splitlines()]


def _join_clean(files: List[Dict[str, Any]]) -> str:
    return "\n".join(
        ln for f in files if _is_tex(f["path"])
        for ln in _clean_lines(str(f.get("content", "")))
    )


def _diag(file: str, line: int, severity: str, code: str,
          root_cause: str, fix_suggestion: str) -> Dict[str, Any]:
    return {
        "file": file,
        "line": int(line),
        "severity": severity,
        "code": code,
        "root_cause": root_cause,
        "fix_suggestion": fix_suggestion,
    }


def _skip_braces(text: str, start: int) -> int:
    """text[start] == '{'，返回配对 '}' 之后的下标。"""
    depth = 0
    i = start
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(text)


def _brace_positions(line: str, char: str) -> List[int]:
    """返回未转义 char 的位置（char 为 '{' 或 '}'）。"""
    positions: List[int] = []
    for i, ch in enumerate(line):
        if ch != char:
            continue
        bs = 0
        k = i - 1
        while k >= 0 and line[k] == "\\":
            bs += 1
            k -= 1
        if bs % 2 == 0:
            positions.append(i)
    return positions


# ---------------------------------------------------------------------------
# 1) \ref / \cite 解析
# ---------------------------------------------------------------------------

def _split_keys(raw: str) -> List[str]:
    return [k.strip() for k in raw.split(",") if k.strip()]


def scan_references(files: List[Dict[str, Any]], diags: List[Dict[str, Any]],
                    uncertainty: List[str]) -> Tuple[Dict[str, bool], Dict[str, int], Dict[str, int]]:
    labels: Dict[str, int] = {}
    ref_uses: Dict[str, int] = {}
    bib_keys: Dict[str, int] = {}
    cite_uses: Dict[str, int] = {}

    tex_files = [f for f in files if _is_tex(f["path"])]
    bib_files = [f for f in files if _is_bib(f["path"])]

    for f in tex_files:
        clean = "\n".join(_clean_lines(str(f.get("content", ""))))
        for m in re.finditer(r"\\label\s*\{([^{}]*)\}", clean):
            for key in _split_keys(m.group(1)):
                labels[key] = 0
        for m in re.finditer(r"\\bibitem(?:\[[^\]]*\])?\s*\{([^{}]*)\}", clean):
            for key in _split_keys(m.group(1)):
                bib_keys[key] = 0

    for f in bib_files:
        for entry in parse_bib_entries(str(f.get("content", "")), f["path"]):
            bib_keys[entry["key"]] = 0

    for f in tex_files:
        path = f["path"]
        lines = _clean_lines(str(f.get("content", "")))
        for lineno, line in enumerate(lines, 1):
            for m in re.finditer(r"\\" + REF_CMDS + r"\s*\{([^{}]*)\}", line):
                for key in _split_keys(m.group(1)):
                    ref_uses[key] = ref_uses.get(key, 0) + 1
                    if key not in labels:
                        diags.append(_diag(
                            path, lineno, "error", "REF_UNDEFINED",
                            f"\\ref 引用了不存在的 label “{key}”：全部 .tex 文件中没有 \\label{{{key}}}",
                            f"检查 \\label{{{key}}} 的拼写与所在文件；若 label 由宏生成，请人工确认后补充或改写引用。"
                        ))
            for m in re.finditer(r"\\" + CITE_CMDS + r"\s*(?:\[[^\]]*\])*\s*\{([^{}]*)\}", line):
                for key in _split_keys(m.group(1)):
                    cite_uses[key] = cite_uses.get(key, 0) + 1
                    if key not in bib_keys:
                        diags.append(_diag(
                            path, lineno, "error", "CITE_UNDEFINED",
                            f"\\cite 引用了不存在的文献条目 “{key}”：未找到 \\bibitem{{{key}}} 或 BibTeX @{key}",
                            f"核对 refs.bib 中的条目键名，或补上该文献条目；注意 BibTeX 键区分大小写。"
                        ))

    for key in labels:
        labels[key] = ref_uses.get(key, 0)
    citations: Dict[str, bool] = {}
    for key in sorted(set(cite_uses) | set(bib_keys)):
        citations[key] = key in bib_keys
    return citations, labels, ref_uses


# ---------------------------------------------------------------------------
# 2) BibTeX 条目解析与字段检查
# ---------------------------------------------------------------------------

def parse_bib_entries(content: str, path: str) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    n = len(content)
    i = 0
    skip_kinds = {"string", "preamble", "comment"}
    while i < n:
        at = content.find("@", i)
        if at < 0:
            break
        m = re.match(r"@([A-Za-z]+)\s*\{", content[at:])
        if not m:
            i = at + 1
            continue
        kind = m.group(1).lower()
        brace_start = at + m.end() - 1
        depth = 0
        in_quote = False
        j = brace_start
        while j < n:
            ch = content[j]
            if ch == "\\":
                j += 2
                continue
            if ch == '"':
                in_quote = not in_quote
            if not in_quote:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        break
            j += 1
        if kind in skip_kinds:
            i = j + 1
            continue
        body = content[brace_start + 1:j]
        line = content.count("\n", 0, at) + 1
        d2 = 0
        comma = -1
        k = 0
        while k < len(body):
            ch = body[k]
            if ch == "\\":
                k += 2
                continue
            if ch == "{":
                d2 += 1
            elif ch == "}":
                d2 -= 1
            elif ch == "," and d2 == 0:
                comma = k
                break
            k += 1
        key = body[:comma].strip() if comma >= 0 else body.strip()
        fields: set = set()
        if comma >= 0:
            field_text = body[comma + 1:]
            d = 0
            p = 0
            while p < len(field_text):
                ch = field_text[p]
                if ch == "\\":
                    p += 2
                    continue
                if ch == "{":
                    d += 1
                elif ch == "}":
                    d -= 1
                if d == 0:
                    fm = re.match(r"\s*([A-Za-z][A-Za-z0-9_-]*)\s*=", field_text[p:])
                    if fm:
                        fields.add(fm.group(1).lower())
                        p += fm.end()
                        continue
                p += 1
        entries.append({"type": kind, "key": key, "fields": fields,
                        "line": line, "file": path})
        i = j + 1
    return entries


def scan_bib_fields(files: List[Dict[str, Any]], rules: Dict[str, Any],
                    diags: List[Dict[str, Any]], uncertainty: List[str]) -> int:
    required_map = rules.get("bib_required_fields", DEFAULT_RULES["bib_required_fields"])
    if not isinstance(required_map, dict):
        required_map = DEFAULT_RULES["bib_required_fields"]
    total = 0
    unknown_types: set = set()
    for f in files:
        if not _is_bib(f["path"]):
            continue
        for entry in parse_bib_entries(str(f.get("content", "")), f["path"]):
            total += 1
            req = required_map.get(entry["type"])
            if req is None:
                unknown_types.add(entry["type"])
                continue
            missing = [name for name in req if name not in entry["fields"]]
            for name in missing:
                diags.append(_diag(
                    entry["file"], entry["line"], "warning", "BIB_FIELD_MISSING",
                    f"BibTeX @{entry['type']}{{{entry['key']}}} 缺少字段 “{name}”",
                    f"在条目中补齐 {name} = {{...}}；若确有理由留空，请人工确认模板/参考文献样式是否接受。"
                ))
    if unknown_types:
        uncertainty.append(
            "以下 BibTeX 条目类型无内置必填字段规则，未判定字段完整性: " + ", ".join(sorted(unknown_types))
        )
    return total


# ---------------------------------------------------------------------------
# 3) 表格列数检查
# ---------------------------------------------------------------------------

def _count_tabular_columns(spec: str) -> int:
    s = re.sub(r"[<>@!]\{[^{}]*\}", "", spec)
    s = re.sub(r"\*\{(\d+)\}\{([^{}]*)\}", lambda m: m.group(2) * int(m.group(1)), s)
    count = 0
    i = 0
    while i < len(s):
        ch = s[i]
        if ch in "lcrpmbXSH":
            count += 1
            i += 1
            if ch in "pmbXSH" and i < len(s) and s[i] == "{":
                i = _skip_braces(s, i)
            if ch == "S" and i < len(s) and s[i] == "[":
                end = s.find("]", i)
                i = end + 1 if end >= 0 else i
            continue
        if ch == "{":
            i = _skip_braces(s, i)
            continue
        i += 1
    return count


def _row_column_count(line: str, end_row: bool) -> int:
    clean = _strip_comments(line)
    extra = 0

    def repl(m: "re.Match[str]") -> str:
        nonlocal extra
        extra += int(m.group(1)) - 1
        return ""

    clean = re.sub(r"\\multicolumn\s*\{\s*(\d+)\s*\}", repl, clean)
    amp = 0
    i = 0
    while i < len(clean):
        ch = clean[i]
        if ch == "\\":
            if i + 1 < len(clean) and clean[i + 1] == "\\":
                i += 2
                continue
            i += 2
            continue
        if ch == "&":
            amp += 1
        i += 1
    return amp + 1 + extra


def _has_row_end(line: str) -> bool:
    clean = _strip_comments(line)
    i = 0
    while i < len(clean) - 1:
        if clean[i] == "\\":
            if clean[i + 1] == "\\":
                return True
            i += 2
            continue
        i += 1
    return False


def scan_tables(files: List[Dict[str, Any]], diags: List[Dict[str, Any]],
                uncertainty: List[str]) -> int:
    """逐文件扫描 tabular 列指定与数据行列数，返回检查的 tabular 个数。"""
    checked = 0
    for f in files:
        if not _is_tex(f["path"]):
            continue
        path = f["path"]
        lines = str(f.get("content", "")).splitlines()
        clean = [_strip_comments(ln) for ln in lines]
        for idx, line in enumerate(clean):
            tm = re.search(r"\\begin\s*\{(tabular|tabular\*|tabularx|longtable)\*?\}\s*\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}", line)
            if not tm:
                continue
            checked += 1
            expected = _count_tabular_columns(tm.group(2))
            if expected <= 0:
                uncertainty.append(f"{path}:{idx + 1} 无法解析 tabular 列指定 “{tm.group(2)}”，未判定列数")
                continue
            envname = tm.group(1)
            end_re = re.compile(r"\\end\s*\{" + re.escape(envname) + r"\}")
            buf_amps = 0
            buf_lines = 0
            seen_rows = 0
            k = idx + 1
            while k < len(clean):
                body_line = clean[k]
                if end_re.search(body_line):
                    break
                stripped = body_line.strip()
                if stripped and not any(stripped.startswith(p) for p in STRUCTURAL_ROW_PREFIXES):
                    amp_count = _row_column_count(body_line, end_row=False)
                    if amp_count > 0:
                        buf_amps += amp_count - 1
                        buf_lines += 1
                if _has_row_end(body_line):
                    if buf_lines > 0:
                        seen_rows += 1
                        actual = buf_amps + 1
                        if actual != expected:
                            diags.append(_diag(
                                path, k + 1, "error", "TABLE_COLUMN_MISMATCH",
                                f"表格数据行列数为 {actual}，但 \\begin{{{tm.group(1)}}}{{{tm.group(2)}}} 指定了 {expected} 列",
                                f"核对每行的 & 分隔数、\\multicolumn 跨度与列指定；必要时调整列格式或补齐缺失单元格。"
                            ))
                    buf_amps = 0
                    buf_lines = 0
                k += 1
            if buf_lines > 0:
                seen_rows += 1
                actual = buf_amps + 1
                if actual != expected:
                    diags.append(_diag(
                        path, min(k, len(clean)), "error", "TABLE_COLUMN_MISMATCH",
                        f"表格末行列数为 {actual}，但列指定为 {expected} 列",
                        "核对最后一行 & 分隔数与 \\multicolumn 跨度，或调整列指定。"
                    ))
            if seen_rows == 0:
                uncertainty.append(f"{path}:{idx + 1} tabular 环境中未找到数据行，未判定列数一致性")
    return checked


# ---------------------------------------------------------------------------
# 4) 数学定界符与环境/括号平衡
# ---------------------------------------------------------------------------

def scan_math_and_balance(files: List[Dict[str, Any]], rules: Dict[str, Any],
                          diags: List[Dict[str, Any]], uncertainty: List[str]) -> None:
    math_envs = set(rules.get("math_environments", DEFAULT_RULES["math_environments"]))
    for f in files:
        if not _is_tex(f["path"]):
            continue
        path = f["path"]
        lines = _clean_lines(str(f.get("content", "")))
        bracket_open_line: Optional[int] = None
        bracket_depth = 0
        dollar_open = False
        dollar_line = 0
        brace_depth = 0
        brace_open_line = 0
        env_stack: List[Tuple[str, int]] = []

        for lineno, line in enumerate(lines, 1):
            # 4a) \[ ... \]
            i = 0
            while i < len(line) - 1:
                if line[i] == "\\" and line[i + 1] in "[]":
                    bs = 0
                    k = i - 1
                    while k >= 0 and line[k] == "\\":
                        bs += 1
                        k -= 1
                    if bs % 2 == 0:
                        if line[i + 1] == "[":
                            if bracket_depth == 0:
                                bracket_open_line = lineno
                            bracket_depth += 1
                        else:
                            if bracket_depth == 0:
                                diags.append(_diag(
                                    path, lineno, "error", "MATH_DELIMITER_STRAY",
                                    "出现无配对的 \\]（没有对应的 \\[）",
                                    "删除多余的 \\]，或在前面补上 \\[ 并确认配对。"
                                ))
                            else:
                                bracket_depth -= 1
                    i += 2
                    continue
                i += 1

            # 4b) $ 配对（忽略 \$）
            i = 0
            while i < len(line):
                if line[i] == "$":
                    bs = 0
                    k = i - 1
                    while k >= 0 and line[k] == "\\":
                        bs += 1
                        k -= 1
                    if bs % 2 == 0:
                        dollar_open = not dollar_open
                        if dollar_open:
                            dollar_line = lineno
                i += 1

            # 4c) 花括号平衡（含 \{ \} 转义）
            for pos in _brace_positions(line, "{"):
                if brace_depth == 0:
                    brace_open_line = lineno
                brace_depth += 1
            for _pos in _brace_positions(line, "}"):
                brace_depth -= 1
                if brace_depth < 0:
                    diags.append(_diag(
                        path, lineno, "warning", "BRACE_EXTRA_CLOSE",
                        "出现多余的 '}'（花括号栈已为空）",
                        "检查该行是否有未转义的多余右花括号；注意 \\} 是字面量。"
                    ))
                    brace_depth = 0

            # 4d) \begin{...} / \end{...} 平衡
            for m in re.finditer(r"\\(begin|end)\s*\{([^{}]+)\}", line):
                kind, env = m.group(1), m.group(2).strip()
                if kind == "begin":
                    env_stack.append((env, lineno))
                elif env_stack and env_stack[-1][0] == env:
                    env_stack.pop()
                else:
                    diags.append(_diag(
                        path, lineno, "error", "ENV_MISMATCH",
                        f"\\end{{{env}}} 与最近的 \\begin{{{env_stack[-1][0] if env_stack else '?'}}} 不匹配",
                        "核对环境名拼写与嵌套顺序，保证 \\begin/\\end 成对且正确嵌套。"
                    ))
                    if env_stack:
                        env_stack.pop()

        if bracket_depth > 0:
            diags.append(_diag(
                path, bracket_open_line or 1, "error", "MATH_UNCLOSED",
                f"\\[ 未闭合：文件内还有 {bracket_depth} 个 \\[ 没有对应的 \\]",
                "在对应位置补上 \\]，或检查是否被误注释掉。"
            ))
        if dollar_open:
            diags.append(_diag(
                path, dollar_line or 1, "error", "MATH_DOLLAR_UNPAIRED",
                "行内数学定界符 $ 数量为奇数，存在未配对的 $",
                "找到该行后面的 $ 补上；若需字面美元符请写 \\$。"
            ))
        if brace_depth > 0:
            diags.append(_diag(
                path, brace_open_line or 1, "warning", "BRACE_UNBALANCED",
                f"文件内还有 {brace_depth} 个 '{{' 未闭合",
                "检查是否有遗漏的 '}'；若花括号出现在 \\verb 或逐字环境中可能属于误报，需人工确认。"
            ))
        for env, lineno in env_stack:
            severity = "error" if env in math_envs or env == "document" else "warning"
            diags.append(_diag(
                path, lineno, severity, "ENV_UNCLOSED",
                f"环境 \\begin{{{env}}} 未闭合（没有对应的 \\end{{{env}}}）",
                f"在合适位置补上 \\end{{{env}}}，或确认该环境是否被条件宏隐藏。"
            ))


# ---------------------------------------------------------------------------
# 5) 宏包缺失提示 / 模板必填项 / 未提供的 \input 文件
# ---------------------------------------------------------------------------

def scan_packages_template_inputs(payload: Dict[str, Any], files: List[Dict[str, Any]],
                                  rules: Dict[str, Any], diags: List[Dict[str, Any]],
                                  uncertainty: List[str]) -> Tuple[List[str], List[str]]:
    tex_files = [f for f in files if _is_tex(f["path"])]
    main_file = tex_files[0]["path"] if tex_files else (files[0]["path"] if files else "main.tex")
    clean_text = _join_clean(files)
    all_paths = {_norm_path(f["path"]) for f in files}

    # 已加载宏包（来自源码中真实出现的 \usepackage / \RequirePackage）
    loaded: set = set()
    for m in re.finditer(r"\\(?:usepackage|RequirePackage)(?:\[[^\]]*\])?\s*\{([^{}]*)\}", clean_text):
        for pkg in _split_keys(m.group(1)):
            loaded.add(pkg.strip().lower())
            loaded.add(pkg.strip())

    pkg_rules = rules.get("package_dependencies", DEFAULT_RULES["package_dependencies"])
    engine = str(payload.get("engine") or "").lower()
    for pkg, spec in pkg_rules.items():
        if not isinstance(spec, dict):
            continue
        loaded_any = any(p.lower() in pkg.lower() or pkg.lower() in p.lower() for p in loaded)
        if loaded_any:
            continue
        triggers = [str(t) for t in spec.get("triggers", []) if str(t)]
        used = [t for t in triggers if t in clean_text]
        if spec.get("triggers_cjk") and re.search(r"[\u3400-\u9fff]", clean_text):
            if engine in [str(e).lower() for e in spec.get("engines", [])]:
                used.append("中文字符 + xelatex")
        if used:
            diags.append(_diag(
                main_file, 0, "warning", "PKG_MISSING",
                f"源码使用了 {', '.join(sorted(set(used)))[:120]}，但未发现 \\usepackage{{{pkg}}}",
                f"若编译需要该宏包，请在导言区加载 {pkg}；纯文本提示不证明编译一定失败，请结合编译日志确认。"
            ))

    # 模板必填项
    template = payload.get("template")
    tpl_name = ""
    required: List[Any] = []
    if isinstance(template, dict):
        tpl_name = str(template.get("name") or "")
        req = template.get("required", template.get("required_items", []))
        if isinstance(req, list):
            required = req
    elif isinstance(template, str):
        tpl_name = template
    if not required:
        uncertainty.append(
            f"模板“{tpl_name or '未命名'}”未提供必填项清单（template.required），无法机器判定模板必填项是否满足"
        )
    for item in required:
        token = ""
        label = ""
        if isinstance(item, str):
            token = label = item
        elif isinstance(item, dict):
            token = str(item.get("token") or item.get("key") or item.get("name") or "")
            label = str(item.get("label") or token)
        token = token.strip()
        if not token:
            continue
        if token not in clean_text:
            diags.append(_diag(
                main_file, 0, "error", "TEMPLATE_REQUIRED_MISSING",
                f"模板“{tpl_name or '未命名'}”要求 {label}，但所有 .tex 文件中均未出现 {token}",
                f"按模板要求补上 {label}；若该项由模板类自动提供，请人工确认后标记为已满足。"
            ))

    # \input / \include 指向但未提供内容的文件
    for f in tex_files:
        lines = _clean_lines(str(f.get("content", "")))
        for lineno, line in enumerate(lines, 1):
            for m in re.finditer(r"\\(?:input|include)\s*\{([^{}]+)\}", line):
                ref = m.group(1).strip()
                ref = ref if ref.lower().endswith(".tex") else ref + ".tex"
                if _norm_path(ref) not in all_paths and not any(
                    _norm_path(p).endswith("/" + _norm_path(ref)) for p in all_paths
                ):
                    diags.append(_diag(
                        f["path"], lineno, "warning", "INPUT_FILE_NOT_PROVIDED",
                        f"\\input/\\include 引用了 {ref}，但输入 files 中未提供该文件内容",
                        "把被引用的 .tex 文件加入 files 后重新检查；否则无法保证完整编译。"
                    ))
                    uncertainty.append(f"{f['path']}:{lineno} 引用的 {ref} 未在 files 中提供，检查范围不完整")

    return sorted(p for p in loaded if not p.startswith("\\")), [tpl_name]


# ---------------------------------------------------------------------------
# 6) 编译日志解析（不实际执行编译）
# ---------------------------------------------------------------------------

def _infer_fix(message: str) -> str:
    low = message.lower()
    if "undefined" in low and ("reference" in low or "citation" in low or "label" in low):
        return "核对 \\label/\\cite 键名拼写，并按规定轮次重新编译（ref/cite 常需多轮解析）。"
    if "not found" in low or "cannot find" in low or "missing" in low and "file" in low:
        return "确认所缺宏包/文件已安装、路径正确，且宏包名拼写无误。"
    if "undefined control sequence" in low:
        return "检查命令拼写是否错误、是否遗漏了提供该命令的宏包。"
    if "unterminated" in low or "missing }" in low or "missing $" in low:
        return "补上配对的分隔符（}、$、\\[ 等），再重新编译。"
    if "float" in low or "too large" in low:
        return "调整浮动体位置或尺寸参数；该项通常警告但不影响产物生成。"
    return "按日志定位到源文件对应行，核对上下文后修正，并重新编译确认。"


def parse_compile_log(log_text: str, files: List[Dict[str, Any]]) -> Dict[str, Any]:
    entries: List[Dict[str, Any]] = []
    lines = log_text.splitlines()
    tex_files = [f["path"] for f in files if _is_tex(f["path"])]
    fallback = tex_files[0] if tex_files else "unknown.tex"
    current_file = fallback
    i = 0
    while i < len(lines):
        raw = lines[i]
        fm = re.search(r"\((\S+\.(?:tex|sty|cls|bib))", raw)
        if fm:
            current_file = re.sub(r"^\./", "", fm.group(1))
        line_no = 0
        is_error = raw.startswith("!")
        is_warning = (not is_error) and re.search(r"\b(?:LaTeX|Package|Class)\s+Warning\b", raw) is not None
        if is_error or is_warning:
            if not is_error:
                lm = re.search(r"(?:input line|on line|line)\s+(\d+)", raw, re.I)
                if lm:
                    line_no = int(lm.group(1))
            if line_no == 0:
                for j in range(i + 1, min(i + 9, len(lines))):
                    lm2 = re.match(r"\s*l\.(\d+)", lines[j])
                    if lm2:
                        line_no = int(lm2.group(1))
                        break
            if is_error:
                message = raw[1:].strip()
                code = "COMPILE_ERROR"
                severity = "error"
            else:
                message = raw.strip()
                code = "COMPILE_WARNING"
                severity = "warning"
            entries.append({
                "file": current_file,
                "line": line_no,
                "severity": severity,
                "code": code,
                "message": message[:600],
                "root_cause": message[:600],
                "fix_suggestion": _infer_fix(message),
            })
        i += 1
    errors = sum(1 for e in entries if e["severity"] == "error")
    return {
        "status": "attempted",
        "source": "input.compile_log",
        "note": "仅解析输入提供的编译日志文本；本脚本未实际调用 TeX 引擎、未生成 PDF/PNG。",
        "error_count": errors,
        "warning_count": len(entries) - errors,
        "entries": entries,
    }


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def analyse(payload: Dict[str, Any], rules: Dict[str, Any], rule_notes: List[str],
            out_path: Optional[str] = None) -> Dict[str, Any]:
    files_raw = payload.get("files")
    if not isinstance(files_raw, list) or not files_raw:
        raise ValueError("输入必须含非空 files 数组，每项形如 {path, content}")
    files: List[Dict[str, Any]] = []
    for idx, item in enumerate(files_raw):
        if not isinstance(item, dict) or "path" not in item or "content" not in item:
            raise ValueError(f"files[{idx}] 必须是含 path 与 content 的对象")
        files.append({
            "path": _norm_path(item["path"]),
            "content": str(item["content"]),
        })

    diags: List[Dict[str, Any]] = []
    uncertainty: List[str] = []
    sources: List[Dict[str, Any]] = []
    for f in files:
        sources.append({
            "path": f["path"],
            "role": "bib" if _is_bib(f["path"]) else "tex" if _is_tex(f["path"]) else "auxiliary",
            "ext": Path(f["path"]).suffix.lower(),
            "size_bytes": len(f["content"].encode("utf-8")),
            "sha256": hashlib.sha256(f["content"].encode("utf-8")).hexdigest(),
        })

    citations, labels, _ref_uses = scan_references(files, diags, uncertainty)
    bib_count = scan_bib_fields(files, rules, diags, uncertainty)
    tabular_count = scan_tables(files, diags, uncertainty)
    scan_math_and_balance(files, rules, diags, uncertainty)
    loaded_packages, tpl_names = scan_packages_template_inputs(payload, files, rules, diags, uncertainty)

    build = payload.get("build") if isinstance(payload.get("build"), dict) else {}
    engine = payload.get("engine") if payload.get("engine") else None
    command = build.get("command") if build.get("command") else None
    passes = build.get("passes")
    if isinstance(passes, bool) or not isinstance(passes, (int, str)):
        passes = None
        uncertainty.append("build.passes 未提供或类型非法，未记录轮次")
    else:
        try:
            passes = int(passes)
        except (TypeError, ValueError):
            passes = None
            uncertainty.append("build.passes 不是整数，未记录轮次")

    fonts = build.get("fonts") if build.get("fonts") else None
    tex_dist = build.get("tex_distribution") if build.get("tex_distribution") else None
    manifest_notes = [
        "宏包名仅来自输入源码中真实出现的 \\usepackage/\\RequirePackage，未给出版本，不虚构版本号。",
        "字体、TeX 发行版与宏包版本仅当输入显式提供时记录；未提供则标注未知。",
    ]
    if not fonts:
        uncertainty.append("输入未提供字体名称/版本，无法确认字体依赖与复现一致性")
    if not tex_dist:
        uncertainty.append("输入未提供 TeX 发行版与宏包版本，复现性需人工按环境记录确认")
    if not command or passes is None:
        uncertainty.append("输入未提供完整的 build.command / build.passes，无法按记录复现编译")

    build_manifest: Dict[str, Any] = {
        "engine": engine,
        "command": command,
        "passes": passes,
        "tex_distribution": tex_dist,
        "fonts": fonts,
        "packages": loaded_packages,
        "notes": manifest_notes,
    }

    log_text = payload.get("compile_log")
    if isinstance(log_text, str) and log_text.strip():
        compile_attempt = parse_compile_log(log_text, files)
        for e in compile_attempt["entries"]:
            diags.append(_diag(e["file"], e["line"], e["severity"], e["code"],
                               e["root_cause"], e["fix_suggestion"]))
    else:
        compile_attempt = {
            "status": "not_attempted",
            "reason": "输入未提供 compile_log 文本；本脚本不执行任意编译命令，也不伪造编译成功或 PDF/PNG 产物。",
            "error_count": 0,
            "warning_count": 0,
            "entries": [],
        }
        uncertainty.append(
            "未提供 compile_log，未实际编译，无法确认源码在指定模板与发行版下编译通过；"
            "请按 build_manifest 编译并提供日志后复审"
        )

    template_note = (tpl_names[0] if tpl_names else "")
    errors = sum(1 for d in diags if d["severity"] == "error")
    warnings = sum(1 for d in diags if d["severity"] == "warning")
    infos = sum(1 for d in diags if d["severity"] == "info")
    compile_verified = compile_attempt["status"] == "attempted" and compile_attempt["error_count"] == 0
    all_refs = not any(d["code"] == "REF_UNDEFINED" for d in diags)
    all_cites = not any(d["code"] == "CITE_UNDEFINED" for d in diags)
    math_ok = not any(d["code"] in ("MATH_UNCLOSED", "MATH_DOLLAR_UNPAIRED",
                                    "MATH_DELIMITER_STRAY", "ENV_UNCLOSED", "ENV_MISMATCH")
                      for d in diags)
    tpl_ok: Optional[bool] = None
    if any(d["code"] == "TEMPLATE_REQUIRED_MISSING" for d in diags):
        tpl_ok = False
    elif not any("未提供必填项清单" in u and "模板" in u for u in uncertainty):
        tpl_ok = True
    bib_ok = not any(d["code"] == "BIB_FIELD_MISSING" for d in diags)

    if errors > 0 or compile_attempt.get("error_count", 0) > 0:
        status = "blocked"
        uncertainty.append(f"静态检查或编译日志发现 {errors + compile_attempt.get('error_count', 0)} 个 error，详见 diagnostics")
    elif compile_verified and not uncertainty:
        status = "success"
    else:
        status = "partial"
        uncertainty.append("静态检查未发现 error，但编译通过性、版本、模板必填项等仍需人工确认")

    verification: Dict[str, Any] = {
        "files_scanned": len(files),
        "tex_files_scanned": sum(1 for f in files if _is_tex(f["path"])),
        "bib_files_scanned": sum(1 for f in files if _is_bib(f["path"])),
        "tabular_environments_checked": tabular_count,
        "bib_entries_checked": bib_count,
        "diagnostic_count": len(diags),
        "error_count": errors,
        "warning_count": warnings,
        "info_count": infos,
        "all_refs_resolved": all_refs,
        "all_citations_resolved": all_cites,
        "all_math_delimiters_balanced": math_ok,
        "template_required_all_present": tpl_ok,
        "bib_entries_all_complete": bib_ok,
        "compile_verified": compile_verified,
        "template_name": template_note or None,
        "notes": [
            "已扫描全部输入文件，未在第一条错误处停止。",
            "所有无法从输入判定的项均写入 uncertainty，未用常识或默认值替代。",
        ],
    }

    changes = [
        {"action": "load_rules", "detail": "; ".join(rule_notes) if rule_notes else "使用内建规则"},
        {"action": "scan_files", "detail": f"读取并校验 {len(files)} 个输入文件的 path/content"},
        {"action": "check_references", "detail": f"收集 {len(labels)} 个 label、{len(citations)} 个 cite key 并解析引用状态"},
        {"action": "check_tables", "detail": f"核对 {tabular_count} 个 tabular 环境的列指定与数据行列数"},
        {"action": "check_math_and_envs", "detail": "核对数学定界符、环境嵌套与花括号平衡"},
        {"action": "check_packages_template_bib", "detail": f"检查宏包提示、模板必填项与 {bib_count} 个 BibTeX 条目字段"},
        {"action": "parse_compile_log", "detail": f"compile_attempt.status={compile_attempt['status']}"},
    ]

    # items：把每条诊断映射为带证据条目；quote 取对应源码行的真实文本（全局检查为空说明）。
    source_lines: Dict[str, List[str]] = {
        f["path"]: str(f.get("content", "")).splitlines() for f in files
    }
    items: List[Dict[str, Any]] = []
    for d in diags:
        line = d["line"]
        lines = source_lines.get(d["file"], [])
        quote = lines[line - 1].strip()[:300] if 0 < line <= len(lines) else ""
        if not quote and line == 0:
            quote = "（全局检查，无对应源码行）"
        items.append({
            "claim": f"{d['code']}: {d['root_cause']}",
            "source_id": d["file"],
            "paragraph_id": line if line > 0 else None,
            "location": f"{d['file']}:{line}",
            "quote": quote,
            "status": d["severity"],
        })

    validation: Dict[str, Any] = {
        "local_checks": [
            {"name": "reference_integrity", "ok": all_refs and all_cites},
            {"name": "table_columns", "ok": not any(x["code"] == "TABLE_COLUMN_MISMATCH" for x in diags)},
            {"name": "math_delimiters", "ok": math_ok},
            {"name": "template_required", "ok": tpl_ok},
            {"name": "bib_fields", "ok": bib_ok},
            {"name": "compile_verified", "ok": compile_verified},
        ],
        "note": "本地检查结论，不是官方分数；无法替代真实编译。",
    }
    artifacts: List[str] = [Path(out_path).name] if out_path else []
    changes.append({"action": "align_contract", "detail": "同步 changes/change_records，补写 artifacts/validation/items"})
    change_records = changes

    result: Dict[str, Any] = {
        "case_id": payload.get("case_id", ""),
        "status": status,
        "sources": sources,
        "diagnostics": diags,
        "citations": citations,
        "labels": labels,
        "build_manifest": build_manifest,
        "compile_attempt": compile_attempt,
        "verification": verification,
        "uncertainty": uncertainty,
        "changes": changes,
        "change_records": change_records,
        "artifacts": artifacts,
        "validation": validation,
        "items": items,
    }
    return result


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="LaTeX 源码静态检查与编译日志解析（标准库实现，不伪造编译结果）"
    )
    ap.add_argument("--input", required=True, help="输入 JSON 文件或 JSON 字符串，含 files/engine/template/build 等")
    ap.add_argument("--out", required=True, help="输出 JSON 路径")
    ap.add_argument("--rules", default=None, help="可选：自定义 latex_rules.json 路径")
    args = ap.parse_args(argv)

    try:
        raw = args.input
        p = Path(raw)
        if p.is_file():
            raw = p.read_text(encoding="utf-8")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("输入 JSON 顶层必须是对象")
        rules, rule_notes = _load_rules(args.rules)
        out = Path(args.out)
        result = analyse(payload, rules, rule_notes, str(out))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        v = result["verification"]
        print(json.dumps({
            "out": str(out),
            "status": result["status"],
            "diagnostics": v["diagnostic_count"],
            "errors": v["error_count"],
            "warnings": v["warning_count"],
            "compile_attempt": result["compile_attempt"]["status"],
            "uncertainty": len(result["uncertainty"]),
        }, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI 需要可读错误
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
