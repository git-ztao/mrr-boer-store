---
name: method-experiment-chapter-build
description: 把带 source 定位的事实、步骤、数据集与对照实验整理为可复做的方法与实验章节草稿（六节结构、参数溯源表、无来源数值守卫、复现清单、具体失效场景）。当用户要求写方法章节、写实验设置、列参数来源、核对数据集划分、整理对照实验或检查可复现性时使用。英文触发词：methods section writing, experiment setup, parameter provenance, dataset split, baseline comparison, reproducibility checklist。
---

# 方法与实验章节写作 Skill

## 用途与适用条件
面向论文**方法与实验章节**，聚焦一个可收敛的问题：只用输入中**带来源的事实**生成可复做的章节骨架，并把所有缺口显式交还作者。
适用前提：事实卡 `{name, value, scope, source}`（`source` 形如 `config.yaml:12` / `log.txt:34`）、步骤 `{order, input, action, output, condition?}`、数据集 `{name, version, size, split, seed}`、对照 `{name, version, budget}` 均来自用户材料。
不适用：需要从零设计实验、需要补齐缺失参数、需要代替作者确认数值真实性。

## 触发方式
- 用户要求“写方法 / 写实验设置 / 列参数与来源 / 核数据集划分 / 整理对照实验 / 查可复现性”。
- 赛题 `task.md` 关注点含“写得全 / 写得准 / 做得着 / 说得住”或六个可选方向中的任一项。

## 输入
1. **必读**：`/input/case.json`（取 `case_id`、`output_contract`、材料路径或内联文本）。
2. **专用输入**：`facts[]`、`steps[]`、`datasets[]`、`baselines[]`、可选 `limits[]`；每项字段见上节。
3. 工作目录 `/app/work`；输出目录 `/app/output`。

## 输出契约
`/app/output/result.json` 必须含 `case_id` 与 `output_contract` 全部字段，至少包括：
`chapter_sections`（方法步骤 / 实验设置 / 参数与来源 / 数据集与划分 / 对照实验 / 可复现性与限制 六节）、
`parameter_table`、`traceability`、`unverifiable_values`、`reproducibility_checklist`、`limitations`、
`verification`、`sources`、`uncertainty`、`changes` / `change_records`、
`artifacts`、`validation`、`items`、`status`。
`status` 仅取 `success` / `partial` / `blocked`：仅当无来源数值为空、字段齐全、复现五项全覆盖且 `uncertainty` 为空时才写 `success`，否则必须降级；
`validation` 是本地检查结论，不是官方分数；`items` 为带证据条目，`changes` 与 `change_records` 必须同步。

## 工作流
1. 读取 `case.json`，用 `scripts/case_io.py` 发现材料并记录 sha256。
2. 核对事实卡 `source` 是否为 `file:line` 形态；非此形态视为无来源，写入 `uncertainty`。
3. 运行 `python scripts/method_build.py --input <输入.json> --out /app/work/method.json`。
4. 检查 `unverifiable_values`：脚本扫描输入文本全部数值，与带合法 `source` 的数值比对；无来源数值**禁止**写入章节草稿作为事实。
5. 检查 `chapter_sections` 六节是否齐全，草稿是否只引用输入字段；任何“（输入未提供）”标记必须同步进入 `uncertainty`。
6. 检查 `parameter_table` 与 `traceability`：每条参数、步骤均能指回 `source`；步骤无 `source` 时不得猜测出处。
7. 检查 `reproducibility_checklist`：代码版本 / 环境 / 命令 / 数据获取 / 种子五项缺一即写入 `uncertainty`。
8. 检查 `limitations`：每条须指向具体失效场景；缺条件或缺依据时写入 `uncertainty`，交作者确认。
9. 将 `method.json` 合并入 `result.json`，用 `case_io.py` 补齐契约字段并 `--check-only` 自检。

## 确定性脚本用法
```bash
python scripts/case_io.py --case /input/case.json --out /app/output
python scripts/method_build.py --input /app/work/method_input.json --out /app/work/method.json
python scripts/case_io.py --case /input/case.json --out /app/output --check-only
```
`method_build.py` 仅用 Python 3 标准库；`--input` 接受 JSON 路径或内联 JSON 字符串，`--help` 可用。
成功退出码 0；失败打印 `ERROR: ...` 并返回非零。关键词与阈值见 `resources/method_fields.json`，可用 `--config` 覆盖。

## 四维关注点自检
- **写得全**：六节草稿齐全；`verification.all_*_have_required_fields` 为真；步骤、参数、数据集、划分、对照、重复次数（若输入给出）均落到字段。缺项写入 `uncertainty`。
- **写得准**：`parameter_table` 逐项含 `source`；`unverifiable_values` 必须为空才能写 `success`；不得为段落顺畅补出任何数值。
- **做得着**：`reproducibility_checklist` 五项全覆盖，版本 / 环境 / 命令 / 数据获取 / 种子均有 `evidence`；步骤带条件与材料定位。
- **说得住**：材料缺口与无来源数值显式进入 `uncertainty`；`limitations[].concrete_failure_scenario` 为真，否则标注需人工确认。

## 异常处理
- 输入非对象、`facts/steps/datasets/baselines` 非数组 → 脚本打印 `ERROR:` 并以非零码退出。
- `source` 不符合 `file:line` → 视为无来源，相关数值列入 `unverifiable_values`，写 `uncertainty`。
- 步骤 `order` 非整数 → 置于末尾并写入 `uncertainty`，不猜测顺序。
- 复现五项缺项、限制无场景 → 写入 `uncertainty`，`status` 降级 `partial`。
- `--check-only` 返回码 2 → 按 `issues` 补齐 `result.json` 字段后重跑。

## 禁止行为
- 不为段落顺畅补出任何参数、数值、数据集版本或划分比例。
- 不把 `unverifiable_values` 中的数值写入章节草稿作为事实。
- 不猜测步骤或限制的 `source`；不把“未提供”写成“已确认”。
- 不提交预制答案或固定案例的章节结果；不把示例输出当作赛题结果。

## 最小示例
见 `examples/run.md`：含最小输入、调用命令与**示例输出（非赛题结果，不得作为预制答案）**。
