# Source-bound schematic method

This method implements the contest workorder `editable_relationship_schematic`: scientific judgment comes from the actual case sources and native/LLM review, while these rules make the work reproducible. They do not supply answers to any fixed case.

## 1. Evidence ledger and source precedence

Read all supplied material before drawing. For each source record:

```json
{"id":"src-1","path":"relative/or/absolute/runtime/path","sha256":"observed digest","version":"source version or null","parser":"observed tool/version or null"}
```

For each depicted item record `element_id`, `svg_id`, `source_ids`, `locator`, `source_text_or_value`, `interpretation`, and `status`. A locator should be as specific as the source permits: PDF page plus figure/table region, document heading and paragraph, worksheet/cell, CSV header plus 1-based data-row number, or source SVG object ID. Do not call an OCR guess a quotation.

Use separate ledger arrays for:

- **Entities:** exact name, type, aliases only when sources establish them, attributes, values, and units.
- **Relationships:** subject, object, relation, direction, evidence status, and source. Direction is `source → target`; never derive it from layout.
- **Structure:** containment, siblings, sequence, branches, feedback, grouping, and panel membership.
- **Visual mappings:** every meaningful color, shape, line, size, legend item, axis, and label. Decorative choices must be identified as decorative.
- **Constraints:** canvas, target format, physical size, DPI, fonts, line widths, color mode, panel letters, and required labels.

Explicit current-case requirements take precedence over a template. For conflicting primary sources, retain both citations and ask the case's stated precedence rule; if none exists, mark uncertainty. Missing evidence is different from conflicting evidence and different from a renderer failure.

## 2. Relationship grammar

| Meaning | Graphic encoding | Frequent error to reject |
|---|---|---|
| containment/part-of | bounded group or nested container | containment drawn as activation/flow |
| parallel/sibling | same-level containers, no implied connector | siblings placed in a causal chain |
| directed process/sequence/causation | arrow from upstream to downstream | reversed source and target |
| inhibition | perpendicular bar endpoint, never an ordinary arrow | red color used as the only inhibition cue |
| association/binding | non-arrow connector when direction is unsupported | adding an arrow for visual symmetry |
| uncertain/unknown relation | dashed/dotted connector plus explicit label | silently selecting a canonical mechanism |
| modification/transport | labeled directed connector with distinct style | dropping the relation label |

Color is redundant encoding, never the only carrier of scientific meaning. Every non-obvious symbol appears in a legend. Legends contain exactly the categories/relations used or explicitly requested; no fabricated categories. If a diagram has no meaningful quantitative scale, state “not to scale” where appropriate. Do not introduce numeric scales from pixels.

## 3. Layout as constrained semantics

1. Draw groups/containers before nodes and connectors. Preserve nesting depth.
2. Place upstream-to-downstream reading order consistently; branches and feedback must remain explicit rather than being forced into a line.
3. Route to node boundaries, not hidden centers. Use the builder's explicit `points` for important bends. Arrowheads must touch the intended target and no other node.
4. Check source and target endpoints in the SVG and preview. A visually nearby connector is not evidence of a relationship.
5. Maintain readable type at final physical size, adequate contrast, aligned panels, and consistent labels. Use panel letters only when requested or needed by the source.
6. At small size, prefer simplifying decoration or adding a panel over shrinking essential text. Never remove required entities to make layout easier.

## 4. Deterministic SVG specification

`scripts/build_schematic.py` accepts UTF-8 JSON:

```text
{
  "width": 1200, "height": 700,
  "title": "source-supported title",
  "font_family": "Arial, Helvetica, sans-serif",
  "font_size": 18,
  "metadata": {"case_id":"copied runtime ID", "source_ids":["src-1"]},
  "groups": [{"id":"g1","label":"...","x":20,"y":60,"width":400,"height":300,
              "fill":"#f7f7f7","stroke":"#555555","evidence":["src-1"]}],
  "nodes": [{"id":"n1","label":"...","x":60,"y":120,"width":150,"height":60,
             "shape":"rounded|rect|ellipse|diamond","fill":"#ffffff",
             "stroke":"#222222","evidence":["src-1:page 2"]}],
  "edges": [{"id":"e1","source":"n1","target":"n2",
             "kind":"directed|causal|sequence|inhibition|association|uncertain",
             "label":"optional relation", "evidence":["src-1:page 2"],
             "points":[[x1,y1],[x2,y2],"..."]}],
  "legend": [{"label":"...","kind":"directed|inhibition|association|uncertain|node",
              "color":"#222222","evidence":["src-1"]}],
  "footnotes": ["not to scale; uncertainty statement"]
}
```

