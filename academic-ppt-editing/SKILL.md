---
name: academic-ppt-editing
description: Generate and iteratively edit evidence-traceable academic PowerPoint decks from actual papers, research materials, and an optional starting deck/template. Use for slide generation, compression/expansion, audience or language edits, figure/table insertion, speaker notes, local revisions, version diffs, and render repair. Do not use for de novo literature review, scientific writing without source material, data-visualization algorithm research, or a task whose only request is audience/time narrative planning or wholesale migration to a new master/layout.
---

# Academic PPT generation and editing

Produce a real editable deck whose scientific statements remain traceable through every revision. Optimize page-level claims and local editability, not paragraph transfer or decorative novelty.

## 官方运行时快速路径（Official runtime quick path，优先执行）

1. **检查实际输入。** 读取 `/input/case.json`、`/input/task.md`、实际 `/input/materials`、`/input/resources`、提供的起始 deck/模板与 `environment/resources.yaml`。记录精确 `case_id`、**原始 `output_contract` 的全部字段与类型**（mapping / list / 内嵌 JSON / JSON-Schema 风格）、必需文件名、固定听众/语言/时长/页数、允许的图表变换。**先运行 `python scripts/pptx_inspect.py <实际模板或起始deck> --json /app/work/inputs/<name>-inspect.json --full`**，读取真实 slide size、全部 master/layout 的精确名称与 `global_index`、占位符 `idx`/`type`/几何、每页稳定 shape ID/name、表格/图表/图片/替代文字与 notes。plan 的 layout 用真实名称/`global_index`，edit/adapt 的 shape 用 inspect 看到的唯一 ID/name，不凭文件名或旧经验猜索引/选择器。
2. **提前 scaffold 并快照输入。** 运行 `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json`，在重活前留下保留原契约的诚实 partial。将提供的起始 deck 快照为 `/app/work/versions/v000-input.pptx`，输入复制到 `/app/work/inputs` 并记录 SHA-256；不修改原件。最终产物写入 `/app/output`。
3. **做最小真实 deck 改动/构建。** 有起始 deck 时只做请求的局部编辑（`pptx_engine.py edit --source <实际起始deck> --operations ...`），保留未修改对象与包部件字节、原生备注、图表、母版/主题和可编辑对象；无起始 deck 时用实际模板构建（`pptx_engine.py build --plan ...`，模板自带示例页则先检查后显式 `remove_template_slides: true` + `template_slide_reason`）。图片替换用原子 `replace_image`（按稳定 ID/唯一名称定位 `p:pic`，保留 shape ID/name/alt text/备注/其他部件，默认原容器内比例 contain，记录旧/新媒体哈希与几何）；固定页数需要少于当前 deck 时用显式 `delete_slide`（带 reason；OPC 级删除并仅清理该页独占 notes/图表/媒体，保留共享媒体与包完整性，绝不静默删页）。纯图片页/公式页保留原图，可用 `add_textbox` 叠加原生可编辑文字，不声称图片内部可编辑；绝不把整页压成图片。尽早把真实 editable PPTX 输出到 `/app/output/presentation.pptx` 或契约指定名。
4. **渲染实际 PPTX。** 优先 `python scripts/render_workflow.py export --pptx <实际pptx> --output-dir <新的版本目录> --report ...`（LibreOffice/soffice → PDF → pdftoppm，缺 pdftoppm 时用 PyMuPDF 栅格化）。若没有 LibreOffice/soffice，改用实际可用的运行时工具：`office-renderer` 将实际 PPTX 渲染为 PDF/PNG，`pdf-render-tool` 将实际 PDF 转为逐页 PNG，`browser-automation` 仅作最后兜底预览；把真实 PDF/PNG 放入 `/app/output`（PNG 文件名以页码结尾），再运行 `render_workflow.py verify` 检查页数/哈希。
5. **查看真实预览并如实记录。** 以可读比例查看最终每页 PNG（必要时拼 contact sheet 检查一致性），逐页记录绑定当前 PPTX/PNG SHA-256 的观察（`slide_number`, `status`, `findings`, `observer`, `observation`, 带时区 `inspected_at`, `pptx_sha256`, `png_sha256`），运行 `render_workflow.py verify --require-inspection`。修复溢出/裁切/字体替换/缺字/重叠后重渲染受影响页面；无法修复或没有渲染器时如实标 `issues`/partial，不伪造视觉通过。
6. **按原始契约收尾并停止。** 把选定的最终 PPTX、PDF、逐页 PNG、evidence map、change_records、run/render 记录复制到 `/app/output`（契约未指定名称时默认 `presentation.pptx`、`presentation.pdf`、`previews/slide-001.png`）。以真实 `case_id`、全部原始契约字段、实际路径与哈希、sources、uncertainty/limitations、change_records、status 完成 `result.json`，运行 `python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output`。交付成立即停止，不把 64 请求/900 秒预算耗在可选审计上。

