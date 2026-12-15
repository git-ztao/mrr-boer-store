# Biological mechanism/pathway method

This method implements the contest workorder `biological_mechanism_pathway`. The primary biological source is the factual basis. A relation-legend or export pass does not replace native/LLM scientific judgment, and no fixed-case answer is stored here.

## Runtime quick path

Official cases run with 64 requests, 900 seconds, and 16384 tokens/response. Use `scripts/contract_guard.py scaffold` to create an honest `partial` `result.json` shell from the actual `output_contract` as soon as the case is read (it refuses to overwrite an existing result), then preserve a supplied editable SVG (inspect it first with `scripts/svg_inspect.py`; create a derived working copy with `--output-with-ids` when targets lack stable IDs, keeping the original source untouched) or build from primary sources. Before rendering, create `provenance.json` with `sources`, `elements`, `changes`, and `exports: []`, then run `scripts/render_svg.py --svg ... --pdf ... --provenance ... --report ...`; `--renderer auto` tries PyMuPDF, CairoSVG, Inkscape, rsvg-convert, and Playwright-Chromium in order. Do not wait for or install a missing renderer. Inspect actual previews and record honest observations, then finalize with `contract_guard.py validate --case ... --result ... --output-root /app/output` and stop. Builder warnings (`--strict` is optional and returns 2 after writing the SVG) and advanced validator failures should be recorded in `validation.json`/`result.json` limitations rather than blocking usable SVG/PDF/PNG deliverables; use `partial` when required biology or exports remain unresolved. `python -m unittest discover -s tests -v` is for authors/CI only, is not required during official case execution, and must not block delivery.

## 1. Evidence units: entity, edge, location, encoding

Record every input source with `id`, `path`, `sha256`, actual version, and parser/tool. Use primary paper page/figure/panel/table locators where possible; distinguish direct text, figure interpretation, and OCR. When the task names `figure03`, inspect the real supplied figure and its primary context rather than assuming a pathway from its label.

Maintain four linked ledgers:

### Entity ledger

For each entity record stable ID, exact display name, entity type (`gene`, `protein`, `complex`, `family`, `cell_type`, `small_molecule`, `other`), species, supported aliases/old names, external identifier, and source locator. Do not treat naming normalization as permission to merge biological concepts:

- gene ≠ its encoded protein;
- complex ≠ an individual subunit;
- family ≠ a specific member;
- same display string across species ≠ one entity without evidence;
- alias/old name requires a source or authoritative naming material supplied/available to the agent.

Preserve source-supported capitalization and gene/protein typography. Do not apply a species naming rule when species is unknown.

### Edge ledger

For each edge record `source`, `target`, `relation`, `direction`, `evidence`, optional source-supported `evidence_strength`, `uncertain`, and exact locator. Direction is explicitly `source_to_target`, `undirected`, or `unknown`; visual left/right position never determines it.

| Relation | Required default semantics |
|---|---|
| activation | directed ordinary arrow, source activates target |
| inhibition | directed perpendicular bar, source inhibits target |
| binding | undirected line unless the source explicitly supports another relation; binding is not activation |
| phosphorylation | directed labeled arrow; substrate/target is not reversed |
| ubiquitination / other modification | directed labeled arrow naming the modification |
| recruitment | directed labeled arrow; recruited entity and destination remain source-supported |
| transport | directed labeled/dashed arrow across the correct boundary |
| unknown | dotted/dashed, explicitly labeled unknown; no canonical relation substituted |

A relation can be uncertain independently of its direction. If direction itself is unknown, use an undirected unknown-style line and disclose it. Feedback and branches must appear explicitly; do not simplify them into a linear chain.

### Location ledger

Record each entity's compartment (`extracellular`, `membrane`, `cytoplasm`, `nucleus`, or `other`) and source. A transmembrane receptor should intersect the membrane band, not sit wholly in cytosol. Nuclear entities remain inside nucleus bounds. Transport edges should connect the actual source-supported compartments; an arrow crossing a membrane does not by itself prove transport.

### Encoding ledger

For every meaningful fill, size, stroke width, shape, and grouping record attribute, exact values/categories, source field/locator, and legend entry. Expression, significance, confidence, and time are different quantities and must not share an unlabeled scale. Decorative colors are labeled as style decisions and must not imply regulation. Activation/inhibition always has a line-end cue in addition to color.

## 2. Topology and layout constraints

