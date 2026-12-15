---
name: scientific-data-chart-editing
description: Create, restyle, annotate, or edit scientific data charts while preserving exact source-data-to-mark mappings. Use for 科研数据图表、柱状图、折线图、散点图、图例与单位核验、源字段回溯、可编辑 SVG 和投稿导出; not for choosing statistical tests, judging significance methods, designing experiments, non-data concept diagrams, or artistic visualization.
---

# Scientific data chart editing

Preserve the chain **actual data → physical row/field mapping → editable chart → annotation/export checks**. A visually plausible chart is unacceptable when values, units, series, errors, or source rows cannot be reconciled.

## 官方运行时快速路径

官方回合使用 3 个固定案例、64 次请求、900 秒、16384 tokens/response；必须交付真实可编辑 SVG/PDF/PNG 与 source-preserving edit。每个案例先按本节推进，先出可用交付物再增量改进：

1. **读事实与合同**：读取 `/input/case.json`、`/input/task.md`、`environment/resources.yaml` 和所有实际数据/材料/可编辑源，先确认 `case.json.output_contract` 的字段名、类型、`case_id` 与要求文件名。
2. **先落诚实骨架**：`result.json` 尚不存在时立即运行 `python "$SKILL_ROOT/scripts/contract_guard.py" scaffold --case /input/case.json --result /app/output/result.json`，保留每个原始合同字段/类型并以 `partial` 起步；之后原子更新，不覆盖原合同、不编造数据。
3. **保留源或从实际数据构建**：提供可编辑 SVG 时先复制到 `/app/work`，用 `scripts/edit_svg.py` 做稀疏编辑并保留无关字节/ID，并按实际来源补齐等价 mapping；否则从实际 CSV/字段派生 `/app/output/chart-spec.json`，运行 `scripts/build_chart.py --data ... --spec ... --output /app/output/chart.svg --mapping /app/output/data-mapping.json`（自动生成物理行/字段 mapping；官方运行时不要加 `--strict`，布局警告记录而非阻塞）。
4. **真实渲染**：先确保 `/app/output/data-mapping.json` 存在且含 `sources`、`marks`、`annotations`、`changes`、`exports: []`（builder 用 `--mapping` 生成；源保持编辑时按实际来源/标注补齐等价 mapping），再用 `scripts/render_svg.py` 渲染当前 SVG 并同步 `exports`：
   `python "$SKILL_ROOT/scripts/render_svg.py" --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png --provenance /app/output/data-mapping.json --report /app/output/render-report.json --dpi 300`
   `--renderer auto` 自动依次尝试 PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium；不要等待或安装不可用渲染器。也可改用 `render_chart.py --renderer auto`（现已支持 PyMuPDF → CairoSVG → Inkscape 及显式 `command`），它同样保留 mapping/validation 并写出 `export-report.json`；保留可编辑 SVG，禁止改扩展名或位图替代。
5. **检查真实预览并诚实记录**：实际查看渲染出的 PNG/PDF（裁剪、重叠、缺字、刻度/单位、图例、误差线与标注），将观察与缺陷写入 mapping/provenance、`--render-log` 或 `result.json`，不要宣称未观察的检查。
6. **收尾合同即停**：补齐 `result.json` 合同字段、`main_result`、`artifacts`（当前路径与 sha256）、`sources`、`uncertainty`、`limitations` 和 change records，设置诚实 status，运行 `python "$SKILL_ROOT/scripts/contract_guard.py" validate --case /input/case.json --result /app/output/result.json --output-root /app/output` 后停止。警告或高级校验（builder warnings、`validate_chart.py` 报告等）应记录到 `validation.json`/limitations，不得阻塞已可用交付物；只有未解决的必要数据/导出项才使状态保持 `partial`/`failed`。作者 unittest 不属于官方案例执行步骤，不得阻塞交付。

## Trigger boundary

Trigger for creating or editing scientific bar, line, scatter, box, heatmap, or multi-panel charts; adapting chart style to a journal; checking axes, units, legends, error bars, significance annotations, sample sizes, or data provenance. A nearby **non-trigger** is selecting a statistical model, deciding whether a significance calculation is valid, designing an experiment, or drawing a non-data mechanism/concept illustration. The bundled builder implements only linear one-panel bar/line/scatter charts; do not claim that its other trigger scenarios are automated chart types.

