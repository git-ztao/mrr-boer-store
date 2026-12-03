---
name: literature-knowledge-graph-build
description: 从两篇独立、许可可再分发的论文文本构建可回查的知识图谱，完成实体识别与对齐、关系抽取、来源绑定、图谱查询与增量更新。当用户要求文献知识图谱、实体对齐、关系抽取、JATS 证据定位或子图查询时使用。英文触发词：knowledge graph, entity alignment, relation extraction, JATS locator, subgraph query。
---

# 文献知识图谱构建 Skill

## 用途与适用条件
面向赛题 `product-arena-10-760d1a0b`。从两篇**独立、真实、许可可再分发**的论文文本标注中构建知识图谱：实体对应论文里真实出现的对象，关系与方向以原文为准，别名/缩写/同名冲突正确处理，每条结果可用 JATS 段落 ID 回查并支撑至少 3 条查询。不做常识补全，不把共现、综述转述或推测当作直接证据。

## 本题特有输入修订（必须在输入与脚本校验中体现）
1. 必须提供**两篇独立**论文文本；不得把同一篇的 JSON 与 Markdown 当作两篇。`papers` 中 DOI、title、`source_hash` 必须彼此不同；脚本检测到重复 `source_hash`/DOI/title 直接报错退出。
2. `corpus-manifest.json` 按 DOI 列出各篇的作者、来源哈希与许可证；`material.json` 是两篇正文段落汇总索引；`primary-material.json` 保留原论文，`secondary-material.json` 是新增论文。脚本按 DOI 交叉核对 manifest 与 `papers`，缺项写入 `uncertainty`。
3. 输入根部的 `doi`/`title`/`authors` **只属第一篇**，脚本只把它绑定到 `primary`，不得套用到第二篇；若发现根元数据匹配第二篇则报错。
4. 位置是组织方 **JATS 段落 ID**（`jats_id` 或 `locator`），**不是 PDF 页码**；本包无 PDF 页码，不得把自建页面 1 称作原 PDF 页。页码形式的位置进入 `uncertainty` 并标记 `locator_kind=page_invalid`。
5. 正文行内公式/上下标已线性化，`secondary-publisher.xml` 留供核对；不提供图像像素、补充附件、底层临床或实验数据，脚本不推断其中数值。
6. 相同通用方法/材料术语**不代表**两篇使用了相同物理样品、模型实例、数据集或实验条件；仅同篇多种文件格式不算跨篇证据。跨篇同名一律不合并，跨篇关系须有覆盖两篇的原文证据，否则记为 `undecidable`。

## 触发方式
- 用户给出两篇论文的文本标注与查询，要求“建图谱/抽实体/对齐别名/抽关系/按 JATS 回查/跑子图查询”。
- 赛题输入含 `task.md`，关注点为“抽得准 / 连得对 / 对得齐 / 查得到回得去”。
- 英文关键词：knowledge graph、entity alignment、relation extraction、JATS locator、subgraph query。

## 输入
1. **必读**：`/input/case.json`（取 `case_id`、`output_contract`、材料路径或内联文本）。
2. 专用输入 JSON：
   - `papers`：数组，每篇独立 `{paper_id, doi, title, authors, source_hash, license}`；
   - `entities`：数组，每项 `{surface, type, locator, jats_id, quote, paper_id, attribution}`，可选 `id`/`canonical_id`/`merge_evidence`/`alias_of`；
   - `relations`：数组，每项 `{source, target, type, direction, condition, evidence, paper_id}`；
   - `queries`：至少 3 条 `{id, template, params}`；
   - `manifest`、`files`、`existing_graph` 可选。
3. 材料文件：`corpus-manifest.json`、`material.json`、`primary-material.json`、`secondary-material.json`、`secondary-publisher.xml`（供核对）。
4. 工作目录 `/app/work`；输出目录 `/app/output`。

## 输出契约
`/app/output/result.json` 必须含 `case_id` 与 `output_contract` 全部字段，至少包括：
`nodes`（`canonical_id/aliases/merge_evidence/locator/quote`）、
`edges`（`type/direction/condition/evidence/locator`）、
`alignments`（合并与冲突处置记录）、
`query_results`（每条查询的结果子图 + 证据 + `undecidable`）、
`export`（JSON 图谱文件结构）、
`status`、`sources`、`uncertainty`、`changes`。
`status` 必须诚实：仅当无未决项才写 `success`，否则以 `partial`/`blocked` 开头并在 `uncertainty` 说明边界；`status` 仅取 `success`/`partial`/`blocked`，`uncertainty` 非空时必须降级，不得高报。另须保留平台契约字段 `change_records`（与 `changes` 同步）、`artifacts`（实际输出相对路径）、`validation`（本地检查结论，不是官方分数）、`items`（带证据条目）。

