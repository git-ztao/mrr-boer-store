# 最小调用示例（示例输出，非赛题结果）

> 本页所有输出均为**示意**，不是任何赛题的真实案例结果，不得作为预制答案提交。

## 输入
`examples/input.json`：单页双栏示例，含标题、摘要、两个章节、一个公式与一张表格。

## 调用
```bash
python scripts/pdf_parse.py --input examples/input.json --out /app/work/parsed.json
# 平台运行时再执行 case_io.py 生成 /app/output/result.json
```

## 示意输出（节选）
```json
{
  "pages": 1,
  "blocks": [
    {"block_id": "p1-b000", "page": 1, "order": 0, "type": "heading", "level": 1, "text": "Two-Column Paper Title"},
    {"block_id": "p1-b003", "page": 1, "order": 3, "type": "formula_candidate", "raw": "Left column first paragraph with a formula E = mc^2 (1).", "number": "1"},
    {"block_id": "p1-b0008", "page": 1, "order": 8, "type": "header_footer", "in_body": false}
  ],
  "tables": [{"page": 1, "row_count": 2, "col_count": 2, "markdown": "| Metric | Value |\n| --- | --- |\n| Accuracy | 0.91 |"}],
  "verification": {"char_coverage": 1.0, "header_footer_excluded": 1, "every_block_has_anchor": true}
}
```

## 字段解释
- `blocks[].order`：版面阅读顺序，双栏时左栏先于右栏。
- `header_footer.in_body=false`：页眉页脚已剔除正文，但仍保留可核验记录。
- `formula_candidates[].number`：行内公式编号，原文对照在 `raw`。
- `verification.char_coverage`：纳入块字符数 / 输入字符数，机器可判定。