> 作者测试（`python -m unittest discover -s tests`）仅供 Skill 维护，官方 case 执行时不是必需步骤。`pptx_audit.py`、`specialized_check.py`、`run_observer.py` 与引擎内置 audit 是可选质量增强：若可选检查失败或会阻塞有效交付，记录未解决项后继续交付真实可编辑 PPTX/PDF/PNG/result.json。

## Trigger boundary

Trigger on requests such as “make a slide deck from this paper,” “shorten slide 4 without changing the result,” “insert Figure 2 with its original caption,” or “repair this deck after PDF export.” A supplied starting `.pptx` is edited in place through snapshots; a supplied template is used for new decks. Nearby non-triggers: only audience/time narrative planning; only wholesale master/theme migration (template-adaptation); inventing results or literature review.

## Runtime, inputs, and outputs

- Resolve skill resources relative to the installed `SKILL.md` (`/skills/weekly-skill`); never depend on authoring paths. Work in `/app/work`; deliverables in `/app/output`.
- Read actual `/input/case.json`, `/input/task.md`, materials/resources, supplied template/starting deck, and `environment/resources.yaml` when present. The `output_contract` may be a mapping, list, embedded JSON string, or JSON-Schema-like object; preserve every original key and declared type.
- Python 3.10+ standard library runs the validators; the engine uses direct OPC/OOXML for `edit`/`adapt` and an actually installed `python-pptx`/Pillow for `build`/images/notes. Discover and record versions; do not install globally, use credentials, upload, or claim unavailable software.
- High-level libraries may drop masters, notes, charts, embedded workbooks, animations, or unsupported XML; preserve them via direct OOXML (`edit`) or disclose losses.

## Core quality rules（完成标准）

- **Evidence ledger:** assign source IDs + page/section/figure/table locators + short excerpts. Classify claims as `directly_stated`, `faithfully_paraphrased`, `computed_from_supplied_data`, or `uncertain`; never round/infer/translate a symbol or complete a missing value from memory.
- **Page plan:** one primary claim per page, title states the takeaway, small number of evidence items, figure/table + caption + citation bound to the same claim, notes explain transitions/conditions/caveats instead of repeating visible text.
- **Editable + local edits:** keep text/shapes/tables/charts separate and native; change only targeted objects for local revisions; snapshot each logical version and log before/after/reason/source IDs/hashes. Never flatten a slide or silently discard starting-deck content.
- **Figures:** prefer original graphics; preserve figure number, caption, axes, units, legends, annotations; scale proportionally; redraw only from supplied readable data with permission and record deterministic method/hash.
- **Constraints:** respect exact slide count and time; do not add unrequested backup pages to a fixed count; if impossible, deliver closest honest partial and identify conflict.
- **Honesty:** status `complete` only when mandatory artifacts + rendered inspection are done; use `partial` with explicit limits when editable output exists but rendering/notes/evidence remain unresolved; never fabricate tool versions, inspections, or scores.

## Executable engine (`scripts/pptx_engine.py`) — primary tool

For new generation / source-backed rebuild:

```bash
python scripts/pptx_engine.py build --plan /app/work/build-plan.json --output /app/work/versions/v001.pptx --change-log /app/work/change_records.json --audit /app/work/pptx_audit.json --require-notes
```

For targeted edits to the actual starting deck:

```bash
python scripts/pptx_engine.py edit --source /app/work/versions/v000-input.pptx --operations /app/work/edits.json --output /app/work/versions/v001.pptx --change-log /app/work/change_records.json --audit /app/work/pptx_audit.json --require-notes
```

The builder uses actual layouts/placeholders, native editable text/pictures/notes, proportional image contain, alt text, explicit boxes, and bounded text-fit estimates; it refuses ambiguity/overflow/collision and never silently removes template sample slides. Run `scripts/pptx_inspect.py` on the actual template/starting deck first and copy its exact layout names/zero-based `global_index`, placeholder `idx`/types and shape IDs/names into plans; do not guess selectors. The direct-OOXML editor changes only selected shape/notes XML plus needed relationships; unaffected package parts keep original bytes. Supported edit ops: `replace_text`, `fit_text`, `add_image`, `replace_image`, `add_textbox`, `move_shape`, `remove_shape`, `delete_slide`, `set_notes`. `replace_image` targets one existing `p:pic` by stable ID/unique name, copies the new real image into `ppt/media`, updates relationship/content types and xfrm, preserves shape ID/name/alt text/notes/unrelated parts, fits proportionally (`contain`) inside the original container (or explicit `box_inches`) centered with no crop, records old/new hashes and geometry, and rejects missing files, non-picture targets, unsupported fit, non-finite geometry, or ambiguous names. `delete_slide` deletes one current 1-based slide at OPC level and prunes only parts exclusively owned by it (notes/chart/embedded workbook/media) while keeping shared media and remaining slides intact; it refuses to delete the last slide or leave dangling relationships. `add_textbox` creates native editable text (with optional `font_pt`, `bold`, `fit`, `alt_text`) — use it to overlay text on image-only slides while preserving the original picture. Read `references/engine-schema.md` for full JSON schema/examples. On engine failure, keep the prior snapshot, fix the plan without altering scientific facts, and write a new version. The engine does not extract evidence, render, or certify science/font fit.