## 工作流
1. 读取 `case.json`，用 `scripts/case_io.py` 发现材料并记录 sha256。
2. 按“本题特有输入修订”核对两篇论文的独立性、根元数据归属、manifest/文件清单与 JATS 位置。
3. 运行 `python scripts/kg_build.py --input <输入.json> --out /app/work/kg.json`。
4. 复核 `nodes`：只保留原文出现的实体；别名合并是否有 `merge_evidence`；跨篇同名是否保持分离。
5. 复核 `edges`：类型/方向/条件是否与原文一致；`co_occurs_with` 是否标为非证据；综述转述/推测是否降级为 `indirect`；跨篇关系是否有覆盖两篇的证据。
6. 复核 `query_results`：至少 3 条查询均返回结果子图、证据与 `undecidable`；按 JATS ID 回查支撑片段。
7. 将结果合并进 `result.json`，用 `case_io.py` 补齐契约字段；运行 `--check-only` 自检。
8. 按 `resources/checklist.md` 四维逐项复核；未通过项写入 `uncertainty`，`status` 降级。

## 确定性脚本用法
```bash
python scripts/case_io.py --case /input/case.json --out /app/output
python scripts/kg_build.py --input /app/work/kg_input.json --out /app/work/kg.json
python scripts/case_io.py --check-only --case /input/case.json --out /app/output
```
`kg_build.py` 仅用 Python 3 标准库；`--input` 接受 JSON 文件路径或 JSON 字符串；`--help` 可用；失败输出 `ERROR:` 并返回非零。

## 四维关注点自检
- **抽得准**：实体 `surface` 与 `quote` 为原文片段，类型属于六类白名单。机器：类型白名单与 `quote` 非空；需人工确认：实体确为论文里真实出现的对象，未凭常识补全。
- **连得对**：关系类型属于五类白名单，方向符合约定；`co_occurs_with` 标为 `non_evidential`；综述转述/推测降级。机器：`edges[].type/direction/evidence_strength`；需人工确认：条件与原文一致、跨篇关系证据充分。
- **对得齐**：同篇内规范表面相等或显式别名才合并；跨篇同名不合并；大小写/缩写/同名冲突有 `alignments` 记录。机器：`canonical_id` 唯一性与 `alignments[].action`；需人工确认：疑似别名但无依据的项。
- **查得到回得去**：≥3 条查询含结果子图、证据与 `undecidable`；每个节点/边可回查 JATS 段落 ID。机器：`case_io.py --check-only` 与 `locator_kind` 检查；需人工确认：按 JATS ID 回查原文。

## 异常处理
- 两篇论文 DOI/title/source_hash 重复 → `ERROR:` 非零退出，不生成图谱。
- 根元数据匹配第二篇 → `ERROR:` 非零退出；与第一篇不一致 → 以 `papers[0]` 为准并写入 `uncertainty`。
- 位置为页码形式或缺失 → `locator_kind=page_invalid/missing`，写入 `uncertainty`，不伪造 PDF 页码。
- 关系端点无法唯一解析（同名冲突）→ 不生成边，写入 `uncertainty`。
- 缺少 manifest 或 `secondary-publisher.xml` → 写入 `uncertainty`，不声称已核对。
- 提供了 `existing_graph` → 不静默覆盖，写入 `uncertainty` 要求人工确认增量合并。

## 禁止行为
- 不把同一篇论文的不同格式当作两篇独立论文。
- 不把根 DOI/title/authors 套到第二篇；不把 JATS 段落 ID 伪装成 PDF 页码。
- 不从线性化公式、图像像素、补充附件或底层临床/实验数据推断数值。
- 不把共现、综述转述、推测当作直接证据；不合并跨篇同名实体。
- 不提交预制答案；不凭常识补全实体、关系或元数据；不把无法判断项写成确定结论。

## 最小示例
见 `examples/run.md`：包含最小输入、调用命令与**示例输出（非赛题结果，不得作为预制答案）**。
