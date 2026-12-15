# Source-value chart method

This method implements the contest workorder `source_value_chart`. Its central invariant is that every admitted data record can be traced to an actual physical row and field and every such record has exactly one reconciled mark. Scientific judgment remains native/LLM review; export validity alone is not scientific correctness.

## Runtime quick path

Official cases run with 64 requests, 900 seconds, and 16384 tokens/response. Use `scripts/contract_guard.py scaffold` to create an honest `partial` `result.json` shell from the actual `output_contract` as soon as the case is read (it refuses to overwrite an existing result), then preserve a supplied editable SVG or build from actual data. For a supplied/editable SVG, run `svg_inspect.py --source ... --report ...` first (add `--output-with-ids` for a derived working copy when targets lack IDs), then `edit_svg.py` for sparse source-preserving edits. For simple linear single-panel bar/line/scatter charts, derive a builder spec from actual CSV fields: `build_chart.py --mapping` creates `data-mapping.json` with `exports: []`; then run `scripts/render_svg.py --svg ... --pdf ... --provenance data-mapping.json --report render-report.json` (preferred), or `scripts/render_chart.py --renderer auto` (PyMuPDF → CairoSVG → Inkscape, plus explicit `command`). `render_svg.py --renderer auto` tries PyMuPDF, CairoSVG, Inkscape, rsvg-convert, and Playwright-Chromium in order; do not wait for or install a missing renderer. For box, heatmap, multi-panel, log axes, limits, complex annotations, or errorbar (including asymmetric errors), use `scripts/matplotlib_chart.py --data ... --spec ... --svg ... --pdf ... --png ... --mapping ...` in the scientific-python runtime (installed matplotlib+numpy): it writes real editable SVG (`svg.fonttype='none'`), PDF (`pdf.fonttype=42`), PNG, and its source-to-artist mapping directly in one command, so no separate `render_svg.py` step is needed. Inspect actual previews and record honest observations, then finalize with `contract_guard.py validate --case ... --result ... --output-root /app/output` and stop. Builder warnings (`--strict` is optional and returns 2 after writing SVG/mapping) and advanced validator failures should be recorded in `validation.json`/`result.json` limitations rather than blocking usable SVG/PDF/PNG deliverables; use `partial` when required data/export items remain unresolved. `python -m unittest discover -s tests -v` is for authors/CI only, is not required during official case execution, and must not block delivery.

## 1. Data inventory and mapping ledger

Never edit the original source table. Record each source with `id`, `path`, `sha256`, `bytes`, `version` (if actually available), parser/tool version, sheet/table, headers, and row-count observations. For the bundled CSV builder, use UTF-8 with an optional BOM and actual header names. `source_row`/`source_end_row` are 1-based physical lines. A one-line header puts the first data record at line 2, but quoted multiline headers/records are handled by the CSV parser rather than by a fixed line assumption. Blank and ragged records are rejected so rows cannot be silently renumbered.

For every mark, store:

```json
{
  "mark_id":"mark-r2",
  "source_id":"data-1",
  "source_row":2,
  "source_end_row":2,
  "x":{"field":"condition","value":"control"},
  "y":{"field":"response","value":"1.25","parsed":1.25},
  "series":{"field":"treatment","value":"A"},
  "error":{"field":"provided_se","value":"0.1","parsed":0.1,"meaning":"source-supplied SE"},
  "source_sha256":"observed digest"
}
```

The example names and values illustrate structure only; do not reuse them as case data. `data-mapping.json` contains `sources`, `marks`, `annotations`, `changes`, `exports`, and observed `counters`. `build_chart.py --mapping ...` creates the initial ledger automatically from the exact current CSV. `matplotlib_chart.py` writes its own mapping schema described in section 4A: top-level `sources`, `panels`, `marks`/`lines`/`cells`/`boxes`, `annotations`, `notes`, `outputs`, `hashes`, `exports`, `changes`, and `limitations`; every mark/line/cell/box references stable gids that the adapter has verified exist in the generated SVG. Add actual source locators for titles, axis units, significance, sample sizes, and notes in `annotations`; do not treat an empty array as annotation review. Keep source values verbatim in addition to parsed numeric values so rounding and unit changes remain auditable.

