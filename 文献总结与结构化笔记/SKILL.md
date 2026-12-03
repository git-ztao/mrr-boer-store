---
name: research-notes-structure-builder
description: 科研文献总结与结构化笔记：按论文本身章节顺序生成可回查的论文卡片、知识点与检索别名，核验字段完整性与锚点可解析性。当用户要求总结论文、做论文卡片、提取知识点、保留来源或复用结构化笔记时使用。英文触发词：paper summarization, structured notes, paper card, knowledge extraction, source anchoring。
---

# 文献总结与结构化笔记 Skill

## 用途与适用条件
面向科研文献的**可回查总结**，聚焦四种可收敛的问题：对得上（摘要与笔记骨架与论文自身章节和论证顺序一致）、留得住（研究问题/数据/方法条件/主要发现/局限，尤其结论成立的前提条件）、找得回（每条关键笔记指回具体章节/段落/页码/图表）、用得上（可检索、可比较、可继续加工）。
适用于已按章节切分、笔记带 `kind` 与 `anchor` 的材料。不适用：替代人工通读原文、判定论文科学结论真伪、生成无来源的综述。

## 触发方式
- 用户给出论文章节笔记并要求“做总结/生成论文卡片/提知识点/保留来源锚点/整理成可检索笔记”。
- 赛题输入中出现 `task.md` 且关注点含“对得上 / 留得住 / 找得回 / 用得上”。

## 输入
1. **必读**：`/input/case.json`（取 `case_id`、`output_contract`、材料路径或内联文本）。
2. **材料**：JSON 含 `sections`（每项 `{id, title, notes:[{text, anchor, kind}]}`），可选 `paper_meta`（title/authors/year/venue/abstract/section_order）。
3. 工作目录 `/app/work`；输出目录 `/app/output`。

## 输出契约
`/app/output/result.json` 必须含 `case_id` 与 `output_contract` 全部字段，至少包括：
`paper_card`（研究问题/数据/方法条件/主要发现/局限各字段带锚点）、`knowledge_points`（概念/变量/方法/结论，含 aliases）、
`notes`（每条带 anchor 与 kind）、`verification`（字段完整性、锚点可解析性、机器可判定 vs 需人工确认分类）、
`sections_checked`、`notes_checked`、`status`、`sources`、`uncertainty`、`changes`、`change_records`、`artifacts`、`validation`、`items`。
`status` 必须诚实且仅取 `success` / `partial` / `blocked`：仅当五字段齐全、锚点齐全且无未决项时才写 `success`；缺字段或锚点不可解析时必须降级为 `partial`（或 `blocked`）并逐条列入 `uncertainty`。`change_records` 与 `changes` 同步记录每步真实动作；`artifacts` 为实际写入 `/app/output` 的相对路径；`items` 为带证据条目；`validation` 是本地检查结论，不是官方分数。

## 工作流
1. 读取 `case.json`，用 `scripts/case_io.py` 发现材料并记录 sha256。
2. 按论文本身章节顺序归一化 `sections[]`，笔记保留原始 `text`、`kind`、`anchor`；不改写、不补造。
3. 运行 `python scripts/notes_build.py --input <归一输入.json> --out /app/work/notes.json`。
4. 逐项检查：论文卡片五字段是否都有带锚点的笔记；`paper_meta.section_order` 是否与章节顺序一致；锚点格式是否可识别、章节引用是否指向存在的章节。
5. 将 `notes.json` 合并进 `result.json`，用 `case_io.py` 补齐契约字段。
6. 运行 `python scripts/case_io.py --check-only --case /input/case.json --out /app/output` 自检。
7. 按 `resources/checklist.md` 四维复核；未通过项写入 `uncertainty`，`status` 降级为 `partial`。

## 确定性脚本用法
```bash
python scripts/case_io.py --case /input/case.json --out /app/output
python scripts/notes_build.py --input /app/work/input.json --out /app/work/notes.json
python scripts/case_io.py --check-only --case /input/case.json --out /app/output
```
`--input` 接受 JSON 文件路径或内联 JSON 字符串；可用 `--rules` 指向自定义 `note_fields.json`。
脚本无第三方依赖，不联网；失败打印 `ERROR: ...` 并返回非零码。

## 四维关注点自检
- **对得上**：`verification.machine_decidable[section_order_consistent]` 为真；笔记与卡片字段按输入章节顺序生成，不重排论证顺序。
- **留得住**：`verification.field_completeness` 五项全真；方法条件与局限字段含前提/边界类 kind 的笔记。
- **找得回**：`notes[].anchor` 非空且格式可识别；章节引用可解析到输入 `sections[].id`；每条卡片 `items[]` 带 note_id 与 anchor。
- **用得上**：`knowledge_points[]` 含 `aliases`、`kind`、`anchor`、`source_note_id`；输出为稳定 id 的 JSON，可直接检索与继续加工。

## 异常处理
- 无 `sections` 或笔记为空 → `ERROR` 并返回非零码，或按缺项写入 `uncertainty`，不编造内容。
- 卡片字段无对应 kind → 该字段 `complete=false` 并写入 `uncertainty`，不补造笔记。
- 锚点缺失/格式异常/引用不存在的章节 → 保留原值并写入 `uncertainty`，不自行修正锚点。
- 页码、图表锚点只能校验格式，实际位置列入 `needs_human`，不冒充已核验。
- 输入不是合法 JSON → `ERROR: ...`，退出码非 0。

## 禁止行为
- 不提交预制总结或固定案例的论文卡片。
- 不编造研究问题、数据、方法条件、发现、局限、别名或锚点。
- 不把机器可判定的格式检查说成语义正确；不把无法定位的笔记写成“已核验”。
- 不按外部常识重排论文论证顺序。

## 最小示例
见 `examples/run.md`：包含最小输入、调用命令与**示例输出（非赛题结果，不得作为预制答案）**。
