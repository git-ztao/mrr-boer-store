# 文献知识图谱构建 Skill — 使用与方法说明

## 一、交付内容
| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 本体：用途、输入修订、输入输出、工作流、异常处理 |
| `scripts/case_io.py` | 输入发现、输出契约写出与 `result.json` 自检（与参考实现逐字节一致） |
| `scripts/kg_build.py` | 核心处理：论文校验、实体对齐、关系抽取、图谱查询、增量更新记录 |
| `resources/contract.json` | 输出字段定义与必需性 |
| `resources/checklist.md` | 四维关注点自检清单 |
| `resources/graph_schema.json` | 六类实体、五类关系、证据强度、查询模板与输入合法性规则 |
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
3. 按 `SKILL.md` 的“本题特有输入修订”整理两篇独立论文的文本标注，生成 `/app/work/kg_input.json`：
   ```json
   {"papers":[{"paper_id":"primary","doi":"10.1/a","title":"...","authors":["..."],"source_hash":"...","license":"CC-BY"},
              {"paper_id":"secondary","doi":"10.2/b","title":"...","authors":["..."],"source_hash":"...","license":"CC BY"}],
    "doi":"10.1/a","title":"...","authors":["..."],
    "entities":[{"surface":"...","type":"method","jats_id":"p3","quote":"...","paper_id":"primary","locator":"p3"}],
    "relations":[{"source":"...","target":"...","type":"uses","direction":"method->material","condition":[],"evidence":[{"text":"...","jats_id":"p4","kind":"direct"}],"paper_id":"primary"}],
    "queries":[{"id":"Q1","template":"neighbors","params":{"node":"..."}}]}
   ```
4. 执行：
   ```bash
   python /skills/weekly-skill/scripts/kg_build.py \
     --input /app/work/kg_input.json --out /app/work/kg.json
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
- `papers` 必须是两篇独立论文；DOI/title/`source_hash` 重复会直接报错，防止把同篇 JSON 与 Markdown 当作两篇。
- 根 `doi`/`title`/`authors` 只绑定到 `primary`；脚本检测是否误套到 `secondary`。
- `nodes[].canonical_id` 由 `paper_id + type + 规范表面` 的 sha256 派生；`aliases` 与 `merge_evidence` 记录合并依据。
- `edges[].evidence_strength` ∈ {direct, indirect, weak, undecidable}；`co_occurs_with` 恒为 `weak` 且 `non_evidential=true`。
- `alignments[].action` ∈ {merge, not_merged}；跨篇同名冲突绝不合并。
- `query_results[]` 每条含 `result_subgraph`、`evidence`、`undecidable`；至少 3 条真实查询。

## 五、关键方法
1. **论文校验**：两篇独立性、manifest 交叉核对、根元数据归属、许可证白名单。
2. **位置规范**：优先 `jats_id`；页码形式的位置标记 `page_invalid` 并写入 `uncertainty`，不伪造 PDF 页码。
3. **实体对齐**：同篇内规范表面相等或显式 `alias_of` 才合并；跨篇同名一律分离；形似但无依据记 `undecidable`。
4. **关系抽取**：五类白名单 + 方向约定 + 证据强度；综述转述/推测降级，跨篇关系须覆盖两篇。
5. **图谱查询**：实现 neighbors/path/support_chain/cross_paper_compare/subgraph_by_type 五种模板，输出子图、证据与不可判定项。

## 六、适用范围与限制
- 适用：已标注实体/关系/查询的两篇论文文本，需要可回查图谱与子图查询的场景。
- 限制：不验证论文“真实性”的具体实验事实（需人工）；不从线性化公式或底层数据推断数值；增量更新不自动合并。
- 不使用领域常识补造实体、关系或元数据；不确定项写入 `uncertainty`。

## 七、失败处理
- 脚本非零退出：读 stderr 的 `ERROR:` 行，修正输入 JSON 后重试。
- `--check-only` 返回码 2：按 `issues` 列表补齐字段后重跑。
- `locator_kind=page_invalid` 或 `undecidable` 较多：按 JATS 段落 ID 补齐证据后重跑。

## 八、自查方法
执行 `python scripts/case_io.py --check-only ...`，并逐条对照 `resources/checklist.md`。

## 九、增益验证方法（对照说明，不虚构分数）

同一输入、同一模型与同一执行预算下，分别运行「基础 Agent」与「加载本 Skill 的 Agent」：

1. 基础 Agent 仅按 `task.md` 直接产出，不加载本 Skill。
2. 加载本 Skill 后按 `SKILL.md` 工作流产出，并运行 `scripts/` 中的确定性脚本自检。
3. 以本 Skill **机器可判定**的检查项做对照，重点看是否稳定减少以下失败：凭常识补实体、把共现当关系、别名误并/重复、节点边无法回查。
   本 Skill 对应的判定字段：`query_results` 的证据覆盖与 `undecidable` 标注、别名合并依据。
4. 需人工判定的项单独列出，不以文字自述替代运行证据；不比较或宣称任何官方分数、基线分数。

增益结论应以同一案例多次重复的可核验记录为依据；本地自查只证明格式与可判定项，不代表平台评分。
