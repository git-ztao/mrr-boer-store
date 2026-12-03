# 最小调用示例（示例输出，非赛题结果，不得作为预制答案）

> 本页所有输入与输出均为**示意**，不是任何赛题的真实案例结果，**不得作为预制答案提交**。

## 输入
`examples/input.json`：5 条参考文献（其中 r1/r2 DOI 重复，r3/r4 为中英题名互译且 `preprint_of` 指向）与 4 条正文引用；目标格式 `gbt7714-2015`。

## 调用
```bash
python scripts/citation_manage.py --input examples/input.json --out /app/work/citation_result.json
python scripts/citation_manage.py --help
# 平台运行时再由 case_io.py 生成 /app/output/result.json
```

## 示意输出（节选，非赛题结果）
```json
{
  "references": [
    {"id": "r1", "canonical_id": "r1", "merge_basis": ["doi_exact"], "merged_ids": ["r1", "r2"]},
    {"id": "r3", "canonical_id": "r3", "merge_basis": ["translation_and_preprint"], "merged_ids": ["r3", "r4"]},
    {"id": "r5", "canonical_id": "r5", "merge_basis": [], "merged_ids": ["r5"]}
  ],
  "citation_map": {"2": "1", "1": "1", "3": "2", "5": "3"},
  "body_marks": [
    {"order": 1, "old_mark": "[2]", "mark": "[1]",
     "context": "Earlier work established dense retrieval [2].",
     "canonical_ids": ["r1"], "unresolved": false},
    {"order": 2, "old_mark": "[1]", "mark": "[1]",
     "context": "We follow this line [1].", "canonical_ids": ["r1"]}
  ],
  "bibliography": "[1] Smith J, Doe A. Neural Retrieval for Dense Text[J]. JMLR, 2020. DOI:10.1000/abc.\n[2] Lee K. A Study of Citation Graphs[J]. Scientometrics, 2019. DOI:10.1000/xyz.\n[3] Wang Y. Unrelated Work on Topic Models[C]. ACL, 2021. DOI:10.1000/uvw.",
  "verification": {
    "no_orphan_citations": true, "numbering_continuous": true, "numbers_assigned": 3,
    "doi_unique": true, "field_completeness": true, "no_author_only_merge": true, "ok": true
  },
  "dedup_log": [
    {"canonical_id": "r1", "merged_ids": ["r1", "r2"], "merge_basis": ["doi_exact"],
     "selected_reason": "prefer_non_preprint=1, prefer_doi=1, field_completeness=6, tie_break=earliest_input_order",
     "conflicts": [{"field": "title", "values": [{"id": "r1", "value": "Neural Retrieval for Dense Text"},
                                                  {"id": "r2", "value": "neural retrieval for dense text."}]}]}
  ],
  "uncertainty": [
    "引用是否插在真正需要来源支撑的位置、文献是否真实存在、元数据是否准确、论断与文献主题结论是否匹配，均无法由本 Skill 机器核验，需人工逐条确认"
  ]
}
```

## 字段解释
- `references[].merge_basis`：本次归并的**决定性依据**（doi_exact / title_year_first_author / translation_and_preprint）；`merged_ids` 为被并入的原 id。
- `citation_map`：旧编号字符串 → 新编号字符串（按正文首次出现顺序分配 1..N）。
- `body_marks[].context`：逐条原样保留的引用所在句，`old_mark` 与 `mark` 可直接回查「挂得对 / 编得顺」。
- `bibliography`：按目标格式渲染的文末列表；缺字段使用显式缺失标记，不编造。
- `verification`：无孤儿引用、编号连续、DOI 唯一、字段完整、无仅凭作者合并，均为机器可判定。
- `uncertainty`：文献真实性、元数据准确性、论断与文献匹配等人工项，必须如实保留。
