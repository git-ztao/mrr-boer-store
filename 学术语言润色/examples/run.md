# 最小调用示例（示例输出，非赛题结果，不得作为预制答案）

> 本页所有输入与输出均为**示意**，不是任何赛题的真实案例结果，**不得作为预制答案提交**。

## 输入
`examples/input.json`：一段含拼写/主谓一致错误的英文结论句，附带 5 条修改清单、目标文体 `journal` 与术语映射。

## 调用
```bash
python scripts/polish_apply.py --input examples/input.json --out /app/work/polished.json
python scripts/polish_apply.py --help
# 平台运行时再由 case_io.py 生成 /app/output/result.json
```

## 示意输出（节选，非赛题结果）
```json
{
  "polished_text": "This study shows that the treatment significantly reduces error rates from 12.5 % to 8.0 % (Fig. 1), consistent with prior work [3]. However, it does not prove causality.",
  "changes": [
    {"id": "e1", "original": "This study show that", "revised": "This study shows that",
     "type": "grammar", "reason": "主谓一致：主语 study 为单数，谓语动词改为 shows",
     "position": {"start": 0, "end": 20, "offset_basis": "working_text_at_application_step", "step": 1},
     "occurrences_in_input_text": 1}
  ],
  "verification": {
    "numbers": {"before": {"12.5": 1, "8.0": 1}, "after": {"12.5": 1, "8.0": 1}, "consistent": true},
    "units": {"before": {"%": 2}, "after": {"%": 2}, "consistent": true},
    "citation_marks": {"before": {"[3]": 1}, "after": {"[3]": 1}, "consistent": true},
    "figure_table_refs": {"before": {"fig:1": 1}, "after": {"fig:1": 1}, "consistent": true},
    "negation_qualifiers": {"before": {"not": 1, "significantly": 1}, "after": {"not": 1, "significantly": 1}, "consistent": true},
    "terminology_consistency": {"glossary_size": 1, "residue": {}, "consistent": true},
    "all_semantic_invariants_hold": true,
    "counts": {"edits_total": 5, "edits_applied": 5, "edits_unresolved": 0}
  },
  "uncertainty": [
    "语义等价（原意、限定强度、结论强弱）无法完全机器判定，需人工逐条对照 changes 与上下文确认；中文数字/序数亦需人工核对",
    "目标文体语域 style='journal' 是否匹配需人工通读确认"
  ]
}
```

## 字段解释
- `polished_text`：逐处应用 `edits` 后的完整文本；定位失败或多重匹配处保持原文。
- `changes[].position`：替换时在工作文本中的字符区间 `[start,end)`，`step` 为应用序号；`occurrences_in_input_text` 可由人工回查是否唯一命中。
- `verification.*`：五类“不可变标记”的改前/改后多重集合与一致性，全部机器可判定；`ok=false` 时不得写 `status: success`。
- `uncertainty`：定位失败、多重匹配、语义等价与语域匹配等需人工确认的项，必须如实保留。
