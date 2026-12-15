---
name: academic-ppt-template-adaptation
description: Adapt academic presentations to a supplied PowerPoint master/layout/theme while preserving scientific content, evidence mappings, editable objects, and batch consistency. Use for template application, placeholder/layout mapping, font/color hierarchy, overflow repair, aspect-preserving figure fitting, footer/page-number normalization, and PPTX-to-PDF/PNG verification. Do not use for creating a research narrative from scratch, audience-specific content selection as the sole task, scientific data/figure invention, literature review, or purely local copy editing without template adaptation.
---

# Academic PPT template and format adaptation

Migrate or build the requested content within the **actual target template**, preserve scientific meaning, and prove the result through package relationships and rendered inspection. Changing colors on slide objects is not template inheritance.

## 官方运行时快速路径（Official runtime quick path，优先执行）

1. **检查实际输入。** 读取 `/input/case.json`、`/input/task.md`、实际 `/input/materials`、`/input/resources`、实际起始 deck、实际目标模板与 `environment/resources.yaml`。记录精确 `case_id`、**原始 `output_contract` 的全部字段与类型**（mapping / list / 内嵌 JSON / JSON-Schema 风格）、必需文件名、固定页数、听众/时长、full-source/uncertainty 规则、允许的模板/字体/导出约束。**分别对实际起始 deck 与目标模板运行 `python scripts/pptx_inspect.py <pptx> --json /app/work/inputs/<name>-inspect.json --full`**，读取真实 slide size、全部 master/layout 的精确名称与 `global_index`、占位符 `idx`/`type`/几何、每页稳定 shape ID/name、表格/图表/图片/替代文字与 notes；plan 的 layout 用目标模板的真实唯一名称或 `global_index`，对象映射用源 deck 的唯一 shape ID/name，不凭文件名假设。
2. **提前 scaffold 并快照两套 deck。** 运行 `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json` 保留原契约与诚实 partial；把起始 deck 和目标模板分别快照为 `/app/work/versions/source-input.pptx` 与 `target-template.pptx` 并记 SHA-256，不覆盖原件。最终产物写入 `/app/output`。
3. **做最小真实 adapt。** 必须从实际起始 deck 与目标模板出发，调用 `pptx_engine.py adapt --source <实际起始deck> --template <实际模板> --plan /app/work/adapt-plan.json --output /app/work/versions/v001-adapted.pptx --template-map ... --deviations ... --change-log ... --audit ...`。用真实目标 layout/master/theme 关系重连每页，按精确对象名/ID 映射占位符；保留科学数字/单位/图注/引用、原生备注、图表/媒体/动画/未支持 XML 和可编辑对象。图片按比例 contain，不拉伸/不静默裁切；整页图片内容保留原图，必要时用 `add_textbox` 叠加原生文字并如实说明。替换科学图片用原子 `replace_image`（按稳定 ID/唯一名称定位 `p:pic`，保留 shape ID/name/alt text/备注，原容器内比例 contain，记录旧/新媒体哈希与几何）；若固定页数小于源 deck，可在 adapt plan 里显式 `drop_slides: [{"slide": N, "reason": "..."}]`，或之后用 `edit` 的 `delete_slide`（带 reason）；OPC 级删除只清理被删页独占 notes/图表/媒体并保留共享媒体与其余页完整性，绝不静默删页。不要把模板重建为纯文本框或整页位图；尽早把真实 adapted PPTX 写入 `/app/output/presentation.pptx` 或契约指定名。
4. **渲染实际 PPTX。** 优先 `python scripts/render_workflow.py export --pptx <实际pptx> --output-dir <新的版本目录> --report ...`（LibreOffice/soffice → PDF → pdftoppm，缺 pdftoppm 时 PyMuPDF 栅格化）。若缺少 LibreOffice/soffice，改用实际可用运行时工具：`office-renderer` 把实际 PPTX 渲染为 PDF/PNG，`pdf-render-tool` 把实际 PDF 转为逐页 PNG，`browser-automation` 仅作最后兜底预览；把真实 PDF/PNG 放入 `/app/output`（PNG 文件名以页码结尾），再运行 `render_workflow.py verify` 校验页数/哈希。
5. **查看真实预览并如实记录。** 以可读比例查看最终每页 PNG（辅以 contact sheet 检查全 deck 一致性），逐页记录绑定当前 PPTX/PNG SHA-256 的观察（`slide_number`, `status`, `findings`, `observer`, `observation`, 带时区 `inspected_at`, `pptx_sha256`, `png_sha256`），并更新 `layout_deviations.json` 的对应页记录；运行 `render_workflow.py verify --require-inspection`。未修复问题标 `partial`/`issues` 并写入 deviations/uncertainties，不伪造 pass。
6. **按原始契约收尾并停止。** 把选定的最终 adapted PPTX、PDF、逐页 PNG、template_map、layout_deviations、evidence map、change/run 记录复制到 `/app/output`（契约未指定时默认 `presentation.pptx`、`presentation.pdf`、`previews/slide-001.png`）。用真实 `case_id`、全部原始契约字段、实际路径/哈希、sources、uncertainty/limitations、change_records、status 完成 `result.json`，运行 `python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output`。交付成立即停止，不把 64 请求/900 秒预算耗在可选审计上。

