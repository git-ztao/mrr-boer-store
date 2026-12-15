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
3. **保留源或从实际数据构建（按图型选路径）**：
   - **已有可编辑 SVG**：先复制到 `/app/work`，运行 `python "$SKILL_ROOT/scripts/svg_inspect.py" --source /app/work/original.svg --report /app/work/svg-inventory.json` 清点 ID/文本/形状；目标缺少 ID 时追加 `--output-with-ids /app/work/working.svg` 生成仅补确定性 ID 的派生工作副本（不改几何/样式/文本/既有 ID），再用 `scripts/edit_svg.py` 做稀疏源保持编辑并保留无关字节/ID，按实际来源补齐等价 mapping。清点报告不证明视觉重叠或科学含义。
   - **简单线性单面板 bar/line/scatter**：从实际 CSV/字段派生 `/app/output/chart-spec.json`，运行 `python "$SKILL_ROOT/scripts/build_chart.py" --data ... --spec ... --output /app/output/chart.svg --mapping /app/output/data-mapping.json`（stdlib；官方运行时不加 `--strict`，布局警告记录而非阻塞）。
   - **box / heatmap / 多面板 / 对数轴 / 复杂标注 / 误差线（含非对称）**：从实际表格与字段派生 JSON spec，运行 `python "$SKILL_ROOT/scripts/matplotlib_chart.py" --data ... --spec ... --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png --mapping /app/output/data-mapping.json`（需要已安装 matplotlib+numpy 的 scientific-python 运行时；一次直接生成真实可编辑 SVG（`svg.fonttype='none'`）、PDF、PNG 及含 sources/panels/marks/lines/cells/boxes/outputs/hashes/limitations 的 source-to-artist mapping，无需再单独渲染）。如需复用期刊或团队样式，追加 `--style-profile /app/work/style-profile.json`；也可在 spec 中写相对 `style_profile` 路径。显式 spec 样式键优先于 profile，mapping 记录 profile 路径/哈希、继承键与被 spec 覆盖键。`render_svg.py` 仍是 SVG 编辑/已有图表的渲染兜底。
   - 决策规则：仅简单线性单面板柱/线/散点且不需要复杂标注时优先 `build_chart.py`；出现箱线图、热图、多面板、log 轴、多序列误差线/非对称误差、复杂标注或统一矢量导出时用 `matplotlib_chart.py`；已有 SVG 的源保持编辑用 `svg_inspect.py` + `edit_svg.py`。
4. **真实渲染**：
   - `matplotlib_chart.py` 已直接写出经结构校验的 SVG/PDF/PNG 并在 mapping 中记录当前 hashes/exports，不需要再调用 `render_svg.py`；仍需实际查看 PNG/PDF 预览。
   - 对 `build_chart.py` 生成的 SVG 或编辑后的已有 SVG：先确保 `/app/output/data-mapping.json` 存在且含 `sources`、`marks`、`annotations`、`changes`、`exports: []`（builder 用 `--mapping` 生成；源保持编辑时按实际来源/标注补齐等价 mapping），再用 `scripts/render_svg.py` 渲染当前 SVG 并同步 `exports`：
     `python "$SKILL_ROOT/scripts/render_svg.py" --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png --provenance /app/output/data-mapping.json --report /app/output/render-report.json --dpi 300`
     `--renderer auto` 自动依次尝试 PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium；不要等待或安装不可用渲染器。也可改用 `render_chart.py --renderer auto`（PyMuPDF → CairoSVG → Inkscape 及显式 `command`），它同样保留 mapping/validation 并写出 `export-report.json`；保留可编辑 SVG，禁止改扩展名或位图替代。
