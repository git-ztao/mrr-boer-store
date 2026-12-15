---
name: scientific-schematic-editing
description: Create or edit source-bound scientific process, structural, conceptual, and relationship schematics from supplied papers, notes, tables, or editable artwork. Use for 科研示意图、实验流程、结构层级、概念关系、SVG 图稿修改、实体关系溯源和期刊导出检查; not for statistical analysis, data-chart method selection, posters, artistic illustration, or manuscript writing.
---

# Scientific schematic editing

Build a checkable chain **actual source → entity/relationship ledger → editable SVG → real PDF/PNG exports**. Scientific fidelity and traceability take priority over decoration.

## 官方运行时快速路径

官方回合使用 3 个固定案例、64 次请求、900 秒、16384 tokens/response；必须交付真实可编辑 SVG/PDF/PNG 与 source-preserving edit。每个案例先按本节推进，先出可用交付物再增量改进：

1. **读事实与合同**：读取 `/input/case.json`、`/input/task.md`、`environment/resources.yaml` 和所有实际材料/可编辑源，先确认 `case.json.output_contract` 的字段名、类型、`case_id` 与要求文件名。
2. **先落诚实骨架**：`result.json` 尚不存在时立即运行 `python "$SKILL_ROOT/scripts/contract_guard.py" scaffold --case /input/case.json --result /app/output/result.json`，保留每个原始合同字段/类型并以 `partial` 起步；之后原子更新，不覆盖原合同、不编造数据。
3. **保留源或从实际来源构建**：提供可编辑 SVG 时先复制到 `/app/work` 并保持原文件不动；先运行 `python "$SKILL_ROOT/scripts/svg_inspect.py" --source /app/work/source.svg --report /app/work/svg-inventory.json` 检查对象 ID、文本与 `<tspan>` 子标记；若目标元素缺少稳定 ID，再运行 `python "$SKILL_ROOT/scripts/svg_inspect.py" --source /app/work/source.svg --output-with-ids /app/work/source-with-ids.svg --report /app/work/svg-inventory.json` 生成派生工作副本（原源文件不动、已有 ID 不重命名、文本/几何保留；副本会重新序列化格式），然后用 `scripts/edit_svg.py` 编辑该副本并保留无关 ID/几何/字节。根 `<svg>` 的 `width`/`height`/`viewBox` 等属性用选择器 `__root__`（禁止改 `id`）；含 `<tspan>` 子元素的 `<text>` 可直接替换内部文本（保留 `<text>` 的 ID 与安全属性，但会移除子 tspan 及其多行样式/ID，优先编辑叶子 `<tspan>` ID）。否则从实际来源派生 `/app/output/schematic-spec.json`，运行 `scripts/build_schematic.py --spec ... --output /app/output/schematic.svg`（官方运行时不要加 `--strict`，布局警告记录而非阻塞）。
4. **真实渲染**：先写好含 `sources`、`elements`、`changes`、`exports: []` 的 `/app/output/provenance.json`，再运行
   `python "$SKILL_ROOT/scripts/render_svg.py" --svg /app/output/schematic.svg --pdf /app/output/schematic.pdf --png /app/output/schematic.png --provenance /app/output/provenance.json --report /app/output/render-report.json --dpi 300`
   `--renderer auto` 自动依次尝试 PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium；不要等待或安装不可用渲染器，始终保留可编辑 SVG，禁止改扩展名或用位图替代矢量。
5. **检查真实预览并诚实记录**：实际查看渲染出的 PNG/PDF（裁剪、重叠、缺字、箭头/端点、分组和图例），将观察与缺陷写入 provenance、`--render-log` 输出或 `result.json`，不要宣称未观察的检查。
6. **收尾合同即停**：补齐 `result.json` 合同字段、`main_result`、`artifacts`（当前路径与 sha256）、`sources`、`uncertainty`、`limitations` 和 change records，设置诚实 status，运行 `python "$SKILL_ROOT/scripts/contract_guard.py" validate --case /input/case.json --result /app/output/result.json --output-root /app/output` 后停止。警告或高级校验（builder warnings、`validate_delivery.py` 报告等）应记录到 `validation.json`/limitations，不得阻塞已可用交付物；只有未解决的必要科学/导出项才使状态保持 `partial`/`failed`。作者 unittest 不属于官方案例执行步骤，不得阻塞交付。

