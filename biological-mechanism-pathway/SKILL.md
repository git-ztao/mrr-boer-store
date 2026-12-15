---
name: biological-mechanism-pathway
description: Create or edit evidence-bound biological mechanism and pathway diagrams with exact entity naming, activation/inhibition/modification/transport semantics, direction, compartments, legends, editable SVG, and exports. Use for 生物机制图、信号通路、基因蛋白复合物、跨膜与亚细胞定位、调控边溯源; not for statistical conclusions, experimental design, manuscript writing, generic charts, or decorative biomedical art.
---

# Biological mechanism and pathway diagrams

Treat every node, edge, compartment, and encoding as a checkable biological statement. Preserve **primary source → entity/edge/location evidence → editable pathway → real exports**; never substitute a visually plausible canonical pathway for the supplied mechanism.

## 官方运行时快速路径

官方回合使用 3 个固定案例、64 次请求、900 秒、16384 tokens/response；必须交付真实可编辑 SVG/PDF/PNG 与 source-preserving edit。每个案例先按本节推进，先出可用交付物再增量改进：

1. **读事实与合同**：读取 `/input/case.json`、`/input/task.md`、`environment/resources.yaml` 和所有实际材料/可编辑源（如任务指向 `figure03`，必须查看真实原图/原文），先确认 `case.json.output_contract` 的字段名、类型、`case_id` 与要求文件名。
2. **先落诚实骨架**：`result.json` 尚不存在时立即运行 `python "$SKILL_ROOT/scripts/contract_guard.py" scaffold --case /input/case.json --result /app/output/result.json`，保留每个原始合同字段/类型并以 `partial` 起步；之后原子更新，不覆盖原合同、不编造生物学内容。
3. **保留源或从实际来源构建**：提供可编辑 SVG 时先复制到 `/app/work` 并保持原文件不动；先运行 `python "$SKILL_ROOT/scripts/svg_inspect.py" --source /app/work/source.svg --report /app/work/svg-inventory.json` 检查对象 ID、文本与 `<tspan>` 子标记；若目标元素缺少稳定 ID，再运行 `python "$SKILL_ROOT/scripts/svg_inspect.py" --source /app/work/source.svg --output-with-ids /app/work/source-with-ids.svg --report /app/work/svg-inventory.json` 生成派生工作副本（原源文件不动、已有 ID 不重命名、文本/几何保留；副本会重新序列化格式），然后用 `scripts/edit_svg.py` 编辑该副本并保留无关 ID/关系/几何/字节。根 `<svg>` 的 `width`/`height`/`viewBox` 等属性用选择器 `__root__`（禁止改 `id`）；含 `<tspan>` 子元素的 `<text>` 可直接替换内部文本（保留 `<text>` 的 ID 与安全属性，但会移除子 tspan 及其多行样式/ID，优先编辑叶子 `<tspan>` ID）。否则从实际来源派生 `/app/output/pathway-spec.json`，运行 `scripts/build_pathway.py --spec ... --output /app/output/pathway.svg`（官方运行时不要加 `--strict`，布局警告记录而非阻塞）。
4. **真实渲染**：先写好含 `sources`、`elements`、`changes`、`exports: []` 的 `/app/output/provenance.json`，再运行
   `python "$SKILL_ROOT/scripts/render_svg.py" --svg /app/output/pathway.svg --pdf /app/output/pathway.pdf --png /app/output/pathway.png --provenance /app/output/provenance.json --report /app/output/render-report.json --dpi 300`
   `--renderer auto` 自动依次尝试 PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium；不要等待或安装不可用渲染器，始终保留可编辑 SVG，禁止改扩展名或用位图替代矢量。
