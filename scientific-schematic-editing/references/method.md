# Source-bound schematic method

This method implements the contest workorder `editable_relationship_schematic`: scientific judgment comes from the actual case sources and native/LLM review, while these rules make the work reproducible. They do not supply answers to any fixed case.

## Runtime quick path

Official cases run with 64 requests, 900 seconds, and 16384 tokens/response. Use `scripts/contract_guard.py scaffold` to create an honest `partial` `result.json` shell from the actual `output_contract` as soon as the case is read (it refuses to overwrite an existing result), then preserve a supplied editable SVG (inspect it first with `scripts/svg_inspect.py`; create a derived working copy with `--output-with-ids` when targets lack stable IDs, keeping the original source untouched) or build from actual sources. Before rendering, create `provenance.json` with `sources`, `elements`, `changes`, and `exports: []`, then run `scripts/render_svg.py --svg ... --pdf ... --provenance ... --report ...`; `--renderer auto` tries PyMuPDF, CairoSVG, Inkscape, rsvg-convert, and Playwright-Chromium in order. Do not wait for or install a missing renderer. Inspect actual previews and record honest observations, then finalize with `contract_guard.py validate --case ... --result ... --output-root /app/output` and stop. Builder warnings (`--strict` is optional and returns 2 after writing the SVG) and advanced validator failures should be recorded in `validation.json`/`result.json` limitations rather than blocking usable SVG/PDF/PNG deliverables; use `partial` when required science or exports remain unresolved. `python -m unittest discover -s tests -v` is for authors/CI only, is not required during official case execution, and must not block delivery.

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
3. Route to node boundaries, not hidden centers. Use named ports and `via` for important orthogonal bends, or full-boundary `points` for a deliberate manual route. Arrowheads must touch the intended target and no other node.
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
  "font_size": 18, "min_font_size": 9,
  "text_fit": "shrink|error", "routing": "orthogonal|straight",
  "metadata": {"case_id":"copied runtime ID", "source_ids":["src-1"]},
  "groups": [{"id":"g1","label":"...","x":20,"y":60,"width":400,"height":300,
              "fill":"#f7f7f7","stroke":"#555555","evidence":["src-1"]}],
  "nodes": [{"id":"n1","label":"...","x":60,"y":120,"width":150,"height":60,
             "shape":"rounded|rect|ellipse|diamond","fill":"#ffffff",
              "min_font_size":9,"text_fit":"shrink|error",
             "stroke":"#222222","evidence":["src-1:page 2"]}],
  "edges": [{"id":"e1","source":"n1","target":"n2",
             "kind":"directed|causal|sequence|inhibition|association|uncertain",
             "source_port":"auto|north|south|east|west",
              "target_port":"auto|north|south|east|west",
              "label":"optional relation", "evidence":["src-1:page 2"],
             "via":[[bend_x,bend_y]]}],
  "legend": [{"label":"...","kind":"directed|inhibition|association|uncertain|node",
              "color":"#222222","evidence":["src-1"]}],
  "footnotes": ["not to scale; uncertainty statement"]
}
```

Coordinates use SVG's top-left origin; node `x/y/width/height` define its bounding box. IDs must be unique and contain only letters, digits, `_`, `.`, or `-`. Automatic orthogonal routing starts/ends on actual rounded/rectangular/ellipse/diamond boundaries, avoids inflated rectangular node obstacles, and tries a stable sequence of port pairs when both ports are `auto`. Use named `source_port`/`target_port` and optional `via` points to preserve important topology. `via` requests orthogonal intermediate waypoints. Alternatively, `points` is a complete manual polyline, cannot be combined with `via`, and must contain non-zero segments whose first/last points lie on the actual source/target shape boundaries; centers are rejected. `routing=straight` is available for intentional direct connectors.

Text is wrapped at word/CJK boundaries with spaces preserved between words, and fitted down to `min_font_size`; `text_fit=error` forbids shrinking. Edge labels are editable text over a plain white backing rectangle rather than `paint-order` strokes, so PyMuPDF and other renderers do not produce white-stroke artifacts. Impossible fit is an error, while shrinkage, positive-area node bounding-box overlaps, proper edge crossings, overlong edge labels, unrelated-node crossings, and annotation overlap are warnings. Touching node edges are not counted as overlap. `--strict` is an optional author check: it retains the SVG but returns exit 2 whenever warnings remain, so official runtime builds should omit it and record warnings instead of blocking delivery. Annotation rows are wrapped and bottom-reserved deterministically. Text fitting uses conservative character estimates, so actual font/glyph inspection is still required. Unevidenced groups/legend items are marked decorative and must not carry scientific containment or category claims.

Evidence arrays are copied to `data-evidence`; metadata is embedded as JSON in SVG `<metadata>`. Labels remain SVG `<text>`, not rasterized or converted to paths. Shapes and connectors have stable IDs, named layers, geometry attributes, and semantic route points. The builder intentionally does not infer entities, relations, journal settings, or scientific names. It rejects malformed numbers, duplicate IDs, missing endpoints, invalid relations, unsupported shapes/ports, degenerate routes, and out-of-canvas geometry. A warning-free build is not scientific acceptance.

## 5. Source-preserving edits

Before editing, hash the original, copy it to `/app/work`, and keep the original file untouched. Inspect the working copy first:

```bash
python scripts/svg_inspect.py --source /app/work/source.svg --report /app/work/svg-inventory.json
```

The inventory reports source path/SHA-256/bytes, root width/height/viewBox/id, counts (elements, texts, text_spans, other_shapes, groups, ids, missing_ids), text records (`child_tags`, `has_tspan_children`), `<tspan>` span records, shapes, groups, and guidance. If targets lack stable IDs, create a **derived working copy** instead of editing the original or inventing selectors:

```bash
python scripts/svg_inspect.py --source /app/work/source.svg \
  --output-with-ids /app/work/source-with-ids.svg --report /app/work/svg-inventory.json