5. **检查真实预览并诚实记录**：实际查看渲染出的 PNG/PDF（裁剪、重叠、缺字、刻度/单位、图例、误差线与标注），将观察与缺陷写入 mapping/provenance、`--render-log` 或 `result.json`，不要宣称未观察的检查。
6. **收尾合同即停**：补齐 `result.json` 合同字段、`main_result`、`artifacts`（当前路径与 sha256）、`sources`、`uncertainty`、`limitations` 和 change records，设置诚实 status，运行 `python "$SKILL_ROOT/scripts/contract_guard.py" validate --case /input/case.json --result /app/output/result.json --output-root /app/output` 后停止。警告或高级校验（builder warnings、`validate_chart.py` 报告等）应记录到 `validation.json`/limitations，不得阻塞已可用交付物；只有未解决的必要数据/导出项才使状态保持 `partial`/`failed`。作者 unittest 不属于官方案例执行步骤，不得阻塞交付。

## Trigger boundary

Trigger for creating or editing scientific bar, line, scatter, error-bar, box, heatmap, or multi-panel charts; adapting chart style to a journal; checking axes, units, legends, error bars, significance annotations, sample sizes, or data provenance. A nearby **non-trigger** is selecting a statistical model, deciding whether a significance calculation is valid, designing an experiment, or drawing a non-data mechanism/concept illustration. The stdlib `build_chart.py` implements only linear one-panel bar/line/scatter charts; `matplotlib_chart.py` adds errorbar, box, heatmap, multi-panel, log axes, limits, annotations, and shared/panel legends when installed matplotlib+numpy are available. Do not claim either tool chooses a statistical test or certifies journal/visual compliance.

## Runtime contract (mandatory)

1. Read actual `/input/case.json`, `/input/task.md`, all provided data/materials/artifacts, and `environment/resources.yaml` when present. Actual source data and papers are truth; do not infer values from filenames or domain labels.
2. Inspect `case.json.output_contract` first. Create `/app/work` and `/app/output`. Preserve every original contract field and its expected type in `/app/output/result.json`, with exact `case_id`. Do not impose a fixed replacement schema.
3. Save an honest partial result and data-mapping ledger early (create the contract shell with `scripts/contract_guard.py scaffold` when `result.json` does not yet exist), then update atomically. Keep intermediates/logs in `/app/work` and final deliverables in `/app/output`. Record sources, uncertainty, change records, observed tool versions, and export checks. Never invent data, statistical annotations, software state, human confirmation, or scores.
4. Deliver a real editable SVG and genuinely rendered PDF/PNG previews. Use `scripts/render_svg.py` auto fallbacks (PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium) or `render_chart.py` auto (PyMuPDF → CairoSVG → Inkscape) rather than waiting for one renderer. Additional Office/vector outputs must also remain editable. Keep runtime artifacts even if result JSON validation fails. Missing exports and failed checks must remain visible in status and limitations.

Resolve [references/method.md](references/method.md) and scripts relative to the actual installed skill root, normally `/skills/weekly-skill`, never an author-specific path.

## Inputs and dependencies

- Required: actual case/task, source table(s) or supplied editable chart, requested chart/edit/export constraints.
- Optional: source paper/figure, existing SVG/PPTX, style/template, supplied error/significance tables.
- Python 3.9+ standard library runs `build_chart.py`, `edit_svg.py`, `svg_inspect.py`, `validate_chart.py`, `validate_common.py`, `render_svg.py` (needs a renderer backend for real exports), `render_chart.py`, and `contract_guard.py`. The bundled builder accepts UTF-8 CSV with an optional BOM and linear one-panel bar/line/scatter.
- `matplotlib_chart.py` requires installed `matplotlib` and `numpy` (provided by the official scientific-python runtime); it reads UTF-8 CSV/TSV (optional BOM, delimiter from spec/extension/content) and a JSON spec. `pandas` is not required. If matplotlib/numpy are missing it exits 2 with a clear dependency error; it never installs packages or fakes outputs. Optional `--style-profile` or spec `style_profile` loads a reusable JSON style profile (`font_family`, `font_size`, `palette`, `markers`, `linestyles`, `width_in`, `height_in`, `dpi`, `background`, `axis_color`); explicit spec values override profile defaults and the applied/overridden keys are recorded in mapping.
- `svg_inspect.py` is stdlib-only: it inventories existing SVG IDs/text/shapes and can create a derived working copy with deterministic IDs (`--output-with-ids`) without modifying geometry, styles, text, or existing IDs; it never overwrites `--source`.
- `render_svg.py` renders the exact SVG to real PDF/PNG with observed metadata via an available backend: PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium (`--renderer auto`), updating provenance `exports` and writing `--report`. `render_chart.py` also supports PyMuPDF/CairoSVG/Inkscape in auto mode plus an explicit no-shell custom command, writing chart-specific `export-report.json`. Neither installs a renderer. Discover renderer/font versions at runtime. Font embedding, color-mode, DPI-metadata, and advanced format compliance require separate actual tools and observations.