## Trigger boundary

Trigger for a requested experiment workflow, apparatus/structure diagram, concept map, mechanism/flow schematic, or a source-preserving edit to one. A nearby **non-trigger** is choosing a statistical test, recalculating significance, designing an experiment, writing a literature review, or beautifying a poster; use another skill for those. A chart whose primary purpose is numerical data encoding belongs in the data-chart skill.

## Runtime contract (mandatory)

1. Read the actual `/input/case.json`, `/input/task.md`, every supplied material/artifact, and `environment/resources.yaml` when present. Do not infer scientific content from filenames, domain labels, this skill, or challenge examples. The source files are truth.
2. Read `case.json.output_contract` before producing results. Create `/app/work` and `/app/output`. Copy `case_id` exactly and preserve **every original output_contract field with its expected type** in `/app/output/result.json`; never replace the contract with a fixed personal schema.
3. Save an honest partial `result.json` and the evidence ledger as soon as the contract and inputs are understood; create the initial contract shell with `scripts/contract_guard.py scaffold` when `result.json` does not yet exist. Update them atomically as artifacts improve. Use `complete`, `partial`, or `failed` truthfully; distinguish missing material, ambiguous science, unsupported software, and export failure.
4. Final results belong in `/app/output`; intermediate extraction, specifications, and render logs belong in `/app/work`. Include sources and locators, uncertainty, change records, tool/runtime facts actually observed, and export checks. Do not invent data, software state, human confirmation, scores, or benchmark results.
5. Deliver real editable SVG plus genuinely rendered PDF and PNG previews, even if other formats are requested as additions. Use `scripts/render_svg.py` auto fallbacks (PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium) rather than waiting for one renderer. Never rename one format into another. Keep all runtime artifacts even if later JSON validation fails.

The installed skill root is normally `/skills/weekly-skill`; resolve resources relative to the actual skill root rather than an author machine. Detailed rules are in [references/method.md](references/method.md).

## Inputs and dependencies

- Required: actual case/task files and their referenced source material; requested edit/export constraints.
- Optional: existing SVG/PPTX/draw.io artwork, tables, PDFs, target journal/template settings.
- Python 3.9+ standard library runs `build_schematic.py`, `svg_inspect.py`, `edit_svg.py`, `validate_delivery.py`, and `contract_guard.py`. SVG construction and inspection need no third-party package.
- `render_svg.py` renders the exact SVG to real PDF/PNG with observed metadata via an available backend: PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium (`--renderer auto`), or an explicit backend. Discover versions and fonts at runtime; do not claim they exist without checking, install globally, or fetch credentials. Font embedding, color, and DPI-metadata compliance still need separate actual observations.

## Procedure