1. Draw compartment regions first, then interactions, then nodes/labels. Retain nesting such as nucleus within a cell region where specified.
2. Use a consistent upstream-to-downstream reading order but preserve source-to-target edge data independently of coordinates.
3. Keep source-supported branches and feedback loops; route with deliberate bends to avoid suggesting extra edges.
4. Put activation arrowheads at the activated target and inhibition bars at the inhibited target. Binding lines have no arrowhead by default.
5. Keep labels legible at final size and legends close enough to interpret without covering the pathway. For crowding, use panels/callouts; never delete required biology.
6. Check membrane intersection and compartment containment both in the structured spec and the rendered preview. Geometry can support a biological claim but cannot establish it without evidence.

## 3. Deterministic builder specification

`scripts/build_pathway.py` accepts UTF-8 JSON:

```text
{
  "width":1200, "height":750, "title":"source-supported title",
  "font_family":"Arial, Helvetica, sans-serif", "font_size":17,
  "min_font_size":9, "text_fit":"shrink|error", "routing":"orthogonal|straight",
  "metadata":{"case_id":"runtime ID", "source_ids":["paper-1"]},
  "compartments":[{"id":"cytosol", "label":"Cytoplasm", "kind":"cytoplasm",
                   "x":40,"y":180,"width":1120,"height":430,
                   "fill":"#f7fbff","stroke":"#61758a","evidence":["paper-1:fig 3"]}],
  "nodes":[{"id":"receptor", "label":"exact source name", "entity_type":"protein",
            "compartment":"membrane-id", "location":"inside|membrane",
            "x":100,"y":120,"width":150,"height":60,
            "shape":"auto|rounded|rect|ellipse|diamond|hexagon",
            "min_font_size":9,"text_fit":"shrink|error",
            "fill":"#ffffff","stroke":"#222222","evidence":["paper-1:fig 3"],
            "external_id":"optional supported ID", "aliases":["supported alias"]}],
  "edges":[{"id":"edge-1","source":"receptor","target":"effector",
            "relation":"activation|inhibition|binding|phosphorylation|ubiquitination|modification|recruitment|transport|unknown",
            "direction":"source_to_target|undirected|unknown",
            "label":"relation or source-supported label", "uncertain":false,
            "source_port":"auto|north|south|east|west",
            "target_port":"auto|north|south|east|west",
            "crosses_compartment":false,
            "evidence_strength":"optional source-supplied wording",
            "evidence":["paper-1:fig 3"], "via":[[bend_x,bend_y]]}],
  "encodings":[{"attribute":"fill|size|stroke_width|shape|group",
                 "label":"exact legend/scale meaning", "color":"#4878a8",
                 "source_ids":["paper-1"], "locator":"table/panel/field"}],
  "footnotes":["source-supported uncertainty or abbreviation notes"]
}
```

Compartment `kind` is `extracellular`, `membrane`, `cytoplasm`, `nucleus`, or `other`. `location=inside` requires the full node bounding box inside its declared compartment. `location=membrane` requires its center inside a compartment of kind `membrane`, allowing the node to extend across the band. Nodes and compartments cannot extend outside the canvas.

Default direction is `source_to_target` for directed relations, `undirected` for binding, and `unknown` for unknown relation. Activation/inhibition/modification/recruitment/transport must be directed. Binding must remain undirected in this builder; represent a distinct directional regulation as its actual supported relation instead. Unknown relation may have unknown or explicit direction and must be visibly labeled. Modification/transport labels are retained as editable text.

The builder rejects duplicate IDs, missing endpoints/compartments, invalid semantics, missing evidence, unsupported geometry/ports, degenerate routes, and location violations. Automatic orthogonal routing uses actual rounded/rect/ellipse/diamond/hexagon boundaries, including hexagon east/west mid-vertices, avoids inflated rectangular node obstacles, and tries deterministic alternative port pairs when both ports are automatic. Named `source_port`/`target_port` plus `via` constrain important routes. `via` creates orthogonal intermediate waypoints. A full manual `points` polyline is an alternative to `via`, must have non-zero segments, and must start/end on actual node boundaries rather than hidden centers. `routing=straight` supports intentional direct lines.

Node/compartment labels use deterministic word/CJK wrapping (spaces between words preserved) and shrink no lower than `min_font_size`; `text_fit=error` forbids shrinking. Edge labels are editable text over a plain white backing rectangle rather than `paint-order` strokes, so PyMuPDF and other renderers do not produce white-stroke artifacts. Impossible fit fails. Shrinkage, positive-area node bounding-box overlaps, node/edge crossings, overlong labels, and annotation overlap produce warnings; touching node edges are allowed. `--strict` is an optional author check: it keeps the SVG but returns exit 2 if any warning remains, so official runtime builds should omit it and record warnings instead of blocking delivery. Legend and footnote rows are wrapped and bottom-reserved; the relation legend includes uncertainty and exactly the relation/direction/uncertainty combinations used. Text fit is estimated, so inspect actual rendered fonts and glyphs.

