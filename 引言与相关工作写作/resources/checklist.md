# 四维关注点自检 — 引言与相关工作写作

| 关注点 | 可判定检查项 | 判定方式 |
|-|-|-|
| 立得住 | `background[]` 每条要点至少有 1 个 `sources[]`，含 `work_id` 与 `quote_locator` | 机器可判定：`verification.background_points_with_sources` |
| 立得住 | 背景要点逐字来自已引文献 `problem`，`lineage_by_year` 只按输入年份排序，无自行补写的因果叙事 | 机器可判定：字段来源比对；需人工确认：研究脉络是否指向真实未解决问题 |
| 立得住 | 不含“近年来受到广泛关注”式空转铺垫 | 机器可判定：`verification.banned_filler_phrases_found` 为空；需人工确认：背景是否具体到问题 |
| 分得清 | `related_work` 三个视图均存在；每组含 `within_group_comparison` | 机器可判定：结构存在性 |
| 分得清 | 同维度对照逐字段并列双方原文与定位符，无“优于/首次”等自行判定 | 机器可判定：`axes[].a/b` 与输入逐字一致；需人工确认：结论、适用条件与局限转述是否准确 |
| 分得清 | 不是逐篇摘要拼接（同组出现 ≥2 篇时必须有对照条目） | 机器可判定：`len(works)>=2 → len(within_group_comparison)>=1` |
| 说得实 | 每条 `gaps[].statement` 逐字等于某已引文献的 `limitation`，且 `derived_from` 非空 | 机器可判定：`verification.all_gaps_have_derived_from` + 原文比对 |
| 说得实 | `filled_by_candidates` 仅列词项重叠候选，未写成确定性结论 | 机器可判定：`mapping_status` 取值检查；需人工确认：本文是否真的填补该空白 |
| 说得实 | 断言性措辞有 `evidence_locator`，否则标注作者判断或进入 `uncertainty` | 机器可判定：`contributions[].assertion_markers` 与 `verifiability` |
| 对得上 | 每条贡献的 `evidence_locator` 格式可识别；缺定位符进入 `uncertainty` | 机器可判定：`verification.all_contributions_have_locator` |
| 对得上 | 贡献与实际方法/图表/实验结果一一对应 | 需人工确认：按 `evidence_locator` 回查正文、图、表 |
| 对得上 | `citation_coverage` 无未引用工作；关键/代表作判断经作者核对；元数据（作者/年份/ venue）与原文一致 | 机器可判定：`uncited_works` 计数；需人工确认：代表性与元数据准确性 |

**禁止**：把空转铺垫当背景；把逐篇摘要当相关工作；把词项重叠当“本文已解决”；把示例输出当赛题结果。