1. **Inventory and fingerprint.** Record each source path, bytes, SHA-256, available version, and parser/tool version. Extract PDF text/layout from the actual PDF; use OCR only when necessary and flag it. Keep page/figure/table/row/cell locators.
2. **Preserve an edit.** For existing editable art, copy it to `/app/work`, keep the original untouched, and inspect the working copy first with `scripts/svg_inspect.py --source ... --report ...` (inventory of root attributes, IDs, text, `<tspan>` spans, missing IDs, and guidance). If target elements lack stable IDs, create a **derived working copy** with the same tool using `--output-with-ids /app/work/source-with-ids.svg`: existing IDs are preserved, text and geometry are unchanged, and the original source file is not modified; the derived copy is re-serialized, so formatting/namespace prefixes/comments may differ. Change only requested objects on the working/derived copy and retain unrelated IDs, labels, geometry, groups, style, and source bytes where practical. Use `scripts/edit_svg.py` for sparse leaf-text/attribute edits and its JSON change/hash/warning report; never overwrite the original. `edit_svg.py` also supports selector `"__root__"` for root `<svg>` attributes such as `width`/`height`/`viewBox` (with `"remove": true` to delete an attribute; `id` replacement is always rejected) and replacing inner text of a `<text>` that currently contains `<tspan>` children; the `<text>` element's stable ID and safe attributes are preserved, while child tspans and their styling/IDs are removed (the report records `child_markup_replaced`, `replaced_child_elements`, `removed_child_ids`, and a warning). Prefer editing a leaf `<tspan>` ID when multi-line styling matters. Builder-generated art should instead be changed in its spec and deterministically rebuilt. Do not redraw an entire figure merely because a label edit was requested. A PDF/PNG alone is not an editable source; disclose reconstruction limits.
3. **Make the evidence ledger.** List every scientific entity, attribute, value/unit, relation, group boundary, visual encoding, and required annotation. Each item gets a stable ID and source locator. Separate explicit facts, calculations allowed by the task, layout decisions, and unresolved interpretations. No unsupported gene names, concentrations, times, units, or causal links.
4. **Choose graphic semantics.** Use containers for containment, separate siblings for parallel items, directed connectors for direction/causation/sequence, and distinct endpoints for inhibition or uncertainty. Do not turn inclusion into a flow arrow or an ambiguous noun list into a network. Preserve relative scale only when supported; otherwise label diagrams “not to scale.”
5. **Build deterministically.** Create a JSON specification and run `scripts/build_schematic.py` without `--strict` in official runs (with `--strict`, the SVG is retained but warnings return exit 2; treat that as recorded warning, not a blocked delivery), or edit existing SVG directly with stable IDs. Choose explicit ports/`via` for important routing; automatic orthogonal routing avoids node obstacles and tries deterministic port pairs. Fitted text is an estimate, not a substitute for font/render inspection. Resolve material warnings when feasible by adjusting canvas, labels, node bounds, ports, or annotation space; if a warning persists, keep the usable SVG and record it honestly in `validation.json`/`result.json` limitations. Positive-area node overlaps, proper edge crossings, unrelated-node crossings, overlong edge labels, and annotation collisions are warned explicitly. Data-driven labels or legends must map exactly to their source categories and values.
6. **Render and inspect.** Export the exact current SVG with `scripts/render_svg.py --svg ... --pdf ... --png ... --provenance ... --report ...` using requested dimensions, DPI, color settings, and fonts; add EPS/TIFF or other target formats when an actual tool supports them. `render_svg.py --renderer auto` tries PyMuPDF/CairoSVG/Inkscape/rsvg-convert/Playwright in order; do not wait for or install an unavailable renderer. Inspect the rendered previews for clipping, overlap, accidental crossings, wrong endpoints, tiny text, missing glyphs, and legend mismatch, and record honest observations in provenance/`render-log.json`/`result.json`. Fix the source/spec and rerender when feasible; never patch only the preview.
7. **Finalize provenance.** Record source version, spec/artwork hashes, every manual/scientific/style/export change, renderer command/version, font availability/embedding observations, dimensions/DPI/color checks, unresolved uncertainties, and any required human confirmation. Each PDF/PNG export record must include `path`, `renderer`, `version`, `command`, current `source_sha256`, and output `sha256` (render_svg.py writes these); the validator recomputes both hashes. Finalize `result.json` against the exact original contract with `contract_guard.py validate`; record non-blocking warnings honestly and stop.

## Output set

Use contract-required names first. Unless the case says otherwise, provide:

- `schematic.svg`: layered, editable source with selectable text and stable object IDs;
- `schematic.pdf` and `schematic.png`: real renders from that exact source;
- `schematic-spec.json`: deterministic rebuild input when the builder is used;
- `provenance.json`: sources, element/relationship locators, mappings, versions, changes, and checks;
- `render-report.json`: actual renderer selection/version, source hash, export records and success/failure counters from `render_svg.py --report`;
- `validation.json`: actual automated check report (advanced checks; warnings/failures recorded);
- `result.json`: exact case contract fields, `case_id`, main artifact paths, honest status, sources, uncertainty, limitations, and change records (validated with `contract_guard.py`).