5. **检查真实预览并诚实记录**：实际查看渲染出的 PNG/PDF（箭头/抑制端点、方向、分区/跨膜、交叉、缺字、图例一致性），将观察与缺陷写入 provenance、`--render-log` 输出或 `result.json`，不要宣称未观察的检查。
6. **收尾合同即停**：补齐 `result.json` 合同字段、`main_result`、`artifacts`（当前路径与 sha256）、`sources`、`uncertainty`、`limitations` 和 change records，设置诚实 status，运行 `python "$SKILL_ROOT/scripts/contract_guard.py" validate --case /input/case.json --result /app/output/result.json --output-root /app/output` 后停止。警告或高级校验（builder warnings、`validate_pathway.py` 报告等）应记录到 `validation.json`/limitations，不得阻塞已可用交付物；只有未解决的必要生物学/导出项才使状态保持 `partial`/`failed`。作者 unittest 不属于官方案例执行步骤，不得阻塞交付。

## Trigger boundary

Trigger for biological mechanism diagrams, signaling/regulatory pathways, receptor-to-nucleus cascades, molecular complexes, transport, cellular compartments, or source-preserving edits to these. A nearby **non-trigger** is performing statistical analysis, judging experimental logic, designing experiments, writing a review, making a numerical data chart, or creating decorative biomedical artwork.

## Runtime contract (mandatory)

1. Read actual `/input/case.json`, `/input/task.md`, all supplied primary papers/materials/artifacts, and `environment/resources.yaml` when present. For a task referencing `figure03` or another figure, inspect the actual primary biological source rather than trusting a label or extracted answer layer.
2. Read `case.json.output_contract` before authoring output. Create `/app/work` and `/app/output`. Preserve exact `case_id` and **every original output_contract field and expected type** in `/app/output/result.json`; do not substitute a fixed personal schema.
3. Save an honest partial result and entity/edge evidence ledger early; create the initial contract shell with `scripts/contract_guard.py scaffold` when `result.json` does not yet exist. Update atomically as artifacts improve. Keep working files/logs in `/app/work` and final outputs in `/app/output`. Record sources/locators, uncertainty, changes, observed tool versions, and export checks. Do not invent entities, interactions, expression values, software state, human confirmation, or scores.
4. Deliver real editable SVG and genuinely rendered PDF/PNG previews, plus other requested editable formats. Use `scripts/render_svg.py` auto fallbacks (PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium) rather than waiting for one renderer. Never rename formats or embed a screenshot as the editable figure. Retain runtime artifacts even if final JSON validation fails.

Use [references/method.md](references/method.md) and scripts via paths relative to the actual skill root, normally `/skills/weekly-skill`.

## Inputs and dependencies

- Required: actual case/task and primary source material; requested diagram/edit/export constraints.
- Optional: existing SVG/draw.io/PPTX, source figure, naming tables, supplied expression/significance/confidence/time data.
- Python 3.9+ standard library runs `build_pathway.py`, `svg_inspect.py`, `edit_svg.py`, `validate_pathway.py`, and `contract_guard.py`.
- `render_svg.py` renders the exact SVG to real PDF/PNG with observed metadata via an available backend: PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium (`--renderer auto`), or an explicit backend. Discover actual versions and fonts; do not assume them, install globally, or use credentials. Font/color/DPI inspection requires separate actual tools and observations.

## Procedure