## 2. Scope: map supplied results, do not choose statistics

Preserve the distinction between raw values, means, counts, model estimates, SD, SE, CI, and supplied significance annotations. Use task-provided values and labels. Do not decide which statistical test is appropriate, compute a new p-value, infer sample size, convert between SD/SE/CI, or aggregate raw observations unless the task explicitly requests a deterministic transformation and supplies the rule. Duplicate bar category/series records are rejected rather than silently aggregated. If an error bar's meaning is absent, keep its source field but mark the meaning unresolved rather than calling it SE or CI; both builder and matplotlib adapter require an explicit `error_label`. `matplotlib_chart.py` additionally accepts supplied asymmetric errors via independent `yerr_low_field`/`yerr_high_field` (nonnegative, recorded verbatim) without inferring their meaning. Boxplots summarize supplied source values using matplotlib's default Tukey-style statistics (linear-interpolation quartiles, 1.5×IQR whiskers, fliers shown); this is derived display evidence and does not choose or certify a statistical method. Heatmap cells map one-to-one to source values/cells; colormap normalization is visual encoding only.

Significance brackets, sample-size labels, and figure-note statements need source support. An asterisk copied without its supplied definition is incomplete. No visual pattern should be promoted into a scientific conclusion.

## 3. Encoding and annotation checks

Check the following before styling:

- **Entities:** exact gene/protein/species/compound and condition names; aliases only when sources define them.
- **Fields:** x, y, grouping/series, panel, error, and annotation columns are not swapped.
- **Values:** numeric parsing is finite; no silent rounding before geometry; source categories are not coerced to numbers accidentally.
- **Units/scale:** labels carry actual units and scale; axis range includes required marks/errors; no unreported truncation or transformation. Bar charts include a meaningful zero baseline unless the task explicitly specifies otherwise and discloses it.
- **Legend:** one entry per displayed source series, exact spelling/order/color correspondence, and no extra configured categories or series. The builder rejects unused explicit entries.
- **Errors:** symmetric builder/adapter errors come only from the named supplied field and are nonnegative. Asymmetric errors require `yerr_low_field`/`yerr_high_field` in `matplotlib_chart.py` (both fields, nonnegative, recorded independently); on log y axes all error extents must stay positive or the build fails.
- **Annotations:** supplied significance, sample size, panel letters, captions, and units agree with their sources.

Colors, markers, and line styles should remain distinguishable in grayscale where relevant. The basic builder assigns colors but does not automatically assign redundant marker shapes/dash styles; `matplotlib_chart.py` cycles a colorblind-safe Okabe-Ito default palette with distinct markers/line styles across series and supports per-series overrides. Meaningful visual encodings need legends; decorative styling must not imply an unsupported category or quantity. Styling is not journal or accessibility certification.

## 4. Deterministic builder interface

`scripts/build_chart.py` accepts a CSV and UTF-8 JSON specification:

```text
{
  "chart_type":"bar|line|scatter",
  "title":"visible source-supported title",
  "x_field":"actual header", "y_field":"actual numeric header",
  "series_field":"optional actual header",
  "error_field":"optional actual nonnegative numeric header",
  "error_label":"exact supplied meaning, required with error_field",
  "source_id":"stable ledger ID; default data-1",
  "x_type":"category|number",
  "categories":["explicit source category order; no unused entries"],
  "series":[{"name":"exact observed source series", "color":"#4878a8"}],
  "line_order":"source|x",
  "max_category_lines":3,
  "x_label":"label with actual unit", "y_label":"label with actual unit",
  "x_min":null, "x_max":null, "y_min":null, "y_max":null,
  "width":1000, "height":650,
  "font_family":"Arial, Helvetica, sans-serif", "font_size":16,
  "marker_radius":4.5, "line_width":2,
  "background":"#ffffff", "axis_color":"#222222",
  "metadata":{"case_id":"runtime ID", "source_ids":["data-1"]},
  "footnotes":["source-supported notes"]
}
```