For transport known to cross a compartment boundary, set `crosses_compartment=true`; this is valid only for `transport` and requires different source/target node compartments. It does not infer biological transport from geometry. SVG groups include `data-entity-type`, `data-compartment`, `data-relation`, `data-direction`, uncertainty/cross-compartment flags, `data-evidence`, route points, and geometry attributes. Text remains editable and metadata is embedded as JSON.

## 4. Source-preserving editing

Hash the original, copy it to `/app/work`, and keep the original file untouched. Inspect the working copy first:

```bash
python scripts/svg_inspect.py --source /app/work/source.svg --report /app/work/svg-inventory.json
```

The inventory reports source path/SHA-256/bytes, root width/height/viewBox/id, counts (elements, texts, text_spans, other_shapes, groups, ids, missing_ids), text records (`child_tags`, `has_tspan_children`), `<tspan>` span records, shapes, groups, and guidance. If targets lack stable IDs, create a **derived working copy** instead of editing the original or inventing selectors:

```bash
python scripts/svg_inspect.py --source /app/work/source.svg \
  --output-with-ids /app/work/source-with-ids.svg --report /app/work/svg-inventory.json
```

`--output-with-ids` adds deterministic IDs (`sci-<tag>-NNNN`) only to previously unlabelled selectable elements, keeps existing IDs and text content/geometry values intact, records the assigned ID/path/text list under `derived_copy`, and verifies `source_unchanged`. The derived copy is re-serialized, so formatting, namespace prefixes, comments, or processing instructions may differ; the original source remains byte-identical and is authoritative for provenance hashes. `svg_inspect.py` refuses `--output-with-ids` or `--report` paths that collide with `--source` (and report/output collisions), and writes a failed report for invalid XML or duplicate IDs without touching the source or creating outputs.

Record each change with `object_id`, `field`, `before`, `after`, `reason`, `source_ids`, and actor (`human` only for an observed human action). A requested label/style edit must not silently change relation, direction, compartment, or data encoding. Preserve unrelated objects and verify with before/after inventories.

Use `scripts/edit_svg.py --source working.svg --operations edits.json --output edited.svg --report edit-report.json` for sparse source-span edits. Operations are a non-empty array (or `{"operations":[...]}`) containing one of:

- `{"id":"...","text":"..."}` — replace leaf text content;
- `{"id":"__root__","attribute":"width","value":...}` — set/remove a root `<svg>` attribute such as `width`, `height`, or `viewBox` (`"remove":true` deletes the whole attribute); `id` replacement is always rejected;
- `{"id":"...","attribute":"stroke","value":"..."}` or `{"id":"...","attribute":"stroke","remove":true}` — set or delete an element attribute.

Each accepts optional `reason`, `source_ids`, and `actor`. Text replacement is also allowed on a `<text>` element whose children are all `<tspan>` elements: the `<text>` element's stable ID and attributes (`x`, `y`, `font-size`, `fill`, `text-anchor`, etc.) are preserved, while the inner tspan markup is replaced by the new escaped text. This simplifies multi-line tspan styling into one line and removes child tspan IDs; the change record adds `child_markup_replaced: true`, `replaced_child_elements`, and `removed_child_ids`, and the report adds a `warnings` entry. Prefer editing a leaf `<tspan>` ID when multi-line styling or child IDs must survive. Non-`<text>` child markup and non-`tspan` children inside `<text>` are rejected.

The tool preserves unrelated UTF-8 bytes (including comments and whitespace outside the changed span), escapes XML, writes atomically, records source/output SHA-256, structured before/after changes, `schema_version: "1.1"`, and `warnings`, and refuses source=output, report=source, report=output, operations path collisions, duplicate/missing IDs, duplicate operations, overlapping edits, and stable-ID replacement. Ordinary leaf text/attribute edits remain byte-preserving outside the changed span; attribute removal deletes the complete attribute rather than leaving an empty value. Geometry/style changes still require biological topology and routing review.

