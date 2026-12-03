# 文献翻译 Skill — 使用与方法说明

## 一、交付内容
| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 本体：用途、触发、输入输出、工作流、异常处理 |
| `scripts/case_io.py` | 输入发现、输出契约写出与 `result.json` 自检（与参考实现逐字节一致） |
| `scripts/translation_align.py` | 段落双语对齐、术语执行核验、候选术语骨架抽取（双模式） |
| `resources/contract.json` | 输出字段定义与必需性 |
| `resources/checklist.md` | 四维关注点自检清单 |
| `resources/translation_rules.json` | 数字/单位/引文/公式/否定/限定识别规则与术语抽取规则 |
| `examples/input.json` | 最小示例输入（非真实案例） |
| `examples/run.md` | 调用步骤与示意输出（明确标注为示例） |

脚本只有 1 个专用文件，`--mode` 提供两种能力：`align`（默认，有 `segments` 时自动启用）与 `glossary`（只有 `text` 时自动启用）。

## 二、安装与依赖
- 需要 Python 3.9+，仅用标准库；无需网络、无需下载模型。
- 平台将 Skill 安装到 `/skills/weekly-skill`；运行时读写 `/input`、`/app/work`、`/app/output`。

## 三、完整调用步骤
1. 确认 `/input/case.json` 与 `task.md` 存在，读取 `case_id` 与 `output_contract`。
2. 若需先建术语表，提供 `{"text": "..."}` 并运行：
   ```bash
   python /skills/weekly-skill/scripts/translation_align.py --mode glossary \
     --input /app/work/source.json --out /app/work/glossary.json
   ```
   将 `glossary_execution.candidate_skeleton[].translation` 由人工填写并确认，作为后续 `glossary` 输入。
3. 提供 `{"segments":[{"id":"s1","role":"title","source":"...","translation":"..."}],"glossary":{...},"text":"..."}` 并运行：
   ```bash
   python /skills/weekly-skill/scripts/translation_align.py \
     --input /app/work/input.json --out /app/work/aligned.json
   ```
4. 将 `aligned.json` 合并入 `result.json`，再执行：
   ```bash
   python /skills/weekly-skill/scripts/case_io.py --case /input/case.json --out /app/output
   python /skills/weekly-skill/scripts/case_io.py --case /input/case.json --out /app/output --check-only
   ```
5. 按 `resources/checklist.md` 复核四维；不通过项写入 `uncertainty` 并下调 `status`。

## 四、输入输出解释
- `bilingual[]`：每段含 `id/role/page/source/translation/source_quote/source_sha256/translation_sha256/checks`，可逐段回查。
- `checks`：数字、单位、引文标记、公式编号、否定、限定、术语执行的机器可判定结果；输出双方取值便于人工复核。
- `glossary_execution.terms[].status`：`consistent` / `inconsistent` / `not_applicable`；`not_applicable` 不表示通过。
- `verification.machine_decidable` 与 `verification.needs_human` 分开列出，避免把词形检查冒充语义核验。
- `uncertainty`：所有无法判断、跨语言词形无法对应、缺译文、段号异常项均在此列出；非空时 `status` 必须降级为 `partial` 或 `blocked`。
- `status` 仅取 `success`/`partial`/`blocked`；`change_records` 与 `changes` 同步；`artifacts` 仅列真实写入 `/app/output` 的路径；`items` 为带证据条目；`validation` 是本地检查结论，不是官方分数。

## 五、关键方法
1. **术语执行**：仅使用用户锁定术语表；术语在源文出现而译文缺约定译名即记为不一致，写入 `uncertainty`。
2. **数字与单位**：数字按归一化字符串计数比对；单位按白名单识别英/中文单位，缺失即提示，不擅自换算。
3. **引文与公式号**：分别用方括号/年份与 `(1)`/`Eq.(1)`/`公式(1)` 模式提取并比对计数。
4. **否定与限定**：跨语言只比“是否出现”，保留词形清单供人工回查，不把差异判为确定错误。
5. **术语骨架**：抽取括号缩写、全大写缩写、标题式词组、引号术语、重复 n-gram；译名字段恒为空。

## 六、适用范围与限制
- 适用：段落级中英互译、术语一致的批量核验、术语表冷启动。
- 限制：不做机器翻译；不评价译文质量；指代与因果让步需人工确认；`text` 缺失时段落完整性只能靠段号连续性作弱检查。
- 不使用领域常识补造译名，不输出虚构的引文/公式/哈希或完成状态。

## 七、失败处理
- 脚本非零退出：读 stderr 的 `ERROR:` 行，修正输入 JSON 后重试。
- `--check-only` 返回码 2：按 `issues` 列表补齐字段后重跑。
- `uncertainty` 非空属诚实标注，不是脚本失败；需由人工复核后再决定是否升级 `status`。

## 八、自查方法
执行 `python scripts/case_io.py --check-only ...`，并逐条对照 `resources/checklist.md`。

## 九、增益验证方法（对照说明，不虚构分数）

同一输入、同一模型与同一执行预算下，分别运行「基础 Agent」与「加载本 Skill 的 Agent」：

1. 基础 Agent 仅按 `task.md` 直接产出，不加载本 Skill。
2. 加载本 Skill 后按 `SKILL.md` 工作流产出，并运行 `scripts/` 中的确定性脚本自检。
3. 以本 Skill **机器可判定**的检查项做对照，重点看是否稳定减少以下失败：术语漂移、漏段重复、数字/单位/引文标记/否定范围失真、译文无法回指原文。
   本 Skill 对应的判定字段：`verification.machine_decidable` 中的数字/单位/引文/否定/段号一致性。
4. 需人工判定的项单独列出，不以文字自述替代运行证据；不比较或宣称任何官方分数、基线分数。

增益结论应以同一案例多次重复的可核验记录为依据；本地自查只证明格式与可判定项，不代表平台评分。
