# 四维关注点自检 — Nanopublication

| 关注点 | 可判定检查项 | 判定方式 |
|-|-|-|
| 拆得细 | 结论至少拆出 1 条断言；每条断言只含一个关系触发词 | 机器：`assertions` 非空且 `source_clause` 为 `conclusion` 的字面子串 |
| 拆得细 | 条件与限定范围保留 | 机器：`conditions` 非空或 `scope.discourse_marker`/`scope.limiting_terms` 已记录；需人工确认：逐条判断断言是否可独立判真假 |
| 对得上 | `snippet` 是某条 `evidence[].text` 的连续子串 | 机器：`snippet in evidence.text` 逐条成立 |
| 对得上 | 每条断言有 `kind` ∈ {direct, indirect, none}；直接证据需触发词逐字出现 | 机器：`kind` 值与证据片段中是否含 `trigger` 一致；需人工确认：片段是否真正支撑断言 |
| 追得回 | `provenance` 含 title/authors/year/version/doi + assertion_id + evidence_id + locator | 机器：必填字段非空检查；需人工确认：按 locator 回查原文位置 |
| 追得回 | `sources` 含结论与各证据片段的 sha256 与大小 | 机器：`sources[].text_sha256` 存在且可重算 |
| 读得懂 | 输出为 UTF-8 JSON、字段类型固定、数组为 JSON array | 机器：`case_io.py --check-only` 通过；`quality_check`/`uncertainty`/`changes` 均为数组 |
| 读得懂 | 标识符为本地派生而非伪造外部 DOI/URI | 机器：`identifiers.id_note` 标注派生；需人工确认：下游解析器可直接读取 |
| 质量闭环 | 五类判据（断言过宽/证据不足/关系类型错误/主体混淆/来源缺失）均有 `reproducible_rule` | 机器：`quality_check` 含五个 id；失败项已进入 `uncertainty` |

**禁止**：把 `kind=indirect/none` 写成已验证；凭常识补造 subject/predicate/object 或元数据；把无法判断项写成确定结论；提交预制答案。
