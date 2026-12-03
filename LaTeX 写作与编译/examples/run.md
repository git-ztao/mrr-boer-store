# 最小调用示例（示例输出，非赛题结果，不得作为预制答案）

> 本页所有输入与输出均为**示意**，不是任何赛题的真实案例结果，不得作为预制答案提交。

## 输入
`examples/input.json`：两个文件（`main.tex`、`refs.bib`）、`engine=pdflatex`、模板必填项清单、`build` 记录与一段**示例** `compile_log`。示例故意包含若干错误，用于展示诊断覆盖，不代表真实案例。

## 调用
```bash
python scripts/latex_check.py --input examples/input.json --out /app/work/latex_check.json
# 平台运行时再执行 case_io.py 生成 /app/output/result.json
```

## 示意输出（节选，非赛题结果）
```json
{
  "status": "blocked: 静态检查或编译日志发现 error，详见 diagnostics",
  "diagnostics": [
    {"file": "main.tex", "line": 14, "severity": "error", "code": "REF_UNDEFINED",
     "root_cause": "\\ref 引用了不存在的 label “fig:missing”",
     "fix_suggestion": "检查 \\label{fig:missing} 的拼写与所在文件"},
    {"file": "main.tex", "line": 14, "severity": "error", "code": "CITE_UNDEFINED",
     "root_cause": "\\cite 引用了不存在的文献条目 “unknown2020”",
     "fix_suggestion": "核对 refs.bib 中的条目键名"},
    {"file": "main.tex", "line": 23, "severity": "error", "code": "TABLE_COLUMN_MISMATCH",
     "root_cause": "数据行列数为 4，但列指定为 3 列",
     "fix_suggestion": "核对 & 分隔数与 \\multicolumn 跨度"},
    {"file": "main.tex", "line": 34, "severity": "error", "code": "MATH_DOLLAR_UNPAIRED",
     "root_cause": "行内数学定界符 $ 数量为奇数", "fix_suggestion": "补上 $ 或写 \\$"},
    {"file": "main.tex", "line": 1, "severity": "error", "code": "TEMPLATE_REQUIRED_MISSING",
     "root_cause": "模板要求 \\begin{abstract} 但未出现", "fix_suggestion": "按模板补上摘要环境"},
    {"file": "refs.bib", "line": 1, "severity": "warning", "code": "BIB_FIELD_MISSING",
     "root_cause": "@article{smith2020} 缺少字段 author", "fix_suggestion": "补齐 author = {...}"},
    {"file": "main.tex", "line": 30, "severity": "error", "code": "COMPILE_ERROR",
     "root_cause": "LaTeX Error: File `graphicx.sty' not found.", "fix_suggestion": "确认宏包已安装"}
  ],
  "citations": {"smith2020": true, "unknown2020": false},
  "labels": {"eq:energy": 1},
  "build_manifest": {
    "engine": "pdflatex",
    "command": "pdflatex -interaction=nonstopmode main.tex",
    "passes": 3,
    "packages": ["amsmath"],
    "notes": ["宏包名来自真实 \\usepackage，未给出版本，不虚构版本号"]
  },
  "compile_attempt": {
    "status": "attempted", "source": "input.compile_log",
    "error_count": 1, "warning_count": 2
  },
  "verification": {
    "files_scanned": 2, "diagnostic_count": 13, "error_count": 6, "warning_count": 7,
    "all_refs_resolved": false, "all_citations_resolved": false,
    "all_math_delimiters_balanced": false, "compile_verified": false
  },
  "uncertainty": ["输入未提供字体名称/版本，无法确认字体依赖与复现一致性"],
  "changes": [{"action": "scan_files", "detail": "读取并校验 2 个输入文件的 path/content"}],
  "change_records": [{"action": "scan_files", "detail": "读取并校验 2 个输入文件的 path/content"}],
  "artifacts": ["latex_check.json"],
  "validation": {"local_checks": [], "note": "本地检查结论，不是官方分数"},
  "items": [{"claim": "REF_UNDEFINED: 引用不存在的 label", "source_id": "main.tex",
             "paragraph_id": 14, "location": "main.tex:14", "quote": "参见 \\ref{fig:missing}...", "status": "error"}]
}
```
> 上述数值仅为示意，真实输出以脚本对该输入的实跑结果为准。

## 字段解释
- `diagnostics[].line=0`：全局检查（如模板必填项、宏包提示），无法定位到单一行。
- `citations[key]=true`：在 `.bib` 或 `\\bibitem` 中找到同名文献键。
- `labels[label]`：`\\ref` 系列命令引用该 label 的次数（不含 `\\label` 自身）。
- `compile_attempt.status=not_attempted`：输入未提供 `compile_log`，脚本不执行编译也不伪造成功状态。
- `verification.compile_verified`：仅当提供了编译日志且日志中无 error 时为 `true`。
- `status` 仅取 `success`/`partial`/`blocked`；`uncertainty` 非空时必须降级，`validation` 是本地检查结论、不是官方分数。
- `changes` 与 `change_records` 同步；`artifacts` 为实际写入的相对路径；`items` 为带证据条目，`quote` 取对应源码行原文。