> 作者测试（`python -m unittest discover -s tests`）仅供 Skill 维护，官方 case 执行时不是必需步骤。`specialized_check.py`、`pptx_audit.py`、`run_observer.py` 和引擎内置 audit 属于可选质量增强：若可选检查失败或会阻塞有效交付，记录未解决偏差并继续交付真实可编辑 PPTX/PDF/PNG/result.json。

## Trigger boundary

Trigger on “apply this university template,” “move this deck to 16:9 without clipping,” “normalize all title/body/footer styles,” or “fit the original figures into these layouts and verify PDF export.” An adaptation task normally supplies both a starting deck/content and a target template; inspect both. Nearby non-triggers: only audience/time narrative planning; only local claim rewriting/figure insertion without template change; inventing data or redesigning a mandatory template.

## Runtime, inputs, and outputs

- Resolve resources relative to installed `SKILL.md` (`/skills/weekly-skill`); use `/app/work` for snapshots/audits and `/app/output` for final artifacts.
- Read `/input/case.json`, `/input/task.md`, actual materials/resources, starting deck, target template, `environment/resources.yaml`; the `output_contract` may be mapping/list/embedded JSON/JSON-Schema-like — preserve every original field name and type.
- Python 3.10+ stdlib runs OOXML/contract validators; the engine uses direct OPC/OOXML and an actually installed `python-pptx`/Pillow where needed. Discover/record versions; no global installs, credentials, uploads, or unobserved software claims.
- High-level PPTX libraries can lose masters, notes, charts, embedded workbooks, animations, or unsupported XML; use direct OOXML (`adapt`/`edit`) and compare package inventories.

## Core quality rules（完成标准）

- **Three-deck model:** source establishes scientific content/object identity; target establishes design/inheritance; output is the only delivery candidate. Never overwrite input packages.
- **Real inheritance:** every output slide links through actual target layout → master → theme; map placeholders by semantic type/index, not position alone; do not fake inheritance with styled text boxes.
- **No scientific drift:** preserve numbers, units, symbols, captions, figure/table IDs, references, notes, caveats, uncertainty; log any content change forced by layout with before/after + evidence IDs.
- **Editable content:** keep text, shapes, tables, charts separately editable; original figures remain images; never flatten whole slides; preserve charts/workbooks via package-level operations.
- **Geometry/typography:** uniform contain scale for scientific figures; no crop that removes axes/legends/labels; respect target hierarchy/fonts; reflow/rebalance within fixed slide count instead of unreadable shrinking or dropping caveats.
- **Whole-deck consistency:** apply title/body/footer/page-number/format rules across all slides; `layout_deviations.json` covers every final slide including clean ones.
- **Honest status:** `complete` only with mandatory content, real inheritance/editable output, actual rendered whole-deck inspection; `partial` for unresolved fonts/objects/rendering/other gaps; never fabricate visual parity or scores.

## Executable adaptation engine (`scripts/pptx_engine.py`) — primary tool

```bash
python scripts/pptx_engine.py adapt --source /app/work/versions/source-input.pptx --template /app/work/versions/target-template.pptx --plan /app/work/adapt-plan.json --output /app/work/versions/v001-adapted.pptx --template-map /app/work/template_map.json --deviations /app/work/layout_deviations.json --change-log /app/work/change_records.json --audit /app/work/template_audit.json --require-notes
```

Run `scripts/pptx_inspect.py` on both the actual starting deck and actual target template first. Use its real target layout names/zero-based `global_index`, placeholder `idx`/types/geometry, and source shape IDs/names; do not guess layout indices or selectors. Use `default_layout` or per-slide `layout`; integer selectors are zero-based, names exact/unique. Map selected objects by exact unique name/ID to target placeholders (`title`, `body:1`, `pic:2`), add bounded `fit_text` rules and proportional image containment. Omit `notes` to preserve original notes bytes; supply it only for intentional logged replacement. `resize_geometry` defaults true; all pictures (including unlisted/nested groups) retain aspect ratio across cross-aspect migration. Optional `drop_slides: [{"slide": N, "reason": "..."}]` explicitly excludes source slides from adaptation and deletes them at OPC level after kept slides are processed; `template_map.json` records `dropped_slides`, and only parts exclusively owned by dropped slides (notes/charts/embedded workbooks/media) are pruned while shared media remains. Failure/missing reason/all-slides-dropped/conflict exits without output. The adapter starts from the source package and imports target layout/master/theme graph with collision-free names; unaffected source parts keep bytes. Fallback `build`/`edit` commands and `add_textbox` (for image-only slides) are available — plus atomic `replace_image` (stable `p:pic` ID/unique name, proportional contain, preserve ID/name/alt text/notes, old/new hash+geometry records) and `delete_slide` (explicit reason, orphan-safe OPC deletion). See `references/engine-schema.md`. Generated deviations start `uninspected`/`partial`; replace only after actual rendered review. The engine does not render or certify fonts/science/visual parity.