`bar` requires categorical x. `line` and `scatter` accept categorical or numeric x. Both axes are linear. Series and categories use first-appearance order unless explicit arrays are supplied; explicit entries must exactly cover observed values. All CSV records are included. The builder rejects empty/non-finite x/y values, missing columns, unknown/unused series/categories, duplicate bar cells, negative errors, invalid ranges, and clipped baselines/error extents.

`line_order=source` connects each series in physical source-record order. `line_order=x` uses stable x order with source row as the tiebreaker; this is a deterministic presentation choice, not an inferred scientific ordering. Tick values are six deterministic linear interpolations formatted with `.6g`, not a claim about optimal statistical presentation.

Text and layout behavior:

- title, legend entries, error meaning, axis labels, category ticks, and footnotes remain editable SVG text;
- word/CJK wrapping uses deterministic estimated character widths and preserves spaces between words;
- legend entries flow into rows, category labels wrap within their slots, and all annotation blocks are reserved before plot bounds are computed;
- impossible text/plot constraints fail with an actionable error instead of clipping; `--strict` is an optional author check that returns nonzero for estimated font-shrink warnings after retaining the SVG and mapping, so official runtime builds should omit it and record warnings instead of blocking delivery;
- actual renderer font/glyph inspection is still required because the builder does not use font metrics.

The SVG has `mark-r<physical start line>` groups with `data-source-row`, `data-source-end-row`, current `data-source-sha256`, field names, verbatim x/y values, parsed y/error values, series, and vector bar/point/error geometry. Line polylines record ordered source rows. Embedded metadata contains mapping version, current CSV SHA-256, and mapping fields. `--mapping` emits observed source-row/mark/series counters and the initial bidirectional ledger.

## 4A. Matplotlib adapter interface (`scripts/matplotlib_chart.py`)

`matplotlib_chart.py --data table.csv --spec spec.json --svg chart.svg --pdf chart.pdf --png chart.png --mapping data-mapping.json [--report report.json] [--dpi N]` uses installed matplotlib+numpy (scientific-python runtime; pandas not required), reads actual UTF-8 CSV/TSV with physical start/end line tracking, and writes real editable SVG (`svg.fonttype='none'`), PDF (`pdf.fonttype=42`), PNG, and mapping directly from one figure. It is the required path for box, heatmap, multi-panel, log axes, limits, complex annotations, or errorbar/asymmetric-error charts when libraries are available; simple linear single-panel bar/line/scatter may use the stdlib builder instead. Output files are rendered to temporaries, structurally validated, and atomically replaced only on success; on any validation/parse/render error the process exits 2, prints `ERROR: ...`, writes no partial outputs, and leaves pre-existing files untouched.

### Top-level spec keys

- `schema_version`: `1`; `source_id` (default `data-1`); `delimiter`: `auto`, `,`/`csv`, `\t`/`tab`/`tsv` (auto uses extension `.tsv/.tab/.csv` then header tabs/commas).
- `width_in`, `height_in`: 2–40 inches (aspect ratio 0.2–5.0). Defaults scale by layout: `max(6, 4.4*cols + 1.2)` by `max(4.2, 3.4*rows + 1.0)`.
- `dpi`: 72–1200 (default 300) for PNG rasterization; PNG pixel dimensions are checked against `width_in/height_in × dpi`.
- `font_family`: default `DejaVu Sans`; availability is validated (unknown family fails clearly). `font_size`: 7–30 pt base (default 10); derived sizes: panel title 1.15×, figure title 1.4×, ticks ≥7 pt at 0.82×, legend ≥7 pt at 0.85×, notes ≥6.5 pt at 0.72×, colorbar ticks ≥7 pt at 0.8×. CJK/non-Latin text records a glyph-coverage limitation (verify preview or supply a covering font).
- `palette` (default colorblind-safe Okabe-Ito: `#0072B2 #E69F00 #009E73 #CC79A7 #56B4E9 #D55E00 #F0E442 #000000`), `markers` (default `o s ^ D v P X *`), `linestyles` (`- -- -. :`), `background`, `axis_color`.
- `style_profile`: optional path (relative to the spec) or CLI `--style-profile` override to a reusable JSON profile with `schema_version`, `name`, `description`, and style defaults (`font_family`, `font_size`, `palette`, `markers`, `linestyles`, `width_in`, `height_in`, `dpi`, `background`, `axis_color`). Explicit spec style keys override profile defaults. Mapping records profile path/sha256/bytes, `requested_by`, `spec_reference`, `inherited_keys`, `overridden_by_spec`, and precedence; profile data/panel keys are rejected so style reuse cannot alter source data or mappings.
- `hash_salt`: non-empty single-line string (default `scientific-data-chart-editing`), assigned to `svg.hashsalt` for deterministic SVG ids/serialization.
- `title` (figure suptitle), `shared_x_label`, `shared_y_label`, `shared_legend` (bool), `shared_legend_loc` (matplotlib loc string, default `upper center`), `shared_legend_title`. Shared labels are placed via figure-level supxlabel/supylabel; shared legend uses the first occurrence of each series name and rejects conflicting color/marker/linestyle across panels.
- `layout`: `{"rows":1..12,"cols":1..12,"order":"row"|"column"}`; may be omitted (auto grid, max 36 panels; rows*cols must hold all panels).
- `panels`: non-empty array (≤36); `footnotes`: array of non-empty strings; `metadata`: finite JSON object.
- Unknown top-level/panel/series/annotation keys are rejected as unsupported configuration.

