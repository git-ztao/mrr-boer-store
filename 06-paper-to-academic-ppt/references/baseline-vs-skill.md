# 基础 Agent 直接做 vs 本 Skill（增益证据依据）

本文件给 `result.json.gain_evidence` 提供可核对的对照依据：左列是"不做校验、直接让基础 Agent 做 PPT"最常出现的失败，右列是本 Skill 的拦截点与可核对证据。

| 常见失败（基础 Agent） | 本 Skill 的拦截点 | 可核对证据 |
| --- | --- | --- |
| 引用了论文里不存在的图/表编号 | `validate` 要求图表引用必须在 `figures` 台账内 | `validation_report.json` 的 errors 与 `figure_inventory` |
| 页面数字与原文不一致 | 要点数值必须在 `source.quote` 中出现，否则需标 `derived` | 校验 errors 与 `slide_ledger` |
| 备注只是复述页面文字 | 备注与页面文字相似度 > 0.85 判 error | 校验报告中的相似度 |
| 页数/讲述时长与要求不符 | 按 `slide_limit` 与 `duration_min` 核算 | `validation_report.json` 的 `estimated_speaking_min` |
| 内容写进错误占位符或另建文本框 | `build` 按版式与占位符写入并逐页记录 | `build_report.json` 的 `per_slide` |
| 覆盖母版样式、字体静默替换 | 样式集中在 `style` / `assets/theme.json`，导出后核对 | `check_report.json` 与导出预览 |
| 改一页就整册重做，格式漂移 | `edit` 子命令做源保留式局部改写 | `edit_report.json` 的 before/after |
| 只有 md/html，没有可编辑演示稿 | 交付 `deck.pptx`，缺失时给可编辑 `deck.fodp` | `build_report.json` 与 `editable_deck` |

## 写 `gain_evidence` 的要求
- 每条都要能指回某个报告字段或文件，不要写主观形容词。
- 数字用"分子/分母"形式（如 `slides_with_source: 5/5`）。
- 没拦住就写空数组，并在 `uncertainty` 说明原因。