## Optional sidecars and advanced references

- `pptx_inspect.py`: read-only structural inventory of both decks (`--json`, `--full`, `--slides`) — master/layout exact names + `global_index`, placeholder idx/type/geometry, shape IDs/names/boxes, tables/charts/pictures, alt text, notes. Run before adapt planning; never certifies fit or science.
- `template_map.json` / `template_audit.json`: source/target/output layouts, masters, placeholders, themes, inheritance, page mapping (including explicit `dropped_slides`), hashes. Inspect and augment with content roles/evidence references.
- `evidence_map.json`: final page/object/claim and visual → original source locators. `layout_deviations.json`: per-page static/render findings, repairs, exceptions, unresolved issues; validate coverage with `specialized_check.py --layout_deviations ... --slide-count <actual>` (optional).
- `change_records.json`, `run_log.json`, `render.json`, `inspection.json`: actual snapshots/hashes/tools/commands/inspections; `run_observer.py` optionally measures time/requests/hashes (never official scores).
- Method references: `references/adaptation-method.md` (three-deck model, inheritance, geometry, figures, batch control), `references/engine-schema.md` (engine JSON), `references/runtime-and-output.md` (contract shapes, deviation schema, failure taxonomy), `examples/README.md` (generated synthetic fixture, never official material).

## Realistic failure handling

- **No LibreOffice/soffice:** use `office-renderer` / `pdf-render-tool` / `browser-automation` on the actual PPTX/PDF per quick path step 4; verify with `render_workflow.py verify`. If no render is possible, deliver editable PPTX + audits, mark visual verification unresolved as partial.
- **Image-only slides / equations:** preserve original image and editability boundary; use `add_textbox`/`set_notes` for native overlays; disclose in deviations/uncertainties.
- **Replace scientific figure or enforce smaller fixed count:** use atomic `replace_image` (stable shape ID first) or explicit `drop_slides`/`delete_slide` with reasons. Failures (missing file, non-picture target, unsupported fit, non-finite geometry, ambiguous name, missing drop reason, dropping every slide, conflicting drop/mapping) exit without writing output; shared media and remaining notes/charts stay intact.
- **Missing target layout/placeholder:** choose nearest permitted layout and add a separate editable object; label as fallback, never pretend inheritance; do not silently modify target master.
- **Missing font:** record requested/available fonts and observed substitution; do not install globally or claim fidelity.
- **Output-contract variation:** preserve exact field names/types; contract filenames override defaults; when contract declares non-array `sources`/`uncertainty`/`change_records`, populate declared shape rather than forcing arrays.
- **Fixed slide/time count conflict:** reflow/rebalance; report unavoidable conflict honestly, never silently exceed/reduce count or shrink below readable minimum.
- **Broken/unsupported package or late regression:** preserve source snapshot/last-known-good, disclose unsupported feature loss, write new version rather than overwriting the only good deck.

## Outputs（默认，契约优先）

`presentation.pptx` (adapted editable), `presentation.pdf`, `previews/slide-001.png` onward, `template_map.json`, `template_audit.json`, `evidence_map.json`, `layout_deviations.json`, `change_records.json`, `run_log.json`, `render.json`/`inspection.json`/`observation-summary.json` when produced, and `result.json` with all original contract fields + honest metadata.

## Self-check for maintainers (not required during official case execution)

`python -m unittest discover -s tests -p "test_*.py" -v` runs synthetic interface tests. In an actual run verify: output opens as OOXML ZIP, slide count matches fixed requirement, every slide's layout/master/theme chain is real, scientific text/figures/notes preserved, no whole-slide flattening, final PDF/PNG counts match and every page was actually inspected (or honestly marked unresolved), deviations cover every slide, and `result.json` preserves contract fields/paths/hashes. Technical checks never certify scientific or visual fidelity.

## Illustrative invocation — not a formal case or prepared answer

```bash
python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json
python scripts/pptx_inspect.py /app/work/versions/source-input.pptx --json /app/work/inputs/source-inspect.json --full
python scripts/pptx_inspect.py /app/work/versions/target-template.pptx --json /app/work/inputs/template-inspect.json --full
python scripts/pptx_engine.py adapt --source /app/work/versions/source-input.pptx --template /app/work/versions/target-template.pptx --plan /app/work/adapt-plan.json --output /app/work/versions/v001-adapted.pptx --template-map /app/work/template_map.json --deviations /app/work/layout_deviations.json --change-log /app/work/change_records.json --audit /app/work/template_audit.json --require-notes
python scripts/render_workflow.py export --pptx /app/work/versions/v001-adapted.pptx --output-dir /app/work/render/v001 --report /app/work/render/v001/render.json
python scripts/render_workflow.py verify --pptx /app/output/presentation.pptx --pdf /app/output/presentation.pdf --png-dir /app/output/previews --inspection /app/output/inspection.json --require-inspection --report /app/output/render-verification.json
python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output
```
