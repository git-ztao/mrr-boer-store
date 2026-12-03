# LaTeX 写作与编译 Skill — 使用与方法说明

## 一、交付内容
| 文件 | 作用 |
|-|-|
| `SKILL.md` | Skill 本体：用途、触发、输入输出、工作流、异常处理 |
| `scripts/case_io.py` | 输入发现、输出契约写出与 `result.json` 自检（逐字节复制统一实现） |
| `scripts/latex_check.py` | 核心检查：全文件扫描、引用/表格/数学/宏包/模板/BibTeX/编译日志解析 |
| `resources/contract.json` | 输出字段定义与必需性 |
| `resources/checklist.md` | 四维关注点自检清单 |
| `resources/latex_rules.json` | 常见错误模式、宏包依赖表、模板必填项样例、BibTeX 必填字段 |
| `examples/input.json` | 最小示例输入（非真实案例） |
| `examples/run.md` | 调用步骤与示意输出（明确标注为示例） |

## 二、安装与依赖
- 需要 Python 3.8+，仅用标准库，无需网络或模型。
- 无需安装 TeX 发行版即可做静态检查；**真实编译须由运行环境另行提供**。
- 可选：把自定义规则放到 `resources/latex_rules.json`，或用 `--rules <path>` 指定。

## 三、完整调用步骤
1. 将 Skill 安装到 `/skills/latex-writing-compilation`（平台自动完成）。
2. 运行时确认 `/input/case.json` 与 `task.md` 存在。
3. 把源码整理为归一输入（示例）：
   ```json
   {
     "case_id": "case-001",
     "engine": "pdflatex",
     "files": [{"path": "main.tex", "content": "\\documentclass{article} ..."}],
     "template": {"name": "conference", "required": ["\\title", "\\begin{abstract}"]},
     "build": {"command": "pdflatex -interaction=nonstopmode main.tex", "passes": 3}
   }
   ```
4. 执行检查：
   ```bash
   python /skills/latex-writing-compilation/scripts/latex_check.py \
     --input /app/work/input.json --out /app/work/latex_check.json
   ```
5. 若环境允许真实编译，按 `build.command` 与 `build.passes` 编译，把真实日志文本写入输入的 `compile_log` 后重跑第 4 步，并记录真实产物路径；若不允许，在 `uncertainty` 中如实说明。
6. 把检查字段合并入 `result.json`，并执行：
   ```bash
   python /skills/latex-writing-compilation/scripts/case_io.py \
     --case /input/case.json --out /app/output
   python /skills/latex-writing-compilation/scripts/case_io.py \
     --case /input/case.json --out /app/output --check-only
   ```
7. 按 `resources/checklist.md` 复核四维；不通过项写入 `uncertainty` 并下调 `status`。

## 四、输入输出解释
- `diagnostics[]`：每条含 `file/line/severity/code/root_cause/fix_suggestion`；`line=0` 表示全局检查（无法定位到单一行）。脚本扫描**全部**文件，不在首条错误处停止。
- `citations`：cite key → `true/false`，`true` 表示在 `.bib` 条目或 `\\bibitem` 中找到同名字段。
- `labels`：label → 被 `\\ref` 系列命令引用的次数（不含 `\\label` 自身）。
- `build_manifest`：仅记录输入真实给出的引擎/命令/轮次/字体/发行版，宏包名从源码 `\\usepackage` 提取，不虚构版本号。
- `compile_attempt`：有 `compile_log` 时解析 error/warning 并给出行号；否则 `not_attempted` 并说明原因。
- `verification.compile_verified`：仅当提供了编译日志且其中无 error 时为 `true`。
- `uncertainty`：所有无法判定项（未提供编译日志、版本信息、模板清单等）均落在此处。
- `status` 仅取 `success`/`partial`/`blocked`：`success` 时 `uncertainty` 必须为空，否则降级；`changes` 与 `change_records` 同步；`artifacts` 记录实际写入的相对路径；`validation` 是本地检查结论，不是官方分数；`items` 为带源码引文的证据条目。

## 五、关键方法
1. **交叉引用**：跨全部 `.tex` 收集 `\\label`，跨 `.bib` 与 `\\bibitem` 收集文献键，再逐条比对 `\\ref`/`\\cite` 系列命令。
2. **表格列数**：解析 `tabular` 列指定（`l/c/r/p{}/m{}/b{}/X/S`、`*{n}{...}`、`@{}`），按行累计未转义 `&` 与 `\\multicolumn` 跨度后比较。
3. **数学定界符**：逐文件跟踪 `\\[`/`\\]`、`$` 奇偶、`\\begin`/`\\end` 栈与花括号栈，错误定位到打开/失配行。
4. **宏包提示**：仅当源码使用了需要宏包的命令且未加载该宏包时给出 `warning`，不声称编译必然失败。
5. **编译日志**：识别 `!` 开头的错误行与 `LaTeX/Package/Class Warning`，从 `l.<n>` 或 `input line <n>` 提取行号。

## 六、适用范围与限制
- 适用：源码级静态检查、编译日志复核、模板与参考文献字段核对。
- 限制：不执行编译、不生成 PDF/PNG；静态检查不能替代真实编译；宏包版本与字体一致性需人工按环境确认。
- 不使用领域常识补造缺失源码、行号、版本号或编译状态。

## 七、失败处理
- 脚本非零退出：读 `stderr` 的 `ERROR:` 行，修正输入 JSON 后重试。
- `--check-only` 返回码 2：按 `issues` 列表补齐 `result.json` 字段后重跑。
- 若静态检查报 error，先按 `diagnostics` 逐条修复源码，再重新检查并提供编译日志。

## 八、自查方法
执行 `python scripts/case_io.py --check-only ...`，并逐条对照 `resources/checklist.md`。

## 九、增益验证方法（对照说明，不虚构分数）

同一输入、同一模型与同一执行预算下，分别运行「基础 Agent」与「加载本 Skill 的 Agent」：

1. 基础 Agent 仅按 `task.md` 直接产出，不加载本 Skill。
2. 加载本 Skill 后按 `SKILL.md` 工作流产出，并运行 `scripts/` 中的确定性脚本自检。
3. 以本 Skill **机器可判定**的检查项做对照，重点看是否稳定减少以下失败：停在首条报错、公式/表格/引用不合模板、交付不可编译片段、构建不可复现。
   本 Skill 对应的判定字段：`diagnostics` 的 file/line/root_cause 覆盖率、`build_manifest` 完整性。
4. 需人工判定的项单独列出，不以文字自述替代运行证据；不比较或宣称任何官方分数、基线分数。

增益结论应以同一案例多次重复的可核验记录为依据；本地自查只证明格式与可判定项，不代表平台评分。
