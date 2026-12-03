# 引言与相关工作写作 Skill — 使用与方法说明

## 一、交付内容
| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 本体：用途、触发、输入输出、工作流、异常处理 |
| `scripts/case_io.py` | 输入发现、输出契约写出与 `result.json` 自检（与统一实现逐字节一致） |
| `scripts/argument_build.py` | 论证骨架：背景要点、三视图对照矩阵、缺口推导、贡献定位、引用覆盖 |
| `resources/contract.json` | 输出字段定义与必需性 |
| `resources/checklist.md` | 四维关注点自检清单（区分机器可判定 / 需人工确认） |
| `resources/argument_fields.json` | 分组关键词、断言标记、禁用空转短语、覆盖判定口径 |
| `examples/input.json` | 最小示例输入（非真实案例） |
| `examples/run.md` | 调用步骤与示意输出（明确标注为示例） |

## 二、安装与依赖
- Python 3.9+，仅用标准库，无网络、无模型下载。
- 安装到 `/skills/weekly-skill`（平台自动完成）后，从该目录根运行脚本。
- `GITHUB_URL.txt` 第一行为 <https://github.com/git-ztao/mrr-boer-store/tree/main/引言与相关工作写作>，第二行为 `SKILL.md`；未登录即可打开，目录内容与本包一致。

## 三、完整调用步骤
1. 确认 `/input/case.json` 与 `task.md` 存在。
2. 从材料中抽取文献卡片，形成 `works[]` 与 `contributions[]`（字段见 `SKILL.md` 输入节）。缺字段就留空，**不得代填**。
3. 执行论证骨架构建：
   ```bash
   python /skills/weekly-skill/scripts/argument_build.py \
     --input /app/work/argument_input.json --out /app/work/argument.json
   ```
4. 将 `argument.json` 字段并入 `result.json`，执行契约写出与自检：
   ```bash
   python /skills/weekly-skill/scripts/case_io.py \
     --case /input/case.json --out /app/output
   python /skills/weekly-skill/scripts/case_io.py \
     --case /input/case.json --out /app/output --check-only
   ```
5. 按 `resources/checklist.md` 逐条复核四维；把未通过项写入 `uncertainty` 并下调 `status`。

## 四、输入输出解释
- `background[]`：每条要点带 `sources[{work_id, year, field, locator, quote}]` 与按输入年份的 `lineage_by_year`。
- `related_work`：三个视图 `by_problem / by_method / by_technical_route`；组内 `within_group_comparison` 逐字段并列原文，**不判定优劣**。
- `gaps[]`：`statement` 逐字来自 `limitation`；`derived_from` 指明来源；`filled_by_candidates` 只是词项重叠候选，需人工确认。
- `contributions[]`：`verifiability` 标记证据定位是否可识别；断言性措辞缺定位符会写入 `uncertainty`。
- `citation_coverage`：给出关键 / 代表作候选 / 近期 / 未引用计数；“是否真正关键”只能人工确认。
- `verification.banned_filler_phrases_found`：命中即说明输入含空转铺垫，禁止作为背景结论。
- `items[]`：带证据条目（claim / source_id / paragraph_id / location / quote / status），按背景来源、缺口来源与贡献逐条给出。
- `changes` 与 `change_records` 内容同步；`artifacts` 为实际写入的相对路径；`validation` 仅为本地检查结论，不是官方分数。
- `status` 仅取 `success` / `partial` / `blocked`；`success` 要求 `uncertainty` 为空，否则必须降级。

## 五、关键方法
1. **分组**：按 `argument_fields.json` 关键词在指定字段匹配；首个命中词为组名，全部命中词记入 `matched_terms`，未命中归为「未归类」并写入 `uncertainty`。
2. **同维度对照**：同组两文献逐 `problem / method / data / evaluation / limitation` 比较字符串是否相同，列出双方原文与定位符。
3. **缺口推导**：相同 `limitation` 合并为一条 gap；缺口→贡献用中英文词项重叠筛候选，绝不自动断言“本文已解决”。
4. **覆盖**：关键 = 在背景或缺口中被实际引用；近期 = 年份 ≥ 输入最大年份 − 窗口（默认 5 年）；代表作 = 提供 `venue` 的候选。

## 六、适用范围与限制
- 适用：已有可靠文献卡片与贡献声明的引言/相关工作组织、自检与修订。
- 限制：不检索文献、不验证引用真实性、不判断科学结论；语义转述与贡献对应必须人工确认。
- 不使用领域常识补造背景叙事、不虚构引用或证据定位。

## 七、失败处理
- 脚本非零退出：读 stderr 的 `ERROR:` 行，修正输入 JSON 后重试。
- `--check-only` 返回码 2：按 `issues` 列表补齐 `result.json` 字段后重跑。
- 分组全为「未归类」：检查 `argument_fields.json` 关键词或改用人工分组，并把情况写入 `uncertainty`。

## 八、自查方法
执行 `python scripts/case_io.py --check-only ...`，并逐条对照 `resources/checklist.md` 的四个关注点。

## 九、增益验证方法（对照说明，不虚构分数）

同一输入、同一模型与同一执行预算下，分别运行「基础 Agent」与「加载本 Skill 的 Agent」：

1. 基础 Agent 仅按 `task.md` 直接产出，不加载本 Skill。
2. 加载本 Skill 后按 `SKILL.md` 工作流产出，并运行 `scripts/` 中的确定性脚本自检。
3. 以本 Skill **机器可判定**的检查项做对照，重点看是否稳定减少以下失败：空转铺垫、逐篇摘要拼接、空白无依据、贡献与结果不对应。
   本 Skill 对应的判定字段：`citation_coverage`、`gaps.derived_from`、`contributions.evidence_locator`。
4. 需人工判定的项单独列出，不以文字自述替代运行证据；不比较或宣称任何官方分数、基线分数。

增益结论应以同一案例多次重复的可核验记录为依据；本地自查只证明格式与可判定项，不代表平台评分。
