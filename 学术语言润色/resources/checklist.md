# 四维关注点自检 — 学术语言润色

| 关注点 | 可判定检查项 | 判定方式 |
|-|-|-|
| 改得对 | 每条 edit 的 `original` 在文本中唯一命中（0 次或 ≥2 次均进入 `uncertainty`，不静默替换） | 机器：`changes[].occurrences_in_input_text == 1`、`uncertainty` 中定位失败项 |
| 改得对 | `revised` 非空且不等于 `original`；`type` 属于 `change_types.json` 标签；`reason` 非空 | 机器：edit 输入结构与 `verification.edits_well_formed` |
| 改得对 | 语法/句法/搭配/标点/用词错误是否确被改正、是否引入新病句 | 需人工确认：逐条对照 `changes` 的原文/改文与上下文通读 |
| 说得像 | 若提供 `glossary`，每个非规范写法在 `polished_text` 中零残留 | 机器：`verification.terminology_consistency` |
| 说得像 | 术语全篇统一、语域符合 `style`（journal/thesis/fund/rebuttal/abstract），仍像同行写的学术文本 | 需人工确认：通读 `polished_text` 并核对术语表 |
| 没改坏 | 数字、单位、引用编号、图表指向、否定词与限定词强度改前改后一致 | 机器：`verification.numbers/units/citation_marks/figure_table_refs/negation_qualifiers` 的 `consistent` |
| 没改坏 | `changes` 每条含 original/revised/type/reason/位置 | 机器：`verification.change_records_complete` |
| 没改坏 | 原意、限定强度与结论强弱未被偷偷加强或削弱；中文数字/序数未变 | 需人工确认：对照 `verification` 报警项与 `uncertainty` 逐条判定 |
| 讲得清 | 每条修改有原文、改文、修改类型与理由，且位置可回查 | 机器：`changes[]` 字段完整性与 `position.offset_basis` |
| 讲得清 | 理由真实、充分、与改动一致，非“润色了事”的空泛说明 | 需人工确认：抽样复核 `changes[].reason` |

**禁止**：把定位失败的 edit 当作已应用；把语义等价说成机器已验证；虚构数字/引用/图表编号；用常识补写原文或理由；提交预制答案。
