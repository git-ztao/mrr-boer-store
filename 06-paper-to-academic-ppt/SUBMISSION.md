# 提交说明：论文转学术 PPT（06-paper-to-academic-ppt）

## 好任务

论文是连续叙述，PPT 是页级离散表达，两者之间的转换不是"把段落切成行"，而是一次结构重写。现有 Agent 的典型失败是生成一份看起来像 PPT、却进不了真实科研流程的产物：摘要与正文按顺序贴进页面导致主线丢失；图表编号与正文引用错位；数值与单位在搬运中被改写；长句塞进窄文本框后溢出；模板的标题配色页脚被覆盖；备注缺失或只是重复页面文字。

本作品针对的正是这条"论文 → 可讲、可核验、可编辑 PPT"的链路。

## 好作品

- **核心方法**：以页级中间表示 `deck_ir.json` 表达"页角色 + 唯一主张 + 要点（各带来源）+ 图表引用 + 讲解备注"，先用脚本做四类机器检查，再生成可编辑文件：
  1. **图表引用可解析**：`evidence.ref` 必须存在于 `figures` 台账，直接拦下"引用了不存在的图"；
  2. **数值不改写**：要点中的每个数字必须在原文 `quote` 中出现，否则必须显式标 `derived`；
  3. **备注不复述页面**：备注与页面文字的字符相似度 > 0.85 判 error；
  4. **页数与时长匹配**：页数不得超过任务上限；按备注估算的讲述时长与设定时长明显不符时给 warning。
  另有主线完整性（缺问题/方法/结果/结论页）、图注缺失、重绘无数据来源等检查。
- **构建与导出**：python-pptx 可用时生成含备注与图片的 `presentation.pptx`；不可用时降级为 `presentation.md` + `presentation.html` 并在 `build_report.json` 写明原因，`result.json` 的 `status` 只能是 `partial`。导出用 soffice，缺失时如实记录并给出可复现命令。
- **迭代**：`diff` 子命令比较两个版本 IR，输出逐页增删改字段，配合 `change_log` 支持回退与版本比对。
- **输入输出**：输入 `case.json`/`task.md` 与论文；输出 `result.json`（含 `case_id` 与 `output_contract` 全部字段）、`presentation.pptx`/`presentation.md`、导出件与四份检查报告。

## 好效果

- 自测（示意论文 `examples/minimal_deck_ir.json`）：`deckkit.py all --profile paper` 通过，`errors=0`、`warnings=0`，5 页覆盖封面/问题/方法/结果/结论，估算讲述时长 3.08 分钟落在 5 分钟预算区间内。
- 制作过程中校验器真实拦下三类问题并已修复：① 封面与结论页备注过短（备注应讲过渡与补充，不复述页面）；② 引用原图但未给 `path`——因此在 IR 中增加 `substitute` 字段，要求明确写出替代方案而不是留空；③ 备注总字数不足导致估算时长低于设定 0.6 倍。这说明检查在起作用，而不是空跑。
- 相对基础 Agent 的预期增益点（正式对照由平台在固定案例上执行，本文档不编造分数）：
  - 引用不存在的图、数值被改写、备注照抄页面这三类高频错误在出图前被拦下；
  - 每页主张与来源可逐条核对，页级证据映射可直接审查；
  - 改一页只改 IR 一处并重跑，不会"改坏母版和后面所有页"；
  - 环境缺 python-pptx / soffice 时不伪造产物，而是给出降级交付与可复现命令。
- 未覆盖：无法从 PDF 提取的图片只能以编号+图注占位；多栏复杂版式需要模板提供对应版式。

## v2 增补（导出兜底与源保留式编辑）
- 导出链扩展为 cairosvg → inkscape → rsvg-convert → soffice → 无头浏览器，PNG 与 PDF 同时产出；PPT 侧为 soffice 转 PDF + pdftoppm/PyMuPDF 逐页 PNG 预览。
- 新增 `edit` 子命令：在既有 SVG / pptx 上做局部改写，未触及的图层、版式、母版与格式逐字节保留，并输出 before/after 的 `edit_report.json`。
- PPT 构建改为真正按模板版式与占位符写入（`build_report.json` 逐页记录版式与占位符），python-pptx 缺失时降级为可编辑的 `presentation.fodp`。

## P0 增补（增益证据 / 工具兜底 / 可复用资产）
- `result.json` 新增 `gain_evidence`：用可核对数字说明本 Skill 拦下了哪些错误、修了哪些溢出/错配、来源覆盖率是多少。
- 脚本导出不可用时，必须改用 `office-renderer` / `browser-automation` / `pdf-render-tool` 生成真实 PNG/PDF/逐页预览并落盘，禁止直接写 `unavailable` 收工。
- 新增 `assets/`：色板与图元库（绘图题）或主题与版式映射（PPT 题），脚本在 IR 未指定样式时自动读取，跨题可整套复用。
- **输出契约对齐**：`result.json` 根字段按平台 `output_contract` 输出（`case_id, status, editable_source, export_artifact, content_map, compliance_checks, exceptions`），并附 `gain_evidence`、`change_log`；导出后必须做像素自检并记录。