### Panel spec keys

Common: `id` (regex `[A-Za-z0-9][A-Za-z0-9_.-]{0,31}`, default `p1`, unique), `chart_type` (`bar|line|scatter|errorbar|box|heatmap`), `title`, `x_label`, `y_label`, `x_unit`, `y_unit` (rendered as `label (unit)`, or `unit` alone; original label/unit/rendered text recorded), `annotations`, `grid` (bool), `x_tick_rotation` (0–90), optional `row_filter` (`{"field":"...","value":"..."}` exact string selection; empty match is an error; admitted physical lines recorded per panel).

Non-heatmap: `x_field`, `y_field`; optional `series_field`, `series_name` (single-series label when no series_field; default `value`); `x_type` (`category` default or `number`; bar/box require category; log x requires number); explicit `categories` order (must exactly cover observed categories); explicit `series` array of `{name,color?,marker?,linestyle?,linewidth?,markersize?}` (must exactly cover observed series; names preserved verbatim); `x_scale`/`y_scale` (`linear|log`, default linear; bar log-y rejected; log requires positive values/error extents); optional `x_min/x_max/y_min/y_max` (categorical x rejects x limits; any limit clipping source values or error extents is rejected; bars include a zero baseline); `legend` (bool or omitted=auto: shown for multiple series or explicit series/series_field), `legend_loc`, `legend_title`; errors: `error_field` (symmetric) XOR `yerr_low_field`+`yerr_high_field` (asymmetric), nonnegative, with required `error_label` stating supplied meaning (also rendered as a bottom note).

- `bar`: grouped bars by series (`bar_width` 0.05–1, default 0.8); duplicate category/series slot rejected.
- `line`: `line_order` `source` (physical record order) or `x` (stable x/category then source row); `markers` bool default true; `marker_size`, `line_width`; errors allowed.
- `scatter`: numeric or categorical x; `marker_size`, `line_width`; errors allowed; no `line_order`.
- `errorbar`: requires error fields; `connect` bool default false; `line_order` only with `connect=true`; draws per-source-row markers with per-point errorbar/cap artists, optional series lines.
- `box`: categorical `x_field`, numeric `y_field`, optional `series_field`; `categories`/`series`; `y_scale` linear/log; `y_min/y_max` must span all values including fliers; `box_width` default 0.6. Summaries derived with `matplotlib.cbook.boxplot_stats(whis=1.5)` defaults; mapping records every contributing row/value, derived q1/median/q3/whiskers/fliers, and `flier_source_rows`; limitation states this does not select a statistical method.
- `heatmap`: exactly one form — **long** (`x_field`, `y_field`, `value_field`; duplicate/missing cells and any non-rectangular grid rejected) or **matrix** (`row_field`, `value_fields` non-empty unique headers; duplicate row labels and non-numeric/non-finite cells rejected). Optional `x_categories`/`y_categories` exact order; `colormap` registered matplotlib name (default `viridis`); `colorbar` bool true, `colorbar_label`; `value_min`/`value_max` must not clip cell values (constant matrices expand an unspecified bound by ±0.5 and disclose it); `show_values` + `value_format` (default `.4g`). Each cell is an individually editable vector `Rectangle` with gid; colorbar solids are forced to vector paths (not raster images); heatmap annotations require `coordinate_system='axes'`.

