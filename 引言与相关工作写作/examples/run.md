# 最小调用示例（示例输出，非赛题结果，不得作为预制答案）

> 本页所有输出均为**示意**，不是任何赛题的真实案例结果，**不得作为预制答案提交**。

## 输入
`examples/input.json`：3 篇示例文献卡片（均为虚构占位作者与占位载体）+ 2 条示例贡献声明。

## 调用
```bash
python scripts/argument_build.py --help
python scripts/argument_build.py --input examples/input.json --out /app/work/argument.json
# 平台运行时再用 case_io.py 生成并自检 /app/output/result.json
```

## 示意输出（节选，仅示意结构）
```json
{
  "status": "success",
  "background": [
    {
      "point": "已引文献关注的问题：节点分类的预测精度不足",
      "sources": [
        {"work_id": "W1", "year": 2021, "field": "problem",
         "locator": "ref.bib:12", "quote": "节点分类的预测精度不足"}
      ],
      "lineage_by_year": [{"work_id": "W1", "year": 2021}]
    }
  ],
  "related_work": {
    "by_method": {
      "groups": [{
        "dimension": "图神经",
        "matched_terms": ["图神经", "神经网络"],
        "works": [{"id": "W1", "method": "图神经网络与注意力机制"}],
        "within_group_comparison": []
      }]
    }
  },
  "gaps": [{
    "gap_id": "G1",
    "statement": "图神经网络在异配图上泛化能力下降",
    "derived_from": [{"work_id": "W1", "field": "limitation", "locator": "ref.bib:12"}],
    "filled_by_candidates": [{"contribution_index": 0, "overlap_terms": ["异配图", "泛化能力"], "verification": "需人工确认"}],
    "mapping_status": "candidates_only_human_confirm"
  }],
  "contributions": [{
    "index": 0,
    "text": "本文提出端到端图神经网络方法，针对异配图泛化能力下降问题在公开数据集上取得提升",
    "evidence_locator": "sec.3:fig.2",
    "verifiability": "locator_present_human_confirm"
  }],
  "verification": {"banned_filler_phrases_found": [], "machine_check_only": true},
  "uncertainty": []
}
```

## 字段解释
- `background[].sources`：每个背景要点可回查的文献 id、定位符与原文引文。
- `related_work`：三个视图分别按问题 / 方法 / 技术路线分组；`within_group_comparison` 为同维度并列对照。
- `gaps[].derived_from`：缺口来源；`filled_by_candidates` 只是候选，不是“本文已解决”的结论。
- `contributions[].verifiability`：证据定位是否可识别；与实际图表/实验的对应仍需人工核对。
- `verification.banned_filler_phrases_found`：命中空转铺垫即须改写背景，不得作为结论。
