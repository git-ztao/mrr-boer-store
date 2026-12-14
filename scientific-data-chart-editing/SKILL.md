---
name: scientific-data-chart-editing
description: Create, restyle, annotate, or edit scientific data charts while preserving exact source-data-to-mark mappings. Use for 科研数据图表、柱状图、折线图、散点图、图例与单位核验、源字段回溯、可编辑 SVG 和投稿导出; not for choosing statistical tests, judging significance methods, designing experiments, non-data concept diagrams, or artistic visualization.
---

# Scientific data chart editing

Preserve the chain **actual data → row/field mapping → editable chart → annotation/export checks**. A visually plausible chart is not acceptable when values, units, series, error bars, or source rows cannot be reconciled.

## Trigger boundary

Trigger for creating or editing bar, line, scatter, box, heatmap, or multi-panel scientific charts; adapting chart style to a journal; checking axes, units, legends, error bars, significance annotations, sample sizes, or data provenance. A nearby **non-trigger** is selecting a statistical model, deciding whether a significance calculation is valid, designing an experiment, or drawing a non-data mechanism/concept illustration. Do not drift into statistical method selection.

## Runtime contract (mandatory)

1. Read actual `/input/case.json`, `/input/task.md`, all provided data/materials/artifacts, and `environment/resources.yaml` when present. Actual source data and papers are truth; do not infer values from filenames or domain labels.
2. Inspect `case.json.output_contract` first. Create `/app/work` and `/app/output`. Preserve every original contract field and its expected type in `/app/output/result.json`, with exact `case_id`. Do not impose a fixed replacement schema.
3. Save an honest partial result and data-mapping ledger early, then update atomically. Keep intermediates/logs in `/app/work` and final deliverables in `/app/output`. Record sources, uncertainty, change records, observed tool versions, and export checks. Never invent data, statistical annotations, software state, human confirmation, or scores.
4. Deliver a real editable SVG and genuinely rendered PDF/PNG previews. Additional Office/vector outputs must also remain editable. Keep runtime artifacts even if result JSON validation fails. Missing exports and failed checks must remain visible in status and limitations.

Resolve [references/method.md](references/method.md) and scripts relative to the actual installed skill root, normally `/skills/weekly-skill`, never an author-specific path.

## Inputs and dependencies

- Required: actual case/task, source table(s) or supplied editable chart, requested chart/edit/export constraints.
- Optional: source paper/figure, existing SVG/PPTX, style/template, supplied error/significance tables.
- Python 3.9+ standard library is sufficient for `build_chart.py` and `validate_chart.py`.
- PDF/PNG rendering, font embedding, color-mode, and advanced format checks require tools actually available in the environment. Discover renderer/font versions; do not assume them, install globally, or use credentials.

## Procedure

1. **Inventory without mutation.** Record path, SHA-256, byte size, source/data version, delimiter/encoding, headers, and actual row identifiers. For PDFs, extract the actual page/figure/table and flag OCR. Preserve original files unchanged.
2. **Classify supplied quantities.** Distinguish raw observations, already calculated summaries, provided uncertainty intervals, and annotations. This skill maps them; it does not choose a test, recompute significance, or silently turn SD/SE/CI into one another.
3. **Create a bidirectional mapping.** For every mark record source file/hash, header, 1-based data-row number (CSV physical line 2 for the first row when there is one header), x/y/series/error fields, exact source value, and resulting SVG mark ID. For existing charts, map every edited mark/label to its source before changing style.
4. **Check semantics before style.** Confirm scientific entity spelling, x/y roles, category and series order, units and scale, error-bar meaning, sample-size and significance text against their sources. No fabricated units, ticks, categories, values, or legend entries.
5. **Edit or build deterministically.** For existing editable art, preserve unrelated object IDs, values, geometry, groups, and labels; log before/after changes. For a supported new linear chart, write a spec and run `scripts/build_chart.py`. For boxplots, heatmaps, log axes, or multi-panel layouts, use an available scientific plotting tool while retaining the same mapping and provenance requirements.
6. **Apply reusable style.** Keep style separate from data. Match requested dimensions, font sizes, line widths, color mappings, panels, spacing, and background. Do not let color be the only series cue when distinguishable markers/line styles are needed. Verify CJK and scientific glyphs in rendered output.
7. **Render and reconcile.** Render the exact current SVG to PDF and PNG. Inspect clipping, overlap, glyph substitution, panel alignment, legend placement, error bars, ticks, and annotations. Reconcile every SVG mark with the source CSV using the validator; visually inspect both previews. Fix the editable source and rerender rather than patching a bitmap.

## Output set

Follow contract-required names first. Otherwise provide:

- `chart.svg`: editable vector marks and selectable text with stable IDs and source-row attributes;
- `chart.pdf` and `chart.png`: real renders of that exact source;
- `chart-spec.json`: deterministic chart/style specification when the builder is used;
- `data-mapping.json`: source version, fields, row-to-mark links, annotations, and manual edits;
- `validation.json`: actual contract/mapping/export check report;
- `result.json`: exact contract fields plus `case_id`, honest status, main artifacts, sources, uncertainty, and change records.

## Failure handling

- **Missing columns/data:** stop numeric construction for affected marks, list exact headers and missing fields, and save the partial contract/ledger. Do not impute values.
- **Empty/non-finite numeric cells or negative supplied errors:** reject them with source-row locators; skip only if the case explicitly permits and disclose every omission.
- **Conflicting data/labels/legend:** preserve both sources and versions, apply explicit case precedence, otherwise mark unresolved. Never silently rename a series to make it fit.
- **Long labels, crowding, or missing fonts:** preserve scientific labels; adjust layout or approved font fallback and record the change. Report any unmet target constraint.
- **Renderer failure:** retain SVG/spec/mapping, report the exact failed export, and do not claim PDF/PNG, font, DPI, or color compliance.

## Self-check

```bash
python "$SKILL_ROOT/scripts/validate_chart.py" \
  --case /input/case.json --result /app/output/result.json \
  --data /path/to/actual/source.csv --spec /app/output/chart-spec.json \
  --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png \
  --provenance /app/output/data-mapping.json --report /app/output/validation.json
```

Run `python -m unittest discover -s tests -v` from the installed skill root for synthetic builder success/failure tests. Also view rendered output, test that one label/mark remains editable, and independently compare annotations with the supplied material. The validator checks structural value fidelity, not the appropriateness of a statistical method or journal compliance.

## Minimal invocation — illustrative only, not a formal result

```bash
SKILL_ROOT=/skills/weekly-skill
python "$SKILL_ROOT/scripts/build_chart.py" \
  --data /app/work/actual-source.csv --spec /app/work/chart-spec.json \
  --output /app/output/chart.svg
```

The CSV and spec must come from the current case. This illustrates only the command interface and is neither a prepared answer nor an official test output.

## Limitations

The standard-library builder supports linear bar, line, and scatter charts with categorical/numeric x as documented, optional supplied symmetric errors, and one panel. It does not fit models, calculate statistics, infer error meanings, perform log transforms, or guarantee font/color compliance. Other chart types and advanced export checks require available tools and equivalent evidence. Automated mapping checks cannot detect every incorrect scientific interpretation or visual defect.