Annotations: `{text, x, y, coordinate_system?: "data"|"axes", xytext?: [x,y], arrow?: bool, ha?, va?, font_size?, color?, arrow_color?, source?}`. Data coordinates: for categorical x, `x`/`xytext[0]` may be a category string (resolved to its index) or numeric index; log axes require positive data coordinates. Axes coordinates must be 0–1. `arrow=true` requires `xytext`. Text/coordinates/source come from the spec and are recorded as specification-supplied, not independently verified.

### Deterministic ids and mapping

The adapter sets `svg.fonttype='none'`, `svg.hashsalt`, `pdf.fonttype=42`, `Date/CreationDate/ModDate=None`, and deterministic draw order, so SVG/PDF/PNG bytes are identical across repeated runs in the same matplotlib/font environment (verified by tests; changing `hash_salt` changes SVG ids/bytes). Assigned gids are verified to exist in the SVG alongside unique SVG ids and no raster `<image>` or `<image>` colorbar:

- `panel-<id>-axes`, `-title`, `-xlabel`, `-ylabel`, `-xtick-<i>`, `-ytick-<i>`, `-legend`, `-legend-label-<i>`, `-legend-handle-<i>`, `-legend-title`;
- `panel-<id>-mark-r<physical row>-bar|point|errorbar|caplow|caphigh`; line charts with markers use point gids per row; `panel-<id>-line-<series index>`;
- `panel-<id>-box-<index>` plus `-median`, `-whisker-low/high`, `-cap-low/high`, `-fliers`;
- `panel-<id>-cell-<row index>-<col index>`, optional `-celltext-...`, `-colorbar-axes`, `-colorbar-label`;
- `panel-<id>-ann-<index>` (+ `-arrow`), `panel-<id>-error-label`, `footnote-<i>`, `figure-title`, `figure-x-label`, `figure-y-label`, `figure-legend` (+ label/handle/title ids).

Mapping top-level keys: `schema_version`, `mapping_version`, `generator` (script/matplotlib/numpy/python versions), `spec` path+sha256, `style_profile` provenance or null, `source_id`, `data_sha256`, `sources` (path, sha256, bytes, encoding, delimiter, headers, data_records, physical-line semantics), `figure` (inch size/defaults, dpi, fonts, colors, layout, hash salt, fonttype, title/shared labels, figure legend, figure artist ids, metadata), `panels` (panel_id, index, grid_position, chart_type, title, labels with original/rendered, scales, specified+rendered limits, fields, row_filter, admitted_rows, categories/y_categories, series style records, mark/line/cell/box/annotation ids, legend, heatmap info incl. matrix/norm limits, error note, artist_ids, data_extents), `marks` (bar/point: mark_id, kind, artist_ids, source_id/hash, physical source_row/end_row, x/y/series/error with field + verbatim value + parsed value + error meaning/extent/artist_ids, plot_x), `lines` (line_id, artist_id, series, order, ordered source_rows, points with verbatim/parsed x/y), `cells` (cell_id/artist_id, value_text_artist_id, row/col indices, x/y category refs, value field + verbatim + parsed, source row/end), `boxes` (box_id, category/series/position, source rows, verbatim/parsed values, derived summary method/n/q1/median/q3/iqr/whislo/whishi/fliers/flier_source_rows, artist_ids), `annotations`, `notes` (footnotes and error labels with rendered wrapped lines and gids), `outputs` (svg/pdf/png path, sha256, bytes, dimensions, status), `hashes` (data/spec/svg/pdf/png + salt), `exports` (pdf/png records with `source_sha256` = current SVG hash, renderer=matplotlib, version, command, sha256), `used_source_rows`, `counters`, `changes`, and `limitations`. Limitations always include honest statements that no statistics/filtering beyond explicit row_filter were performed, matplotlib styling is not journal certification, text/legend fit requires actual preview inspection, SVG text editability depends on viewer fonts, determinism holds within the environment, and ticks/colorbar ticks are display aids; boxplot, heatmap, log, error-meaning, annotation, shared-legend, CJK, and constant-range caveats are added when relevant.

