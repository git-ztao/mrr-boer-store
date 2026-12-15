# Intermediate representation and invariants

`model.json` is UTF-8 JSON. Unknown additional metadata is allowed, but the following fields are the stable validator/builder interface. Use `source_refs` arrays of source-locator IDs. The validator checks referential and structural integrity; it cannot decide whether an excerpt truly supports a claim.

## Top level

```json
{
  "case_id": "exact original identifier",
  "sources": [{"id": "S1", "path": "relative/original.pdf", "sha256": "...", "locators": {"L1": {"page": 1, "excerpt": "..."}}}],
  "canvas": {"width": 1200, "height": 700, "background": "#ffffff", "title": "..."},
  "components": [],
  "ports": [],
  "connections": [],
  "steps": [],
  "controls": [],
  "stages": [],
  "legend": [],
  "uncertainties": [],
  "changes": []
}
```

`case_id`, at least one source, and at least one of `components` or `stages` are required for a complete scientific model. `canvas.width` and `canvas.height` must be positive numbers; the builder defaults to 1200 × 700 only for interface testing, never to override a case requirement.

## Sources and references

A source ID is unique. `source_refs` normally use locator IDs (`L1`) declared across `sources[].locators`; the validator also accepts a declared source ID for whole-file references, though precise locators are preferred. Each locator should include page/section/figure/table/object and a short excerpt. A file hash is lowercase hexadecimal SHA-256 when present.

## Components

Required per item:

- `id`, `label`: unique stable ID and faithful display label;
- `source_refs`: nonempty evidence;
- optional `kind`, `alias_of`, `quantity`, `description`;
- `parameters`: list of objects with `name` and `value`; optional `unit`, `qualifier`, `source_refs`;
- layout: finite numeric `x`, `y`, `width`, `height`. Complete explicit rectangles must be positive, nonoverlapping, and inside the canvas. If geometry is omitted, the builder uses deterministic free-cell placement; set it deliberately for final work.

A parameter's evidence may be on the parameter or inherited from its component, but precise parameter locators are preferred. Preserve numeric spelling and unit separately; no unit conversion is performed.

## Ports

Each port has unique `id`, existing `component_id`, `label`, optional `role` (`inlet`, `outlet`, `interface`, `unknown`), `source_refs`, and optional finite numeric `x`, `y`. Port coordinates are absolute SVG coordinates for the builder; omitted inlet/outlet ports use the appropriate node edge. A port with `role: unknown` needs an uncertainty entry whose `affected_ids` contains that port ID.

## Connections

Required fields:

- `id`, `from`, `to`, `medium`, `source_refs`;
- `from` and `to` are objects `{ "component_id": "...", "port_id": "optional..." }`;
- `medium` is `material`, `energy`, or `information`;
- optional `label`, `direction` (`forward` default or `bidirectional`), `status` (`confirmed`, `inferred`, `uncertain`), `order`, `parameters`, and `waypoints` (a list of finite absolute `{x,y}` corridor points). Without waypoints the builder deterministically routes around unrelated nodes; an explicit route that intersects an unrelated node is rejected, and explicit routes are still visually reviewed.

Self-loops require `recycle: true` and evidence. `inferred` requires `rationale`; `uncertain` requires an `uncertainty_id` present in the top-level uncertainty records. The builder uses dashed lines for non-confirmed relations and labels their status, preventing inference from masquerading as fact.

## Steps

Each step has unique `id`, integer `order`, `label`, `source_refs`, and optional `depends_on` (step IDs), `component_ids`, `input_refs`, `output_refs`, `parameter_refs`, `control_refs`, `branch_group`, `termination_condition`, and `status`. Order values are unique. Dependencies must be acyclic and cannot point to the step itself. Dependencies explain prerequisites; `order` preserves stated sequence even for parallel branches.

## Controls

Each control has unique `id`, `label`, `kind`, `target_component_id`, `source_refs`, and optional `target_port_id`, `parameter`, `setpoint`, `unit`, `mode`, `status`, and layout fields. A setpoint retains its original qualifier and unit. Measurement-only controls should use a measurement/sensor kind rather than claiming feedback.

## Stages and dependencies

Each stage has unique `id`, integer `order`, `objective`, `source_refs`, optional `label`, `method_refs`, `input_refs`, `output_refs`, `milestone`, `depends_on`, `termination_condition`, and layout fields. `depends_on` contains stage IDs and must be acyclic. Method/input/output references should resolve to components, steps, controls, or explicit source locators. The builder draws stage dependencies using a separate information-style arrow.

## Legend, uncertainties, and changes

Legend entries have unique `id`, `label`, optional `medium`/`status`, and visual `stroke`, `dash`, `marker`. Every used medium and non-confirmed status should have an explanatory legend entry. Do not define a color that is never used or omit a used encoding.

Uncertainty records have `id`, `kind`, `description`, optional `affected_ids`, `source_refs`, and `impact`. Change records have `id`, `target_id`, `before`, `after`, `reason`, `source_refs`, and `kind` (`scientific`, `layout`, `export`, or `repair`). Use empty strings for genuinely absent prior values in a new object, not fabricated before-states.

## Semantic self-check beyond the validator

- Trace each displayed parameter and control to its exact context; inherited component evidence is only a minimum.
- Verify arrowheads by looking at the rendered image; a syntactically valid edge may still be visually reversed.
- Compare the set of source-required operations with model steps, including terminations and loops.
- Confirm a roadmap dependency was not accidentally drawn as material flow.
- Ensure unresolved scientific content is disclosed and not visually styled as confirmed.
- Treat the generic builder's fitted text and obstacle routing as deterministic starting points. It raises an error when content cannot fit at readable sizes or no route is available; enlarge/reposition nodes or supply source-consistent waypoints rather than accepting clipping. Manual SVG/native edits must retain model IDs and trigger another validation/render cycle.