```

`--output-with-ids` adds deterministic IDs (`sci-<tag>-NNNN`) only to previously unlabelled selectable elements, keeps existing IDs and text content/geometry values intact, records the assigned ID/path/text list under `derived_copy`, and verifies `source_unchanged`. The derived copy is re-serialized, so formatting, namespace prefixes, comments, or processing instructions may differ; the original source remains byte-identical and is the authoritative source for provenance hashes. `svg_inspect.py` refuses `--output-with-ids` or `--report` paths that collide with `--source` (and refuses report/output collisions), and writes a failed report for invalid XML or duplicate IDs without touching the source or creating outputs.

For every change record `object_id`, `field`, `before`, `after`, `reason`, `source_ids`, and `actor` (`agent` or actually observed human action). Preserve all unrelated XML nodes where practical; do not replace selectable text with outlines or embed a screenshot. If source art is only PDF/PNG, label the result a reconstruction and list features that could not be recovered.

`scripts/edit_svg.py --source working.svg --operations edits.json --output edited.svg --report edit-report.json` applies sparse UTF-8 source-span edits rather than serializing the whole XML tree. Operations are a non-empty array (or `{"operations":[...]}`) containing one of:

- `{"id":"...","text":"..."}` — replace leaf text content;
- `{"id":"__root__","attribute":"width","value":...}` — set/remove a root `<svg>` attribute such as `width`, `height`, or `viewBox` (`"remove":true` deletes the whole attribute); `id` replacement is always rejected;
- `{"id":"...","attribute":"fill","value":"..."}` or `{"id":"...","attribute":"fill","remove":true}` — set or delete an element attribute.

Each accepts optional `reason`, `source_ids`, and `actor`. Text replacement is also allowed on a `<text>` element whose children are all `<tspan>` elements: the `<text>` element's stable ID and attributes (`x`, `y`, `font-size`, `fill`, `text-anchor`, etc.) are preserved, while the entire inner tspan markup is replaced by the new escaped text. This simplifies multi-line tspan styling into one line and removes child tspan IDs; the change record adds `child_markup_replaced: true`, `replaced_child_elements`, and `removed_child_ids`, and the report adds a `warnings` entry. Prefer editing a leaf `<tspan>` ID when multi-line styling or child IDs must survive. Non-`<text>` child markup and non-`tspan` children inside `<text>` are rejected.

The tool preserves unrelated bytes (including comments and whitespace outside the changed span), escapes XML, writes atomically, records source/output SHA-256 and structured before/after changes plus `schema_version: "1.1"` and `warnings`, and refuses source=output, report=source, report=output, operations path collisions, duplicate/missing IDs, duplicate operations, overlapping edits, and stable-ID replacement. Ordinary leaf text and attribute edits remain byte-preserving outside the changed span; attribute removal deletes the complete attribute rather than leaving an empty value.

After editing, compare original and new SVG object inventories (re-run `svg_inspect.py` or diff the edit report) and inspect the diff. A requested label change should not silently alter connector direction, group membership, units, or unrelated colors. Check whether any `removed_child_ids` are still cited in provenance. Geometry/style edits may require route and text-fit review. Rebuild all exports from the edited source and update hashes.

## 6. Export and inspection

Preferred export command: `scripts/render_svg.py --svg final.svg --pdf out.pdf --png out.png --provenance provenance.json --report render-report.json --dpi 300`. Auto mode detects PyMuPDF, CairoSVG, Inkscape, rsvg-convert, then Playwright-Chromium and records the selected renderer/version, source SHA-256, export hashes, PNG pixel dimensions, and success/failure counters. It checks PDF header/EOF/startxref and PNG signature/IHDR/IEND, writes outputs atomically only if the SVG hash is unchanged, and updates/replaces matching `provenance.json` export records. If `--provenance` is missing or lacks an `exports` array, the rendered PDF/PNG may remain on disk but the command reports failure, so create/fix provenance and rerun. Optional `--render-log render-log.json` records unreviewed visual-inspection metadata that the agent should update with honest observations. `render_svg.py` never installs tools.

Discover available renderers in `environment/resources.yaml` and with non-destructive version checks. Record exact commands and versions. PyMuPDF, CairoSVG, Inkscape, rsvg-convert, and Playwright have different font, transparency, and page-size behavior; never transfer a check made by one tool to another.

Check, as requested and supported:

- PDF exists, is a real PDF, has expected page count/size, opens in the available renderer, and has readable text; inspect actual font embedding with an available PDF/font tool rather than assuming it.
- PNG has expected pixel dimensions and DPI metadata if required. Pixel dimensions alone do not prove DPI. Verify RGB/CMYK and transparency using actual tools; SVG/PNG normally do not establish a CMYK print workflow.
- SVG contains editable text and vector objects, no substituted raster screenshot, no broken external references, and usable IDs/layers.
- Rendered previews match the current source hash and show no clipping, glyph boxes, overlap, connector mistakes, or legend inconsistencies.

If the requested format cannot be produced, retain source and partials, mark that output/check failed, and report the blocker. Do not claim publication compliance from a file-signature check.

## 7. Provenance and result contract

A useful `provenance.json` has top-level `sources`, `elements`, `changes`, and `exports`. `elements` must cover every builder spec group/node/edge as well as every required entity, relation, numeric label, and meaningful visual encoding; each names an `svg_id` present in the final source. Every PDF/PNG `exports` record requires `path`, `renderer`, `version`, `command`, `source_sha256`, and `sha256`, plus dimensions/DPI/color/font checks where observed. The validator recomputes current SVG/export hashes, checks required-object coverage, verifies PNG chunk boundaries/CRC/IEND and PDF final startxref/EOF structure, and rejects `complete` if any check fails. It still does not establish visual quality, font embedding, DPI/color compliance, journal compliance, or whether a cited source truly supports a claim.

Build `result.json` by starting with the actual `output_contract`, not by guessing keys from this document. `scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json` creates the initial shell only when the result does not exist; it fills declared standard fields (status/partial, empty or clearly marked arrays) while preserving declared field names/types and refusing to invent scientific content. `contract_guard.py validate --case ... --result ... --output-root /app/output` checks exact `case_id`, all declared contract fields and types, status honesty, required standard arrays, declared artifact file existence, and optional artifact SHA-256 values; it is structural and does not judge science or visual quality. Warnings or advanced-validator failures belong in limitations/validation.json and should not block already usable deliverables; null or empty values must be explained by status and limitations. Never report a score or human approval not observed.

## 8. Review order

1. Contract fields and case identity.
2. Source coverage and every required entity/value/unit.
3. Relation type, direction, containment, and hierarchy.
4. Legend/data/annotation agreement.
5. Inspection/derived-copy ID map, edit preservation, and deterministic rebuild.
6. Rendered visual quality and export parameters.
7. Honest status, limitations, versions, and change log.

Stop with `partial` rather than `complete` whenever any required scientific or export item remains unresolved.