## Procedure

1. **Inventory without mutation.** Record path, SHA-256, byte size, source/data version, delimiter/encoding, headers, and actual physical row identifiers. For PDFs, extract the actual page/figure/table and flag OCR. For existing SVG/PPTX, run `svg_inspect.py` (or equivalent) to inventory object IDs, text, groups, and missing-ID counts before editing. Preserve original files unchanged.
2. **Classify supplied quantities.** Distinguish raw observations, already calculated summaries, provided uncertainty intervals, and annotations. This skill maps them; it does not choose a test, recompute significance, or silently turn SD/SE/CI into one another.
3. **Create a bidirectional mapping.** For every mark record source file/hash, header, physical CSV/TSV start/end lines, x/y/series/error fields, verbatim and parsed source values, and resulting SVG mark ID. CSV record 1 normally starts at physical line 2 when a one-line header is present; quoted multiline records and multiline headers are located by the parser rather than assumed. For matplotlib charts use the adapter-generated `panels`/`marks`/`lines`/`cells`/`boxes` mapping with gids verified in the SVG. For existing charts, map every edited mark/label to its source before changing style.
4. **Check semantics before style.** Confirm scientific entity spelling, x/y roles, category and series order, units and scale, error-bar meaning, sample-size and significance text against their sources. No fabricated units, ticks, categories, values, or legend entries.
5. **Edit or build deterministically.** For an existing SVG, first run `svg_inspect.py --source ... --report ...` (add `--output-with-ids` to create a derived working copy when targets lack IDs), then use `scripts/edit_svg.py` for sparse leaf-text/attribute edits; it preserves unrelated UTF-8 bytes, stable IDs, and the original file and emits before/after hashes. Style-only edits must not alter source attributes or mark geometry. Data/value updates require rebuilding geometry from the new source version. Builder-generated charts should be changed in their spec and rebuilt; matplotlib charts should be changed in their spec/data and regenerated with `matplotlib_chart.py`.
6. **Generate supported charts.**
   - **Decision rule:** simple linear single-panel **bar/line/scatter** without complex annotations may use `scripts/build_chart.py --data ... --spec ... --output ... --mapping ...` (stdlib, no `--strict` in official runs; with `--strict`, SVG/mapping are written but warnings return exit 2 — record warnings rather than blocking delivery). Use `scripts/matplotlib_chart.py` for **box, heatmap, multi-panel, log axes, limits, complex annotations, or errorbar (including asymmetric errors)**, or whenever a unified editable SVG+PDF+PNG with gid/source-artist mapping is preferred. Use **`svg_inspect.py` + `edit_svg.py` + `render_svg.py`** for source-preserving edits of an existing/editor-supplied SVG. Never substitute a different chart type to fit the basic builder.
   - Builder behavior: reserves title, wrapped legend/error label, ticks, axis labels, category labels, and footnotes before computing plot bounds; fails rather than clipping impossible text. All admitted CSV records produce exactly one mark; duplicate bar category/series cells and unused configured series/categories are errors. `line_order=source` preserves record order; `line_order=x` uses stable x/row order. Resolve material warnings when feasible; otherwise retain the usable chart and record them honestly.
   - Matplotlib adapter behavior: reads actual CSV/TSV with physical row numbers, exact verbatim values, series/category/error fields and optional explicit `row_filter`; writes one real editable SVG (`svg.fonttype='none'`), PDF (`pdf.fonttype=42`), PNG, and a mapping with sources, panels, marks/lines/cells/boxes, annotations, notes, outputs, hashes, exports, and honest limitations. Supports shared/panel titles and x/y labels/units, legends (panel or shared), annotations (data/axes coordinates, optional arrows/source locators), x/y log scales (base 10; positive values/error extents required; bar log-y rejected), optional axis limits (clipped values/error extents rejected), symmetric/asymmetric supplied errors, bar/line/scatter/errorbar/box/heatmap (long or matrix), and shared/panel-specific labels. Defaults: Okabe-Ito colorblind-safe palette with cycling markers/linestyles, inch-based proportional sizing, minimum readable font sizes, deterministic `svg.hashsalt` and fixed metadata dates. See `references/method.md` for the full JSON spec.
