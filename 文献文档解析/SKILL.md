---
name: research-pdf-structure-parse
description: 解析科研 PDF/论文文本为可核验的结构化结果（多栏阅读顺序、章节层级、表格网格、公式候选、页码与块锚点）。当用户要求提取论文全文、还原双栏顺序、拆解表格结构、保留公式编号或做扫描件文字识别时使用。英文触发词：PDF parsing, multi-column reading order, table extraction, section hierarchy。
---

# 文献文档解析 Skill

## 用途与适用条件
面向真实科研 PDF 的**结构解析**，聚焦一种可收敛的问题：多栏阅读顺序 + 版式结构 + 表格/公式结构保真。
图表与公式**只按结构元素识别**，不要求解释其科学含义。适用于题面提供的 PDF、已提取文本或带坐标的块数据。
不适用：需要判断论文科学结论真伪、需要改写论文内容。

## 触发方式
- 用户给出 PDF/论文文本并要求“提取全文/还原顺序/拆表格/保留公式编号/做结构化解析”。
- 赛题输入中出现 `task.md` 且关注点含“提得全 / 排得对 / 拆得清 / 核得回”。

## 输入
1. **必读**：`/input/case.json`（取 `case_id`、`output_contract`、材料路径或内联文本）。
2. **材料**：PDF 文件、纯文本、带 `blocks[].bbox` 的 JSON，或已按页切分的文本。
3. 工作目录 `/app/work`；输出目录 `/app/output`。

## 输出契约
`/app/output/result.json` 必须含 `case_id` 与 `output_contract` 全部字段，至少包括：
`pages`、`blocks`（每块 `block_id/page/order/type/quote/bbox/text_sha256`）、
`headings`、`tables`（`cells/markdown/锚点`）、`formula_candidates`、`body_text`、
`verification`、`sources`、`uncertainty`、`changes` / `change_records`、
`artifacts`、`validation`、`items`。
`status` 仅取 `success` / `partial` / `blocked`：仅当覆盖率、锚点、表格网格全部通过
且 `uncertainty` 为空时才写 `success`，否则必须降级。`validation` 是本地检查结论，不是官方分数。

## 工作流
1. 读取 `case.json`，用 `scripts/case_io.py` 发现材料并记录 sha256。
2. 将输入归一为 `pages[].blocks[]`：优先 PDF 提取器（PyMuPDF → pdftotext -layout），
   失败时用纯文本；**不得用常识补写缺失文本**。
3. 运行 `python scripts/pdf_parse.py --input <归一输入.json> --out /app/work/parsed.json`。
4. 逐页检查：跨页续表是否合并、标题层级是否符合原文编号、公式候选是否带编号与原文对照。
5. 将 `parsed.json` 结果合并进 `result.json`，用 `case_io.py` 补齐契约字段。
6. 运行 `python scripts/case_io.py --check-only --case /input/case.json --out /app/output` 自检。
7. 按 `resources/checklist.md` 四维逐项复核；未通过项写入 `uncertainty`，`status` 降级为 `partial`。

## 确定性脚本用法
```bash
python scripts/case_io.py --case /input/case.json --out /app/output
python scripts/pdf_parse.py --input /app/work/normalised.json --out /app/work/parsed.json
python scripts/case_io.py --check-only --case /input/case.json --out /app/output
```
脚本无第三方依赖；PyMuPDF/pdftotext 缺失时自动降级，降级事实写入 `changes`。

## 四维关注点自检
- **提得全**：`verification.char_coverage ≥ 0.98`；类型分布覆盖标题/摘要/章节/题注/参考文献/脚注。
- **排得对**：双栏按左→右、跨栏块按 y 序；相邻块不拼接为一句。
- **拆得清**：`headings[].level` 与编号位数一致；`tables[].cells` 为矩形；公式保留上下标/希腊字母。
- **核得回**：每块 `page+block_id+quote+sha256` 齐全；读不出处进入 `uncertainty`。

## 异常处理
- PDF 提取器全部不可用 → `status: failed`，`uncertainty` 写明“仅有纯文本，无法核对坐标”。
- 扫描版 PDF 无文本层 → 不猜测内容；`uncertainty` 写明需 OCR，若提供 OCR 文本则记录来源。
- 表格列数不一致 → 保留原始行并在 `uncertainty` 标注，不强行拉齐。
- 跨页续表无法判定 → 分别建表并在 `uncertainty` 说明。

## 禁止行为
- 不提交预制答案或固定案例解析结果。
- 不把页眉页脚、脚注混入正文。
- 不虚构页码、bbox、覆盖率或科学数据。
- 不以“看起来像全文”的纯文本替代结构化块。

## 最小示例
见 `examples/run.md`：包含最小输入、调用命令与**示例输出（非赛题结果）**。
