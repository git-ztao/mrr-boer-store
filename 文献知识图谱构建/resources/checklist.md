# 四维关注点自检 — 文献知识图谱构建

| 关注点 | 可判定检查项 | 判定方式 |
|-|-|-|
| 输入修订 | `papers` ≥2 篇且 DOI/title/source_hash 各不相同；根元数据只属 primary | 机器：脚本启动时校验，重复即 `ERROR:` 非零退出 |
| 输入修订 | 位置为 JATS 段落 ID，无 PDF 页码；公式线性化有说明 | 机器：`locator_kind` ∈ {jats, missing, page_invalid, unrecognised}；`uncertainty` 含线性化说明 |
| 抽得准 | 实体 `surface` 与 `quote` 为原文片段，类型属于六类白名单 | 机器：类型白名单 + `quote` 非空；需人工确认：确为论文真实对象，未凭常识补全 |
| 连得对 | 关系类型属于五类白名单、方向符合约定、条件与原文一致 | 机器：`edges[].type/direction/condition`；需人工确认：方向与适用条件逐条对照原文 |
| 连得对 | 共现/综述转述/推测不作为直接证据；跨篇关系有覆盖两篇的证据 | 机器：`co_occurs_with.non_evidential=true`、`evidence_strength` 降级、`cross_paper` 检查；需人工确认：跨篇证据是否充分 |
| 对得齐 | 同篇别名/缩写/大小写合并有依据，跨篇同名不合并 | 机器：`canonical_id` 唯一、`alignments[].action` 与 `merge_evidence`；需人工确认：形似但无依据的别名 |
| 查得到回得去 | ≥3 条查询均返回结果子图、证据与 `undecidable` | 机器：`query_results` 长度与字段；需人工确认：按 JATS ID 回查证据 |
| 完整性 | `export` 含 nodes/edges/metadata，且声明无 PDF 页码与无底层数据 | 机器：`case_io.py --check-only` 通过、`uncertainty` 为数组 |

**禁止**：把同一篇的不同格式当两篇；把根元数据套到第二篇；把 JATS 段落 ID 伪装成 PDF 页码；从线性化公式/图像/补充数据推断数值；把共现或推测当直接证据；自动合并跨篇同名实体；提交预制答案。