7. **Apply reusable style.** Keep style separate from data. Configure dimensions, fonts, colors, marker radius/size, line width, background, and series/category order in the spec, or put shared defaults in a separate `--style-profile` JSON and let chart specs override only what differs. Match the requested journal/template where supported. Do not let color be the only series cue when distinguishable markers/line styles are needed: `build_chart.py` assigns colors only (add validated markers/dashes manually or use `matplotlib_chart.py`, which cycles markers/linestyles by series and supports per-series overrides). Matplotlib styling is not journal certification.
8. **Render and reconcile.** For `matplotlib_chart.py`, SVG/PDF/PNG are written directly from the same figure and the adapter structurally checks unique SVG IDs, editable `<text>`, absence of raster `<image>`, all assigned gids present, PDF/PNG integrity, PNG pixel dimensions, and current data/spec/output hashes before writing mapping. Still inspect the actual previews. For `build_chart.py` SVG or edited existing SVG, run `scripts/render_svg.py --svg ... --pdf ... --png ... --provenance /app/output/data-mapping.json --report /app/output/render-report.json --dpi 300` (preferred) or `scripts/render_chart.py --renderer auto` (PyMuPDF → CairoSVG → Inkscape, plus explicit `command`) to render the exact current SVG and update observed export records/hashes in the mapping. The builder's `validate_chart.py` complete mode expects a builder spec/CSV; do not apply it to matplotlib charts or external SVGs as if it covered them—for matplotlib charts reconcile by rerunning the adapter from spec/data and checking mapping hashes, and preserve equivalent custom evidence for unrelated SVG/PPTX. When time permits run `validate_chart.py` on builder outputs; if it reports warnings/failures, save `validation.json` and record them honestly in `result.json` limitations rather than blocking usable deliverables. Inspect clipping, overlap, glyph substitution, legend placement, error bars, ticks, and annotations. Fix the editable source/spec and rerender when feasible rather than patching a bitmap.

For boxplots, heatmaps, log axes, asymmetric errors, or multi-panel layouts, the stdlib builder is not applicable: use `matplotlib_chart.py` in the scientific-python runtime with equivalent row/artist evidence and real exports, or (if required libraries/capabilities are unavailable) return a partial result identifying the unsupported requested capability; never substitute a different chart type.

## Output set

Follow contract-required names first. Otherwise provide:

- `chart.svg`: editable vector marks and selectable text with stable IDs and physical-source-row attributes/gids (matplotlib adapter uses `svg.fonttype='none'` and verifies assigned gids exist in the SVG);
- `chart.pdf` and `chart.png`: real renders/exports of that exact source (`matplotlib_chart.py` writes them directly from the same figure; builder/edited SVG charts use `render_svg.py`/`render_chart.py`);
- `chart-spec.json` (or `chart-spec.json` / custom spec name): deterministic chart/style specification; `matplotlib_chart.py` specs document panels/chart types/fields/scales/limits/annotations (see `references/method.md`);
- `data-mapping.json`: current source version/hash, fields, bidirectional row-to-mark links, annotations, changes, and observed exports. For `matplotlib_chart.py` it contains `sources`, `panels`, `marks`/`lines`/`cells`/`boxes`, `annotations`, `notes`, `outputs`, `hashes`, `exports`, `changes`, and `limitations`;
- `render-report.json` / `export-report.json` / optional adapter report: actual renderer selection/versions, commands, structural checks, counters, and failures from `render_svg.py`, `render_chart.py`, or `matplotlib_chart.py --report`;
- `validation.json`: actual contract/mapping/geometry/export check report (advanced checks; warnings/failures recorded); `validate_chart.py` complete mode applies to builder specs, not matplotlib specs;
- `result.json`: exact contract fields plus `case_id`, honest status, main artifacts, sources, uncertainty, limitations, and change records (validated with `contract_guard.py`).

