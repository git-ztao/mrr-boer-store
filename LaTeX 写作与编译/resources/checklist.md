# 四维关注点自检 — LaTeX 写作与编译

| 关注点 | 可判定检查项 | 判定方式 |
|-|-|-|
| 编译得通 | `diagnostics` 中 `severity=error` 为 0；`compile_attempt.status=attempted` 且 `error_count=0` | 机器：`verification.error_count`、`compile_attempt.error_count` |
| 编译得通 | 错误**不停在首条**：已扫描全部 `files` 与整份 `compile_log`，每条错误带 `file`/`line`/`code`/`root_cause` | 机器：`verification.files_scanned` 等于输入文件数；逐条核对 `diagnostics[].line`；需人工抽查日志末尾错误是否也被收录 |
| 编译得通 | 数学定界符 `\\[`/`\\]`、`$`、`\\begin`/`\\end`、花括号平衡 | 机器：无 `MATH_UNCLOSED`/`MATH_DOLLAR_UNPAIRED`/`ENV_UNCLOSED`/`ENV_MISMATCH`；`BRACE_*` 为 warning 需人工确认 |
| 改得对 | `\\ref`/`\\eqref` 均有对应 `\\label`；`\\cite` 均有对应 bib 条目 | 机器：`verification.all_refs_resolved`、`all_citations_resolved`，`citations`/`labels` 映射逐一核对（需人工确认引用意图） |
| 改得对 | 表格数据行列数 = `\\begin{tabular}{...}` 列指定；`\\multicolumn` 跨度正确 | 机器：无 `TABLE_COLUMN_MISMATCH`；需人工按原文核对数值、列宽与对齐意图 |
| 改得对 | 模板必填项齐全（标题/作者/摘要/文档环境等）；BibTeX 条目必填字段完整 | 机器：无 `TEMPLATE_REQUIRED_MISSING`、`BIB_FIELD_MISSING`；需人工确认模板版本与字段语义 |
| 交得可用 | 交付的是可继续编辑的 `.tex`/`.bib` 源码与 `result.json`，不是 PDF/截图/片段 | 机器：`sources[].ext` 均为文本源码；需人工打开源码确认可编辑性与结构清晰 |
| 交得可用 | `\\input`/`\\include` 引用文件均在 `files` 中提供 | 机器：无 `INPUT_FILE_NOT_PROVIDED`；需人工确认交付目录完整 |
| 复现得了 | `build_manifest` 含引擎、命令、轮次、宏包/字体依赖，且全部来自输入真实信息 | 机器：`build_manifest` 各字段非空或为 `null`，无虚构版本号；需人工按记录实跑比对产物哈希 |
| 复现得了 | 模板版本、TeX 发行版、宏包/字体版本缺失时写入 `uncertainty`，不伪造 | 机器：`uncertainty` 含未给出的版本/编译信息；需人工补全后复跑 |

**禁止**：把静态检查通过写成编译通过；伪造 PDF/PNG 或编译日志；停在首条错误；用常识补写缺失源码；把无法判定项写成确定结论。