## Runtime contract (mandatory)

1. Read actual `/input/case.json`, `/input/task.md`, all provided data/materials/artifacts, and `environment/resources.yaml` when present. Actual source data and papers are truth; do not infer values from filenames or domain labels.
2. Inspect `case.json.output_contract` first. Create `/app/work` and `/app/output`. Preserve every original contract field and its expected type in `/app/output/result.json`, with exact `case_id`. Do not impose a fixed replacement schema.
3. Save an honest partial result and data-mapping ledger early (create the contract shell with `scripts/contract_guard.py scaffold` when `result.json` does not yet exist), then update atomically. Keep intermediates/logs in `/app/work` and final deliverables in `/app/output`. Record sources, uncertainty, change records, observed tool versions, and export checks. Never invent data, statistical annotations, software state, human confirmation, or scores.
4. Deliver a real editable SVG and genuinely rendered PDF/PNG previews. Use `scripts/render_svg.py` auto fallbacks (PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium) or `render_chart.py` auto (PyMuPDF → CairoSVG → Inkscape) rather than waiting for one renderer. Additional Office/vector outputs must also remain editable. Keep runtime artifacts even if result JSON validation fails. Missing exports and failed checks must remain visible in status and limitations.

Resolve [references/method.md](references/method.md) and scripts relative to the actual installed skill root, normally `/skills/weekly-skill`, never an author-specific path.

## Inputs and dependencies

- Required: actual case/task, source table(s) or supplied editable chart, requested chart/edit/export constraints.
- Optional: source paper/figure, existing SVG/PPTX, style/template, supplied error/significance tables.
- Python 3.9+ standard library runs `build_chart.py`, `edit_svg.py`, `validate_chart.py`, `validate_common.py`, and `contract_guard.py`. The bundled builder accepts UTF-8 CSV with an optional BOM.
- `render_svg.py` renders the exact SVG to real PDF/PNG with observed metadata via an available backend: PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium (`--renderer auto`), updating provenance `exports` and writing `--report`. `render_chart.py` also supports PyMuPDF/CairoSVG/Inkscape in auto mode plus an explicit no-shell custom command, writing chart-specific `export-report.json`. Neither installs a renderer. Discover renderer/font versions at runtime. Font embedding, color-mode, DPI-metadata, and advanced format compliance require separate actual tools and observations.

## Procedure

1. **Inventory without mutation.** Record path, SHA-256, byte size, source/data version, delimiter/encoding, headers, and actual physical row identifiers. For PDFs, extract the actual page/figure/table and flag OCR. Preserve original files unchanged.
2. **Classify supplied quantities.** Distinguish raw observations, already calculated summaries, provided uncertainty intervals, and annotations. This skill maps them; it does not choose a test, recompute significance, or silently turn SD/SE/CI into one another.
3. **Create a bidirectional mapping.** For every mark record source file/hash, header, physical CSV start/end lines, x/y/series/error fields, verbatim and parsed source values, and resulting SVG mark ID. CSV record 1 normally starts at physical line 2 when a one-line header is present; quoted multiline records and multiline headers are located by the parser rather than assumed. For existing charts, map every edited mark/label to its source before changing style.
4. **Check semantics before style.** Confirm scientific entity spelling, x/y roles, category and series order, units and scale, error-bar meaning, sample-size and significance text against their sources. No fabricated units, ticks, categories, values, or legend entries.
5. **Edit or build deterministically.** For an existing SVG, use `scripts/edit_svg.py` for sparse leaf-text/attribute edits; it preserves unrelated UTF-8 bytes, stable IDs, and the original file and emits before/after hashes. Style-only edits must not alter source attributes or mark geometry. Data/value updates require rebuilding geometry from the new source version. Builder-generated charts should be changed in their spec and rebuilt.
6. **Generate supported charts.** Write a spec and run `scripts/build_chart.py --mapping ...` without `--strict` in official runs (with `--strict`, the SVG/mapping are written but warnings return exit 2; record these warnings rather than blocking delivery). The builder reserves title, wrapped legend/error label, ticks, axis labels, category labels, and footnotes before computing plot bounds. It fails rather than clipping impossible text. All admitted CSV records produce exactly one mark; duplicate bar category/series cells and unused configured series/categories are errors. `line_order=source` preserves record order; `line_order=x` uses stable x/row order. Resolve material warnings when feasible; otherwise retain the usable chart and record them honestly.
7. **Apply reusable style.** Keep style separate from data. Configure dimensions, fonts, colors, marker radius, line width, background, and series/category order in the spec. Match the requested journal/template where supported. Do not let color be the only series cue when distinguishable markers/line styles are needed; the basic builder does not automatically assign multiple marker shapes or dash styles.
8. **Render and reconcile.** Preferred: run `scripts/render_svg.py --svg ... --pdf ... --png ... --provenance /app/output/data-mapping.json --report /app/output/render-report.json` to render the exact current SVG and update observed export records/hashes in the mapping; alternative: `scripts/render_chart.py --renderer auto` (now PyMuPDF → CairoSVG → Inkscape, plus explicit `command`) writes chart-specific `export-report.json`. Inspect clipping, overlap, glyph substitution, legend placement, error bars, ticks, and annotations, and record honest observations. Run the validator when time permits to reconcile every source row, verbatim value, bar/point/error geometry, line connectivity, legend, current source hash, and current export hash; if it reports warnings/failures, save `validation.json` and record them honestly in `result.json` limitations rather than blocking usable deliverables. Visually inspect both previews. Fix the editable source/spec and rerender when feasible rather than patching a bitmap.

