# 提交说明：学术 PPT 生成与编辑（07-academic-ppt-create-edit）

## 好任务

学术演示稿很少一次成稿：先是组会版，再是评审版、跨学科版、英文版；中间还会插入图表、重绘图、压缩页数。现有 Agent 在这类"多轮编辑"上的失败很具体：压缩时把数值或结论强度改掉；扩写时补进材料里没有的内容；重绘图表却说不清数据来源；改一页牵连到模板母版和其他页；改坏之后没有版本可回退，也无法逐页说清"这一轮改了什么、为什么"。

本作品针对的正是"生成 + 多轮编辑 + 可回退"这条链路。

## 好作品

- **核心方法**：编辑不改源文件，改的是页级中间表示 `deck_ir.json`；每轮修改带操作标注与留痕，脚本在出图前做机器检查。
  - 页级编辑留痕：有 `edit_ops` 必须有 `edit_log`（改了什么、为什么），有版本必须有 `changes` + `reason`，无版本记录给 warning；
  - 数值与结论强度不变量：要点中的数字必须在原文 `quote` 中出现，否则必须标 `derived`；
  - 图表决策可审查：`cite` / `redraw` 二选一，重绘必须给 `redraw_source`，没有数据来源的"凭印象重绘"直接判 error；
  - 引用可解析：`evidence.ref` 必须在图表台账内；
  - 备注不复述页面：相似度 > 0.85 判 error；
  - 页数上限与要点密度校验。
- **版本与回退**：`diff` 子命令输出逐页字段差异（`version_diff.json`），配合每版 IR 与成稿文件实现回退；出现 errors 变多时回退重做而不是叠改。
- **构建与导出**：python-pptx 可用时生成含备注与图片的 `deck.pptx`；不可用时降级 `deck.md` + `deck.html` 并在 `build_report.json` 写明原因，`status` 只能为 `partial`。导出用 soffice，缺失时如实记录可复现命令。
- **输入输出**：输入 `case.json`/`task.md` 与材料；输出 `result.json`（含 `case_id` 与 `output_contract` 全部字段）、可编辑演示稿、导出件、`version_diff.json` 与四份检查报告。

## 好效果

- 自测（示意论文 `examples/minimal_deck_ir.json` 与 `minimal_deck_ir_v2.json`）：两个版本的 `deckkit.py all --profile edit` 均通过，`errors=0`、`warnings=0`；`diff` 正确列出 v1→v2 的受众、时长与 S2 要点数量变化（`changed: 3`）。制作过程中校验器曾拦下"备注过短"与"引用原图未给 path"两类问题，已分别通过补齐备注与新增 `substitute` 字段修复，说明检查在起作用而不是空跑。
- 相对基础 Agent 的预期增益点（正式对照由平台在固定案例上执行，本文档不编造分数）：
  - "压缩改掉数值""扩写编内容""无来源重绘""改坏母版""无版本可退"五类高频失败被前置拦截或可复盘；
  - 每一页的来源、编辑操作与理由都能逐条核对；
  - 改一页只动 IR 一处并重跑，不牵连其他页与母版；
  - 环境缺 python-pptx / soffice 时不伪造产物，给出降级交付与可复现命令。
- 未覆盖：换语言编辑只保证术语、单位、数值不变，不保证翻译文风；页数 > 30 需按"主线 + 备用页"分层组织。

## v2 增补（导出兜底与源保留式编辑）
- 导出链扩展为 cairosvg → inkscape → rsvg-convert → soffice → 无头浏览器，PNG 与 PDF 同时产出；PPT 侧为 soffice 转 PDF + pdftoppm/PyMuPDF 逐页 PNG 预览。
- 新增 `edit` 子命令：在既有 SVG / pptx 上做局部改写，未触及的图层、版式、母版与格式逐字节保留，并输出 before/after 的 `edit_report.json`。
- PPT 构建改为真正按模板版式与占位符写入（`build_report.json` 逐页记录版式与占位符），python-pptx 缺失时降级为可编辑的 `deck.fodp`。
