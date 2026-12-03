# Nanopublication Skill — 使用与方法说明

## 一、交付内容
| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 本体：用途、触发、输入输出、工作流、异常处理 |
| `scripts/case_io.py` | 输入发现、输出契约写出与 `result.json` 自检（与参考实现逐字节一致） |
| `scripts/nanopub_build.py` | 核心处理：断言拆分、证据绑定、nanopub 组装、质量检查 |
| `resources/contract.json` | 输出字段定义与必需性 |
| `resources/checklist.md` | 四维关注点自检清单 |
| `resources/nanopub_schema.json` | 字段定义、关系类型白名单、标识符规范、质量判据阈值 |
| `examples/input.json` | 最小示例输入（非真实案例） |
| `examples/run.md` | 调用步骤与示意输出（明确标注为示例） |
| `GITHUB_URL.txt` | 本仓库对应赛题目录的公开链接（第一行），第二行为 `SKILL.md` |

## 二、安装与依赖
- Python 3.9+，仅用标准库（无第三方依赖、无网络、无模型下载）。
- `--input` 接受 JSON 文件路径或 JSON 字符串；`--out` 为输出 JSON 路径；`--schema` 可覆盖领域资源路径。
- 失败时 stderr 输出 `ERROR: ...` 并返回非零退出码；成功返回 0。

## 三、完整调用步骤
1. 平台将 Skill 安装到 `/skills/weekly-skill`（自动完成）。
2. 运行时确认 `/input/case.json` 与 `task.md` 存在。
3.  Agent 按 `SKILL.md` 工作流整理 `/app/work/input.json`：
   ```json
   {"paper":{"title":"...","authors":["..."],"year":2024,"version":"v1","doi":"10.x/y"},
    "conclusion":"在条件 A 下，方法 M 使指标 I 提高 12%。",
    "evidence":[{"text":"方法 M 使指标 I 提高 12%","locator":"p3-para2"}]}
   ```
4. 执行：
   ```bash
   python /skills/weekly-skill/scripts/nanopub_build.py \
     --input /app/work/input.json --out /app/work/nanopubs.json
   ```
5. 把输出字段合并进 `result.json`，并执行：
   ```bash
   python /skills/weekly-skill/scripts/case_io.py \
     --case /input/case.json --out /app/output
   python /skills/weekly-skill/scripts/case_io.py \
     --case /input/case.json --out /app/output --check-only
   ```
6. 按 `resources/checklist.md` 复核四维；不通过项写入 `uncertainty` 并下调 `status`。

## 四、输入输出解释
- `assertions[].subject/predicate/object` 均为输入文本的**字面片段**；关系类型必须命中 `nanopub_schema.json` 白名单，否则 `predicate=null` 并进入 `uncertainty`。
- `conditions` 保留“如果/当/在…下/under/when”等条件；`scope.limiting_terms` 保留“显著/all”等限定词，同时触发“断言过宽”检查。
- `evidence_bindings[].snippet` 是证据文本的连续子串（最小覆盖窗口）；`kind=direct` 表示关系触发词在证据中逐字出现，`kind=indirect` 表示仅覆盖主体/客体，`kind=none` 表示未找到支撑。
- `nanopubs[].identifiers.local_nanopub_id` 为本地派生标识符，不冒充外部注册 DOI/URI。
- `quality_check` 五类判据均给出 `reproducible_rule`，可逐条复现。

## 五、关键方法
1. **拆分**：先按句末标点与英文句点分句，再按“并且/然而/and/while”等连接词切分；连接词记入 `scope.discourse_marker`。
2. **关系识别**：从白名单触发词中取最长匹配；多个关系类型命中时记歧义到 `uncertainty`，不擅自选边。
3. **证据绑定**：以关系触发词、主体/客体字面片段、中英文关键片段的重叠数计分，取最高分证据；最小窗口覆盖所有命中片段。
4. **直接/间接**：关系触发词在证据片段中逐字出现判为直接证据，否则判为间接推论。
5. **质量检查**：五类判据全部可复现，失败项同时写入 `uncertainty`。

## 六、适用范围与限制
- 适用：已有结论文本与独立证据片段，需要原子化、锚定与追溯的场景。
- 限制：不做语义推理补全；证据与结论用不同表述时只能得到间接绑定；上游断言优先于自动拆分。
- 不使用领域常识补造缺失内容；不输出虚构的 DOI、哈希或科学结论。

## 七、失败处理
- 脚本非零退出：读 stderr 的 `ERROR:` 行，修正输入 JSON 后重试。
- `--check-only` 返回码 2：按 `issues` 列表补齐字段后重跑。
- `kind=none` 或 `predicate=null`：人工补充原文证据或确认关系类型，不得直接标为 success。

## 八、自查方法
执行 `python scripts/case_io.py --check-only ...`，并逐条对照 `resources/checklist.md`。

## 九、增益验证方法（对照说明，不虚构分数）

同一输入、同一模型与同一执行预算下，分别运行「基础 Agent」与「加载本 Skill 的 Agent」：

1. 基础 Agent 仅按 `task.md` 直接产出，不加载本 Skill。
2. 加载本 Skill 后按 `SKILL.md` 工作流产出，并运行 `scripts/` 中的确定性脚本自检。
3. 以本 Skill **机器可判定**的检查项做对照，重点看是否稳定减少以下失败：整段塞进一个断言、证据不支撑断言、来源链路断裂、导出不可机读。
   本 Skill 对应的判定字段：`quality_check` 的断言原子性、证据支撑、来源完整性判据。
4. 需人工判定的项单独列出，不以文字自述替代运行证据；不比较或宣称任何官方分数、基线分数。

增益结论应以同一案例多次重复的可核验记录为依据；本地自查只证明格式与可判定项，不代表平台评分。
