# 参考文献与引用管理 Skill — 使用与方法说明

## 一、交付内容
| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 本体：用途、触发、输入输出、工作流、异常处理 |
| `scripts/case_io.py` | 输入发现、输出契约写出与 `result.json` 自检 |
| `scripts/citation_manage.py` | 核心脚本：可解释去重、编号同步、格式渲染、一致性核验 |
| `resources/contract.json` | 输出字段定义与必需性 |
| `resources/checklist.md` | 四维关注点自检清单（机器可判定 / 需人工确认） |
| `resources/dedup_rules.json` | 三级去重判据优先级、禁止项、编号与渲染规则 |
| `examples/input.json` | 最小示例输入（非真实案例） |
| `examples/run.md` | 调用步骤与示意输出（明确标注为示例） |

## 二、安装与依赖
- 需要 Python 3.9+，仅用标准库；无需网络、无需模型。
- `scripts/case_io.py` 从参考实现逐字节复制，核心函数未改动。
- 可选 `--config resources/dedup_rules.json` 覆盖去重优先级与格式规则；不提供时使用内置默认值。
- 不连接任何文献数据库；本 Skill **不核验** DOI 是否真实存在，只做输入内部一致性检查。
- `GITHUB_URL.txt` 第一行为 <https://github.com/git-ztao/mrr-boer-store/tree/main/参考文献与引用管理>，第二行为 `SKILL.md`；未登录即可打开，目录内容与本包一致。

## 三、完整调用步骤
1. 平台将 Skill 安装到 `/skills/weekly-skill`。
2. 读取 `/input/case.json` 与 `task.md`，取得文献数组与正文引用标记。
3. 归一化为 `/app/work/citation_input.json`：
   ```json
   {"references":[{"id":"r1","authors":["Smith J"],"title":"...","year":2020,
     "venue":"...","doi":"10.1000/x","type":"journal"}],
    "citations":[{"mark":"[1]","context":"..."}],
    "style":"gbt7714-2015"}
   ```
4. 执行管理脚本：
   ```bash
   python /skills/weekly-skill/scripts/citation_manage.py \
     --input /app/work/citation_input.json --out /app/work/citation_result.json
   ```
5. 将 `citation_result.json` 合并入 `result.json`，并执行：
   ```bash
   python /skills/weekly-skill/scripts/case_io.py --case /input/case.json --out /app/output
   python /skills/weekly-skill/scripts/case_io.py --case /input/case.json --out /app/output --check-only
   ```
6. 按 `resources/checklist.md` 复核四维；互译与主题匹配写入 `uncertainty` 并下调 `status`。

## 四、输入输出解释
- `references`：归一化条目；`canonical_id` 为合并后代表条目的原 id，`merge_basis` 列出合并依据，`merged_ids` 列出被并入的原 id。
- `citation_map`：旧编号字符串 → 新编号字符串；`body_marks`：按正文顺序重排后的新标记与逐条保留的 `context`。
- `bibliography`：按 `style` 渲染的整段字符串；缺字段用显式“缺失”标记，不编造。
- `verification`：无孤儿引用、编号连续、DOI 唯一、字段完整性，均为机器可判定。
- `dedup_log`：每组归并的依据、入选理由与字段冲突；`uncertainty`：互译、真实性、主题匹配等人工项。

## 五、关键方法
1. **三级去重**：DOI 完全相同（先去除 https://doi.org/ 前缀、大小写与空白差异）> 标题归一+年份+首作者相同 > 题名互译（显式映射或中英题名成对）+`preprint_of` 指向。仅凭同名作者绝不合并。
2. **代表条目选择**：优先正式发表版本（非 preprint）→ DOI 非空 → 字段更完整 → 输入顺序靠前者；字段冲突写入 `conflicts`。
3. **编号同步**：按 `citations` 中首次出现顺序分配 1..N；未被引用条目追加在末尾以保持连续，并写入 `uncertainty`。
4. **格式渲染**：`gbt7714-2015` 为顺序编码制数字标记；`apa7` 为作者—年份制，用 `(作者, 年份)` 作为新标记。

## 六、适用范围与限制
- 适用：引用插入后的编号重排、重复条目归并、常见格式导出、输入内部一致性核验。
- 限制：不联网核验 DOI 真伪；不判断论断是否真由该文献支撑；不自动发现未给出的题名互译关系；中文作者姓名切分需人工复核。
- 不虚构字段、不伪造核验状态、不把人工项写成已确认。

## 七、失败处理
- 脚本非零退出：读 stderr 的 `ERROR:` 行，修正输入 JSON 后重试。
- `--check-only` 返回码 2：按 `issues` 补齐契约字段后重跑。
- 出现孤儿引用或字段缺失：按 `uncertainty` 提示补数据后重跑，不得手工编造后写 `status: success`。

## 八、自查方法
执行 `python scripts/case_io.py --check-only ...`，并逐条对照 `resources/checklist.md`。

## 九、增益验证方法（对照说明，不虚构分数）

同一输入、同一模型与同一执行预算下，分别运行「基础 Agent」与「加载本 Skill 的 Agent」：

1. 基础 Agent 仅按 `task.md` 直接产出，不加载本 Skill。
2. 加载本 Skill 后按 `SKILL.md` 工作流产出，并运行 `scripts/` 中的确定性脚本自检。
3. 以本 Skill **机器可判定**的检查项做对照，重点看是否稳定减少以下失败：引用挂错位置、编号不连续、重复条目未合并、元数据或论断不匹配。
   本 Skill 对应的判定字段：`verification` 的孤儿引用、编号连续性、DOI 唯一性与去重依据。
4. 需人工判定的项单独列出，不以文字自述替代运行证据；不比较或宣称任何官方分数、基线分数。

增益结论应以同一案例多次重复的可核验记录为依据；本地自查只证明格式与可判定项，不代表平台评分。
