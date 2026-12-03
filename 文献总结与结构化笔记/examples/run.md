# 最小调用示例（示例输出，非赛题结果，不得作为预制答案）

> 本页所有输入与输出均为**示意**，不是任何赛题的真实案例结果，不得作为预制答案提交。

## 输入
`examples/input.json`：4 章节、9 条带 kind 与 anchor 的笔记，覆盖论文卡片五个字段。

## 调用
```bash
python scripts/notes_build.py --input examples/input.json --out /app/work/notes.json
# 平台运行时再执行 case_io.py 生成 /app/output/result.json
python scripts/case_io.py --case /input/case.json --out /app/output --check-only
```

## 示意输出（节选，示例输出，非赛题结果，不得作为预制答案）
```json
{
  "case_id": "example-n01-001",
  "status": "success",
  "sections_checked": 4,
  "notes_checked": 9,
  "paper_card": {
    "research_question": {
      "label": "研究问题",
      "complete": true,
      "items": [
        {"note_id": "n1", "text": "How does pretraining affect low-resource text classification?",
         "anchor": "sec:s1", "section_id": "s1", "kind": "research_question"}
      ],
      "anchors": [{"note_id": "n1", "anchor": "sec:s1", "section_id": "s1"}]
    },
    "method_conditions": {
      "label": "方法条件",
      "complete": true,
      "items": [
        {"note_id": "n5", "text": "All results assume the same random seed and fixed learning rate.",
         "anchor": "p:3", "section_id": "s2", "kind": "condition"}
      ]
    }
  },
  "knowledge_points": [
    {"id": "kp-001", "type": "concept", "kind": "concept",
     "text": "“Low-resource” setting is defined as fewer than 100 labeled examples per class.",
     "anchor": "sec:s1#1", "section_id": "s1", "source_note_id": "n2",
     "aliases": ["Low-resource"], "card_field": null}
  ],
  "verification": {
    "field_completeness": {
      "research_question": true, "data": true, "method_conditions": true,
      "main_findings": true, "limitations": true
    },
    "anchor_checks": {"total": 9, "present": 9, "format_valid": 9, "section_resolvable": 7},
    "machine_decidable": [
      {"check": "section_order_consistent", "ok": true},
      {"check": "all_fields_complete", "ok": true}
    ],
    "needs_human": [
      {"check": "anchor_actual_location", "reason": "锚点只能校验格式与章节标识，实际页码/段落/图表位置需对照原文确认"}
    ]
  },
  "uncertainty": []
}
```

## 字段解释
- `paper_card[字段].items[]`：每条带 note_id 与 anchor，可从卡片直接回查原章节笔记。
- `knowledge_points[].aliases`：仅从原文引号与缩写抽取，可检索但需人工确认覆盖度。
- `verification.anchor_checks.section_resolvable`：仅统计引用章节标识的锚点；页码/图表锚点归入 `needs_human`。
- `uncertainty` 非空时 `status` 必须降级为 `partial` 或 `blocked`，不得写成 `success`；`validation` 仅为本地检查结论，不是官方分数。
