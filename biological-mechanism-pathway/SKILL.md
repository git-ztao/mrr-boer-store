---
name: biological-mechanism-pathway
description: Create or edit evidence-bound biological mechanism and pathway diagrams with exact entity naming, activation/inhibition/modification/transport semantics, direction, compartments, legends, editable SVG, and exports. Use for 生物机制图、信号通路、基因蛋白复合物、跨膜与亚细胞定位、调控边溯源; not for statistical conclusions, experimental design, manuscript writing, generic charts, or decorative biomedical art.
---

# Biological mechanism and pathway diagrams

Treat every node, edge, compartment, and encoding as a checkable biological statement. Preserve **primary source → entity/edge/location evidence → editable pathway → real exports**; never substitute a visually plausible canonical pathway for the supplied mechanism.

## Trigger boundary

Trigger for biological mechanism diagrams, signaling/regulatory pathways, receptor-to-nucleus cascades, molecular complexes, transport, cellular compartments, or source-preserving edits to these. A nearby **non-trigger** is performing statistical analysis, judging experimental logic, designing experiments, writing a review, making a numerical data chart, or creating decorative biomedical artwork.

## Runtime contract (mandatory)

1. Read actual `/input/case.json`, `/input/task.md`, all supplied primary papers/materials/artifacts, and `environment/resources.yaml` when present. For a task referencing `figure03` or another figure, inspect the actual primary biological source rather than trusting a label or extracted answer layer.
2. Read `case.json.output_contract` before authoring output. Create `/app/work` and `/app/output`. Preserve exact `case_id` and **every original output_contract field and expected type** in `/app/output/result.json`; do not substitute a fixed personal schema.
3. Save an honest partial result and entity/edge evidence ledger early. Update atomically as artifacts improve. Keep working files/logs in `/app/work` and final outputs in `/app/output`. Record sources/locators, uncertainty, changes, observed tool versions, and export checks. Do not invent entities, interactions, expression values, software state, human confirmation, or scores.
4. Deliver real editable SVG and genuinely rendered PDF/PNG previews, plus other requested editable formats. Never rename formats or embed a screenshot as the editable figure. Retain runtime artifacts even if final JSON validation fails.

Use [references/method.md](references/method.md) and scripts via paths relative to the actual skill root, normally `/skills/weekly-skill`.

## Inputs and dependencies

- Required: actual case/task and primary source material; requested diagram/edit/export constraints.
- Optional: existing SVG/draw.io/PPTX, source figure, naming tables, supplied expression/significance/confidence/time data.
- Python 3.9+ standard library runs the builder and validator.
- Real PDF/PNG export and font/color inspection require an available environment renderer/tools. Discover actual versions and fonts; do not assume them, install globally, or use credentials.

## Procedure

1. **Inventory primary evidence.** Record path, SHA-256, source/version, parser/tool, and exact page/figure/table/panel locators. Extract the actual PDF; flag OCR uncertainty. Preserve originals and distinguish primary-source statements from supplied numeric overlays.
2. **Disambiguate entities.** Record exact gene, protein, complex, family member, cell type, small molecule, species, alias/old name, and external ID only when supported. Do not merge gene and protein, complex and subunit, or family and member merely because names look similar. Keep naming/style species-appropriate; do not guess italics or prefixes.
3. **Create an edge ledger before layout.** For each interaction record source entity, target entity, relation, direction, compartment, evidence locator/strength, and uncertainty. Distinguish activation, inhibition, binding, phosphorylation, ubiquitination/other modification, recruitment, and transport. Binding is not automatically directional. An unknown relation or direction remains explicitly unknown.
4. **Constrain topology and compartments.** Preserve upstream/downstream order, branches, feedback loops, receptor/membrane placement, extracellular/cytoplasmic/nuclear location, and transport across boundaries. A clean layout never justifies moving an entity to another compartment or reversing an edge.
5. **Audit visual encodings.** Map color, size, line width, shape, and grouping to supplied expression, significance, confidence, time, or entity categories only. Legend, figure, and source data must contain the same categories and values. Use redundant line/endpoint cues, not color alone, for regulation.
6. **Edit or build deterministically.** Preserve unrelated IDs, geometry, labels, groups, style, and source bytes in source-preserving edits; log before/after values. Use `scripts/edit_svg.py` for sparse leaf-text/attribute edits to existing SVG without overwriting the original; rebuild builder-generated art from its changed spec. For a new diagram, derive a JSON spec and run `scripts/build_pathway.py --strict`. Choose ports/`via` for important interactions, mark cross-compartment transport explicitly, and resolve every warning rather than patching previews. The builder emits stable IDs, fitted editable text, obstacle-aware orthogonal routes, explicit edge semantics, compartment constraints, evidence attributes, and a matching relation/uncertainty legend. It routes to actual hexagon mid-vertices and warns on positive-area node overlaps as well as edge/annotation collisions.
7. **Render and inspect.** Export the exact current SVG to PDF/PNG with requested dimensions, DPI, fonts, line widths, and color settings; add every case-requested target format. Check arrow/bar endpoints, direction, crossings, compartment membership, glyph rendering, legends, labels, and crowding in both previews. Correct the editable source/spec and rerender. Record each export's `path`, `renderer`, `version`, `command`, current `source_sha256`, and output `sha256`; stale-source or stale-output records fail validation.