1. **Inventory primary evidence.** Record path, SHA-256, source/version, parser/tool, and exact page/figure/table/panel locators. Extract the actual PDF; flag OCR uncertainty. Preserve originals and distinguish primary-source statements from supplied numeric overlays.
2. **Disambiguate entities.** Record exact gene, protein, complex, family member, cell type, small molecule, species, alias/old name, and external ID only when supported. Do not merge gene and protein, complex and subunit, or family and member merely because names look similar. Keep naming/style species-appropriate; do not guess italics or prefixes.
3. **Create an edge ledger before layout.** For each interaction record source entity, target entity, relation, direction, compartment, evidence locator/strength, and uncertainty. Distinguish activation, inhibition, binding, phosphorylation, ubiquitination/other modification, recruitment, and transport. Binding is not automatically directional. An unknown relation or direction remains explicitly unknown.
4. **Constrain topology and compartments.** Preserve upstream/downstream order, branches, feedback loops, receptor/membrane placement, extracellular/cytoplasmic/nuclear location, and transport across boundaries. A clean layout never justifies moving an entity to another compartment or reversing an edge.
5. **Audit visual encodings.** Map color, size, line width, shape, and grouping to supplied expression, significance, confidence, time, or entity categories only. Legend, figure, and source data must contain the same categories and values. Use redundant line/endpoint cues, not color alone, for regulation.
6. **Edit or build deterministically.** For existing editable art, copy it to `/app/work`, keep the original untouched, and inspect the working copy first with `scripts/svg_inspect.py --source ... --report ...` (root attributes, IDs, text, `<tspan>` spans, missing IDs, guidance). If target elements lack stable IDs, create a **derived working copy** with `--output-with-ids /app/work/source-with-ids.svg`: existing IDs are preserved, text and geometry are unchanged, and the original source is not modified; the derived copy is re-serialized, so formatting/namespace prefixes/comments may differ. Preserve unrelated IDs, geometry, labels, groups, style, and source bytes in source-preserving edits; log before/after values. Use `scripts/edit_svg.py` for sparse leaf-text/attribute edits to the working/derived copy without overwriting the original; `edit_svg.py` supports selector `"__root__"` for root `<svg>` attributes such as `width`/`height`/`viewBox` (remove with `"remove": true`; `id` replacement forbidden) and replacing inner text of a `<text>` containing `<tspan>` children while preserving the `<text>` id/attributes (child tspans and their styling/IDs are removed; report records `child_markup_replaced`, `replaced_child_elements`, `removed_child_ids`, and a warning; prefer a leaf `<tspan>` id when multi-line styling matters). Rebuild builder-generated art from its changed spec. For a new diagram, derive a JSON spec and run `scripts/build_pathway.py` without `--strict` in official runs (with `--strict`, the SVG is retained but warnings return exit 2; record warnings rather than block delivery). Choose ports/`via` for important interactions, mark cross-compartment transport explicitly, and resolve material warnings when feasible; if a warning persists, keep the usable SVG and record it honestly in `validation.json`/`result.json` limitations. The builder emits stable IDs, fitted editable text, obstacle-aware orthogonal routes, explicit edge semantics, compartment constraints, evidence attributes, and a matching relation/uncertainty legend. It routes to actual hexagon mid-vertices and warns on positive-area node overlaps as well as edge/annotation collisions.
7. **Render and inspect.** Export the exact current SVG with `scripts/render_svg.py --svg ... --pdf ... --png ... --provenance ... --report ...` using requested dimensions, DPI, fonts, line widths, and color settings; add every case-requested target format when an actual tool supports it. `--renderer auto` tries PyMuPDF/CairoSVG/Inkscape/rsvg-convert/Playwright in order; do not wait for or install an unavailable renderer. Check arrow/bar endpoints, direction, crossings, compartment membership, glyph rendering, legends, labels, and crowding in both previews and record honest observations in provenance/`render-log.json`/`result.json`. Correct the editable source/spec and rerender when feasible; never patch previews only. Record each export's `path`, `renderer`, `version`, `command`, current `source_sha256`, and output `sha256` (render_svg.py writes these); stale-source or stale-output records fail validation.

## Output set

Use contract-required names first. Otherwise provide:

- `pathway.svg`: layered editable source with selectable labels and semantic data attributes;
- `pathway.pdf` and `pathway.png`: real renders from the same source;
- `pathway-spec.json`: deterministic rebuild input when the builder is used;
- `provenance.json`: sources, entity/edge/location/encoding evidence, versions, changes, and export observations;
- `render-report.json`: actual renderer selection/version, source hash, export records and success/failure counters from `render_svg.py --report`;
- `validation.json`: actual automated check report (advanced checks; warnings/failures recorded);
- `result.json`: exact case contract fields, `case_id`, main artifacts, honest status, sources, uncertainty, limitations, and change records (validated with `contract_guard.py`).

