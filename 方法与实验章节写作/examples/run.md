# 最小调用示例（示例输出，非赛题结果，不得作为预制答案）

> 本页所有输出均为**示意**，不是任何赛题的真实案例结果，**不得作为预制答案提交**。

## 输入
`examples/input.json`：10 条示例事实、2 个步骤、1 个数据集、1 个对照、1 条限制；全部数值均带 `file:line` 形态 source。

## 调用
```bash
python scripts/method_build.py --help
python scripts/method_build.py --input examples/input.json --out /app/work/method.json
# 平台运行时再用 case_io.py 生成并自检 /app/output/result.json
```

## 示意输出（节选，仅示意结构）
```json
{
  "status": "success",
  "chapter_sections": [
    {
      "key": "method_steps",
      "title": "方法步骤",
      "paragraphs": ["步骤 1：以「raw graph」为输入，执行「normalise with learning_rate 0.001」，得到「normalised graph」。（材料定位：method.tex:20）"],
      "needs_human_review": true,
      "draft_only": true
    },
    {
      "key": "parameters",
      "title": "参数与来源",
      "paragraphs": ["参数与来源（scope=训练配置）：learning_rate = 0.001（scope: 训练配置；source: config.yaml:12）；epochs = 100（scope: 训练配置；source: config.yaml:13）。"]
    }
  ],
  "parameter_table": [
    {"name": "learning_rate", "value": "0.001", "scope": "训练配置", "source": "config.yaml:12", "traceable": true}
  ],
  "unverifiable_values": [],
  "reproducibility_checklist": [
    {"key": "seed", "label": "随机种子", "covered": true, "evidence": [{"name": "seed", "value": "42", "source": "config.yaml:15"}]}
  ],
  "limitations": [
    {"failure_scenario": "当输入图规模超过 1000000 节点时显存不足导致训练中断", "concrete_failure_scenario": true}
  ],
  "verification": {"unbacked_number_count": 0, "reproducibility_items_covered": 5, "reproducibility_items_total": 5},
  "uncertainty": []
}
```

## 防编造守卫示意（非赛题结果）
若把步骤改为 `{"order": 3, "input": "graph", "action": "train with lr 0.7", "output": "model"}`，
且 `facts` 中没有任何带 source 的 `0.7`，则输出：
```json
"unverifiable_values": [
  {"value": "0.7", "occurrences": [{"path": "steps[2].action", "value": "0.7", "excerpt": "train with lr 0.7"}],
   "reason": "输入文本中出现但无合法 source 支撑"}
]
```
此时 `status` 降级为 `partial`，`0.7` **不得**进入任何章节草稿。

## 字段解释
- `chapter_sections[].paragraphs`：只由输入字段拼装；“（输入未提供）”表示材料缺口。
- `parameter_table`：逐项可追溯到 `source`；`traceable=false` 时必须补来源。
- `unverifiable_values`：无来源数值的守卫输出；这是防止“为段落顺畅补数”的关键检查。
- `reproducibility_checklist`：五项缺一即 `status=partial`，需作者补代码/环境/命令/数据/种子信息。
- `limitations[].concrete_failure_scenario`：为 false 时说明限制未指向具体失效场景，须人工确认。