## Optional sidecars and advanced references

- `pptx_inspect.py` — read-only structural inventory of actual template/starting deck (`--json`, `--full`, `--slides`): layouts/masters with exact names and `global_index`, placeholder idx/type/geometry, shape IDs/names/boxes, tables/charts/pictures, alt text and notes. Use before any plan/edit/adapt; it never certifies fit or science.
- `evidence_map.json` (page/object/claim → source locators, transformation status) — validate with `specialized_check.py --page-count <actual>`.
- `revision_diff.json`, `change_records.json`, `run_log.json` — actual revisions, hashes, tools, commands, inspections; `run_observer.py` optionally measures wall time/requests/hashes.
- `render_workflow.py` — export/verify as in quick path step 4–5; verify hashes and per-slide inspection. Use `--allow-missing-pdf` only when no PDF can be produced, and record the limitation.
- Method references: `references/editing-method.md` (evidence granularity, safe rewriting, figure policy, OOXML practice, diffs), `references/engine-schema.md` (engine JSON), `references/runtime-and-output.md` (contract shapes, evidence map schema, failure taxonomy), `examples/README.md` (generated synthetic fixture, not official material).

## Realistic failure handling

- **No LibreOffice/soffice:** use `office-renderer` / `pdf-render-tool` / `browser-automation` on the actual PPTX/PDF per quick path step 4; verify with `render_workflow.py verify`. If no render output is possible, keep editable PPTX + structural audit, save logs, mark visual inspection incomplete as partial.
- **Image-only slides/equations:** preserve the image; use `add_textbox`/`set_notes` for native editable overlays; label image-only internals as not editable in evidence/uncertainties.
- **Replace a figure or enforce a smaller fixed count:** use atomic `replace_image` (stable shape ID first; unique name only when unambiguous) and explicit `delete_slide` with a reason. Both are transactional: on missing/non-picture/unsupported-fit/non-finite/ambiguous/delete-last errors no output is written, and the failure change log records the error. Shared media is never deleted; `replace_image` only removes an old media part when nothing else references it.
- **Output-contract variation:** keep all original field names and declared types; contract filenames override defaults; if contract uses non-array `sources`/`uncertainty`/`change_records`, populate them in the declared shape (the validators accept explicit contract types).
- **Fixed slide/time count conflict:** rebalance content across existing pages or move secondary detail to notes only when permitted; otherwise disclose the tradeoff, never silently change count.
- **Missing paper/figure/font/placeholder:** record unresolved item; use documented fallback only when permitted; never substitute stock graphics or claim unavailable fonts were kept.
- **Corrupt/encrypted input or late regression:** keep original/error/last-known-good snapshot; write new version rather than overwriting the only good deck.

## Outputs（默认，契约优先）

`presentation.pptx` (editable), `presentation.pdf`, `previews/slide-001.png` onward, `evidence_map.json`, `revision_diff.json`, `change_records.json`, `run_log.json`, `render.json`/`inspection.json`/`observation-summary.json` when produced, and `result.json` with all original contract fields + honest metadata.

## Self-check for maintainers (not required during official case execution)

`python -m unittest discover -s tests -p "test_*.py" -v` runs synthetic interface tests. In an actual run, verify the selected delivered PPTX opens as a ZIP/OOXML package, has the expected slide count/editable objects/notes/layout chains, evidence and citations match source, final PDF/PNG match the deck and were actually inspected (or honestly marked unresolved), and `result.json` preserves contract fields/paths/hashes. Technical checks never certify scientific correctness or visual quality.

## Illustrative invocation — not a formal case or prepared answer

```bash
python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json
python scripts/pptx_inspect.py /app/work/versions/v000-input.pptx --json /app/work/inputs/start-inspect.json --full
python scripts/pptx_engine.py edit --source /app/work/versions/v000-input.pptx --operations /app/work/edits.json --output /app/work/versions/v001.pptx --change-log /app/work/change_records.json --audit /app/work/pptx_audit.json --require-notes
python scripts/render_workflow.py export --pptx /app/work/versions/v001.pptx --output-dir /app/work/render/v001 --report /app/work/render/v001/render.json
python scripts/render_workflow.py verify --pptx /app/output/presentation.pptx --pdf /app/output/presentation.pdf --png-dir /app/output/previews --inspection /app/output/inspection.json --require-inspection --report /app/output/render-verification.json
python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output
```
