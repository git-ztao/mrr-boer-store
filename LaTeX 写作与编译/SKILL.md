---
name: latex-writing-compilation
description: 检查与维护 LaTeX 源码的编译可行性、公式与编号、表格列宽、交叉引用与参考文献、模板必填项及可重复构建（含编译日志解析）。当用户要求 LaTeX 写作、LaTeX 编译报错定位、模板适配、公式编号、交叉引用核对、BibTeX 字段补全或可复现构建时使用。中文触发词：LaTeX 写作、编译报错、交叉引用、参考文献、表格列宽、模板适配、可复现构建；英文触发词：LaTeX writing, pdflatex, xelatex, lualatex, compile error, cross-reference, bibliography, template, reproducible build。
---

# LaTeX 写作与编译 Skill

## 用途与适用条件
面向真实 LaTeX 工程的**可编译性与可交付性检查**，把「编译得通 / 改得对 / 交得可用 / 复现得了」四项关注点转成可判定的静态检查项，并解析用户提供的编译日志定位错误。
检查对象为源码文本（`.tex` / `.bib`）与可选编译日志；**不解释论文科学含义，不代替用户改写学术内容**。
适用于题面提供源码片段、模板要求、构建记录或编译日志的场景；不适用于无源码、只给 PDF/截图的请求。

## 触发方式
- 用户给出 `.tex`/`.bib` 源码并要求“检查能不能编译 / 定位报错 / 核对引用与编号 / 检查模板必填项 / 按模板补字段”。
- 赛题输入中出现 `task.md` 且关注点含“编译得通 / 改得对 / 交得可用 / 复现得了”，或可选方向命中“源码结构与宏包 / 数学公式 / 表格与浮动体 / 引用与参考文献 / 模板适配 / 编译错误与可重复构建”。

## 输入
1. **必读**：`/input/case.json`（取 `case_id`、`output_contract`、材料路径或内联文本）。
2. **材料**：JSON 对象，至少含 `files` 数组，每项 `{path, content}`（如 `main.tex`、`refs.bib`）；可选 `engine`（`pdflatex`/`xelatex`/`lualatex`）、`template`（`{name, required}`）、`build`（`{command, passes, fonts?, tex_distribution?}`）、`compile_log`（编译日志原文）。
3. 工作目录 `/app/work`；输出目录 `/app/output`。

## 输出契约
`/app/output/result.json` 必须含 `case_id` 与 `output_contract` 全部字段，至少包括：
`diagnostics`（数组，每条 `file/line/severity/code/root_cause/fix_suggestion`）、
`citations`（cite key → 是否解析）、`labels`（label → 引用次数）、
`build_manifest`（引擎、编译命令、轮次、宏包/字体依赖说明）、
`compile_attempt`（日志解析结果或 `not_attempted`）、
`verification`、`sources`、`uncertainty`、`changes`、`change_records`、`artifacts`、`validation`、`items`。
`status` 仅取 `success`/`partial`/`blocked`：`success` 时 `uncertainty` 必须为空，否则必须降级为 `partial` 或 `blocked`；`changes` 与 `change_records` 必须同步；`validation` 是**本地检查结论，不是官方分数**。
`status` 必须诚实：仅在静态检查与提供的编译日志均无 error 且无未决项时才写 `success`；发现 error 写 `blocked`，其余写 `partial` 并说明边界。
**环境允许真实编译时**：用指定引擎按 `build.passes` 实际编译，在 `result.json` 中记录产物路径与编译日志文本；**环境不允许时**：如实写入 `uncertainty`，绝不伪造 PDF/PNG、编译成功状态或版本号。

## 工作流
1. 读取 `case.json`，用 `scripts/case_io.py` 发现材料并记录 sha256。
2. 把题面源码整理为 `files` 数组；**逐字保留**原文，不猜测缺失内容。
3. 运行 `python scripts/latex_check.py --input <归一输入.json> --out /app/work/latex_check.json`。
4. 读取 `diagnostics`：**依次检查全部文件**，按 `file+line+code` 逐条核对根因与修复建议；不得停在第一条错误信息。
5. 按 `checklist.md` 四维复核：引用/编号、表格列数与列宽、模板必填项、BibTeX 字段、复现要素。
6. 若环境允许且题目给出模板与发行版：实际编译并记录真实产物路径与日志，把日志作为 `compile_log` 再跑一次脚本；若不允许，如实写入 `uncertainty`，`status` 降级为 `partial`。
7. 将检查结果合并进 `result.json`，用 `case_io.py` 补齐契约字段。
8. 运行 `python scripts/case_io.py --check-only --case /input/case.json --out /app/output` 自检。

## 确定性脚本用法
```bash
python scripts/case_io.py --case /input/case.json --out /app/output
python scripts/latex_check.py --input /app/work/input.json --out /app/work/latex_check.json
python scripts/case_io.py --check-only --case /input/case.json --out /app/output
```
脚本无第三方依赖；`--input` 接受 JSON 文件路径或 JSON 字符串。失败时打印 `ERROR:` 并返回非零码。
`latex_check.py` 只解析输入中真实给出的 `compile_log`，**不执行任意编译命令、不生成 PDF/PNG、不虚构版本号**。

## 四维关注点自检
- **编译得通**：`diagnostics` 中无 `severity=error`；`compile_attempt.error_count=0` 且 `status=attempted`；报错须给出具体文件、行号与根因，且已扫描全部文件而非停在首条。
- **改得对**：`REF_UNDEFINED`/`CITE_UNDEFINED` 为 0；表格数据行列数与 `tabular` 列指定一致；`labels` 引用次数与公式/图表编号意图一致；模板必填项齐全；BibTeX 条目字段完整（需人工核对原文意图与列宽/版式）。
- **交得可用**：交付的是可继续编辑的 `.tex`/`.bib` 源码与检查记录，而非 PDF/截图/无法编译的片段；`\input`/`\include` 引用文件均在 `files` 中提供。
- **复现得了**：`build_manifest` 的引擎、命令、轮次、宏包/字体依赖来自输入真实信息；模板版本、发行版与宏包版本缺失时不得编造，须写入 `uncertainty`。

## 异常处理
- `files` 为空或结构非法 → 脚本非零退出，读 `stderr` 的 `ERROR:` 行修正输入。
- 无 `compile_log` → `compile_attempt.status = not_attempted`，`verification.compile_verified = false`，并写入 `uncertainty`。
- 模板未提供 `required` 清单 → 不判定必填项，写入 `uncertainty`，不得假设模板内容。
- `build.passes`/字体/发行版信息缺失或非法 → 不写入伪造值，写入 `uncertainty`。
- `\input`/`\include` 的文件未随输入提供 → 记录 `INPUT_FILE_NOT_PROVIDED` 并在 `uncertainty` 声明检查范围不完整。
- 花括号/逐字环境可能造成静态检查误报 → 标为 `warning` 并在 `uncertainty` 提示人工确认。

## 禁止行为
- 不提交预制答案或固定案例检查结果。
- 不停在编译日志的第一条错误：必须逐条扫描全部文件与整份日志。
- 不伪造编译成功、PDF/PNG 产物、页码、行号、版本号或引用解析状态。
- 不把无法判断的项写成确定结论；不把静态提示当成编译通过的证明。
- 不把 PDF/截图当作可编辑源码交付。

## 最小示例
见 `examples/run.md`：包含最小输入、调用命令与**示例输出（非赛题结果，不得作为预制答案）**。
