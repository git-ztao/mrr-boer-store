# Source-bound apparatus and roadmap method

## 1. Establish the work order

Read the case before extracting science. Determine whether the requested operation is new creation, source-preserving edit, or adaptation. Record required canvas/aspect ratio, target use, formats, font policy, color mode, and any figure identifier. The organizer work order is `apparatus_and_technical_route`; figure03 tasks use the primary biological sources and charts use actual source data. Never substitute a domain stereotype for those sources.

Inventory every supplied file with path, byte size, SHA-256, and role. For documents, retain page numbers in extracted text. For starting SVG/PPTX/other editable artwork, inventory object IDs, layers, links, and fonts. For charts, locate the underlying supplied data; digitization from an image is uncertain and must never be presented as original data.

## 2. Evidence ledger

Use stable source IDs such as `S1`, not filenames alone. A source record contains:

- `id`, original relative path, SHA-256, version/date when supplied;
- extraction method and actual tool version;
- page/section/figure/table/paragraph or native object locator;
- verbatim excerpt for each scientific assertion;
- extraction warnings (OCR, clipping, encryption, missing glyph, and so on).

A model item's `source_refs` point into this ledger. A locator should let another reviewer find the evidence without rerunning the model. Short excerpts support review but do not replace inspecting context. Distinguish direct statements, visual readings, and inference. Inference is not direct evidence: it needs a rationale and an uncertainty record, and normally should not appear as a confirmed scientific relation.

## 3. Build the scientific IR

### Components and ports

Extract component labels and quantity before assigning geometry. Give repeated units distinct IDs (`pump_1`, `pump_2`) while preserving their original labels. Record aliases only to reconcile names; do not merge physical duplicates. Preserve relevant parameters as strings plus optional numeric value and exact unit. A value such as `< 5 °C` must not silently become `5 °C`.

Model explicit ports when the source identifies inlet/outlet or interface orientation. A connection endpoint includes component ID and optional port ID. `material`, `energy`, and `information` are separate media; do not let a sensor wire look like a material pipe. A `bidirectional` connection is allowed only when supported. A recycle is a directed edge like any other and must cite its path.

### Steps and branches

Represent the source's main sequence with integer `order`, stable step IDs, and explicit `depends_on`. Use dependencies for parallel branches, joins, loops, and termination conditions. Do not force parallel operations into a false linear order. If the text gives a sequence but no causal dependency, retain the order and avoid adding an unsupported causal label.

Link operations to involved components, inputs, outputs, parameters, and controls. Preserve conditions and qualifiers (`until`, `after`, `while`, temperature, duration, pressure) verbatim in the IR. Number badges must follow `order`, not the visual left-to-right accident of layout.

### Controls

A control record identifies its kind (sensor, controller, valve, interlock, manual operation, or other supplied kind), target component/port, controlled or measured parameter, setpoint/range and unit, and evidence. Do not confuse a measurement readout with a feedback controller. If feedback is claimed, the corresponding information path and controller relation must both be supported.

### Roadmap stages

Each stage has an objective, methods, inputs, outputs, milestone, order, and `depends_on` when supplied. A roadmap dependency is not a material pipe. Draw it with a separate style and legend entry. Preserve parallel work packages, feedback between stages, decision gates, and terminal milestones. Do not turn dependencies into a decorative list of equal boxes.

## 4. Reconciliation passes

Perform these as separate checks:

1. **Identity:** every visible scientific object maps to one model ID; quantities and aliases agree.
2. **Connectivity:** every edge endpoint and port exists; no arrow terminates in empty space; direction agrees with evidence; splits, joins, recycles, vents, and waste are accounted for.
3. **Order:** step numbers and dependency topology agree with the source; branch and termination conditions survive.
4. **Parameters:** labels, inequalities, significant digits, units, and conditions are unchanged.
5. **Controls:** sensors/controllers/actuators are not conflated; targets and setpoints remain attached.
6. **Roadmap:** objectives/methods/inputs/outputs/milestones and dependencies are not dropped.
7. **Coverage:** every required source statement is either represented, deliberately assigned to caption/notes, or listed as excluded with a reason.

