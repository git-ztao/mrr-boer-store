# 四维关注点自检 — 方法与实验章节写作

| 关注点 | 可判定检查项 | 判定方式 |
|-|-|-|
| 写得全 | `chapter_sections` 恰含六节：方法步骤 / 实验设置 / 参数与来源 / 数据集与划分 / 对照实验 / 可复现性与限制 | 机器可判定：`key` 集合检查 |
| 写得全 | 关键步骤、实验设置、参数、数据集与划分、对照与重复次数（若输入提供）均落入字段；缺项进 `uncertainty` | 机器可判定：`verification.all_*_have_required_fields`；需人工确认：是否确已覆盖题面要求 |
| 写得准 | 每条参数 `source` 符合 `file:line`，`parameter_table[].traceable=true` | 机器可判定：`verification.all_facts_have_source` |
| 写得准 | `unverifiable_values` 为空；草稿中无无来源数值 | 机器可判定：`verification.unbacked_number_count` 与 `draft_numbers_without_source` |
| 写得准 | 参数取值、数据集版本与划分、训练与评测条件与配置/日志/代码一致 | 需人工确认：按 `sources` 回查 `config.yaml` / `log.txt` / 代码 |
| 做得着 | 复现五项（代码版本 / 环境 / 命令 / 数据获取 / 种子）全部 `covered=true` | 机器可判定：`reproducibility_checklist` 与 `verification.reproducibility_items_covered` |
| 做得着 | 步骤含 `condition` 与材料定位，读者可按序复做 | 机器可判定：`traceability` 中 step 项；需人工确认：步骤是否足够细 |
| 说得住 | 所有“未提供 / 无来源 / 需人工确认”均进入 `uncertainty`，`status` 相应降级 | 机器可判定：`uncertainty` 数组与 `status` 一致性 |
| 说得住 | 每条 `limitations[].concrete_failure_scenario=true`，且给出触发条件与 `source` | 机器可判定：`concrete_failure_scenario`；需人工确认：失效场景是否真实且具体 |

**禁止**：为段落顺畅补出数值；把无来源数值写成事实；猜测步骤或限制的出处；把示例输出当赛题结果。