Working records such as `svg-inventory.json` (inventory plus derived-copy ID map) and `edit-report.json` (edit hashes, before/after changes, warnings) belong in `/app/work` or next to provenance when useful for traceability; they are not substitutes for `result.json`.

## Failure handling

- **Missing evidence:** save the partial ledger/spec/result, identify the missing entity/edge/location, and do not import a remembered pathway.
- **Name ambiguity or conflicting sources:** retain aliases as distinct claims with locators and versions; follow explicit case precedence or leave unresolved. Never silently merge entities.
- **Unknown relation/direction/localization:** omit or draw a clearly labeled unknown connector/location only when useful; record uncertainty and do not turn it into activation.
- **Data/legend conflict:** preserve actual source values and categories, flag the conflict, and stop affected encoding rather than recoloring to fit.
- **Missing font/renderer or crowding:** keep valid editable partials, let `render_svg.py --renderer auto` try PyMuPDF/CairoSVG/Inkscape/rsvg-convert/Playwright without waiting or installing anything, disclose exact failed exports/unmet constraints, and use panels/callouts without deleting required biology.
- **Warnings or advanced validation failures:** record exact warning/failure text in `validation.json`/`result.json` limitations; do not discard usable SVG/PDF/PNG or loop indefinitely. Keep honest `partial`/`failed` status when a required biological or export item is unresolved.
- **Unsafe or failing SVG edit target:** `svg_inspect.py` exits nonzero on invalid XML, duplicate IDs, or colliding source/output/report paths; `edit_svg.py` exits nonzero on missing/duplicate IDs, stable-ID replacement, non-tspan child markup, overlapping/duplicate edits, or colliding paths, without rewriting the source or output. Create a derived copy with `--output-with-ids` for missing IDs, choose a leaf `<tspan>`/`<text>` target, or record the exact failure; never redirect `--report` or `--output` onto the original source.

## Self-check

Finalize the exact contract first (fast, required for official delivery):

```bash
python "$SKILL_ROOT/scripts/contract_guard.py" validate \
  --case /input/case.json --result /app/output/result.json --output-root /app/output
```

Then, when time permits, run the advanced structural validator and save its report:

```bash
python "$SKILL_ROOT/scripts/validate_pathway.py" \
  --case /input/case.json --result /app/output/result.json \
  --spec /app/output/pathway-spec.json --svg /app/output/pathway.svg \
  --pdf /app/output/pathway.pdf --png /app/output/pathway.png \
  --provenance /app/output/provenance.json --report /app/output/validation.json
```

For a source-preserving edit without a builder spec, omit optional `--spec`; generic editable-SVG, provenance, contract, and current-export checks still run, but edge/compartment semantics require independent source review. If the advanced validator reports warnings/failures, save the report and record them honestly in `result.json` limitations; fix contract/current-hash/artifact issues when feasible, but do not block usable SVG/PDF/PNG deliverables or loop indefinitely. Independently compare every node/edge/compartment with primary evidence, inspect both previews, and confirm a label can be edited without altering unrelated topology. After editing, re-run `svg_inspect.py` on the edited SVG (or diff the edit report and inventory) to confirm unchanged IDs/text/geometry and check whether any `removed_child_ids` are still cited in provenance. Automated geometry/export checks do not prove biological correctness.

Author regression tests (`python -m unittest discover -s tests -v` from the installed skill root) are for maintainers/CI, NOT required during official case execution, and must not block delivery.

## Minimal invocation — illustrative only, not a formal result

A reusable synthetic input and explicitly illustrative editable SVG are in `examples/synthetic-spec.json` and `examples/synthetic.svg`; see `examples/README.md`. They are not official answers, biological claims, or completed case outputs.

```bash
SKILL_ROOT=/skills/weekly-skill
python "$SKILL_ROOT/scripts/build_pathway.py" \
  --spec "$SKILL_ROOT/examples/synthetic-spec.json" --output /app/output/pathway.svg
# Official runtime omits --strict so warnings are recorded, not blocking.
# For a real case, use its source-derived spec and keep the exact final rebuild
# input as /app/output/pathway-spec.json.
# Render the exact SVG with --provenance and --report as in the quick path.
```