For boxplots, heatmaps, log axes, asymmetric errors, or multi-panel layouts, the bundled builder is not applicable. Use an actual available plotting implementation with equivalent row/mark evidence and real exports, or return a partial result identifying the unsupported requested capability; never substitute a different chart type.

## Output set

Follow contract-required names first. Otherwise provide:

- `chart.svg`: editable vector marks and selectable text with stable IDs and physical-source-row attributes;
- `chart.pdf` and `chart.png`: real renders of that exact source;
- `chart-spec.json`: deterministic chart/style specification when the builder is used;
- `data-mapping.json`: current source version/hash, fields, bidirectional row-to-mark links, annotations, changes, and observed exports;
- `render-report.json` / `export-report.json`: actual renderer selection/versions, commands, structural checks, counters, and failures from `render_svg.py` or `render_chart.py`;
- `validation.json`: actual contract/mapping/geometry/export check report (advanced checks; warnings/failures recorded);
- `result.json`: exact contract fields plus `case_id`, honest status, main artifacts, sources, uncertainty, limitations, and change records (validated with `contract_guard.py`).

The builder's `--mapping` option creates the initial source/mark ledger and counters. Enrich `annotations` with actual source locators for titles, units, significance, sample sizes, and notes; an empty annotation array is not evidence that those annotations were source-checked.

## Failure handling

- **Missing columns/data:** stop numeric construction for affected marks, list exact headers and missing fields, and save the partial contract/ledger. Do not impute values.
- **Blank/ragged records, empty/non-finite numeric cells, or negative supplied errors:** reject them with physical source-line locators; skip only under an explicit case rule with a disclosed admitted-row mapping and corresponding transparent validation.
- **Conflicting data/labels/legend:** preserve both sources and versions, apply explicit case precedence, otherwise mark unresolved. Never silently rename a series to make it fit.
- **Long labels or crowding:** preserve scientific labels; widen the canvas, allow additional category lines, or simplify decoration. The builder errors if deterministic constraints cannot be met. Do not delete required marks.
- **Missing font/renderer:** keep SVG/spec/mapping, let `render_svg.py --renderer auto` (or `render_chart.py --renderer auto`) try PyMuPDF/CairoSVG/Inkscape/rsvg/Playwright without waiting or installing anything, use an environment-approved fallback without claiming font equivalence, and report missing exports/glyphs as unresolved.
- **Renderer failure:** both renderers remove stale success records before rendering, retain any independently successful current export, record each failure, and return nonzero. Never rename another file into PDF/PNG. Keep usable exports and record failures honestly.
- **Warnings or advanced validation failures:** record exact warning/failure text in `validation.json`/`result.json` limitations; do not discard usable SVG/PDF/PNG or loop indefinitely. Keep honest `partial`/`failed` status when a required data mapping or export item is unresolved.

