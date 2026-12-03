---
name: reference-citation-management
description: 对学术文稿的引用与参考文献做可解释的插入定位、顺序编码制编号同步、重复条目归并、格式渲染与一致性核验。当用户要求插入/删除/调序引用、更新正文编号与文末列表、合并中英文题名或预印本与正式版重复条目、按 GB/T 7714 或 APA 7 排版参考文献、核验引用是否孤儿或元数据是否缺失时使用。英文触发词：citation management, reference deduplication, renumbering, bibliography formatting, GB/T 7714, APA 7, DOI validation。
---

# 参考文献与引用管理 Skill

## 用途与适用条件
面向已有文献清单与正文引用标记的**确定性管理**，聚焦四个可收敛的关注点：挂得对、编得顺、收得净、对得上。
本 Skill 只依据输入的 `references` 与 `citations` 工作：去重判据必须可解释（DOI 完全相同 > 标题归一+年份+首作者相同 > 题名互译+preprint_of 指向），不得仅凭同名作者合并；编号按首次出现顺序重排并保持正文与文末同步；无法判定的题名互译、论断与文献主题匹配等写入 `uncertainty`。
不适用：凭空生成文献、猜测 DOI、替用户判断论断真伪、把预置参考文献表当运行结果。

## 触发方式
- 用户给出文献数组与正文引用标记，要求“插入引用/重新编号/去重合并/按格式导出/检查孤儿引用”。
- 赛题输入中出现 `task.md` 且关注点含“挂得对 / 编得顺 / 收得净 / 对得上”。
- 出现 `bibliography`、`citation`、`dedup`、`renumber`、`GB/T 7714`、`APA` 等关键词。

## 输入
1. **必读**：`/input/case.json`（取 `case_id`、`output_contract`、文献与引用数据路径或内联字段）。
2. 语义输入（可内联，也可由 Agent 归一后传给专用脚本）：
   - `references`：数组，每项 `{id, authors, title, year, venue, doi, type, preprint_of?}`。
   - `citations`：数组，每项 `{mark, context}`；`mark` 形如 `[1]`、`[2,3]`、`(Smith, 2020)`。
   - `style`（可选）：`gbt7714-2015` 或 `apa7`。
   - `translation_map`（可选）：题名互译对照（对象或成对数组），用于第 3 级去重判据。
3. 工作目录 `/app/work`；输出目录 `/app/output`。

## 输出契约
`/app/output/result.json` 必须含 `case_id` 与 `output_contract` 全部字段，至少包括：
`references`（归一化条目，含 `canonical_id` 与 `merge_basis`）、`citation_map`（旧→新编号）、
`body_marks`（按顺序编码制重排后的正文标记与所在 `context`）、`bibliography`（目标格式渲染字符串）、
`verification`（无孤儿引用、编号连续、DOI 唯一性、字段完整性）、`dedup_log`、`sources`、`uncertainty`、`changes`、`change_records`、`artifacts`、`validation`。
`status` 仅取 `success` / `partial` / `blocked`：仅当去重可解释、编号连续、无孤儿引用、
字段完整且 `uncertainty` 为空时才写 `success`；否则降级为 `partial` 或 `blocked` 并在
`uncertainty` 写明边界。`change_records` 与 `changes` 同步，`artifacts` 记录实际写入文件，
`items` 为带证据条目，`validation` 是本地检查结论，不是官方分数。

## 工作流
1. 读取 `case.json`，用 `scripts/case_io.py` 发现材料并记录 sha256。
2. 将输入归一为 `/app/work/citation_input.json`；`authors` 统一为字符串数组，`year` 为整数或空，DOI 去前缀归一。
3. 运行 `python scripts/citation_manage.py --input /app/work/citation_input.json --out /app/work/citation_result.json`。
4. 检查 `dedup_log`：每次合并均有 `merge_basis`，同名作者但证据不足的条目不得被合并；题名互译不确定项进入 `uncertainty`。
5. 检查 `citation_map` 与 `body_marks`：旧编号全部可映射，新编号 1..N 连续，`context` 逐条保留可回查。
6. 按 `resources/checklist.md` 四维复核；“论断与文献主题/结论是否匹配”属人工项，必须写入 `uncertainty`。
7. 合并结果进 `result.json`，执行 `case_io.py --check-only` 自检；确认 `uncertainty` 为数组、无伪造 DOI 或元数据。

## 确定性脚本用法
```bash
python scripts/case_io.py --case /input/case.json --out /app/output
python scripts/citation_manage.py --input /app/work/citation_input.json --out /app/work/citation_result.json
python scripts/citation_manage.py --input /app/work/citation_input.json --out /app/work/citation_result.json --config resources/dedup_rules.json
python scripts/case_io.py --check-only --case /input/case.json --out /app/output
```
`--input` 接受 JSON 文件路径或 JSON 字符串；可选 `--config` 指向 `resources/dedup_rules.json`。
脚本仅用标准库；失败打印 `ERROR:` 并返回非零码。不虚构文献字段，不猜测 DOI。

## 四维关注点自检
- **挂得对**：每条 `citations[].mark` 可解析并映射到某条参考文献；`body_marks[].context` 与输入逐条一致（机器）；引用是否插在真正需要来源支撑的句子位置需人工确认。
- **编得顺**：新编号为 1..N 连续；正文标记与 `bibliography` 序号同步；无孤儿引用（机器）；删除/调序后的语义连贯需人工确认。
- **收得净**：去重按 DOI > 标题归一+年份+首作者 > 题名互译+preprint_of 优先级执行，每次合并有 `merge_basis`，且无仅凭同名作者合并（机器）；中英文题名是否真互译需人工确认。
- **对得上**：DOI 唯一、必填字段完整（机器）；每条文献真实存在、元数据准确、论断与文献主题结论匹配（人工，须写入 `uncertainty`）。

## 异常处理
- `references` 或 `citations` 非数组 → `ERROR:` 并退出非零。
- 引用标记中的编号无法映射到任何文献 → 记入 `verification.no_orphan_citations=false` 与 `uncertainty`，保留原标记，不编造目标。
- 两条文献 DOI 相同但题名/年份冲突 → 按 DOI 合并（最高优先级），冲突写入 `dedup_log.conflicts` 与 `uncertainty`。
- DOI 不同但题名互译无法判定 → 不合并，写入 `uncertainty` 要求人工确认。
- 必填字段缺失 → 渲染时用显式缺失标记，不得编造作者/年份/venue/DOI；`verification.field_completeness=false`。
- `style` 不支持 → `uncertainty` 说明，默认按 `gbt7714-2015` 渲染。

## 禁止行为
- 不提交预制参考文献表或固定案例的编号结果。
- 不虚构 DOI、作者、年份、期刊、卷期或“已核验”状态。
- 不凭借同名作者或模糊相似题名合并条目。
- 不把无法机器判定的互译/主题匹配说成已验证。
- 不删除孤儿引用或空 `context` 来掩盖问题；一律如实记录。

## 最小示例
见 `examples/run.md`：包含最小输入、调用命令与**示例输出（非赛题结果，不得作为预制答案）**。
