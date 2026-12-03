# 最小调用示例（示例输出，非赛题结果，不得作为预制答案）

> 本页所有输入与输出均为**示意**，不是任何赛题的真实案例结果，**不得作为预制答案提交**。

## 输入
`examples/input.json`：一篇合成示例论文的结论（两句）与两条独立证据片段；论文元数据为占位示例。

## 调用
```bash
python scripts/nanopub_build.py --input examples/input.json --out /app/work/nanopubs.json
# 平台运行时再执行 case_io.py 生成 /app/output/result.json
python scripts/case_io.py --case /input/case.json --out /app/output
python scripts/case_io.py --case /input/case.json --out /app/output --check-only
```

## 示意输出（节选，字段形态说明）
```json
{
  "status": "success",
  "assertions": [
    {"assertion_id": "ANP-1a2b3c4d", "subject": "在条件 A 下，方法 M", "predicate": "increases",
     "object": "指标 I 提高 12%", "conditions": ["在条件 A 下"]}
  ],
  "evidence_bindings": [
    {"assertion_id": "ANP-1a2b3c4d", "evidence_id": "EV-000", "snippet": "方法 M 使指标 I 提高 12%",
     "locator": "conclusion-para1", "kind": "direct", "match_score": 5}
  ],
  "nanopubs": [
    {"assertion": {"assertion_id": "ANP-1a2b3c4d"},
     "evidence": {"evidence_id": "EV-000", "kind": "direct"},
     "provenance": {"title": "Synthetic Example: Method M and Metric I", "year": 2024, "doi": "10.0000/example.np.001"},
     "identifiers": {"local_nanopub_id": "local:nanopub/10.0000/example.np.001/ANP-1a2b3c4d", "id_note": "本地派生标识符，非外部注册 DOI/URI"},
     "confidence_basis": ["关系触发词在最小证据片段中逐字出现（直接证据）"]}
  ],
  "quality_check": [
    {"id": "insufficient_evidence", "criterion": "证据不足或不可定位", "count": 0, "status": "pass"}
  ],
  "uncertainty": [],
  "changes": [{"action": "bind_evidence", "by": "nanopub_build.py"}]
}
```
上例 `assertion_id` 的哈希为示意值；实际由 `paper.doi + 断言原文 + 序号` 的 sha256 前 8 位派生。

## 字段解释
- `assertions[].conditions`：从原文抽取的条件片段；`scope.limiting_terms` 记录“显著/all”等限定词。
- `evidence_bindings[].kind`：`direct`=关系触发词逐字出现；`indirect`=仅覆盖主体/客体；`none`=未找到支撑。
- `evidence_bindings[].snippet`：证据文本中覆盖命中片段的最小连续子串，可回查。
- `nanopubs[].identifiers.local_nanopub_id`：本地派生标识符，不冒充真实 DOI。
- `quality_check` 每项含 `reproducible_rule`，失败项会同步进入 `uncertainty` 并下调 `status`。