The builder's `--mapping` option creates the initial source/mark ledger and counters. Enrich `annotations` with actual source locators for titles, units, significance, sample sizes, and notes; an empty annotation array is not evidence that those annotations were source-checked. For matplotlib charts, annotation text/locations are recorded as specification-supplied and explicitly marked as not independently verified unless the spec supplies a source locator.

## Failure handling

- **Missing columns/data:** stop numeric construction for affected marks, list exact headers and missing fields, and save the partial contract/ledger. Do not impute values. `matplotlib_chart.py` exits 2 with missing column names and writes no outputs/mapping.
- **Blank/ragged records, empty/non-finite numeric cells, or negative supplied errors:** reject them with physical source-line locators; skip only under an explicit case rule with a disclosed admitted-row mapping (`row_filter` in matplotlib specs is explicit and recorded) and corresponding transparent validation.
- **Unsupported configuration / invalid heatmap matrix / log or limit violations (matplotlib adapter):** unknown spec keys, unsupported chart types/scales, missing or duplicate heatmap cells/rows, incomplete matrices, non-finite values, nonpositive values/error extents on log axes, and axis/color limits that clip source values or error extents are rejected with clear errors before outputs are replaced. Do not clip, aggregate, transform, or substitute chart types to force success.
- **Conflicting data/labels/legend:** preserve both sources and versions, apply explicit case precedence, otherwise mark unresolved. Never silently rename a series to make it fit. Shared-legend series with conflicting styles across panels are rejected rather than merged silently.
- **Long labels or crowding:** preserve scientific labels; widen the canvas, allow additional category lines, or simplify decoration. The builder errors if deterministic constraints cannot be met; the matplotlib adapter reports text/legend fit as requiring actual preview inspection (`width_in`/`height_in`, `legend_loc`, `x_tick_rotation` are adjustable). Do not delete required marks.
- **Missing fonts/dependencies/renderer:** `matplotlib_chart.py` requires installed matplotlib+numpy and validates `font_family` availability, failing clearly if absent; it never installs packages. For builder/edited SVG charts keep SVG/spec/mapping, let `render_svg.py --renderer auto` (or `render_chart.py --renderer auto`) try PyMuPDF/CairoSVG/Inkscape/rsvg/Playwright without waiting or installing anything, use an environment-approved fallback without claiming font equivalence, and report missing exports/glyphs as unresolved. CJK/non-Latin text records a glyph-coverage limitation; verify in the actual preview.
- **Renderer failure:** both renderers remove stale success records before rendering, retain any independently successful current export, record each failure, and return nonzero. `matplotlib_chart.py` writes temporary outputs, validates them, and atomically replaces targets only on success; on failure pre-existing files remain untouched and nonzero is returned. Never rename another file into PDF/PNG. Keep usable exports and record failures honestly.
- **Warnings or advanced validation failures:** record exact warning/failure text in `validation.json`/`result.json` limitations; do not discard usable SVG/PDF/PNG or loop indefinitely. Keep honest `partial`/`failed` status when a required data mapping or export item is unresolved.

## Self-check

Finalize the exact contract first (fast, required for official delivery):

```bash
python "$SKILL_ROOT/scripts/contract_guard.py" validate \
  --case /input/case.json --result /app/output/result.json --output-root /app/output
```

