# 学术语言润色 Skill — 使用与方法说明

## 一、交付内容
| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 本体：用途、触发、输入输出、工作流、异常处理 |
| `scripts/case_io.py` | 输入发现、输出契约写出与 `result.json` 自检 |
| `scripts/polish_apply.py` | 核心脚本：逐处定位替换、五类一致性校验、修改留痕、不确定性归集 |
| `resources/contract.json` | 输出字段定义与必需性 |
| `resources/checklist.md` | 四维关注点自检清单（机器可判定 / 需人工确认） |
| `resources/change_types.json` | 修改类型标签与语义保持白名单 |
| `examples/input.json` | 最小示例输入（非真实案例） |
| `examples/run.md` | 调用步骤与示意输出（明确标注为示例） |

## 二、安装与依赖
- 需要 Python 3.9+，仅用标准库；无需网络、无需模型。
- `scripts/case_io.py` 从参考实现逐字节复制，核心函数未改动。
- 可选 `--config resources/change_types.json` 覆盖修改类型标签与保留项白名单；不提供时使用内置默认值。
- `GITHUB_URL.txt` 第一行为 <https://github.com/git-ztao/mrr-boer-store/tree/main/学术语言润色>，第二行为 `SKILL.md`；未登录即可打开，目录内容与本包一致。

## 三、完整调用步骤
1. 平台将 Skill 安装到 `/skills/weekly-skill`。
2. 确认 `/input/case.json` 与 `task.md` 存在，读取 `text`、`edits`、可选 `style` 与 `glossary`。
3. 归一化为 `/app/work/polish_input.json`：
   ```json
   {"text":"完整文本","edits":[{"id":"e1","original":"...","revised":"...","type":"grammar","reason":"..."}],
    "style":"journal","glossary":{"非规范写法":"规范术语"}}
   ```
4. 执行润色脚本：
   ```bash
   python /skills/weekly-skill/scripts/polish_apply.py \
     --input /app/work/polish_input.json --out /app/work/polished.json
   ```
5. 将 `polished.json` 合并入 `result.json`，并执行：
   ```bash
   python /skills/weekly-skill/scripts/case_io.py --case /input/case.json --out /app/output
   python /skills/weekly-skill/scripts/case_io.py --case /input/case.json --out /app/output --check-only
   ```
6. 按 `resources/checklist.md` 复核四维；机器项看 `verification`，人工项写入 `uncertainty` 并下调 `status`。

## 四、输入输出解释
- `polished_text`：按 `edits` 顺序逐处应用后的完整文本；定位失败或多重匹配处保持原文并记录在 `uncertainty`。
- `changes[].position`：替换时在**工作文本**中的字符区间 `[start,end)`，`offset_basis` 说明基准，`step` 为应用序号；`occurrences_in_input_text` 记录该 `original` 在初始文本中的命中数，便于回查。
- `verification`：数字、单位、引用编号、图表指向、否定词与限定词强度五类的改前/改后 token 计数与一致性，全部机器可判定。
- `uncertainty`：定位失败、多重匹配、校验不一致、语义等价与语域匹配等无法自动判定的项，均需人工确认。

## 五、关键方法
1. **定位替换**：每项 `original` 在当前工作文本中必须唯一命中才替换；0 次或 ≥2 次都进入 `uncertainty`，不猜测。
2. **语义保持校验**：用确定性正则抽取五类“不可变标记”的多重集合，改前改后逐一比对；任何差异都报警而非解释掉。
3. **术语统一**：若提供 `glossary`，检查非规范写法在改后文本中是否归零；残留即 `terminology_consistency=false`。
4. **留痕完整**：`changes` 每条必带 original/revised/type/reason/位置，机器校验字段完整性。

## 六、适用范围与限制
- 适用：已有明确修改清单的学术文本润色、改写前后一致性核查。
- 限制：中文数字与复杂语序的语义等价无法完全机器判定；`style` 只作提示，不替用户做风格裁决；`glossary` 只检查给出的映射，不自动发现术语。
- 不使用领域常识补造修改、不虚构校验结果、不把人工项写成已确认。

## 七、失败处理
- 脚本非零退出：读 stderr 的 `ERROR:` 行，修正输入 JSON 后重试。
- `--check-only` 返回码 2：按 `issues` 补齐契约字段后重跑。
- `verification` 任一 `consistent=false`：回到文本与 edits 修正后重跑，或在 `uncertainty` 保留并下调 `status`。

## 八、自查方法
执行 `python scripts/case_io.py --check-only ...`，并逐条对照 `resources/checklist.md`。

## 九、增益验证方法（对照说明，不虚构分数）

同一输入、同一模型与同一执行预算下，分别运行「基础 Agent」与「加载本 Skill 的 Agent」：

1. 基础 Agent 仅按 `task.md` 直接产出，不加载本 Skill。
2. 加载本 Skill 后按 `SKILL.md` 工作流产出，并运行 `scripts/` 中的确定性脚本自检。
3. 以本 Skill **机器可判定**的检查项做对照，重点看是否稳定减少以下失败：语法未改净、语域不像学术文本、偷改数字/单位/引用/限定强度、修改无理由。
   本 Skill 对应的判定字段：`verification` 的五类语义不变量与 `change_records_complete`。
4. 需人工判定的项单独列出，不以文字自述替代运行证据；不比较或宣称任何官方分数、基线分数。

增益结论应以同一案例多次重复的可核验记录为依据；本地自查只证明格式与可判定项，不代表平台评分。