## 5. Source-preserving edits

Hash and copy the original editable file. Inventory object IDs and text before changing it: `scripts/svg_inspect.py --source original.svg --report svg-inventory.json [--output-with-ids working.svg]` parses the SVG, rejects duplicate ids, reports text/shape/group inventories and missing-id counts, and optionally writes a derived working copy that only adds deterministic IDs (`sci-<tag>-0001` style) without altering geometry, styles, text, namespaces, or existing IDs; it never overwrites the source. Record each edit as `object_id`, `field`, `before`, `after`, `reason`, `source_ids`, and actor (`human` only for an observed human action). Style-only edits must not change mark coordinates, field mapping, series membership, units, or annotation meaning. Data updates require rebuilding geometry from the actual new source version and updating every affected mapping and legend entry.

`scripts/edit_svg.py --source original.svg --operations edits.json --output edited.svg --report edit-report.json` applies sparse UTF-8 source-span edits rather than serializing the whole XML tree. Operations are a non-empty array (or `{"operations":[...]}`) containing either `{"id":"...","text":"..."}` or `{"id":"...","attribute":"fill","value":"..."}`; attribute removal uses `"remove":true`. It preserves unrelated bytes, escapes XML, writes atomically, refuses source=output, duplicate/missing IDs, duplicate/overlapping edits, stable-ID replacement, and implicit replacement of text containing child markup. Use a leaf `<text>` target or rebuild from the builder spec. The report records source/output SHA-256 and structured before/after changes.

Do not replace editable text/marks with a screenshot or outlined font. If only PDF/PNG is available, disclose that the editable result is a reconstruction and enumerate unrecovered layers/fonts/data mappings. After editing, compare object inventories and rerun mapping/geometry checks. For matplotlib-generated charts, prefer changing the spec/data and rerunning `matplotlib_chart.py`; if an SVG is edited with `edit_svg.py`, re-render and reconcile mapping `outputs`/`hashes` explicitly because the pre-edit output hashes become stale. The bundled complete validator expects the builder spec and current CSV; an unrelated external SVG or matplotlib chart needs equivalent custom mapping evidence rather than a false claim of coverage.

## 6. Real rendering and export records

`matplotlib_chart.py` writes its SVG/PDF/PNG directly from the same figure: PDF/PNG are structurally checked (`%PDF`/startxref/EOF; PNG chunk CRC/IEND) and SVG is checked for unique ids, editable `<text>`, no `<image>`, and presence of every assigned gid; it records observed hashes in both `outputs` and `exports` (`exports[].source_sha256` = current SVG hash), plus `--report` counters. No separate renderer is needed for these charts. For builder SVG or edited existing SVG, use `render_svg.py`:

```bash
python scripts/render_svg.py \
  --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png \
  --provenance /app/output/data-mapping.json --report /app/output/render-report.json --dpi 300
```

`render_svg.py --renderer auto` tries PyMuPDF, CairoSVG, Inkscape, rsvg-convert, and Playwright-Chromium in order; it records renderer/version, source SHA-256, export hashes, PNG pixel dimensions, and structural checks. The chart-specific wrapper `scripts/render_chart.py` remains available and its auto mode now also tries PyMuPDF first, then CairoSVG, then Inkscape, with explicit selection or a custom no-shell command retained:

```bash
python scripts/render_chart.py \
  --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png \
  --provenance /app/output/data-mapping.json --report /app/output/export-report.json \
  --renderer auto --dpi 300
```

Custom chart mode requires `--command` with `{input}`, `{output}`, `{format}`, `{dpi}`, `{width}`, and/or `{height}` placeholders plus an actually observed `--renderer-version`. PNG dimensions can be explicitly requested with `--png-width`/`--png-height` (supported by PyMuPDF/CairoSVG/Inkscape and custom placeholders). Neither wrapper installs tools.

