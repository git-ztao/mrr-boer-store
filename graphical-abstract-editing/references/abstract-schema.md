# Graphical abstract IR schema

`abstract.json` is UTF-8 JSON. It stores science separately from layout. `source_refs` refer to source IDs or locator IDs declared in `sources`. Structural validation cannot prove semantic support.

## Top-level shape

```json
{
  "case_id": "exact original identifier",
  "sources": [{"id": "S1", "path": "paper.pdf", "sha256": "...", "locators": {"L1": {"page": 1, "section": "...", "excerpt": "..."}}}],
  "message": {"text": "one bounded sentence", "source_refs": ["L1"], "qualifiers": [{"text": "condition", "source_refs": ["L1"]}]},
  "canvas": {"width": 1400, "height": 700, "background": "#ffffff", "title": "..."},
  "panels": [],
  "entities": [],
  "relations": [],
  "encodings": [],
  "legends": [],
  "assets": [],
  "uncertainties": [],
  "changes": []
}
```

All four panel roles are required: `question`, `method`, `result`, `conclusion`. If the supplied material genuinely does not report one, use `status: "not_reported"`, an empty claim, and an uncertainty record; do not fill it from general knowledge.

## Message and qualifiers

`message.text` is one nonempty, single-line sentence with evidence. Keep it concise; the validator warns above 240 characters. `qualifiers` is a list of objects with `text` and nonempty `source_refs`. Essential scope/conditions belong here and on the canvas. An interpretation that goes beyond the evidence is not repaired by adding an uncertainty entry.

## Panels

Each panel has unique `id`, `role`, integer `order`, `title`, `claim`, `source_refs`, and optional `status` (`supported` default or `not_reported`) and numeric `x`, `y`, `width`, `height`. Role and order are unique. A supported panel requires a claim and evidence. A not-reported panel requires `uncertainty_id`. Explicit layout is strongly recommended for final work.

## Entities

Each entity has unique `id`, `label`, `kind`, existing `panel_id`, `source_refs`, optional `parent_id` for hierarchy, `description`, and layout fields. Parent must be another entity, with no parent cycles. Explicit rectangles must be nonoverlapping and remain inside their assigned panel. Optional `encoding: {encoding_id, value}` links a generic entity mark to an encoding and matching legend value; it is supported only for color/shape/line/brightness, never as a substitute for an explicit quantitative chart. Entities representing repeated objects should retain source-supported quantity or grouping; do not duplicate icons merely for symmetry.

## Relations

Each relation has unique `id`, `from`/`to` entity IDs, `panel_id`, `relation_type`, `direction`, `source_refs`, and optional `label`, `status`, `rationale`, `uncertainty_id`, and `waypoints`. Waypoints are finite absolute canvas coordinates; the builder rejects an explicit corridor through an unrelated entity.

- `relation_type`: `causal`, `spatial`, `temporal`, `interaction`, `comparison`, `correlation`, `inhibition`, `promotion`, `transport`, or `other`.
- `direction`: `forward`, `bidirectional`, or `none`.
- `status`: `confirmed`, `inferred`, or `uncertain`.

Causal/temporal/transport/inhibition/promotion relations cannot use `direction: none`. Inferred requires rationale; uncertain requires a declared uncertainty ID. The builder styles non-confirmed relations differently and labels their status, but unsupported inference should normally be removed rather than displayed.

## Data encodings

Each encoding has unique `id`, existing `panel_id`, `channel`, `data_ref`, `source_refs`, `legend_id`, and optional `scale`, `domain`, `range`, `unit`, `label`, `status`, and `uncertainty_id`.

`channel` is `color`, `length`, `area`, `brightness`, `position`, `shape`, `line`, or `text`. `data_ref` must also occur in `source_refs`, tying the mapping to an exact source/data locator. Numeric encodings should include unit and scale/domain; `dimensionless` is explicit when appropriate. `legend_id` must resolve. Encodings contain metadata, not permission to generate values. Actual chart marks must be computed from supplied data and separately reviewed.

## Legends and assets

Each legend has unique `id`, `label`, and optional `unit`, `entries`, and layout. Every entry requires a unique `value` and `label`, with optional `#RRGGBB` `color`, `shape` (`rect`, `ellipse`, `diamond`), and `dash`. The same entry object drives a linked entity mark and its visible swatch. Every encoding points to one legend. Unused or mismatched legends are warnings for review.

Assets have unique `id`, `path`, `kind` (`raster`, `vector`, `native`), `source_refs`, optional `sha256`, and layout fields. They represent supplied source figures or other real assets, not generated scientific evidence. Preserve source resolution/vector structure and attribution. Relative paths must remain valid in the delivered package.

A quantified result panel may use a vector SVG generated from actual source data by `scripts/matplotlib_chart.py`. Add `data_mapping` to that asset with required `data_path` (non-empty), `mapping_path` (non-empty), and `data_sha256` (lowercase SHA-256), plus optional `spec_path`, `chart_type`, `used_source_rows` (positive integer physical row numbers), and notes. The asset must have nonempty `source_refs` tying it to declared data locators, and `kind` must be `vector`. `validate_abstract.py` checks this metadata shape; it does not re-read the referenced CSV or prove plotted values. Keep the chart spec and mapping alongside the generated SVG and record their hashes in the final change/source records.

## Uncertainties and changes

Uncertainty records contain `id`, `kind`, `description`, optional `affected_ids`, `source_refs`, and `impact`. Change records contain `id`, `target_id`, `before`, `after`, `reason`, `source_refs`, and `kind` (`scientific`, `encoding`, `layout`, `asset`, `export`, or `repair`). Layout-only changes need not invent scientific evidence, but scientific changes do.

## Required semantic review

The validator does not verify sentence meaning, causality, accurate numeric transcription, data-to-pixel scales, or visual readability. Manually compare each claim and qualifier to context; each arrow to direction/type; each mark and legend to actual source data; and each simplified conclusion to the paper's limitations. A valid JSON schema or matching quote never certifies the whole graphical abstract.