For an existing-SVG edit, inspect the working copy first and create a derived ID copy when targets lack stable IDs (the original source is never modified):

```bash
SKILL_ROOT=/skills/weekly-skill
python "$SKILL_ROOT/scripts/svg_inspect.py" \
  --source /app/work/source.svg --report /app/work/svg-inventory.json
python "$SKILL_ROOT/scripts/svg_inspect.py" \
  --source /app/work/source.svg --output-with-ids /app/work/source-with-ids.svg \
  --report /app/work/svg-inventory.json
```

The illustrative operation input is a non-empty array (or `{"operations":[...]}`) whose items contain either `{"id":"label-1","text":"source-supported replacement","reason":"requested correction","source_ids":["paper-1"],"actor":"agent"}` or `{"id":"label-1","attribute":"fill","value":"#ffffff"}` (attribute removal uses `"remove":true`). `"id":"__root__"` targets root `<svg>` attributes such as `width`/`height`/`viewBox` and never permits `id` replacement. Replacing text on a `<text>` that has only `<tspan>` children preserves the `<text>` id/attributes, removes the child tspans and their styling/IDs, and records `child_markup_replaced`, `replaced_child_elements`, `removed_child_ids`, plus a report warning; prefer a leaf `<tspan>` id when multi-line styling matters. Ordinary leaf text/attribute edits remain byte-preserving outside the changed span. Illustrative outputs are an edited SVG plus hash/change/warning report:

```bash
python "$SKILL_ROOT/scripts/edit_svg.py" \
  --source /app/work/source-with-ids.svg --operations /app/work/edits.json \
  --output /app/output/pathway.svg --report /app/output/edit-report.json
```

The specification and edits must be extracted from the current case sources. These are only interface examples, not prepared answers or official test outputs. `edit_svg.py` rejects duplicate/missing IDs, stable-ID replacement, non-tspan child markup, overlapping edits, and source/output/report path collisions, removing whole attributes on `"remove":true` and exiting nonzero without rewriting the source or output.

## Observed records, not gain claims

Builder stdout reports actual node/edge/compartment/warning counts; `svg_inspect.py --report` records the actual source hash, IDs, texts, spans, missing IDs, and derived-copy ID map; `render_svg.py --report` records actual renderer/version, export hashes, and counters; edit reports record actual hashes, changed objects, and warnings; validation reports actual checks. Record elapsed time, manual edit items, and rebuild/rerender counts only when observed under identical inputs and tool permissions. These are reproducibility records, not a claimed quality/efficiency gain over a baseline Agent; the platform supplies any comparison.

## Limitations

The builder supports common compartment, node, directed/undirected interaction, orthogonal/polyline, and legend primitives. It does not infer mechanisms, resolve biological nomenclature, calculate statistics, perform automatic semantic verification, or guarantee journal compliance. Text fit is a deterministic estimate, not actual renderer font metrics. Routing avoids rectangular node obstacles but does not guarantee crossing-free feedback or publication-quality membrane geometry; crowded feedback and specialized glyphs may require manual editable-spec/SVG work. `render_svg.py` auto fallback availability depends on the runtime; PyMuPDF/CairoSVG/Inkscape/rsvg/Playwright can differ in font substitution, text metrics, transparency, and page sizing, so preview inspection remains necessary. `contract_guard.py` validates contract fields, types, artifact existence/hashes, and honest status only, not biological correctness. PNG/PDF structural checks do not establish visual quality, DPI/color compliance, or font embedding. `svg_inspect.py --output-with-ids` produces a re-serialized derived working copy (IDs added only; existing IDs, text content, and geometry values preserved, while formatting/namespace prefixes/comments may be normalized) and never modifies the original source; parent `<text>` replacement simplifies multi-line tspan markup, and `edit_svg.py` supports UTF-8 SVG only (a UTF-8 BOM is preserved). Visual and primary-source review remain essential. Official runs do not require author unittest execution.
