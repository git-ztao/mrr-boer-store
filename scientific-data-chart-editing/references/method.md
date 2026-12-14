# Source-value chart method

This method implements the contest workorder `source_value_chart`. Its central invariant is that every data mark can be traced to an actual row and field and every source row admitted to the chart has a corresponding mark. Scientific judgment remains native/LLM review; export validity alone is not scientific correctness.

## 1. Data inventory and mapping ledger

Never edit the original source table. Record each source with `id`, `path`, `sha256`, `bytes`, `version` (if actually available), parser/tool version, sheet/table, headers, and row-count observations. For CSV, use UTF-8 (a BOM is accepted), actual header names, and physical source-row numbers: header is line 1, first data row is line 2. For spreadsheets, also record sheet and cell/range; for databases or JSON, record stable keys and array indices.

For every mark, store:

```json
{
  "mark_id":"mark-r2",
  "source_id":"data-1",
  "source_row":2,
  "x":{"field":"condition","value":"control"},
  "y":{"field":"response","value":1.25},
  "series":{"field":"treatment","value":"A"},
  "error":{"field":"provided_se","value":0.1,"meaning":"source-supplied SE"},
  "source_sha256":"observed digest"
}
```

The example field names and values illustrate structure only; do not reuse them as case data. `data-mapping.json` should contain `sources`, `marks`, `annotations`, `changes`, and `exports`. Each annotation needs its own source locator and before/after record when edited. Keep source values verbatim in the ledger in addition to parsed numeric values so unit/rounding changes remain auditable.

## 2. Scope: map supplied results, do not choose statistics

Preserve the distinction between raw values, means, counts, model estimates, SD, SE, CI, and supplied significance annotations. Use the task-provided values and labels. Do not decide which statistical test is appropriate, compute a new p-value, infer sample size, convert between SD/SE/CI, or aggregate raw observations unless the task explicitly requests a deterministic transformation and supplies the rule. If an error bar's meaning is absent, keep its source field but label the meaning as unresolved rather than calling it SE or CI.

Likewise, significance brackets, sample-size labels, and figure-note statements need source support. An asterisk copied without its supplied definition is incomplete. No visual pattern should be promoted into a scientific conclusion.

## 3. Encoding and annotation checks

Check the following before styling:

- **Entities:** exact gene/protein/species/compound and condition names; aliases only when sources define them.
- **Fields:** x, y, grouping/series, panel, error, and annotation columns are not swapped.
- **Values:** numeric parsing is finite; no silent rounding before geometry; source categories are not coerced to numbers accidentally.
- **Units/scale:** labels carry actual units and scale; axis range includes required marks/errors; no unreported truncation or transformation. Bar charts include a meaningful zero baseline unless the task explicitly specifies otherwise and discloses it.
- **Legend:** one entry per displayed series, exact spelling/order/color/marker/line-style correspondence, and no extra categories.
- **Errors:** symmetric builder errors come only from the named supplied field and are nonnegative. Asymmetric errors require a tool/specification that records lower and upper source fields independently.
- **Annotations:** supplied significance, sample size, panel letters, captions, and units agree with their sources.

Colors, markers, and line styles should remain distinguishable in grayscale where relevant. Meaningful visual encodings need legends; decorative styling must not imply an unsupported category or quantity.

## 4. Deterministic builder interface

`scripts/build_chart.py` accepts a CSV and UTF-8 JSON specification:

```text
{
  "chart_type":"bar|line|scatter",
  "title":"...",
  "x_field":"actual header", "y_field":"actual numeric header",
  "series_field":"optional actual header",
  "error_field":"optional actual nonnegative numeric header",
  "x_type":"category|number",
  "categories":["optional explicit source category order"],
  "series":[{"name":"exact source series", "color":"#4878a8"}],
  "x_label":"label with actual unit", "y_label":"label with actual unit",
  "x_min":null, "x_max":null, "y_min":null, "y_max":null,
  "width":1000, "height":650,
  "font_family":"Arial, Helvetica, sans-serif", "font_size":16,
  "error_label":"exact supplied meaning, if error_field is used",
  "metadata":{"case_id":"runtime ID", "source_ids":["data-1"]},
  "footnotes":["source-supported notes"]
}
```

`bar` requires categorical x. `line` and `scatter` accept categorical or numeric x. The y axis is linear. Series and categories use first-appearance order unless explicit arrays are supplied. All CSV rows are included; the builder rejects empty/non-finite x/y values, missing columns, unknown series/categories, negative errors, and invalid ranges rather than silently dropping data.

The SVG has:

- `mark-r<CSV line>` groups with `data-source-row`, `data-x-field`, `data-y-field`, `data-x`, `data-y`, `data-series`, and optional `data-error-field`/`data-error` attributes;
- editable SVG text for title, axis labels, ticks, categories, legend, error meaning, and notes;
- stable layer and mark IDs, vector bars/points/lines/error bars, and embedded metadata containing source SHA-256 and the mapping specification.

The builder does not perform descriptive or inferential statistics. Tick locations are deterministic linear interpolations, not a claim about optimal statistical presentation. Visual inspection is still required for label overlap and final-size legibility.

## 5. Source-preserving edits

Hash and copy the original editable file. Inventory object IDs and text before changing it. Record each edit as `object_id`, `field`, `before`, `after`, `reason`, `source_ids`, and actor. Style-only edits must not change mark coordinates, field mapping, series membership, units, or annotation meaning. Data updates require rebuilding geometry from the actual new source version and updating every affected mapping and legend entry.

Do not replace editable text/marks with a screenshot or outlined font. If only PDF/PNG is available, disclose that the editable result is a reconstruction and enumerate unrecovered layers/fonts/data mappings. Preserve unrelated objects and verify this with before/after inventories.

## 6. Rendering and export verification

Use an actually available renderer and record its command/version, exact source/output hashes, physical dimensions, requested DPI, color/background options, and font settings. Never assume CairoSVG, Inkscape, Office, or a particular font is installed. Render both PDF and PNG from the current SVG and inspect them.

Basic checks can establish PNG signature/dimensions and PDF header/EOF only. They do **not** prove DPI metadata, CMYK/RGB mode, font embedding, page geometry, text extraction, transparency, or publication compliance. Use available PDF/font/image tools for those checks and record actual observations. Missing fonts, glyph boxes, bitmap substitution, clipping, or incorrect panels require correction in source followed by rerendering.

## 7. Validation and provenance limits

`validate_chart.py` checks:

1. exact `case_id` and presence of all discoverable original `output_contract` fields;
2. parseable editable SVG without an embedded raster substitute;
3. exactly one mark per admitted CSV source row and exact x/y/series/error mapping against that row/specification;
4. source/change provenance structure;
5. basic real PNG/PDF integrity.

It cannot prove that the selected fields answer the scientific question, that supplied statistics are valid, that source provenance claims are true, or that the chart looks correct. Review those separately. If the chart intentionally omits rows under an explicit case rule, do not force them through this one-to-one validator: generate a disclosed admitted-row mapping and adapt the check transparently rather than hiding omissions.

## 8. Result and failure discipline

Start `result.json` from the actual contract, preserving every key and expected type. Include exact `case_id`, artifact paths, source references, uncertainties, changes, and honest `complete`/`partial`/`failed` state in the contract-designated fields (or permitted additional fields). A style success does not make a data-mapping failure complete.

Treat missing data, conflicting sources, invalid values, missing fonts, and export failures as distinct conditions. Save partial mapping/specification/source artifacts early. Never conceal a failure by clearing a field, renaming a file extension, inventing a value, or claiming an unobserved check or score.
