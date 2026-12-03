---
name: research-literature-translation
description: 科研文献翻译与译文核验：段落级双语对照、术语表执行、数字/单位/引文/否定/限定/公式编号一致性核验，并可从源文抽取术语表骨架。当用户要求翻译论文、保持术语一致、做双语对照、抽取术语或复核译文时使用。英文触发词：literature translation, terminology consistency, bilingual alignment, glossary extraction, translation verification。
---

# 文献翻译 Skill

## 用途与适用条件
面向科研文献的**可核验翻译**，聚焦四种可收敛的问题：术语稳（同一术语在标题/摘要/正文/图注/结论中同一译名）、段落全（跨页跨栏不漏段不重复、段号一一对应）、关系准（指代、否定与限定、因果让步、数字单位、公式与文献编号一致）、可核验（每段译文指回原文并说明译法依据，译不准处明确标注）。
适用于中英互译的段落级材料、已按段切分的文本、带术语表的稿件。不适用：评价译文文采、代替人工终审、判定论文科学结论真伪。

## 触发方式
- 用户给出论文段落/摘要/章节文本并要求“翻译/保持术语一致/做双语对照/抽术语表/复核译文”。
- 赛题输入中出现 `task.md` 且关注点含“术语稳 / 段落全 / 关系准 / 可核验”。

## 输入
1. **必读**：`/input/case.json`（取 `case_id`、`output_contract`、材料路径或内联文本）。
2. **材料**：JSON 含 `segments`（每项 `{id, source, translation}`，可选 `role/page`）、可选 `glossary`（术语→译名映射）、可选 `text`；或仅含 `text` 用于抽取术语骨架。
3. 工作目录 `/app/work`；输出目录 `/app/output`。

## 输出契约
`/app/output/result.json` 必须含 `case_id` 与 `output_contract` 全部字段，至少包括：
`bilingual`（逐段双语对照、原文 quote 与 sha256、逐项核验）、`glossary_execution`（术语执行与候选骨架）、
`verification`（机器可判定项与需人工确认项分类）、`segments_checked`、`terms_checked`、
`status`、`sources`、`uncertainty`、`changes`、`change_records`、`artifacts`、`validation`、`items`。
`status` 必须诚实且仅取 `success` / `partial` / `blocked`：仅当所有机器核验通过且 `uncertainty` 为空时才写 `success`；存在译不准或无法核验项时必须降级为 `partial`（或 `blocked`）并逐条列入 `uncertainty`。`change_records` 与 `changes` 同步记录每步真实动作；`artifacts` 为实际写入 `/app/output` 的相对路径；`items` 为带证据条目；`validation` 是本地检查结论，不是官方分数。

## 工作流
1. 读取 `case.json`，用 `scripts/case_io.py` 发现材料并记录 sha256。
2. 归一化输入为 `segments[]` 与 `glossary`；术语表若由人工提供则直接锁定为本次唯一标准，不得临时改译名。
3. 如需先建术语表：运行 `python scripts/translation_align.py --mode glossary --input <源文.json> --out /app/work/glossary.json`，人工填写译名后回填 `glossary`。
4. 运行 `python scripts/translation_align.py --mode align --input <归一输入.json> --out /app/work/aligned.json`。
5. 逐段检查：段号唯一且连续、术语译名一致、数字/单位/文献编号/公式编号与否定限定词形提示；`text` 存在时核对每段原文可回查。
6. 将 `aligned.json` 合并进 `result.json`，用 `case_io.py` 补齐契约字段。
7. 运行 `python scripts/case_io.py --check-only --case /input/case.json --out /app/output` 自检；按 `resources/checklist.md` 四维复核，未决项写入 `uncertainty`，`status` 降级。

## 确定性脚本用法
```bash
python scripts/case_io.py --case /input/case.json --out /app/output
python scripts/translation_align.py --input /app/work/input.json --out /app/work/aligned.json
python scripts/translation_align.py --mode glossary --input /app/work/source.json --out /app/work/glossary.json
python scripts/case_io.py --check-only --case /input/case.json --out /app/output
```
`--input` 接受 JSON 文件路径或内联 JSON 字符串；`--mode` 可省略（有 `segments` 走 align，否则 glossary）。
脚本无第三方依赖，不联网，不生成译文；失败打印 `ERROR: ...` 并返回非零码。

## 四维关注点自检
- **术语稳**：`glossary_execution.terms[].status` 为 `consistent`；术语在源文出现处均含约定译名；候选骨架译名留空待人工锁定。
- **段落全**：`bilingual[].id` 唯一且尾号连续；每段 `source` 可在 `text` 中逐字回查；跨页跨栏切分由上游提供，脚本不合并段落。
- **关系准**：数字/单位 multiset 一致、引文标记与公式编号一致、否定与限定出现情况一致；指代与因果让步须人工回查。
- **可核验**：每段含 `source_quote`、`source_sha256`、逐项 `checks`；译不准或核验失败项全部进入 `uncertainty`。

## 异常处理
- 无 `segments` 且要求 align → `ERROR` 并返回非零码；不臆造段落。
- 术语缺少译名 → 跳过该术语执行并在 `uncertainty` 标注，不自行补译。
- 数字/单位/引文/公式号不一致 → 保留双方取值并写入 `uncertainty`，不静默修正。
- 跨语言否定/限定词形无法一一对应 → 仅按“出现与否”提示，具体语义列入 `needs_human`。
- 输入不是合法 JSON 或结构错误 → `ERROR: ...`，退出码非 0。

## 禁止行为
- 不提交预制译文或固定案例结果，不编造术语译名。
- 不把无法核验的段落写成“已核验通过”；不把否定/限定差异说成确定错误。
- 不虚构引文编号、公式编号、数字单位、sha256 或状态。
- 不擅自改动用户锁定后的术语表。

## 最小示例
见 `examples/run.md`：包含最小输入、调用命令与**示例输出（非赛题结果，不得作为预制答案）**。
