# Submission statement

## 好任务

论文转学术 PPT 的真实难点不是把段落切到页面里，而是在固定听众、时长、页数、母版和起始演示文稿约束下重组论文主线，同时让每页主张、图表和引用都能回到论文具体位置。该 Skill 聚焦“可讲、可核验、可编辑”的转换，保留论文自有结果与他人工作、实验数据与示意图、主结论与限制之间的区别，解决图表错引、单位失真、备注重复、模板破坏、渲染工具缺失和导出崩版等高频问题。

## 好作品：已实现的运行时

**官方运行时快速路径。** `SKILL.md` 顶部新增 6 步“官方运行时快速路径”：检查实际 case/task/paper/模板/起始 deck/output_contract → 提前 `contract_guard.py scaffold` 诚实 partial 并快照输入 → 用实际模板/起始 deck 做最小真实可编辑 PPTX 并保留证据/备注/对象 → 用 `render_workflow.py export` 或实际可用的 `office-renderer`/`pdf-render-tool`/`browser-automation` 渲染真实 PDF/PNG → 查看真实预览并写绑定哈希的逐页观察 → 按原契约完成 `result.json`、复制产物到 `/app/output` 并停止。作者测试明确标注为维护用、官方 case 执行时非必需；`validate_deck.py`、`audit_pptx.py`、`run_observer.py` 等降为可选增强，若会阻塞有效交付则如实记录未解决项后继续交付。

运行时读取实际 `/input/case.json`、`task.md`、论文材料、真实模板及起始 deck，在 `/app/work` 建立带来源定位的页级规格，再输出到 `/app/output`。`contract_guard.py scaffold` 修复了当原始 `output_contract` 自身声明 `status`/`sources`/`uncertainty`/`change_records`/`artifacts`/`limitations` 时把标准字段留成 `null` 导致 partial 无法通过的问题，并按契约声明的非数组类型兼容；`artifacts` 同时支持 `{path, sha256}` 对象和纯路径字符串列表。`run_observer.py` 继续真实记录墙钟时间、退出码、调用方观察到的请求数和产物 SHA-256，并在 900 秒预算或 64 请求上限将超时拒绝启动下一步；平台记录仍是权威来源。

`text_layout.py`、`build_deck.py`、规格校验和 PPTX 审计均保留并加强。构建器使用实际 layout、原生可编辑文字/图片/备注、比例包含、图片替代文字和显式文本适配；起始 deck 适配不擅自重排或删页，重复构建只替换受管证据对象。此次新增模板自带示例页的显式删除（`--remove-template-slides --template-slide-reason`，必须人工检查后给出理由并写入构建报告）；全幅背景图或纯图片起始页不再被误判为内容碰撞，使构建器可在原图上叠加原生可编辑标题/正文/引用而不丢弃原图。验证器继续检查来源文件存在性与 SHA-256，适配报告同时保留 `slide` 和 `plan_slide`。

`render_workflow.py` 支持 LibreOffice/`soffice` 的 PATH 与常见系统安装路径发现，`pdftoppm` 缺失时自动改用实际安装的 PyMuPDF 栅格化；PDF 页数依次使用 `pdfinfo`、`pypdf`、PyMuPDF。若官方运行时没有 LibreOffice，可用环境实际提供的 `office-renderer` 将真实 PPTX 渲染为 PDF/PNG、用 `pdf-render-tool` 将真实 PDF 转为逐页 PNG，再用 `render_workflow.py verify` 对真实产物做页数、签名、PNG CRC/尺寸、哈希和逐页检查绑定校验。`verify` 新增 `--allow-missing-pdf` 仅用于确实无法获得 PDF 的兜底，会在报告中写入 `pdf_status` 和 warning，必须作为限制如实披露，不冒充完整 PDF 导出。未解决 `issues` 仍会失败。`check_result.py` 与 `contract_guard.py` 对齐：支持内嵌 JSON 字符串契约、列表值映射、`required` 字段、partial 中的 null 字段与兼容 `id` 的 case 标识。

`examples/make_synthetic.py` 可在运行时生成合成论文、位图、零页模板、带原生备注的起始 deck、规格和 build/edit/adapt 计划，不在 Skill 中存放二进制夹具。所有科学样式数值均明确为任意接口数据，不是官方案例或答案。

## 实测记录与限制

- 2026-12-15 本机环境：Python 3.14.3、`python-pptx 1.0.2`、Pillow 12.2.0、pypdf 6.21.1、PyMuPDF（fitz）已安装；未安装任何依赖。
- 最终执行 `python -m unittest discover -s tests -p "test_*.py" -v`：**45/45 通过**，unittest 报告 2.333 秒；并行 PowerShell 外层实测 2.772 秒。覆盖真实可编辑 PPTX、模板示例页显式删除、纯图片起始 deck 叠加可编辑文字、起始页对象保留与输出页证据位置、来源哈希、CJK/溢出/碰撞失败、契约声明标准字段的 scaffold、字符串制品路径、PyMuPDF 栅格化、PDF 缺失严格/放行行为、内嵌 JSON 契约、严格 JSON、双位数 PNG 排序、CRC 损坏、陈旧/缺失/无效检查记录、缺失渲染器、进程退出码及匹配/不匹配比较。
- 本机未发现 `soffice` 或 `libreoffice`，因此**没有观察到原生 PPTX→PDF 导出，也没有完成真实渲染视觉检查**。PyMuPDF 栅格化仅对测试合成 PDF 做了协议验证；测试中的 PDF/PNG 由 Pillow 或 PyMuPDF 生成/转换，仅用于验证文件/页数/哈希/检查记录协议，绝不作为原生 PPTX 导出或视觉质量证据。官方运行时若提供 `office-renderer`/`pdf-render-tool`，需按快速路径实际渲染并逐页查看。
- 文本适配是保守估计，不证明实际字体替换、字形或渲染效果；结构审计不证明科学正确性、演讲效果或引用语义。复杂原生对象仍可能需要 Office 兼容编辑器。缺失渲染器时应保留 editable partial 和日志，而非宣称 complete。
- 资源计数：20 个 UTF-8 文件，合计 237,397 字节，单文件最大 28,469 字节；无符号链接；frontmatter 仅 `name`/`description`；GITHUB 文件未改动。

## 好效果与公开评分维度

实现对应公开维度的可核验证据：实际效果 40（证据链、可编辑 deck、真实导出/逐页检查接口与外部渲染兜底）、使用增益 25（提前 partial、预算/耗时/哈希观察及同上下文差值、快速路径减少无效审计）、创新 15（原子证据映射、物理输出页适配、哈希绑定检查、纯图片页原生叠加）、可靠性 10（事务性失败、严格输入、契约变体兼容、成功/失败合成测试）、生态 10（标准库工具、已安装 `python-pptx`/LibreOffice/Poppler/pypdf/PyMuPDF 工作流），有效 GitHub 奖励 5 由平台核验。这里只说明机制对应关系，**未运行官方案例或基线 Agent，未观察到质量/效率增益，不声称任何官方分数或奖励分数**；正式结论必须由平台按三个案例、每例三次重复的协议，在相同论文、模板、软件版本和页数约束下真实对照产生。