## Output set

Use contract-required names first. Otherwise provide:

- `pathway.svg`: layered editable source with selectable labels and semantic data attributes;
- `pathway.pdf` and `pathway.png`: real renders from the same source;
- `pathway-spec.json`: deterministic rebuild input when the builder is used;
- `provenance.json`: sources, entity/edge/location/encoding evidence, versions, changes, and export observations;
- `validation.json`: actual automated check report;
- `result.json`: exact case contract fields, `case_id`, main artifacts, honest status, sources, uncertainty, and change records.

## Failure handling

- **Missing evidence:** save the partial ledger/spec/result, identify the missing entity/edge/location, and do not import a remembered pathway.
- **Name ambiguity or conflicting sources:** retain aliases as distinct claims with locators and versions; follow explicit case precedence or leave unresolved. Never silently merge entities.
- **Unknown relation/direction/localization:** omit or draw a clearly labeled unknown connector/location only when useful; record uncertainty and do not turn it into activation.
- **Data/legend conflict:** preserve actual source values and categories, flag the conflict, and stop affected encoding rather than recoloring to fit.
- **Missing font/renderer or crowding:** keep valid editable partials, disclose failed exports/unmet constraints, and use panels/callouts without deleting required biology.

## Self-check

```bash
python "$SKILL_ROOT/scripts/validate_pathway.py" \
  --case /input/case.json --result /app/output/result.json \
  --spec /app/output/pathway-spec.json --svg /app/output/pathway.svg \
  --pdf /app/output/pathway.pdf --png /app/output/pathway.png \
  --provenance /app/output/provenance.json --report /app/output/validation.json
```

For a source-preserving edit without a builder spec, omit optional `--spec`; generic editable-SVG, provenance, contract, and current-export checks still run, but edge/compartment semantics require independent source review. Run `python -m unittest discover -s tests -v` from the installed skill root for synthetic builder/edit/validator success and failure tests. Then independently compare every node/edge/compartment with primary evidence, inspect both previews, and confirm a label can be edited without altering unrelated topology. Automated geometry/export checks do not prove biological correctness.

## Minimal invocation — illustrative only, not a formal result

A reusable synthetic input and explicitly illustrative editable SVG are in `examples/synthetic-spec.json` and `examples/synthetic.svg`; see `examples/README.md`. They are not official answers, biological claims, or completed case outputs.

```bash
SKILL_ROOT=/skills/weekly-skill
python "$SKILL_ROOT/scripts/build_pathway.py" \
  --spec "$SKILL_ROOT/examples/synthetic-spec.json" --output /app/output/pathway.svg --strict
# For a real case, use its source-derived spec and keep the exact final rebuild
# input as /app/output/pathway-spec.json.
```

For an existing-SVG edit, illustrative operation input is `[{"id":"label-1","text":"source-supported replacement","reason":"requested correction","source_ids":["paper-1"],"actor":"agent"}]`; illustrative outputs are edited SVG plus hash/change report:

```bash
python "$SKILL_ROOT/scripts/edit_svg.py" \
  --source /app/work/original.svg --operations /app/work/edits.json \
  --output /app/output/pathway.svg --report /app/output/edit-report.json
```

The specification and edits must be extracted from the current case sources. These are only interface examples, not prepared answers or official test outputs. Sparse editing rejects duplicate/missing IDs, stable-ID replacement, and implicit edits to text containing child markup; edit a leaf `<text>` or rebuild from spec.

## Observed records, not gain claims

Builder stdout reports actual node/edge/compartment/warning counts; edit reports record actual hashes and changed objects; validation reports actual checks. Record elapsed time, manual edit items, and rebuild/rerender counts only when observed under identical inputs and tool permissions. These are reproducibility records, not a claimed quality/efficiency gain over a baseline Agent; the platform supplies any comparison.

## Limitations

The builder supports common compartment, node, directed/undirected interaction, orthogonal/polyline, and legend primitives. It does not infer mechanisms, resolve biological nomenclature, calculate statistics, perform automatic semantic verification, or guarantee journal compliance. Text fit is a deterministic estimate, not actual renderer font metrics. Routing avoids rectangular node obstacles but does not guarantee crossing-free feedback or publication-quality membrane geometry; crowded feedback and specialized glyphs may require manual editable-spec/SVG work. PNG/PDF structural checks do not establish visual quality, DPI/color compliance, or font embedding. Visual and primary-source review remain essential.
