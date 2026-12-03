# 四维关注点自检 — 参考文献与引用管理

| 关注点 | 可判定检查项 | 判定方式 |
|-|-|-|
| 挂得对 | 每条 `citations[].mark` 可解析出至少一个编号；`body_marks[].context` 与输入逐条一致且顺序不变 | 机器：`verification.no_orphan_citations`、`body_marks` 与输入 `context` 对照 |
| 挂得对 | 引用是否插在真正需要来源支撑的那句话/位置；支撑关系是否恰当 | 需人工确认：结合 `context` 与文献题名判断 |
| 编得顺 | 新编号为 1..N 连续；正文标记序号与 `bibliography` 序号同步；未被引用条目追加末尾保持连续 | 机器：`verification.numbering_continuous`、`citation_map`、`bibliography` |
| 编得顺 | 插入/删除/调序后文义与引用位置是否仍顺畅 | 需人工确认：通读重排后的正文标记位置 |
| 收得净 | 归并只依据 DOI 完全相同 > 标题归一+年份+首作者 > 题名互译+preprint_of 指向；每次合并有 `merge_basis` | 机器：`dedup_log[].merge_basis`、`verification.no_author_only_merge` |
| 收得净 | 中英文题名是否真为互译；预印本与正式版是否同一工作 | 需人工确认：核对 `uncertainty` 中的互译未决项 |
| 对得上 | 去重后 DOI 唯一；必填字段（authors/title/year/venue/doi/type）完整 | 机器：`verification.doi_unique`、`verification.field_completeness` |
| 对得上 | 每条引用真实存在、元数据准确、论断与文献主题结论匹配 | 需人工确认：必须写入 `uncertainty`，脚本不得声称已核验 |

**禁止**：仅凭同名作者合并；虚构 DOI/作者/年份；把孤儿引用静默删除；把“论断与文献匹配”写成机器已验证；提交预制参考文献表。