Both wrappers remove stale PDF/PNG success records before rendering. Each output is rendered to a temporary file, structurally checked, accepted only if the SVG hash remains current, atomically moved into place, and recorded with `path`, `renderer`, `version`, exact `command`, `source_sha256`, output `sha256`, requested DPI, and observed PNG pixel dimensions. A partial renderer failure retains any independently successful current export and its record, records the other failure, and returns nonzero. The export report contains actual success/failure counters (`render_svg.py` uses summary `exports`/`counters`; `render_chart.py` uses per-format `attempts`).

Use additional actual tools for requested physical size, DPI metadata, font availability/embedding, page geometry, color mode, and transparency. Requested DPI and pixel dimensions alone do not prove journal compliance. PyMuPDF/CairoSVG/Inkscape/rsvg/Playwright can differ in font substitution, text metrics, and page sizing. Never rename one format into another.

## 7. Validation and provenance limits

`validate_chart.py` checks:

1. exact `case_id`, all discoverable original `output_contract` fields and declared JSON types, and honest status;
2. parseable self-contained editable SVG, unique IDs, and no embedded raster substitute;
3. current CSV hash/mapping metadata and exactly one mark per physical source record;
4. verbatim and parsed x/y/series/error values against current source/specification;
5. every bar rectangle, point circle, error path, and line polyline against shared deterministic source-value geometry;
6. visible title/axis/category/note layout, legend series/order/colors, and current bidirectional provenance coverage;
7. current PDF/PNG export hashes, PNG chunk boundaries/CRC/IEND, PDF final startxref/EOF structure, and rejection of `complete` when any check fails.

It cannot prove that selected fields answer the scientific question, that supplied statistics are valid, that a citation supports an annotation, that text is visually legible in the chosen font, or that an export meets journal requirements. Review those separately. `validate_chart.py`'s complete mode is tied to the builder spec/CSV geometry and does not validate matplotlib specs or external SVGs; for matplotlib charts rely on the adapter's own SVG/PDF/PNG structure+gid+hash checks, inspect previews, rerun from recorded spec/data to reconcile, and record its mapping limitations. Save `validation.json`; if warnings/failures remain, record them honestly in `result.json` limitations and do not block usable deliverables unless required mapping/export items are unresolved. If the case explicitly omits records, create a disclosed admitted-row source/mapping and adapt validation transparently rather than hiding omissions or forcing them through the all-record validator.

## 8. Result, failure, and observed-work records

Start `result.json` from the actual contract, preserving every key and expected type. `scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json` creates the initial shell only when the result does not exist; it fills declared standard fields (status/partial, empty or clearly marked arrays) while preserving declared field names/types and refusing to invent data. `contract_guard.py validate --case ... --result ... --output-root /app/output` checks exact `case_id`, all declared contract fields and types, status honesty, required standard arrays, artifact file existence, and optional artifact SHA-256 values; it is structural and does not judge scientific or visual quality. Include artifact paths, source references, uncertainties, changes, and honest `complete`/`partial`/`failed` state in the contract-designated fields (or permitted additional fields). A style success does not make a mapping failure complete.

Treat missing data, conflicting sources, invalid values, missing fonts, and export failures as distinct conditions. Save partial mapping/specification/source artifacts early. Never conceal a failure by clearing a field, renaming a file extension, inventing a value, or claiming an unobserved check or score. Record warnings/advanced-validator failures in limitations/validation.json rather than discarding usable deliverables or looping indefinitely. `matplotlib_chart.py` fails with exit 2 and a concrete message (and writes no outputs or leaves pre-existing files untouched) for missing columns, empty/non-numeric/non-finite values, negative/asymmetric mismatched errors, missing error labels, unknown spec keys/chart types/scales/colors/fonts/colormaps, invalid heatmap matrices/cells, nonpositive log values or error extents, non-spanning/clipping limits, and conflicting shared-legend styles; record such failures honestly rather than forcing a chart.

Builder counters, renderer attempts, validation checks, actual elapsed time, observed manual edit items, and rebuild/rerender counts may be recorded when measured. Same-input/version/export parameters are required for a fair comparison. These local observations are not a claimed baseline quality or efficiency gain; the platform supplies any comparative evaluation.
