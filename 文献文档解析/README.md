# 文献文档解析 Skill — 使用与方法说明

## 一、交付内容
| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 本体：用途、触发、输入输出、工作流、异常处理 |
| `scripts/case_io.py` | 输入发现、输出契约写出与 `result.json` 自检 |
| `scripts/pdf_parse.py` | 核心解析：阅读顺序、章节层级、表格网格、公式候选、锚点 |
| `resources/contract.json` | 输出字段定义与必需性 |
| `resources/checklist.md` | 四维关注点自检清单 |
| `resources/layout_rules.json` | 版式规则与阈值（可调整） |
| `examples/input.json` | 最小示例输入（非真实案例） |
| `examples/run.md` | 调用步骤与示意输出（明确标注为示例） |

## 二、安装与依赖
- 需要 Python 3.9+，仅用标准库。
- 可选：`pip install pymupdf`（精确 bbox）；或系统安装 `pdftotext`（Poppler，支持 `-layout`）。
- 两者缺失时自动降级为纯文本解析，并在 `result.json.changes` 记录降级事实。
- 无需网络、无需下载模型。

## 三、完整调用步骤
1. 将 Skill 安装到 `/skills/weekly-skill`（平台自动完成）。
2. 运行时确认 `/input/case.json` 与 `task.md` 存在。
3. Agent 按 `SKILL.md` 工作流读取材料，生成 `/app/work/normalised.json`：
   ```json
   {"pages":[{"page":1,"width":600,"height":800,
     "blocks":[{"text":"...","bbox":[x0,y0,x1,y1]}]}]}
   ```
4. 执行解析：
   ```bash
   python /skills/weekly-skill/scripts/pdf_parse.py \
     --input /app/work/normalised.json --out /app/work/parsed.json
   ```
5. 将 `parsed.json` 字段合并入 `result.json`，并执行：
   ```bash
   python /skills/weekly-skill/scripts/case_io.py \
     --case /input/case.json --out /app/output
   python /skills/weekly-skill/scripts/case_io.py \
     --case /input/case.json --out /app/output --check-only
   ```
6. 按 `resources/checklist.md` 复核四维；不通过项写入 `uncertainty` 并下调 `status`。

## 四、输入输出解释
- 输入支持四种形态：`pages`（带坐标块）、`text`（纯文本）、`pdf_path`、`text_file`。
- 输出 `blocks[]` 按阅读顺序排列，每块自带 `page`、`block_id`、`text_sha256` 与原文 `quote`，可逐块回查。
- `verification.char_coverage` 是机器可判定的“提得全”代理指标；低于 0.98 时必须写入 `uncertainty`。

## 五、关键方法
1. **页眉页脚识别**：跨页出现频次 ≥0.6、位于页首/页尾 12% 区域、数字归一后同形的短行。
2. **双栏顺序**：以 x 中心聚类判左右栏，跨栏块作为分隔带，带内左栏先于右栏。
3. **表格**：以 `|` 数量或连续多空格切列，合并连续行成矩形网格并输出 Markdown。
4. **公式**：含数学符号/希腊字母的行记为 `formula_candidate`，保留行内编号，不解释含义。

## 六、适用范围与限制
- 适用：文本层 PDF、双栏论文、结构化表格、公式编号保留。
- 限制：纯扫描 PDF 需要外部 OCR；复杂跨行合并单元格可能需人工确认；
  bbox 缺失时退化为单栏顺序（在 `uncertainty` 明示）。
- 不使用领域常识补造缺失内容，不输出虚构的页码或哈希。

## 七、失败处理
- 脚本非零退出：读 stderr 的 `ERROR:` 行，修正输入 JSON 后重试。
- 提取器不可用：改提供 `pages` 或 `text` 形态输入。
- `--check-only` 返回码 2：按 `issues` 列表补齐字段后重跑。

## 八、自查方法
执行 `python scripts/case_io.py --check-only ...`，并逐条对照 `resources/checklist.md`。

## 九、增益验证方法（对照说明，不虚构分数）

同一输入、同一模型与同一执行预算下，分别运行「基础 Agent」与「加载本 Skill 的 Agent」：

1. 基础 Agent 仅按 `task.md` 直接产出，不加载本 Skill。
2. 加载本 Skill 后按 `SKILL.md` 工作流产出，并运行 `scripts/` 中的确定性脚本自检。
3. 以本 Skill **机器可判定**的检查项做对照，重点看是否稳定减少以下失败：串栏、漏段、页眉页脚混入正文、表格错列、公式失真、结果无法回查页码。
   本 Skill 对应的判定字段：`verification.char_coverage`、`every_block_has_anchor`、表格网格完整性。
4. 需人工判定的项单独列出，不以文字自述替代运行证据；不比较或宣称任何官方分数、基线分数。

增益结论应以同一案例多次重复的可核验记录为依据；本地自查只证明格式与可判定项，不代表平台评分。