Working records such as `svg-inventory.json` (inventory plus derived-copy ID map) and `edit-report.json` (edit hashes, before/after changes, warnings) belong in `/app/work` or next to provenance when useful for traceability; they are not substitutes for `result.json`.

## Failure handling

- **Missing source:** produce the partial ledger/contract shell, identify exactly what is absent, and do not fill from memory.
- **Conflicting sources:** retain both locators and versions; follow explicit case precedence, otherwise mark the affected objects unresolved instead of silently choosing.
- **Ambiguous relation/direction:** use a labeled unknown/ambiguous connector only if useful, otherwise omit it; state the decision and uncertainty.
- **Missing font or renderer:** keep the valid editable source, let `render_svg.py --renderer auto` try PyMuPDF/CairoSVG/Inkscape/rsvg-convert/Playwright without waiting or installing anything, report the exact unavailable capability/renderer error, use an environment-approved fallback without pretending font equivalence, and record missing exports as failed checks while retaining available exports.
- **Crowding/contradictory constraints:** preserve science first, then use panels or callouts; disclose any unmet size/font constraint. Never solve crowding by deleting required evidence.
- **Warnings or advanced validation failures:** record exact warning/failure text in `validation.json`/`result.json` limitations; do not discard usable SVG/PDF/PNG or loop indefinitely. Keep honest `partial`/`failed` status when a required scientific or export item is unresolved.
- **Unsafe or failing SVG edit target:** `svg_inspect.py` exits nonzero on invalid XML, duplicate IDs, or colliding source/output/report paths; `edit_svg.py` exits nonzero on missing/duplicate IDs, stable-ID replacement, non-tspan child markup, overlapping/duplicate edits, or colliding paths, without rewriting the source or output. Create a derived copy with `--output-with-ids` for missing IDs, choose a leaf `<tspan>`/`<text>` target, or record the exact failure; never redirect `--report` or `--output` onto the original source.

## Self-check

Finalize the exact contract first (fast, required for official delivery):

```bash
python "$SKILL_ROOT/scripts/contract_guard.py" validate \
  --case /input/case.json --result /app/output/result.json --output-root /app/output
```

Then, when time permits, run the advanced structural validator and save its report:

```bash
python "$SKILL_ROOT/scripts/validate_delivery.py" \
  --case /input/case.json --result /app/output/result.json \
  --spec /app/output/schematic-spec.json \
  --svg /app/output/schematic.svg --pdf /app/output/schematic.pdf \
  --png /app/output/schematic.png --provenance /app/output/provenance.json \
  --report /app/output/validation.json
```

For a source-preserving edit without a builder spec, omit optional `--spec`. If the advanced validator reports warnings/failures, save the report and record them honestly in `result.json` limitations; fix contract/current-hash/artifact issues when feasible, but do not block usable SVG/PDF/PNG deliverables or loop indefinitely. Independently compare every object and connector with the ledger, view both previews, verify a label remains editable, and confirm that unchanged source objects survived an edit. After editing, re-run `svg_inspect.py` on the edited SVG (or diff the edit report and inventory) to confirm unchanged IDs/text/geometry and check whether any `removed_child_ids` are still cited in provenance. An export pass alone is not scientific validation.

Author regression tests (`python -m unittest discover -s tests -v` from the installed skill root) are for maintainers/CI, NOT required during official case execution, and must not block delivery.

## Minimal invocation — illustrative only, not a formal result

A reusable synthetic input and its explicitly illustrative editable SVG are in `examples/synthetic-spec.json` and `examples/synthetic.svg`; see `examples/README.md`. They are not official answers or completed case outputs.

```bash
SKILL_ROOT=/skills/weekly-skill
python "$SKILL_ROOT/scripts/build_schematic.py" \
  --spec "$SKILL_ROOT/examples/synthetic-spec.json" --output /app/output/schematic.svg
# Official runtime omits --strict so warnings are recorded, not blocking.
# For a real case, use its derived spec and keep the exact final rebuild input
# as /app/output/schematic-spec.json.
# Render the exact SVG with --provenance and --report as in the quick path.
```

