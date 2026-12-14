# Biological mechanism/pathway method

This method implements the contest workorder `biological_mechanism_pathway`. The primary biological source is the factual basis. A relation-legend or export pass does not replace native/LLM scientific judgment, and no fixed-case answer is stored here.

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
  "metadata":{"case_id":"runtime ID", "source_ids":["paper-1"]},
  "compartments":[{"id":"cytosol", "label":"Cytoplasm", "kind":"cytoplasm",
                   "x":40,"y":180,"width":1120,"height":430,
                   "fill":"#f7fbff","stroke":"#61758a","evidence":["paper-1:fig 3"]}],
  "nodes":[{"id":"receptor", "label":"exact source name", "entity_type":"protein",
            "compartment":"membrane-id", "location":"inside|membrane",
            "x":100,"y":120,"width":150,"height":60,
            "shape":"auto|rounded|rect|ellipse|diamond|hexagon",
            "fill":"#ffffff","stroke":"#222222","evidence":["paper-1:fig 3"],
            "external_id":"optional supported ID", "aliases":["supported alias"]}],
  "edges":[{"id":"edge-1","source":"receptor","target":"effector",
            "relation":"activation|inhibition|binding|phosphorylation|ubiquitination|modification|recruitment|transport|unknown",
            "direction":"source_to_target|undirected|unknown",
            "label":"relation or source-supported label", "uncertain":false,
            "evidence_strength":"optional source-supplied wording",
            "evidence":["paper-1:fig 3"], "points":[[x1,y1],[x2,y2]]}],
  "encodings":[{"attribute":"fill|size|stroke_width|shape|group",
                 "label":"exact legend/scale meaning", "color":"#4878a8",
                 "source_ids":["paper-1"], "locator":"table/panel/field"}],
  "footnotes":["source-supported uncertainty or abbreviation notes"]
}
```

Compartment `kind` is `extracellular`, `membrane`, `cytoplasm`, `nucleus`, or `other`. `location=inside` requires the full node bounding box inside its declared compartment. `location=membrane` requires its center inside a compartment of kind `membrane`, allowing the node to extend across the band. Nodes and compartments cannot extend outside the canvas.

Default direction is `source_to_target` for directed relations, `undirected` for binding, and `unknown` for unknown relation. Activation/inhibition/modification/recruitment/transport must be directed. Binding must remain undirected in this builder; represent a distinct directional regulation as its actual supported relation instead. Unknown relation may have unknown or explicit direction and must be visibly labeled. Modification/transport labels are retained as editable text.

The builder rejects duplicate IDs, missing endpoints/compartments, invalid semantics, missing evidence, unsupported geometry, and location violations. It generates relation legend entries only for relations actually used plus explicit encoding entries. SVG groups include `data-entity-type`, `data-compartment`, `data-relation`, `data-direction`, `data-evidence`, and geometry attributes. Text remains editable and metadata is embedded as JSON.

## 4. Source-preserving editing

Hash the original and copy it to work. Inventory object IDs, text, edges, and groups. Record each change with `object_id`, `field`, `before`, `after`, `reason`, `source_ids`, and actor. A requested label/style edit must not silently change relation, direction, compartment, or data encoding. Preserve unrelated objects and verify with before/after inventories.

Do not turn labels into paths or replace the diagram with a raster screenshot. If only PDF/PNG exists, label the editable output as a reconstruction and list unresolved fonts/layers/topology. Re-render all exports after every edit and update hashes.

## 5. Provenance file

Use `provenance.json` with `sources`, `elements`, `changes`, and `exports`:

- `sources`: actual path, ID, SHA-256, version/parser observations;
- `elements`: every biological entity, edge, compartment claim, numeric label, and meaningful encoding with `svg_id`, `source_ids`, `locator`, and interpretation/status;
- `changes`: initial creation plus every scientific/style/export change, including before/after values;
- `exports`: actual renderer command/version, source and output hashes, dimensions/DPI/color/font checks and failures.

The validator checks that references and SVG IDs exist. It does not verify that a cited paper really supports a claimed interaction; that requires source review.

## 6. Rendering and export

Discover available tools in `environment/resources.yaml` and by non-destructive version checks. Record actual renderer/font versions and commands. PDF/PNG must be rendered from the current SVG. Check target dimensions, requested DPI metadata, font availability/embedding with actual tools, line widths, color/background, and page count/size where required.

Basic signature/dimension checks do not establish font embedding, RGB/CMYK, transparency, DPI metadata, or publication compliance. Inspect both previews for missing CJK/Greek glyphs, arrow/bar orientation, accidental crossings, compartment mistakes, label clipping, and legend mismatch. Fix the source and rerender. If a renderer/font is missing, preserve partial source and report the exact failed capability.

## 7. Contract, failure, and review order

Start `result.json` from the actual `output_contract`, preserve every field and expected type, and copy `case_id`. Put main artifacts, sources, uncertainty, changes, and honest `complete`/`partial`/`failed` status in the designated or permitted additional fields. Distinguish missing source, conflicting source, unknown biology, data-encoding conflict, font failure, and export failure. Never invent scores, approval, software state, or scientific values.

Review in this order:

1. contract and case identity;
2. exact biological entity identity/naming;
3. every edge's relation and direction against primary evidence;
4. compartment/membrane topology, branches, and feedback;
5. expression/significance/confidence/time mappings and legends;
6. source-preserving edit history and deterministic rebuild;
7. real preview/export checks and honest limitations.

Any unresolved required biological claim or export prevents a truthful `complete` status.