Then, when time permits and a builder spec/CSV was used, run the advanced structural validator and save its report:

```bash
python "$SKILL_ROOT/scripts/validate_chart.py" \
  --case /input/case.json --result /app/output/result.json \
  --data /path/to/actual/source.csv --spec /app/output/chart-spec.json \
  --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png \
  --provenance /app/output/data-mapping.json --report /app/output/validation.json
```

If the advanced validator reports warnings/failures, save the report and record them honestly in `result.json` limitations; fix contract/current-hash/artifact issues when feasible, but do not block usable SVG/PDF/PNG deliverables or loop indefinitely. Also view rendered output, test that one label/mark remains editable, and independently compare annotations with supplied material. The validator checks structural source-value fidelity, not statistical appropriateness, visual quality, or journal compliance.

For `matplotlib_chart.py` charts, `validate_chart.py`'s builder geometry mode does not apply (different spec schema). The adapter itself verifies real SVG structure (unique IDs, editable `<text>`, no raster `<image>`, every assigned gid present), PDF/PNG integrity, PNG pixel dimensions, and current data/spec/output hashes before writing mapping; re-run it from the recorded spec/data to reconcile, check mapping `outputs`/`hashes` against actual files, inspect previews, and record its limitations. If you edit a matplotlib-generated SVG with `edit_svg.py`, re-render and explicitly reconcile mapping hashes (or regenerate from spec/data) rather than trusting stale hashes.

Author regression tests (`python -m unittest discover -s tests -v` from the installed skill root; covers builder, runtime/contract/render tools, `svg_inspect.py`, and the matplotlib adapter) are for maintainers/CI, NOT required during official case execution, and must not block delivery.

## Minimal invocation — synthetic illustration only

From the installed skill root:

```bash
# Simple linear single-panel bar/line/scatter (stdlib builder):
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

# Multi-panel bar + line(log y) + box + heatmap, direct editable SVG/PDF/PNG + mapping:
python scripts/matplotlib_chart.py \
  --data examples/synthetic-multipanel-data.csv \
  --spec examples/synthetic-multipanel-spec.json \
  --style-profile examples/style-profile-example.json \
  --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png \
  --mapping /app/output/data-mapping.json
```

`style-profile-example.json` is a clearly synthetic reusable style profile; it supplies defaults only and explicit chart-spec values win. Remove `--style-profile` or use the real journal/team profile for a case.

Official runtime omits `--strict` on the builder so layout warnings are recorded, not blocking. The packaged `examples/synthetic.svg` and `examples/synthetic-mapping.json` and the `examples/synthetic-multipanel-*` inputs are explicitly synthetic interface illustrations, not formal case results. Multi-panel generated outputs are produced at runtime and are not packaged; see `examples/README.md` for the edit interface and expected counters. Real case CSV/specifications must be derived from actual inputs.

For a sparse source-preserving edit to an existing SVG, first inventory IDs and create a derived working copy only if targets lack IDs (`svg_inspect.py` never modifies the source):

```bash
python scripts/svg_inspect.py --source /app/work/original.svg \
  --report /app/work/svg-inventory.json --output-with-ids /app/work/working.svg
```

Illustrative operations are `[{"id":"label-1","text":"source-supported replacement","reason":"requested correction","source_ids":["src-1"],"actor":"agent"}]`:

```bash
python scripts/edit_svg.py --source /app/work/working.svg \
  --operations /app/work/edits.json --output /app/output/chart.svg \
  --report /app/output/edit-report.json
```

The standard chart validator's complete mode expects a builder spec and its current CSV. For an unrelated external SVG or matplotlib chart, retain equivalent mapping evidence and perform applicable structural/source checks rather than claiming this builder validator covers it.

## Observed records, not gain claims