For a sparse edit to existing SVG, inspect the working copy first and create a derived ID copy when targets lack stable IDs (the original source is never modified):

```bash
SKILL_ROOT=/skills/weekly-skill
python "$SKILL_ROOT/scripts/svg_inspect.py" \
  --source /app/work/source.svg --report /app/work/svg-inventory.json
python "$SKILL_ROOT/scripts/svg_inspect.py" \
  --source /app/work/source.svg --output-with-ids /app/work/source-with-ids.svg \
  --report /app/work/svg-inventory.json
```

The illustrative operation input is a non-empty array (or `{"operations":[...]}`) whose items contain either `{"id":"label-1","text":"source-supported replacement","reason":"requested correction","source_ids":["src-1"],"actor":"agent"}` or `{"id":"label-1","attribute":"fill","value":"#ffffff"}` (attribute removal uses `"remove":true`). `"id":"__root__"` targets root `<svg>` attributes such as `width`/`height`/`viewBox` and never permits `id` replacement. Replacing text on a `<text>` that has only `<tspan>` children preserves the `<text>` id/attributes, removes the child tspans and their styling/IDs, and records `child_markup_replaced`, `replaced_child_elements`, `removed_child_ids`, plus a report warning; prefer a leaf `<tspan>` id when multi-line styling matters. Ordinary leaf text/attribute edits remain byte-preserving outside the changed span. The illustrative outputs are an edited SVG and edit report:

```bash
python "$SKILL_ROOT/scripts/edit_svg.py" \
  --source /app/work/source-with-ids.svg --operations /app/work/edits.json \
  --output /app/output/schematic.svg --report /app/output/edit-report.json
```

These inputs must be derived from the current case and contain real source IDs. The commands illustrate only the interfaces; they are not prepared answers or official test outputs. `edit_svg.py` rejects duplicate/missing IDs, stable-ID replacement, non-tspan child markup, overlapping edits, and source/output/report path collisions, removing whole attributes on `"remove":true` and exiting nonzero without rewriting the source or output.

## Observed records, not gain claims

Builder stdout reports actual node/edge/warning counts; `svg_inspect.py --report` records the actual source hash, IDs, texts, spans, missing IDs, and derived-copy ID map; `render_svg.py --report` records actual renderer/version, export hashes, and counters; edit reports record actual source/output hashes, changed objects, and warnings; validation reports actual checks. Record elapsed time, manual edit items, and rebuild/rerender counts only when observed under identical input, canvas, and export settings. These are reproducibility records, not a claimed quality/efficiency gain over a baseline Agent; the platform supplies any comparison.

## Limitations

The builder supports common rectilinear/radial schematic primitives, not arbitrary illustration, automatic scientific interpretation, semantic verification, or guaranteed journal compliance. Text fit uses conservative deterministic estimates rather than renderer font metrics; obstacle routing uses rectangular node bounds and can still produce edge crossings or crowded labels. Warnings and font/glyph/geometry issues may need manual spec/SVG adjustment. `render_svg.py` auto fallback availability depends on the runtime; PyMuPDF/CairoSVG/Inkscape/rsvg/Playwright can differ in font substitution, text metrics, transparency, and page sizing, so preview inspection remains necessary. `contract_guard.py` checks contract fields, types, artifact existence/hashes, and honest status; it does not judge scientific correctness or visual quality. `validate_delivery.py` PNG/PDF checks verify real file structure and current hashes, not visual quality, DPI/color compliance, or font embedding. `svg_inspect.py --output-with-ids` produces a re-serialized derived working copy (IDs added only; existing IDs, text content, and geometry values preserved, while formatting/namespace prefixes/comments may be normalized) and never modifies the original source; parent `<text>` replacement simplifies multi-line tspan markup, and `edit_svg.py` supports UTF-8 SVG only (a UTF-8 BOM is preserved). Automated checks cannot establish that an extracted relation is scientifically correct; visual and source review remain necessary. Official runs do not require author unittest execution.
