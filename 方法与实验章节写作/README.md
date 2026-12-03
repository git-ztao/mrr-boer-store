# 方法与实验章节写作 Skill — 使用与方法说明

## 一、交付内容
| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 本体：用途、触发、输入输出、工作流、异常处理 |
| `scripts/case_io.py` | 输入发现、输出契约写出与 `result.json` 自检（与统一实现逐字节一致） |
| `scripts/method_build.py` | 六节草稿、参数溯源、无来源数值守卫、复现清单、限制场景 |
| `resources/contract.json` | 输出字段定义与必需性 |
| `resources/checklist.md` | 四维关注点自检清单（区分机器可判定 / 需人工确认） |
| `resources/method_fields.json` | 必需字段、数值正则、source 形态、复现关键词、限制场景规则 |
| `examples/input.json` | 最小示例输入（非真实案例） |
| `examples/run.md` | 调用步骤与示意输出（明确标注为示例） |

## 二、安装与依赖
- Python 3.9+，仅用标准库，无网络、无模型下载。
- 安装到 `/skills/weekly-skill`（平台自动完成）后，从该目录根运行脚本。
- `GITHUB_URL.txt` 第一行为 <https://github.com/git-ztao/mrr-boer-store/tree/main/方法与实验章节写作>，第二行为 `SKILL.md`；未登录即可打开，目录内容与本包一致。

## 三、完整调用步骤
1. 从材料抽取事实卡，逐条写明 `source`（`config.yaml:12` 或 `log.txt:34` 形态）。**没有 source 的数值不要填进 facts**。
2. 形成 `steps[]`、`datasets[]`、`baselines[]` 与可选 `limits[]`；缺项留空，由脚本写入 `uncertainty`。
3. 执行骨架构建：
   ```bash
   python /skills/weekly-skill/scripts/method_build.py \
     --input /app/work/method_input.json --out /app/work/method.json
   ```
4. 将 `method.json` 字段并入 `result.json`，执行契约写出与自检：
   ```bash
   python /skills/weekly-skill/scripts/case_io.py \
     --case /input/case.json --out /app/output
   python /skills/weekly-skill/scripts/case_io.py \
     --case /input/case.json --out /app/output --check-only
   ```
5. 按 `resources/checklist.md` 逐条复核四维；把未通过项写入 `uncertainty` 并下调 `status`。

## 四、输入输出解释
- `chapter_sections`：六节草稿，含 `key/title/paragraphs/sources/needs_human_review/draft_only`；所有段落只由输入字段拼装。
- `parameter_table`：`name/value/unit/scope/source/traceable`，逐项可追溯。
- `traceability`：参数、步骤（及带 source 的数据集/对照）到 `source` 的映射；步骤无 source 时明确写 null。
- `unverifiable_values`：输入文本中出现但无合法 source 支撑的数值，含 `path` 与上下文 `excerpt`。**这是防编造守卫的核心输出**。
- `reproducibility_checklist`：代码版本 / 环境 / 命令 / 数据获取 / 种子五项，含命中证据。
- `limitations`：逐条失效场景；`concrete_failure_scenario=false` 时须人工补充触发条件。
- `items[]`：参数与步骤的带证据条目（claim / source_id / paragraph_id / location / quote / status）。
- `changes` 与 `change_records` 内容同步；`artifacts` 为实际写入的相对路径；`validation` 仅为本地检查结论，不是官方分数。
- `status` 仅取 `success` / `partial` / `blocked`；`success` 要求 `uncertainty` 为空，否则必须降级。

## 五、关键方法
1. **数值扫描**：递归遍历 `facts/steps/datasets/baselines/limits` 的文本叶子（跳过 `source`、`order` 等定位/结构键），用 `method_fields.json` 的正则抽数值。
2. **来源比对**：只有带 `file:line` 形态 `source` 的条目，其数值才进入“可支撑集合”；其余数值全部进入 `unverifiable_values`。
3. **草稿拼装**：固定模板 + 输入原文；缺字段写“（输入未提供）”并同步写 `uncertainty`，绝不代填。
4. **复现核对**：按关键词在 `facts[].name` 中命中代码/环境/命令/数据/种子，缺项写入 `uncertainty`。
5. **限制核对**：从 `limits[]` 的场景/条件字段逐字取值，检查是否含“当/若/超过/时”等具体触发标记。

## 六、适用范围与限制
- 适用：已有配置/日志/代码等可定位材料的章节起草与自检。
- 限制：不验证输入事实真实性；不补齐缺失参数；不代替作者判断复现是否充分。
- 不使用领域常识补造数值、版本、划分或实验结果。

## 七、失败处理
- 脚本非零退出：读 stderr 的 `ERROR:` 行，修正输入 JSON 后重试。
- `unverifiable_values` 非空：为对应数值补 `source`，或将其从输入中删除后重跑。
- `--check-only` 返回码 2：按 `issues` 列表补齐 `result.json` 字段后重跑。

## 八、自查方法
执行 `python scripts/case_io.py --check-only ...`，并逐条对照 `resources/checklist.md` 的四个关注点。

## 九、增益验证方法（对照说明，不虚构分数）

同一输入、同一模型与同一执行预算下，分别运行「基础 Agent」与「加载本 Skill 的 Agent」：

1. 基础 Agent 仅按 `task.md` 直接产出，不加载本 Skill。
2. 加载本 Skill 后按 `SKILL.md` 工作流产出，并运行 `scripts/` 中的确定性脚本自检。
3. 以本 Skill **机器可判定**的检查项做对照，重点看是否稳定减少以下失败：漏关键设置、为通顺补数值、无法复做、限制条件空泛。
   本 Skill 对应的判定字段：`unverifiable_values`、`traceability`、`reproducibility_checklist`。
4. 需人工判定的项单独列出，不以文字自述替代运行证据；不比较或宣称任何官方分数、基线分数。

增益结论应以同一案例多次重复的可核验记录为依据；本地自查只证明格式与可判定项，不代表平台评分。