Do not turn labels into paths or replace the diagram with a raster screenshot. If only PDF/PNG exists, label the editable output as a reconstruction and list unresolved fonts/layers/topology. After editing, re-run `svg_inspect.py` or diff the edit report to confirm unchanged IDs/text/geometry and check whether any `removed_child_ids` are still cited in provenance. Re-render all exports after every edit and update hashes.

## 5. Provenance file

Use `provenance.json` with `sources`, `elements`, `changes`, and `exports`:

- `sources`: actual path, ID, SHA-256, version/parser observations;
- `elements`: every spec compartment/node/edge and every biological entity, edge, compartment claim, numeric label, and meaningful encoding with `svg_id`, `source_ids`, `locator`, and interpretation/status;
- `changes`: initial creation plus every scientific/style/export change, including before/after values;
- `exports`: for every PDF/PNG, actual `path`, `renderer`, `version`, `command`, current-SVG `source_sha256`, output `sha256`, dimensions/DPI/color/font checks and failures.

The validator checks required-object coverage, references and SVG IDs, semantic/rendered route agreement, uncertainty legends, PNG chunk boundaries/CRC/IEND, PDF final startxref/EOF structure, and current export hashes. It rejects `complete` when any check fails. For a source-preserving edit without a builder spec, omit `--spec`: generic editable-SVG, unique-ID, self-containment, evidence-attribute, provenance, contract, and export checks remain available, but spec-level edge/compartment agreement is not claimed. The validator does not establish visual quality, font embedding, DPI/color compliance, or that a cited paper supports a claimed interaction; those require renderer/tool and primary-source review.

## 6. Rendering and export

Preferred export command: `scripts/render_svg.py --svg final.svg --pdf out.pdf --png out.png --provenance provenance.json --report render-report.json --dpi 300`. Auto mode detects PyMuPDF, CairoSVG, Inkscape, rsvg-convert, then Playwright-Chromium and records the selected renderer/version, source SHA-256, export hashes, PNG pixel dimensions, and success/failure counters. It checks PDF header/EOF/startxref and PNG signature/IHDR/IEND, writes outputs atomically only if the SVG hash is unchanged, and updates/replaces matching `provenance.json` export records. If `--provenance` is missing or lacks an `exports` array, rendered PDF/PNG may remain on disk but the command reports failure, so create/fix provenance and rerun. Optional `--render-log render-log.json` records unreviewed visual-inspection metadata that the agent should update with honest observations. `render_svg.py` never installs tools.

Discover available tools in `environment/resources.yaml` and by non-destructive version checks. Record actual renderer/font versions and commands. PDF/PNG must be rendered from the current SVG. Check target dimensions, requested DPI metadata, font availability/embedding with actual tools, line widths, color/background, and page count/size where required. PyMuPDF, CairoSVG, Inkscape, rsvg-convert, and Playwright can differ in font substitution, text metrics, transparency, and page sizing; inspect actual previews.

Basic signature/dimension checks do not establish font embedding, RGB/CMYK, transparency, DPI metadata, or publication compliance. Inspect both previews for missing CJK/Greek glyphs, arrow/bar orientation, accidental crossings, compartment mistakes, label clipping, and legend mismatch. Fix the source and rerender. If a renderer/font is missing, preserve partial source and report the exact failed capability.

## 7. Contract, failure, and review order

Start `result.json` from the actual `output_contract`, preserve every field and expected type, and copy `case_id`. `scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json` creates the initial shell only when the result does not exist; it fills declared standard fields (status/partial, empty or clearly marked arrays) while preserving declared field names/types and refusing to invent biological content. `contract_guard.py validate --case ... --result ... --output-root /app/output` checks exact `case_id`, all declared contract fields and types, status honesty, required standard arrays, declared artifact file existence, and optional artifact SHA-256 values; it is structural and does not judge biology or visual quality. Put main artifacts, sources, uncertainty, changes, and honest `complete`/`partial`/`failed` status in the designated or permitted additional fields; record warnings/advanced-validator failures in limitations/validation.json rather than blocking usable deliverables. Distinguish missing source, conflicting source, unknown biology, data-encoding conflict, font failure, and export failure. Never invent scores, approval, software state, or scientific values.

Review in this order:

1. contract and case identity;
2. exact biological entity identity/naming;
3. every edge's relation and direction against primary evidence;
4. compartment/membrane topology, branches, and feedback;
5. expression/significance/confidence/time mappings and legends;
6. inspection/derived-copy ID map, source-preserving edit history, and deterministic rebuild;
7. real preview/export checks and honest limitations.

Any unresolved required biological claim or export prevents a truthful `complete` status.