Use two reviewers when available: one traces source-to-model, the other model-to-render. The second direction catches unsupported additions.

## 5. Layout without semantic drift

Choose a reading direction only after the topology is known. Main material paths should be visually dominant; energy and information must remain distinguishable in grayscale as well as color. Use direct labels near edges where crossings would be ambiguous. Place ports before routing. Route around labels rather than through them; add junction dots only for true joins, not mere crossings. Keep repeated units visually consistent but separately named.

For procedures, align number badges with operations and retain branch/loop labels. For roadmaps, group stages by actual progression and use dependency arrows, not chronological assumptions. Local enlargements need a clear parent-region indicator and must not introduce extra interfaces.

Use an explicit coordinate system. The builder preserves complete explicit node geometry, places omitted nodes into deterministic free grid cells, and routes connections on an orthogonal visibility grid around unrelated nodes. Supply `connections[].waypoints` when a source-preserving route needs a specific corridor. Node labels/details are wrapped for English, CJK, and long tokens and fitted together; step badges sit outside first-line label boxes, explicit corridors through unrelated nodes are rejected, and portable inline fills/strokes accompany named classes. The build fails instead of allowing overlap or shrinking below minimum sizes. This determinism makes changes inspectable, but rendered-pixel review is still required. Revise coordinates while keeping scientific IDs stable.

## 6. Source-preserving edits

Work on a copy and keep the original hash. Preserve existing layer/group IDs, styles, linked assets, and native text wherever possible. Change only required objects and log each as `before`, `after`, `reason`, and `source_refs`. If converting from another native format is unavoidable, retain the original and converted source, identify conversion losses, and mark status partial when the requested native fidelity was not achieved.

For SVG, run `svg_inspect.py` on the copy to inventory real texts/shapes/groups and stable IDs. If a target lacks an ID, `--output-with-ids` creates an explicit derived working copy and records the deterministic assignments; keep the original and derived hashes. Use `edit_svg.py` for targeted `replace_text`, `set_attribute` and `remove_attribute` operations. Text edits require `source_refs`; attribute edits state whether they are layout-only. The editor patches only addressed UTF-8 byte spans, preserves all unrelated bytes and every existing ID, can address root attributes with `target: "root"`, and refuses unknown IDs, duplicate IDs/operations, overlapping spans, invalid scalar values and source overwrite. Its report records source/output hashes, the operations hash, each before/after change and ID-preservation evidence. A `<text>` containing only `<tspan>` children keeps those tspan elements/IDs while writing the new text into the first and emptying later spans; this does not reflow text, so render and inspect. For non-SVG native files, use an actually available native editor and log equivalent changes.

Do not rasterize text or the whole diagram to make export easy. Embedded raster source figures may remain raster when that is their original form, but new labels and diagram geometry must remain editable. Never imply that editing an exported PDF is equivalent to preserving the native source. See `references/svg-edit.md` for the exact schema and failure rules.

## 7. Visual and export review

Inspect the final pixels, not only the SVG markup. At intended display size, check minimum readable text, Chinese/special glyphs, arrowhead visibility, line crossings, clipping, panel labels, and legend agreement. Check PDF page geometry and PNG dimensions with real tools. Font embedding is a property to inspect, not a statement to assume. A missing font requires substitution review or an honest failure record.

For chart content, map every mark to supplied data and preserve axes, scales, units, and legends. This skill does not fit or analyze the data. For scientific correctness, use source-bound native/LLM judgment where available; literal string matching and valid exports are only supporting checks.

## 8. Change and uncertainty discipline

Record model and artwork versions separately. Any scientific change must cite evidence; any layout-only change should be labeled as such. Keep uncertainties atomic: missing value, conflicting connection, ambiguous direction, unreadable label, unsupported inference, or tool limitation. State impact on the figure and whether the result is complete, partial, or failed. Never use a low-confidence numeric score as a substitute for an explanation.
