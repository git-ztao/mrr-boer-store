# 最小调用示例（示例输出，非赛题结果，不得作为预制答案）

> 本页所有输入与输出均为**示意**，不是任何赛题的真实案例结果，不得作为预制答案提交。

## 输入
`examples/input.json`：4 段双语对照示例，含锁定术语表、数字、引文标记、否定与限定词。

## 调用
```bash
# 1) 段落对齐与核验（auto 检测到 segments 即走 align）
python scripts/translation_align.py --input examples/input.json --out /app/work/aligned.json

# 2) 术语表骨架抽取（示例：只有源文的输入）
python scripts/translation_align.py --mode glossary \
  --input '{"case_id":"example-g01","text":"Dataset-A uses CNN and Deep Learning (DL). CNN is evaluated repeatedly."}' \
  --out /app/work/glossary.json

# 3) 平台运行时补齐契约并自检
python scripts/case_io.py --case /input/case.json --out /app/output --check-only
```

## 示意输出（节选，示例输出，非赛题结果，不得作为预制答案）
```json
{
  "case_id": "example-t01-001",
  "mode": "align",
  "status": "success",
  "segments_checked": 4,
  "terms_checked": 2,
  "bilingual": [
    {
      "id": "s2",
      "role": "abstract",
      "source": "We report 0.91 accuracy on Dataset-A [1].",
      "translation": "我们在数据集 A 上报告 0.91 的准确率 [1]。",
      "source_quote": "We report 0.91 accuracy on Dataset-A [1].",
      "source_sha256": "<由脚本按原文计算>",
      "checks": {
        "numbers": {"source": {"0.91": 1}, "translation": {"0.91": 1}, "ok": true},
        "citations": {"source": {"[1]": 1}, "translation": {"[1]": 1}, "ok": true},
        "negation": {"source_present": false, "translation_present": false, "ok": true}
      }
    }
  ],
  "glossary_execution": {
    "terms": [
      {"term": "accuracy", "expected_translation": "准确率",
       "segment_hits": [{"segment_id": "s2", "expected_translation_present": true}],
       "status": "consistent", "consistent": true}
    ]
  },
  "verification": {
    "machine_decidable": [
      {"check": "segment_ids_unique", "ok": true},
      {"check": "glossary_expected_translation_present", "ok": true}
    ],
    "needs_human": [
      {"check": "translation_faithfulness", "reason": "脚本不评价译文流畅度与学术准确性"}
    ]
  },
  "uncertainty": [],
  "changes": [{"action": "translation_align", "mode": "align"}]
}
```

## 字段解释
- `bilingual[].checks`：逐段落的机器可判定结果；`ok=false` 的项同时写入 `uncertainty`。
- `glossary_execution.terms[].status`：`not_applicable` 表示源文未出现该术语，不等于通过。
- `verification.needs_human`：只能人工判断的项，不得以机器结果替代。
- `uncertainty`：非空时 `status` 必须降级为 `partial` 或 `blocked`，不得写成 `success`；`validation` 仅为本地检查结论，不是官方分数。
