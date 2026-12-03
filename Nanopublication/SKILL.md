---
name: nanopublication-assertion-evidence
description: 把论文结论拆成可独立判断真假的原子断言，逐条绑定最小证据片段，并导出可机读 nanopublication（含来源与质量检查）。当用户要求结论拆解、断言抽取、证据锚定、 nanopub 构建、来源追溯或成果复核时使用。英文触发词：nanopublication, atomic assertion, evidence binding, provenance, claim decomposition。
---

# Nanopublication Skill

## 用途与适用条件
面向赛题 `product-arena-09-0e8befd4`。把一段研究结论拆成若干**各自可判断真假**的原子断言，为每条断言绑定真正支撑它的**最小证据片段**（可指出 locator），并保证「断言→证据→论文→作者→年份→版本」链路完整、导出结构可被下游直接解析。
只使用输入中实际出现的文字；不补造实体、数值、关系或证据。适用于已有结论文本与证据片段的场景；不适用于从零评判论文科学真伪或替代同行评议。

## 触发方式
- 用户给出 `conclusion` 与 `evidence`，要求“拆断言/逐条核证据/生成 nanopub/做来源追溯”。
- 赛题输入含 `task.md`，关注点为“拆得细 / 对得上 / 追得回 / 读得懂”。
- 英文关键词：nanopublication、claim decomposition、evidence binding、provenance、assertion extraction。

## 输入
1. **必读**：`/input/case.json`（取 `case_id`、`output_contract`、材料路径或内联文本）。
2. 专用输入 JSON：
   - `paper`：`title`/`authors`/`year`/`version`/`doi`；
   - `conclusion`：结论文本（字符串）；
   - `evidence`：数组，每项 `{text, locator}`；
   - `assertions`（可选）：上游已拆好的断言，提供时直接采用，不再重复拆分。
3. 工作目录 `/app/work`；输出目录 `/app/output`。

## 输出契约
`/app/output/result.json` 必须含 `case_id` 与 `output_contract` 全部字段，至少包括：
`assertions`（`assertion_id/subject/predicate/object/conditions`）、
`evidence_bindings`（`assertion_id/evidence_id/snippet/locator/direct|indirect|none`）、
`nanopubs`（`assertion/evidence/provenance/identifiers/confidence_basis`）、
`quality_check`（断言过宽、证据不足、关系类型错误、主体混淆、来源缺失的可复现判据）、
`status`、`sources`、`uncertainty`、`changes`。
`status` 必须诚实：仅当无未决项且五类质量检查全部通过才写 `success`，否则以 `partial`/`blocked` 开头并在 `uncertainty` 说明边界；`status` 仅取 `success`/`partial`/`blocked`，`uncertainty` 非空时必须降级，不得高报。另须保留平台契约字段 `change_records`（与 `changes` 同步）、`artifacts`（实际输出相对路径）、`validation`（本地检查结论，不是官方分数）、`items`（带证据条目）。

## 工作流
1. 读取 `case.json`，用 `scripts/case_io.py` 发现材料并记录 sha256。
2. 将输入整理为 `paper`/`conclusion`/`evidence`；若上游已给出 `assertions` 则保留。
3. 运行 `python scripts/nanopub_build.py --input <输入.json> --out /app/work/nanopubs.json`。
4. 核对 `assertions` 是否各自可独立判真假、条件与限定范围是否保留；过宽或主体混淆项写入 `uncertainty`。
5. 核对 `evidence_bindings`：每条断言的最小片段是否确由原文支持，直接证据与间接推论是否区分；`kind=none` 不得写成已验证。
6. 核对 `nanopubs[].provenance`：论文/作者/年份/版本/DOI/证据 locator 是否齐全，标识符是否为本地派生而非伪造外部 DOI。
7. 将结果合并进 `result.json`，用 `case_io.py` 补齐契约字段；运行 `--check-only` 自检。
8. 按 `resources/checklist.md` 四维逐项复核；未通过项写入 `uncertainty`，`status` 降级。

## 确定性脚本用法
```bash
python scripts/case_io.py --case /input/case.json --out /app/output
python scripts/nanopub_build.py --input /app/work/input.json --out /app/work/nanopubs.json
python scripts/case_io.py --check-only --case /input/case.json --out /app/output
```
`nanopub_build.py` 仅用 Python 3 标准库；`--input` 接受 JSON 文件路径或 JSON 字符串；`--help` 可用；失败输出 `ERROR:` 并返回非零。

## 四维关注点自检
- **拆得细**：按标点与连接词切分，每条断言只含一个关系；`conditions` 保留原文条件，`scope.limiting_terms` 保留限定词。机器：断言数 ≥ 1 且每条 `source_clause` 为原文子串；人工：逐条确认可独立判真假。
- **对得上**：`snippet` 是 `evidence[].text` 的连续子串，`locator` 可指回位置；直接证据需关系触发词逐字出现。机器：`snippet in evidence.text`、`kind` 与触发词一致；人工：确认片段确实支撑断言。
- **追得回**：`provenance` 含 paper 全字段 + `assertion_id` + `evidence_id` + `locator`；`sources` 含 sha256。机器：字段非空检查；人工：按 locator 回查原文。
- **读得懂**：输出固定字段与序列化形态（UTF-8 JSON、indent=2、数组均为 JSON array）。机器：`case_io.py --check-only` 通过、`uncertainty` 为数组；人工：下游解析器可直接读取。

## 异常处理
- `--input` 非合法 JSON 或缺 `conclusion`/`evidence` → `ERROR:` 且非零退出，不生成半成品。
- 结论未命中 `resources/nanopub_schema.json` 的关系白名单 → `predicate` 留空、`uncertainty` 写明原文，不凭常识补关系。
- 证据片段与断言无字面重叠 → `kind=none`，`uncertainty` 写明“证据不足”，不得标为已验证。
- `paper` 缺作者/年份/DOI/版本 → 来源检查失败并进 `uncertainty`，不虚构元数据。
- 上游 `assertions` 与文本拆分冲突 → 以上游为准，并在 `changes` 记录采用来源。

## 禁止行为
- 不提交预制答案或固定案例的断言/证据结果。
- 不凭常识补造 subject/predicate/object、数值、证据或论文元数据。
- 不把 `kind=indirect` 的推论写成直接证据，不把 `kind=none` 写成已验证。
- 不伪造外部 DOI、URI 或哈希；本地标识符必须标明为派生。
- 不把无法判断项写成确定结论。

## 最小示例
见 `examples/run.md`：包含最小输入、调用命令与**示例输出（非赛题结果，不得作为预制答案）**。
