# 最小调用示例（示例输出，非赛题结果，不得作为预制答案）

> 本页所有输入与输出均为**示意**，不是任何赛题的真实案例结果，**不得作为预制答案提交**。
> 示例中的 DOI、作者、source_hash、引文与许可证均为占位合成值。

## 输入
`examples/input.json`：两篇**独立**合成论文（DOI/title/source_hash 不同）、manifest 与材料清单、7 个实体（含同篇别名与跨篇同名）、4 条关系（含共现与跨篇关系）、4 条查询；根 DOI/title/authors 只属第一篇。

## 调用
```bash
python scripts/kg_build.py --input examples/input.json --out /app/work/kg.json
# 平台运行时再执行 case_io.py 生成 /app/output/result.json
python scripts/case_io.py --case /input/case.json --out /app/output
python scripts/case_io.py --case /input/case.json --out /app/output --check-only
```

## 示意输出（节选，字段形态说明）
```json
{
  "status": "partial: 存在未决项，详见 uncertainty",
  "nodes": [
    {"canonical_id": "primary:method:<hash>", "aliases": ["Method M", "M"],
     "merge_evidence": ["p3: Method M (M)"], "locator": {"value": "p3", "jats_id": "p3", "kind": "jats"},
     "quote": "Method M was applied.", "paper_id": "primary"},
    {"canonical_id": "secondary:material:<hash>", "aliases": ["Catalyst X"],
     "merge_evidence": [], "locator": {"value": "p5", "jats_id": "p5", "kind": "jats"},
     "quote": "Catalyst X was used as a reference.", "paper_id": "secondary"}
  ],
  "edges": [
    {"edge_id": "E-000", "source": "primary:method:<hash>", "target": "primary:material:<hash>",
     "type": "uses", "direction": "method->material", "condition": [],
     "evidence": [{"text": "Method M was applied to Catalyst X.", "jats_id": "p3", "kind": "direct"}],
     "locator": "p3", "evidence_strength": "direct", "cross_paper": false},
    {"edge_id": "E-002", "type": "co_occurs_with", "evidence_strength": "weak", "non_evidential": true}
  ],
  "alignments": [
    {"action": "merge", "canonical_id": "primary:method:<hash>", "basis": "explicit_alias"},
    {"action": "not_merged", "reason": "cross_paper_name_collision", "surface": "Catalyst X",
     "paper_ids": ["primary", "secondary"]}
  ],
  "query_results": [
    {"query_id": "Q1", "template": "neighbors", "result_subgraph": {"nodes": [], "edges": []},
     "evidence": [], "undecidable": []}
  ],
  "export": {"format": "graph-json", "node_count": 6, "edge_count": 4,
             "metadata": {"position_system": "组织方 JATS 段落 ID；本包无 PDF 页码", "no_raw_data": true}},
  "uncertainty": [
    "正文行内公式/上下标被线性化，secondary-publisher.xml 留供核对；不提供图像像素、补充附件、底层临床或实验数据，不推断其中数值",
    "entities[6]: 位置『page 1』是 PDF 页码形式；本包无 PDF 页码，不得把自建页面 1 称作原 PDF 页，须改用 JATS 段落 ID",
    "跨篇同名术语 Catalyst X：相同通用方法/材料术语不代表两篇使用了相同物理样品、模型实例、数据集或实验条件，未合并，需人工确认"
  ]
}
```
`<hash>` 表示由 sha256 派生的标识符片段；实际值由输入确定性计算。

## 字段解释
- `nodes[].locator.kind`：`jats` 表示可回查的 JATS 段落 ID；`page_invalid` 表示误用 PDF 页码。
- `alignments[].action`：`merge` 需有 `merge_evidence`；跨篇同名恒为 `not_merged`。
- `edges[].evidence_strength`：`direct`/`indirect`/`weak`/`undecidable`；`co_occurs_with` 恒为 `weak` 且不可作直接证据。
- `query_results[].undecidable`：列出证据不足、共现或跨篇不可判定的关系。
- `export` 为可机读图谱结构；元数据明确声明无 PDF 页码、无底层数据。
