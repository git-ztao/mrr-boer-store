# 四维关注点自检 — 文献翻译

| 关注点 | 可判定检查项 | 判定方式 |
|-|-|-|
| 术语稳 | 用户锁定术语表中的每个术语，在源文出现处译文均含约定译名 | 机器：`glossary_execution.terms[].status == consistent`；`verification.machine_decidable[glossary_expected_translation_present]` |
| 术语稳 | 同一术语在标题/摘要/正文/图注/结论中译名一致；候选骨架译名不预填 | 需人工确认：跨角色译名对照；机器：`candidate_skeleton[].translation == ""` |
| 段落全 | 段号唯一且尾号连续，无重复段与明显漏段 | 机器：`verification.machine_decidable[segment_ids_unique/segment_id_sequence_contiguous]` |
| 段落全 | 每段 `source` 可在 `text` 中逐字回查，跨页跨栏切分不丢段 | 机器（有 text 时）：`segment_source_found_in_text`；需人工确认：跨页跨栏实际切分 |
| 关系准 | 数字与单位在译文中保留，引文标记与公式编号一致 | 机器：`checks.numbers/units/citations/formula_numbers` 及对应 `machine_decidable` 项 |
| 关系准 | 否定与限定出现情况一致；指代、因果让步语义正确 | 机器（仅出现与否）：`checks.negation/qualifiers`；需人工确认：指代与因果让步语义 |
| 可核验 | 每段有原文引文与哈希、逐项核验记录 | 机器：`bilingual[].source_quote/source_sha256/checks` 非缺失 |
| 可核验 | 译不准处明确标注，不写成确定结论 | 机器：`status` 仅取 success/partial/blocked，取 success 时 `uncertainty` 必须为空；需人工确认：`uncertainty` 描述是否具体可定位 |

**禁止**：编造译名或译文；把词形检查冒充语义核验；把无法核验的段落写成通过；擅自修改锁定术语表；提交预制答案。
