---
name: academic-language-polish
description: 对学术文本执行可核验的最小润色（语法句法修正、术语全篇统一、学术语域调整、语义保持与修改留痕），并机器校验数字/单位/引用编号/图表指向/否定与限定强度是否保持不变。当用户要求润色论文、改语法错误、统一术语、调整学术语气、逐条说明修改理由或核查改写是否削弱结论时使用。英文触发词：academic polishing, language editing, grammar correction, terminology consistency, semantic preservation, track changes。
---

# 学术语言润色 Skill

## 用途与适用条件
面向已有完整文本与明确修改清单的**可核验润色**，聚焦四个可收敛的关注点：改得对、说得像、没改坏、讲得清。
本 Skill 不替用户决定结论、不补写实验数据、不做领域真伪判断；它应用用户给出的 `edits`，校验不该变的内容是否变化，并把无法机器判定的语义等价项诚实列入 `uncertainty`。
适用：期刊论文、学位论文、基金申请书、答辩/反驳文本、摘要的中英文语言润色。
不适用：重新撰写论文、重写科学结论、把润色当作翻译或降重工具。

## 触发方式
- 用户给出一段文本与修改清单，要求“改语法/统一术语/调整语气/逐条说明修改了什么”。
- 赛题输入中出现 `task.md` 且关注点含“改得对 / 说得像 / 没改坏 / 讲得清”。
- 出现 `polish`、`proofread`、`language editing`、`academic tone`、`term consistency` 等关键词。

## 输入
1. **必读**：`/input/case.json`（取 `case_id`、`output_contract`、文本与修改清单路径或内联字段）。
2. 语义输入（可内联于 `case.json`，也可由 Agent 归一后传给专用脚本）：
   - `text`：待润色的**完整文本**，字符串。
   - `edits`：数组，每项 `{id, original, revised, type, reason}`；`original` 必须能在 `text` 中逐字定位。
   - `style`（可选）：`journal` / `thesis` / `fund` / `rebuttal` / `abstract`。
   - `glossary`（可选）：对象，键为非规范写法，值为全篇统一的规范术语。
3. 工作目录 `/app/work`；输出目录 `/app/output`。

## 输出契约
`/app/output/result.json` 必须含 `case_id` 与 `output_contract` 全部字段，至少包括：
`polished_text`（逐处应用后的完整文本）、`changes`（每条含 original/revised/type/reason/位置）、
`verification`（数字、单位、引用编号、图表指向、否定词与限定词强度的改前改后一致性，机器可判定）、
`sources`、`uncertainty`、`changes` 与 `change_records`（同步）、`artifacts`、`validation`、`items`。
`status` 仅取 `success` / `partial` / `blocked`：仅在全部 edits 成功应用、机器校验一致且
`uncertainty` 为空时才写 `success`；只要有定位失败、一处校验不一致或需人工确认的语义项，
就降级为 `partial` 并在 `uncertainty` 写明边界。`validation` 是本地检查结论，不是官方分数；
`artifacts` 记录实际写入文件，`items` 在无逐条证据输出时为空数组。

## 工作流
1. 读取 `case.json`，用 `scripts/case_io.py` 发现材料并记录 sha256。
2. 将输入归一为 `{"text":..., "edits":[...], "style":..., "glossary":...}`，写入 `/app/work/polish_input.json`；不得用常识补写原文或修改清单。
3. 运行 `python scripts/polish_apply.py --input /app/work/polish_input.json --out /app/work/polished.json`。
4. 逐条核对 `changes`：每处修改有原文、改文、类型、理由与定位位置；定位失败或多重匹配的条目已进入 `uncertainty` 且**未被静默替换**。
5. 阅读 `verification`：任一类别 `consistent=false`，不得当作“没改坏”，须在 `uncertainty` 说明并下调 `status`。
6. 按 `resources/checklist.md` 四维复核：术语统一、语域匹配、语义等价、引用与数据未变等人工项写入 `uncertainty`。
7. 将 `polished.json` 结果合并进 `result.json`，执行 `case_io.py --check-only` 自检；确认 `uncertainty` 为数组且无预制答案。

## 确定性脚本用法
```bash
python scripts/case_io.py --case /input/case.json --out /app/output
python scripts/polish_apply.py --input /app/work/polish_input.json --out /app/work/polished.json
python scripts/case_io.py --check-only --case /input/case.json --out /app/output
```
`--input` 接受 JSON 文件路径或 JSON 字符串；可选 `--config` 指向 `resources/change_types.json` 以覆盖标签与白名单。
脚本仅用标准库；失败打印 `ERROR:` 并返回非零码。定位失败的 edit 写入 `uncertainty`，绝不静默跳过或伪造替换。

## 四维关注点自检
- **改得对**：每条 edit 的 `original` 唯一命中、`revised` 非空且与原不同、`type` 属于已知标签、`reason` 非空；语法/句法/搭配/标点/用词错误确被改掉（语义正确性需人工确认）。
- **说得像**：`glossary` 中每个非规范写法在 `polished_text` 中零残留（机器）；目标 `style` 的语域与术语全篇一致性需人工通读确认。
- **没改坏**：`verification` 中数字、单位、引用编号、图表指向、否定词与限定词强度五类改前改后一致（机器）；原意与结论强弱是否被偷偷改变需人工逐条确认。
- **讲得清**：`changes` 每条含 original/revised/type/reason/位置且 `change_records_complete=true`（机器）；理由是否真实充分需人工确认。

## 异常处理
- `text` 缺失或非字符串 → `ERROR:` 并退出非零。
- `edits` 中某项 `original` 在文本中 0 次命中 → 写入 `uncertainty`，跳过该项，其余照常处理。
- `original` 命中 ≥2 次 → 写入 `uncertainty` 要求人工指定位置，不做任意一处替换。
- 数字/单位/引用/图表/限定词任一改前改后不一致 → 对应 `consistent=false`，写入 `uncertainty`，`status` 降级。
- `style` 不在允许集合 → 写入 `uncertainty`，按默认语域处理，不臆造风格规则。
- `glossary` 非对象或值为非字符串 → 写入 `uncertainty` 并忽略该项映射。

## 禁止行为
- 不提交预制答案或固定案例的润色结果。
- 不虚构数字、单位、引用编号、图表编号或“已修正”的结论。
- 不在 `original` 定位失败时静默跳过或随机替换一处。
- 不把无法机器判定的语义等价说成已验证；不替用户决定结论强弱。

## 最小示例
见 `examples/run.md`：包含最小输入、调用命令与**示例输出（非赛题结果，不得作为预制答案）**。
