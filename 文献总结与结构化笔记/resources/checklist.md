# 四维关注点自检 — 文献总结与结构化笔记

| 关注点 | 可判定检查项 | 判定方式 |
|-|-|-|
| 对得上 | 笔记与论文卡片按输入章节及笔记顺序生成；`paper_meta.section_order` 与输入顺序一致 | 机器：`verification.machine_decidable[section_order_consistent]`；需人工确认：论证顺序是否忠实于原文 |
| 对得上 | 每条笔记归入指定 kind 对应的卡片字段或知识点类型 | 机器：`all_kinds_classified`；未知 kind 必须进入 `uncertainty` |
| 留得住 | 研究问题/数据/方法条件/主要发现/局限五字段均有带锚点的笔记 | 机器：`verification.field_completeness` 五项全真 |
| 留得住 | 结论成立的前提条件保留在“方法条件”，边界保留在“局限” | 需人工确认：核对 `condition/assumption/premise` 与 `limitation/boundary` 类笔记是否完整 |
| 找得回 | 每条笔记有非空锚点，格式可识别，章节引用指向存在的章节 | 机器：`all_anchors_present/format_valid/section_resolvable`；页码与图表锚点仅校验格式 |
| 找得回 | 每条卡片 `items[]` 与知识点均带 `note_id` 与 `anchor` | 机器：`paper_card[].items[]`、`knowledge_points[]` 字段非空 |
| 用得上 | 知识点含可检索别名、kind、来源笔记 id；输出为稳定 id 的 JSON | 机器：`knowledge_points[].aliases/source_note_id` 存在；需人工确认：别名是否足够支撑检索 |
| 用得上 | 无法判断项被诚实标注，不得写成确定结论 | 机器：`status` 仅取 success/partial/blocked，取 success 时 `uncertainty` 必须为空；需人工确认：描述是否具体 |

**禁止**：编造研究问题/数据/发现/局限/别名/锚点；把格式检查冒充语义核验；按外部常识重排论证顺序；提交预制答案。