Coordinates use SVG's top-left origin; node `x/y/width/height` define its bounding box. IDs must be unique and contain only letters, digits, `_`, `.`, or `-`. `points` is optional and replaces automatic endpoint routing, so all points must be deliberate and visible. Evidence arrays are copied to `data-evidence`; metadata is embedded as JSON in SVG `<metadata>`. Labels remain SVG `<text>`, not rasterized or converted to paths. Shapes and connectors have stable IDs and named layers.

The builder intentionally does not infer entities, relations, journal settings, or scientific names. It rejects malformed numbers, duplicate IDs, missing endpoints, invalid relations, unsupported shapes, and out-of-canvas groups/nodes. Warnings about probable label overflow require visual review, not automatic scientific acceptance.

## 5. Source-preserving edits

Before editing, hash the original and make a working copy. Inventory its object IDs and text. For every change record `object_id`, `field`, `before`, `after`, `reason`, `source_ids`, and `actor` (`agent` or actually observed human action). Preserve all unrelated XML nodes where practical; do not replace selectable text with outlines or embed a screenshot. If source art is only PDF/PNG, label the result a reconstruction and list features that could not be recovered.

After editing, compare original and new SVG object inventories. A requested label change should not silently alter connector direction, group membership, units, or unrelated colors. Rebuild all exports from the edited source and update hashes.

## 6. Export and inspection

Discover available renderers in `environment/resources.yaml` and with non-destructive version checks. Record exact commands and versions. CairoSVG, Inkscape, and Office/PDF tools have different font and transparency behavior; never transfer a check made by one tool to another.

Check, as requested and supported:

- PDF exists, is a real PDF, has expected page count/size, opens in the available renderer, and has readable text; inspect actual font embedding with an available PDF/font tool rather than assuming it.
- PNG has expected pixel dimensions and DPI metadata if required. Pixel dimensions alone do not prove DPI. Verify RGB/CMYK and transparency using actual tools; SVG/PNG normally do not establish a CMYK print workflow.
- SVG contains editable text and vector objects, no substituted raster screenshot, no broken external references, and usable IDs/layers.
- Rendered previews match the current source hash and show no clipping, glyph boxes, overlap, connector mistakes, or legend inconsistencies.

If the requested format cannot be produced, retain source and partials, mark that output/check failed, and report the blocker. Do not claim publication compliance from a file-signature check.

## 7. Provenance and result contract

A useful `provenance.json` has top-level `sources`, `elements`, `changes`, and `exports`. `elements` should cover every required entity, relation, numeric label, and meaningful visual encoding; each names an `svg_id` present in the final source. `exports` records renderer, version, command, source hash, output hash, dimensions, and individual check outcomes. The validator checks structural traceability, not whether the cited source truly supports the claim.

Build `result.json` by starting with the actual `output_contract`, not by guessing keys from this document. Add requested main-result/artifact data in the expected fields and retain `case_id`. Include source references, uncertainties, and changes in the contract-designated locations; if the contract permits additional fields, use `sources`, `uncertainty`, and `changes`. Null or empty values must be explained by status and limitations. Never report a score or human approval not observed.

## 8. Review order

1. Contract fields and case identity.
2. Source coverage and every required entity/value/unit.
3. Relation type, direction, containment, and hierarchy.
4. Legend/data/annotation agreement.
5. Edit preservation and deterministic rebuild.
6. Rendered visual quality and export parameters.
7. Honest status, limitations, versions, and change log.

Stop with `partial` rather than `complete` whenever any required scientific or export item remains unresolved.
