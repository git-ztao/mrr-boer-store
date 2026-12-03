---
name: intro-related-work-argument-build
description: 把已引文献卡片与贡献声明整理为可核验的引言/相关工作论证骨架（带来源的背景要点、分维度对照矩阵、由文献缺口推出的研究空白、带证据定位的贡献与引用覆盖检查）。当用户要求写引言、写相关工作、梳理研究空白、组织文献对照、检查贡献表述或引用覆盖时使用。英文触发词：introduction writing, related work organization, research gap, contribution statement, citation coverage, literature matrix。
---

# 引言与相关工作写作 Skill

## 用途与适用条件
面向科研论文的**引言与相关工作**章节，聚焦一个可收敛的问题：把已有文献卡片与本文贡献声明整理成**可逐条回查的论证骨架**，而不是替作者编造研究叙事。
适用前提：用户能提供每项工作的 `problem / method / data / evaluation / limitation / quote_locator`，以及本文贡献的 `text / evidence_locator`。
不适用：需要检索未知文献、需要判断论文科学结论真伪、需要生成虚构引用或伪造图表证据。

## 触发方式
- 用户要求“写引言 / 写相关工作 / 找研究空白 / 整理文献对照 / 核贡献表述 / 检查引用覆盖”。
- 赛题 `task.md` 关注点含“立得住 / 分得清 / 说得实 / 对得上”或“研究背景 / 相关工作组织 / 研究空白 / 贡献表述 / 引用覆盖”。

## 输入
1. **必读**：`/input/case.json`（取 `case_id`、`output_contract`、材料路径或内联文本）。
2. **专用输入**（可内联在 case.json 或作为独立 JSON）：
   - `works[]`：每项 `{id, authors, year, title, venue, problem, method, data, evaluation, limitation, quote_locator}`。
   - `contributions[]`：每项 `{text, evidence_locator}`。
   - `topic`：可选，仅作为输入主题原样记录，不扩展。
3. 工作目录 `/app/work`；输出目录 `/app/output`。

## 输出契约
`/app/output/result.json` 必须含 `case_id` 与 `output_contract` 全部字段，至少包括：
`background`（每点带 `sources`）、`related_work`（`by_problem / by_method / by_technical_route` 三个视图的分组与同维度对照）、
`gaps`（每条含 `derived_from` 与 `filled_by_candidates`）、`contributions`（每条含 `evidence_locator` 与可核对性标记）、
`citation_coverage`、`verification`、`sources`、`uncertainty`、`changes` / `change_records`、
`artifacts`、`validation`、`items`、`status`。
`status` 仅取 `success` / `partial` / `blocked`：仅当机器可判定项全通过且 `uncertainty` 为空时才写 `success`，否则必须降级；
`validation` 是本地检查结论，不是官方分数；`items` 为带证据条目，`changes` 与 `change_records` 必须同步。

## 工作流
1. 读取 `case.json`，用 `scripts/case_io.py` 发现材料并记录 sha256。
2. 核对文献卡片字段齐全性；缺 `problem / limitation / quote_locator` 的条目写入 `uncertainty`，不得代填。
3. 运行 `python scripts/argument_build.py --input <输入.json> --out /app/work/argument.json`。
4. 检查 `background`：每点必须指向至少一条 `work_id + quote_locator`；按输入年份给出 `lineage_by_year`，不补写因果叙事。
5. 检查 `related_work`：三组视图均须给出同维度逐字并列对照；「未归类」与关键词未命中处写入 `uncertainty`。
6. 检查 `gaps`：每条缺口必须逐字来自已引文献的 `limitation`；`filled_by_candidates` 只列词项重叠候选，不得写成确定结论。
7. 检查 `contributions`：断言性措辞必须有 `evidence_locator`，否则标注为作者判断或写入 `uncertainty`。
8. 将 `argument.json` 合并进 `result.json`，用 `case_io.py` 补齐契约字段；运行 `--check-only` 自检（见确定性脚本用法）。
9. 按 `resources/checklist.md` 四维逐项复核，未通过项写入 `uncertainty` 并下调 `status`。

## 确定性脚本用法
```bash
python scripts/case_io.py --case /input/case.json --out /app/output
python scripts/argument_build.py --input /app/work/argument_input.json --out /app/work/argument.json
python scripts/case_io.py --case /input/case.json --out /app/output --check-only
```
`argument_build.py` 仅用 Python 3 标准库；`--input` 接受 JSON 路径或内联 JSON 字符串，`--help` 可用。
成功退出码 0；失败打印 `ERROR: ...` 并返回非零。分组关键词见 `resources/argument_fields.json`，可用 `--config` 覆盖。

## 四维关注点自检
- **立得住**：背景要点全部来自已引文献的 `problem`，并带 `quote_locator`；`lineage_by_year` 只按输入年份排序。**严禁**“近年来受到广泛关注 / 日益受到重视”式空转铺垫：脚本命中即写入 `verification.banned_filler_phrases_found` 与 `uncertainty`。
- **分得清**：`related_work` 按问题 / 方法 / 技术路线三视图分组，同组给出逐字段并列对照；不逐篇摘要拼接，不判定优劣（结论与适用条件需人工核对原文）。
- **说得实**：`gaps` 逐字取自 `limitation` 并列出 `derived_from`；`filled_by_candidates` 仅为词项重叠候选，填补关系需人工确认。
- **对得上**：每条贡献带 `evidence_locator` 与 `verifiability`；断言性措辞缺证据定位即写入 `uncertainty`；`citation_coverage` 给出关键 / 代表性候选 / 近期 / 未引用计数，实质重要性由人工确认。

## 异常处理
- 输入不是合法 JSON 或顶层非对象 → 脚本打印 `ERROR:` 并以非零码退出。
- `works` / `contributions` 非数组 → 脚本报错退出；元素非对象则忽略并写入 `uncertainty`。
- 缺字段、缺定位符、关键词未命中、未映射空白 → 全部写入 `uncertainty`，`status` 降级 `partial`。
- `--check-only` 返回码 2 → 按 `issues` 补齐 `result.json` 字段后重跑。

## 禁止行为
- **禁止**“近年来受到广泛关注 / 具有广阔前景 / 取得了显著成果”等空转铺垫；不接受其作为背景或研究空白。
- 不生成虚构文献、虚构结论、虚构引用编号或伪造证据定位。
- 不把词项重叠写成“本文解决了该空白”的确定结论；不替作者判断哪篇工作真正关键。
- 不提交预制答案或固定案例的论证结果；不把示例输出当作赛题结果。

## 最小示例
见 `examples/run.md`：含最小输入、调用命令与**示例输出（非赛题结果，不得作为预制答案）**。
