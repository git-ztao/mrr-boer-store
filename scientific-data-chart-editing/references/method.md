# Source-value chart method

This method implements the contest workorder `source_value_chart`. Its central invariant is that every admitted data record can be traced to an actual physical row and field and every such record has exactly one reconciled mark. Scientific judgment remains native/LLM review; export validity alone is not scientific correctness.

## Runtime quick path

Official cases run with 64 requests, 900 seconds, and 16384 tokens/response. Use `scripts/contract_guard.py scaffold` to create an honest `partial` `result.json` shell from the actual `output_contract` as soon as the case is read (it refuses to overwrite an existing result), then preserve a supplied editable SVG or build from actual CSV data. Before rendering, `build_chart.py --mapping` creates `data-mapping.json` with `exports: []`; then run `scripts/render_svg.py --svg ... --pdf ... --provenance data-mapping.json --report render-report.json` (preferred), or `scripts/render_chart.py --renderer auto` (PyMuPDF → CairoSVG → Inkscape, plus explicit `command`). `render_svg.py --renderer auto` tries PyMuPDF, CairoSVG, Inkscape, rsvg-convert, and Playwright-Chromium in order; do not wait for or install a missing renderer. Inspect actual previews and record honest observations, then finalize with `contract_guard.py validate --case ... --result ... --output-root /app/output` and stop. Builder warnings (`--strict` is optional and returns 2 after writing SVG/mapping) and advanced validator failures should be recorded in `validation.json`/`result.json` limitations rather than blocking usable SVG/PDF/PNG deliverables; use `partial` when required data/export items remain unresolved. `python -m unittest discover -s tests -v` is for authors/CI only, is not required during official case execution, and must not block delivery.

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

The example names and values illustrate structure only; do not reuse them as case data. `data-mapping.json` contains `sources`, `marks`, `annotations`, `changes`, `exports`, and observed `counters`. `build_chart.py --mapping ...` creates the initial ledger automatically from the exact current CSV. Add actual source locators for titles, axis units, significance, sample sizes, and notes in `annotations`; do not treat an empty array as annotation review. Keep source values verbatim in addition to parsed numeric values so rounding and unit changes remain auditable.

## 2. Scope: map supplied results, do not choose statistics

Preserve the distinction between raw values, means, counts, model estimates, SD, SE, CI, and supplied significance annotations. Use task-provided values and labels. Do not decide which statistical test is appropriate, compute a new p-value, infer sample size, convert between SD/SE/CI, or aggregate raw observations unless the task explicitly requests a deterministic transformation and supplies the rule. Duplicate bar category/series records are rejected rather than silently aggregated. If an error bar's meaning is absent, keep its source field but mark the meaning unresolved rather than calling it SE or CI; the builder requires an explicit `error_label`.

Significance brackets, sample-size labels, and figure-note statements need source support. An asterisk copied without its supplied definition is incomplete. No visual pattern should be promoted into a scientific conclusion.

## 3. Encoding and annotation checks

Check the following before styling:

- **Entities:** exact gene/protein/species/compound and condition names; aliases only when sources define them.
- **Fields:** x, y, grouping/series, panel, error, and annotation columns are not swapped.
- **Values:** numeric parsing is finite; no silent rounding before geometry; source categories are not coerced to numbers accidentally.
- **Units/scale:** labels carry actual units and scale; axis range includes required marks/errors; no unreported truncation or transformation. Bar charts include a meaningful zero baseline unless the task explicitly specifies otherwise and discloses it.
- **Legend:** one entry per displayed source series, exact spelling/order/color correspondence, and no extra configured categories or series. The builder rejects unused explicit entries.
- **Errors:** symmetric builder errors come only from the named supplied field and are nonnegative. Asymmetric errors require another implementation that records lower and upper source fields independently.
- **Annotations:** supplied significance, sample size, panel letters, captions, and units agree with their sources.

Colors, markers, and line styles should remain distinguishable in grayscale where relevant. The basic builder assigns colors but does not automatically assign redundant marker shapes/dash styles; add and validate these in another editable implementation when needed. Meaningful visual encodings need legends; decorative styling must not imply an unsupported category or quantity.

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

## 5. Source-preserving edits

Hash and copy the original editable file. Inventory object IDs and text before changing it. Record each edit as `object_id`, `field`, `before`, `after`, `reason`, `source_ids`, and actor (`human` only for an observed human action). Style-only edits must not change mark coordinates, field mapping, series membership, units, or annotation meaning. Data updates require rebuilding geometry from the actual new source version and updating every affected mapping and legend entry.

`scripts/edit_svg.py --source original.svg --operations edits.json --output edited.svg --report edit-report.json` applies sparse UTF-8 source-span edits rather than serializing the whole XML tree. Operations are a non-empty array (or `{"operations":[...]}`) containing either `{"id":"...","text":"..."}` or `{"id":"...","attribute":"fill","value":"..."}`; attribute removal uses `"remove":true`. It preserves unrelated bytes, escapes XML, writes atomically, refuses source=output, duplicate/missing IDs, duplicate/overlapping edits, stable-ID replacement, and implicit replacement of text containing child markup. Use a leaf `<text>` target or rebuild from the builder spec. The report records source/output SHA-256 and structured before/after changes.

Do not replace editable text/marks with a screenshot or outlined font. If only PDF/PNG is available, disclose that the editable result is a reconstruction and enumerate unrecovered layers/fonts/data mappings. After editing, compare object inventories and rerun mapping/geometry checks. The bundled complete validator expects the builder spec and current CSV; an unrelated external SVG needs equivalent custom mapping evidence rather than a false claim of coverage.

## 6. Real rendering and export records

Preferred command: `scripts/render_svg.py` renders the exact SVG to real PDF/PNG, updates matching `exports` records in `data-mapping.json`, and writes `--report render-report.json`:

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

It cannot prove that selected fields answer the scientific question, that supplied statistics are valid, that a citation supports an annotation, that text is visually legible in the chosen font, or that an export meets journal requirements. Review those separately. Save `validation.json`; if warnings/failures remain, record them honestly in `result.json` limitations and do not block usable deliverables unless required mapping/export items are unresolved. If the case explicitly omits records, create a disclosed admitted-row source/mapping and adapt validation transparently rather than hiding omissions or forcing them through the all-record validator.

## 8. Result, failure, and observed-work records

Start `result.json` from the actual contract, preserving every key and expected type. `scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json` creates the initial shell only when the result does not exist; it fills declared standard fields (status/partial, empty or clearly marked arrays) while preserving declared field names/types and refusing to invent data. `contract_guard.py validate --case ... --result ... --output-root /app/output` checks exact `case_id`, all declared contract fields and types, status honesty, required standard arrays, artifact file existence, and optional artifact SHA-256 values; it is structural and does not judge scientific or visual quality. Include artifact paths, source references, uncertainties, changes, and honest `complete`/`partial`/`failed` state in the contract-designated fields (or permitted additional fields). A style success does not make a mapping failure complete.

Treat missing data, conflicting sources, invalid values, missing fonts, and export failures as distinct conditions. Save partial mapping/specification/source artifacts early. Never conceal a failure by clearing a field, renaming a file extension, inventing a value, or claiming an unobserved check or score. Record warnings/advanced-validator failures in limitations/validation.json rather than discarding usable deliverables or looping indefinitely.

Builder counters, renderer attempts, validation checks, actual elapsed time, observed manual edit items, and rebuild/rerender counts may be recorded when measured. Same-input/version/export parameters are required for a fair comparison. These local observations are not a claimed baseline quality or efficiency gain; the platform supplies any comparative evaluation.
