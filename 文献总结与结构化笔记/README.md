# 文献总结与结构化笔记 Skill — 使用与方法说明

## 一、交付内容
| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 本体：用途、触发、输入输出、工作流、异常处理 |
| `scripts/case_io.py` | 输入发现、输出契约写出与 `result.json` 自检（与参考实现逐字节一致） |
| `scripts/notes_build.py` | 论文卡片、知识点、锚点与字段完整性核验 |
| `resources/contract.json` | 输出字段定义与必需性 |
| `resources/checklist.md` | 四维关注点自检清单 |
| `resources/note_fields.json` | 字段-kind 映射、知识点类型、锚点格式、别名抽取规则 |
| `examples/input.json` | 最小示例输入（非真实案例） |
| `examples/run.md` | 调用步骤与示意输出（明确标注为示例） |

## 二、安装与依赖
- 需要 Python 3.9+，仅用标准库；无需网络、无需下载模型。
- 平台将 Skill 安装到 `/skills/weekly-skill`；运行时读写 `/input`、`/app/work`、`/app/output`。

## 三、完整调用步骤
1. 确认 `/input/case.json` 与 `task.md` 存在，读取 `case_id` 与 `output_contract`。
2. 按论文章节顺序准备输入：
   ```json
   {"sections":[{"id":"s1","title":"1 Introduction",
     "notes":[{"id":"n1","kind":"research_question","anchor":"sec:s1","text":"..."}]}]}
   ```
3. 执行构建：
   ```bash
   python /skills/weekly-skill/scripts/notes_build.py \
     --input /app/work/input.json --out /app/work/notes.json
   ```
4. 将 `notes.json` 合并入 `result.json`，再执行：
   ```bash
   python /skills/weekly-skill/scripts/case_io.py --case /input/case.json --out /app/output
   python /skills/weekly-skill/scripts/case_io.py --case /input/case.json --out /app/output --check-only
   ```
5. 按 `resources/checklist.md` 复核四维；不通过项写入 `uncertainty` 并下调 `status`。

## 四、输入输出解释
- `paper_card`：五个字段各含 `label/items/anchors/complete`；`items[]` 每条带 `note_id`、`text`、`anchor`、`section_id`、`section_title`、`kind`，可逐条回查。
- `knowledge_points[]`：含 `type`、`text`、`kind`、`anchor`、`source_note_id`、`card_field`、`aliases`；别名来自原文引文与缩写，不虚构。
- `notes[]`：保留全部原始笔记，附 `text_sha256`、`anchor_mode`、`anchor_format_valid`、`anchor_section_resolvable`、`category`。
- `verification.machine_decidable` 与 `verification.needs_human` 分开列出：锚点格式可机器判定，实际位置必须人工确认。
- `uncertainty` 非空时 `status` 必须降级为 `partial` 或 `blocked`。
- `status` 仅取 `success`/`partial`/`blocked`；`change_records` 与 `changes` 同步；`artifacts` 仅列真实写入 `/app/output` 的路径；`items` 为带证据条目；`validation` 是本地检查结论，不是官方分数。

## 五、关键方法
1. **字段归类**：按 `note_fields.json` 的 kind→字段映射归类；未知 kind 保留在 `notes` 并写入 `uncertainty`。
2. **顺序一致性**：卡片与知识点按输入章节与笔记顺序生成；若 `paper_meta.section_order` 与输入顺序不符则提示。
3. **锚点校验**：检查非空、格式模式匹配、章节引用存在于 `sections[].id`/`title`；页码与图表锚点仅校验格式。
4. **检索别名**：从 `aliases` 字段、引号/书名号/反引号内容、全大写缩写中抽取并去重。
5. **前提保留**：`condition`/`assumption`/`premise` 类笔记归入“方法条件”，`limitation`/`boundary` 归入“局限”。

## 六、适用范围与限制
- 适用：章节化论文笔记、论文卡片冷启动、知识点检索与复用。
- 限制：不自动摘要原文、不生成缺失笔记、不校准页码与图表真实位置、不评价结论真伪。
- 不使用领域常识补造字段内容，不输出虚构的别名、锚点或完成状态。

## 七、失败处理
- 脚本非零退出：读 stderr 的 `ERROR:` 行，修正输入 JSON 后重试。
- `--check-only` 返回码 2：按 `issues` 列表补齐字段后重跑。
- 字段缺失与锚点不可解析属诚实标注，不是脚本失败；需人工补齐后再决定是否升级 `status`。

## 八、自查方法
执行 `python scripts/case_io.py --check-only ...`，并逐条对照 `resources/checklist.md`。

## 九、增益验证方法（对照说明，不虚构分数）

同一输入、同一模型与同一执行预算下，分别运行「基础 Agent」与「加载本 Skill 的 Agent」：

1. 基础 Agent 仅按 `task.md` 直接产出，不加载本 Skill。
2. 加载本 Skill 后按 `SKILL.md` 工作流产出，并运行 `scripts/` 中的确定性脚本自检。
3. 以本 Skill **机器可判定**的检查项做对照，重点看是否稳定减少以下失败：套用通用摘要模板、漏记前提条件、锚点笼统、笔记不可复用。
   本 Skill 对应的判定字段：`verification` 的字段完整性与锚点可解析率。
4. 需人工判定的项单独列出，不以文字自述替代运行证据；不比较或宣称任何官方分数、基线分数。

增益结论应以同一案例多次重复的可核验记录为依据；本地自查只证明格式与可判定项，不代表平台评分。