Builder stdout reports observed `source_rows`, `marks`, `series`, `data_sha256`, and warnings; `matplotlib_chart.py` reports observed `source_rows`, `panels`, `marks`, `lines`, `cells`, `boxes`, `annotations`, `data_sha256`, output hashes, pixel dimensions, warnings, and limitations. Export reports count actual successes/failures; `render_svg.py --report` records actual renderer/version, export hashes, and counters. Validation reports actual checks. Record manual edit items, rebuild/rerender attempts, and elapsed time only when actually observed under the same input/version/export settings. These counters support reproducibility; they do **not** establish a quality or efficiency gain over a baseline Agent. The platform must supply any comparative result.

## Limitations

- **Builder scope (stdlib):** one-panel linear bar, line, and scatter charts, categorical/numeric x as documented, and optional supplied nonnegative symmetric errors. It does not fit models, calculate descriptive/inferential statistics, infer error meanings, aggregate duplicate bar cells, perform log transforms, implement boxplots/heatmaps/pie charts/multi-panel layouts, asymmetric errors, or guarantee font/color/journal compliance. Text fit uses deterministic estimated character widths, not renderer font metrics.
- **Matplotlib adapter scope:** bar, line, scatter, errorbar, box, heatmap and multi-panel layouts with shared/panel titles, x/y labels and units (`x_unit`/`y_unit` appended as `label (unit)`), legends (panel/shared), annotations (data/axes coordinates, optional arrows/source locators), base-10 x/y log scales (positive values/error extents required; bar log-y rejected due to zero baseline), optional non-clipping limits, symmetric/asymmetric supplied errors, and heatmap long/matrix inputs. It requires installed matplotlib+numpy; no statistical test, significance calculation, aggregation, error-meaning inference, imputation, or hidden filtering is performed. Per-panel `row_filter` selections are explicit and recorded.
- **Boxplot summaries:** derived from source values via `matplotlib.cbook.boxplot_stats` defaults (linear-interpolation quartiles, whiskers at the furthest datum within 1.5×IQR, beyond as fliers); this is a display summary from supplied values and does **not** select a statistical method or certify a quartile/whisker convention. Every contributing source row/value and flier row is recorded.
- **Style and preview:** the default Okabe-Ito palette is colorblind-safe-oriented, with cycling markers/linestyles and per-series overrides where possible, and figure size scales by panel grid with readable font floors; `style_profile` / `--style-profile` provides reusable defaults without changing data or panel mappings, and explicit spec values override profile defaults. This is configurable styling, **not** journal-specific or accessibility certification. Text, tick, legend, and annotation fit/overlap are not guaranteed by deterministic generation (matplotlib constrained layout is used, notes/footnotes reserve a bottom strip) and **still require actual preview inspection**; adjust `width_in`/`height_in`, labels, `legend_loc`, or rotation when needed.
- **Exports and determinism:** `matplotlib_chart.py` fixes `svg.hashsalt`, `svg.fonttype='none'`, `pdf.fonttype=42`, and metadata dates so SVG/PDF/PNG are deterministic within the same matplotlib/font environment; other environments may serialize different SVG bytes while preserving data mappings. SVG/CSS/font substitution and CJK/non-Latin glyph coverage depend on viewer fonts; PDF font embedding, DPI metadata, RGB/CMYK, transparency, and journal compliance require separate actual checks. `render_svg.py`/`render_chart.py` auto fallback availability depends on the runtime; PyMuPDF/CairoSVG/Inkscape/rsvg/Playwright can differ in font substitution, text metrics, transparency, and page sizing, so preview inspection remains necessary.
- **Validation scope:** `contract_guard.py` validates contract fields, types, artifact existence/hashes, and honest status only; `validate_chart.py` checks builder source-value geometry (not matplotlib specs) and neither proves statistical appropriateness or visual quality. `matplotlib_chart.py` validates its own SVG structure/gids, real PDF/PNG structure, pixel dimensions, and current hashes in mapping; mappings record annotation provenance as specification-supplied unless a source locator is given. Export/validator checks establish real file structure and current hashes, not visual quality, DPI metadata, font embedding, RGB/CMYK, transparency, or that selected fields answer the scientific question. Official runs do not require author unittest execution.