## Self-check

Finalize the exact contract first (fast, required for official delivery):

```bash
python "$SKILL_ROOT/scripts/contract_guard.py" validate \
  --case /input/case.json --result /app/output/result.json --output-root /app/output
```

Then, when time permits, run the advanced structural validator and save its report:

```bash
python "$SKILL_ROOT/scripts/validate_chart.py" \
  --case /input/case.json --result /app/output/result.json \
  --data /path/to/actual/source.csv --spec /app/output/chart-spec.json \
  --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png \
  --provenance /app/output/data-mapping.json --report /app/output/validation.json
```

If the advanced validator reports warnings/failures, save the report and record them honestly in `result.json` limitations; fix contract/current-hash/artifact issues when feasible, but do not block usable SVG/PDF/PNG deliverables or loop indefinitely. Also view rendered output, test that one label/mark remains editable, and independently compare annotations with supplied material. The validator checks structural source-value fidelity, not statistical appropriateness, visual quality, or journal compliance.

Author regression tests (`python -m unittest discover -s tests -v` from the installed skill root) are for maintainers/CI, NOT required during official case execution, and must not block delivery.

## Minimal invocation — synthetic illustration only

From the installed skill root:

```bash
python scripts/build_chart.py \
  --data examples/synthetic-data.csv --spec examples/synthetic-spec.json \
  --output /app/output/chart.svg --mapping /app/output/data-mapping.json

python scripts/render_svg.py \
  --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png \
  --provenance /app/output/data-mapping.json --report /app/output/render-report.json --dpi 300

# Alternative chart-specific renderer (also PyMuPDF -> CairoSVG -> Inkscape auto):
python scripts/render_chart.py \
  --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png \
  --provenance /app/output/data-mapping.json --report /app/output/export-report.json \
  --renderer auto --dpi 300
```

Official runtime omits `--strict` on the builder so layout warnings are recorded, not blocking. The packaged `examples/synthetic.svg` and `examples/synthetic-mapping.json` are explicitly synthetic interface illustrations, not formal case results. See `examples/README.md` for the edit interface. Real case CSV/specifications must be derived from actual inputs.

For a sparse edit to existing SVG, illustrative operations are `[{"id":"label-1","text":"source-supported replacement","reason":"requested correction","source_ids":["src-1"],"actor":"agent"}]`:

```bash
python scripts/edit_svg.py --source /app/work/original.svg \
  --operations /app/work/edits.json --output /app/output/chart.svg \
  --report /app/output/edit-report.json
```

The standard chart validator's complete mode expects a builder spec and its current CSV. For an unrelated external SVG, retain equivalent mapping evidence and perform applicable structural/source checks rather than claiming this builder validator covers it.

## Observed records, not gain claims

Builder stdout reports observed `source_rows`, `marks`, `series`, `data_sha256`, and warnings. Export reports count actual successes/failures; `render_svg.py --report` records actual renderer/version, export hashes, and counters. Validation reports actual checks. Record manual edit items, rebuild/rerender attempts, and elapsed time only when actually observed under the same input/version/export settings. These counters support reproducibility; they do **not** establish a quality or efficiency gain over a baseline Agent. The platform must supply any comparative result.

## Limitations

The standard-library builder supports one-panel linear bar, line, and scatter charts, categorical/numeric x as documented, and optional supplied nonnegative symmetric errors. It does not fit models, calculate descriptive/inferential statistics, infer error meanings, aggregate duplicate bar cells, perform log transforms, implement boxplots/heatmaps/pie charts/multi-panel layouts, or guarantee font/color/journal compliance. Text fit uses deterministic estimated character widths, not renderer font metrics. `render_svg.py`/`render_chart.py` auto fallback availability depends on the runtime; PyMuPDF/CairoSVG/Inkscape/rsvg/Playwright can differ in font substitution, text metrics, transparency, and page sizing, so preview inspection remains necessary. `contract_guard.py` validates contract fields, types, artifact existence/hashes, and honest status only, not statistical or visual correctness. Export/validator checks establish real file structure and current hashes, not visual quality, DPI metadata, font embedding, RGB/CMYK, transparency, or that selected fields answer the scientific question. Official runs do not require author unittest execution.
