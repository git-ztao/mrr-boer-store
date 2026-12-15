# Graphical abstract method

## 1. Define the communication contract

Identify audience, target venue/use, physical or pixel dimensions, orientation, required text/language, and create/edit/adapt mode. Read the actual work order: the organizer task is `graphical_abstract`; figure03 uses primary biological sources and charts use actual source data. Retain original sources and starting artwork hashes.

A graphical abstract is not a collage of every paper figure. It is a single-page answer to: what question, which approach, what core evidence, and what bounded conclusion? Keep the four roles distinguishable even if one visual region carries more than one role.

## 2. Build an evidence ledger

Assign source and locator IDs. A locator records original path/hash, page, section, figure/table/panel, paragraph or native object, and a short verbatim excerpt. For data, record dataset path, table/sheet/column/row or other exact coordinates and units. For a visual reading of a figure, record the rendered page and panel; use OCR only as a labeled aid.

Separate:

- **direct evidence:** explicitly stated or plotted in supplied sources;
- **interpretation:** source-supported synthesis whose scope must not exceed the evidence;
- **inference:** not directly established and normally excluded from a confirmed abstract;
- **design choice:** coordinates, generic colors, spacing, and other nonscientific decisions.

Every visible scientific mark must trace back to the first two categories or a clearly disclosed uncertain status. A plausible canonical pathway is not evidence for this paper.

## 3. Choose one message and its boundary

Draft one sentence containing the system, core finding, and essential condition. Compare it to title/abstract, results, discussion, and limitations; do not rely on the abstract alone if full text qualifies it. Avoid causal verbs for observational results. Do not generalize beyond the tested species, material, range, or comparison.

List qualifiers that cannot be dropped without changing the message: dose/temperature/time, sample group, direction of comparison, statistical or practical uncertainty, context dependence, and stated limitations. The conclusion panel should be a visual compression of the same message, not a second, stronger claim.

Select at most a few evidence clusters that carry this message. Assign omitted details to caption/notes with a reason. Omission is acceptable only when it does not reverse or exaggerate the central conclusion.

## 4. Model the visual science

### Question and method

Show the research object and knowledge gap without adding a motivational claim absent from the source. Method panels include only steps needed to understand the result. Preserve order and branch logic. Do not confuse a schematic proposed mechanism with an experimentally observed result.

### Entities and relations

Use stable IDs for molecules, cells, tissues, materials, devices, samples, and groups. Preserve hierarchy (cell within tissue, component within device) and same/different identity. Spatial containment, temporal sequence, physical interaction, correlation, and causation are different relation types. Use different visual grammar and legends; never make every relation the same solid arrow.

Arrow direction must match evidence. Inhibition, promotion, binding, transport, comparison, and correlation need distinct labels/styles. A spatial relation need not imply a temporal or causal relation. Unknown direction remains unresolved and cannot be made visually definitive.

### Results and data encodings

For each encoding record channel, exact data reference, unit, scale, domain/range, and legend. Preserve zero baselines where relevant and avoid area/length distortions. Do not turn arbitrary icon size into an unintended quantitative encoding. If icon size is not data-driven, keep it consistent or explicitly decorative in the design record.

Color must agree between mark and legend and remain interpretable under common color-vision differences and grayscale. Add shape, line style, labels, or patterns where needed. Do not encode more dimensions than the evidence supports. Keep units/conditions adjacent to the result and use actual supplied data for charts. For a quantitative result panel, generate an editable vector chart from the actual table using `matplotlib_chart.py` and embed it as an asset with `data_mapping`; the chart spec's source rows, units, error labels, and categories must come from the case material. No statistical analysis is performed by this skill.

## 5. Compose the single page

Use panel numbers or a clear reading path for question → method → result → conclusion. Establish one focal point, normally the core result. Give the message/conclusion enough room for qualifiers. Avoid repeated titles, paragraphs, tiny references, and unrelated decoration. Captions or a sidecar notes file can carry secondary detail, but central conditions belong on the canvas.

Set explicit coordinates in the IR. The builder's defaults deterministically place omitted panels/entities but only demonstrate the interface. Explicit panel/entity overlap and canvas/panel overflow are validation errors. English/CJK/long-token text is conservatively fitted, relations are routed around unrelated entities, and explicit corridors through obstacles are rejected. Adjust layout after inspecting real rendering; do not change IDs or evidence when moving objects. Check text metrics with the actual font because character-based fitting remains approximate. Portable inline fills/strokes reduce renderer dependence but do not replace pixel review.

For existing artwork, preserve native layers and objects. A source-preserving edit should retain the composition and unaffected objects unless the task asks for restructuring. Log before/after values and reasons for every scientific or source-asset change. Conversion to SVG alone does not prove native edit fidelity.

For an SVG starting source, first run `svg_inspect.py --source <copy.svg> --report <inventory.json>` to inventory actual text/shape/group IDs, root dimensions and missing IDs. If edit targets lack IDs, run it with `--output-with-ids <derived.svg>` and edit that explicit derived copy; the original is untouched and the report records assigned IDs plus the derived SHA-256. Then use `edit_svg.py` with explicit `replace_text` (with `source_refs`, reflow/fit limits) or allowlisted `set_attributes` operations. It preserves all existing IDs, including tspan IDs, and emits source/output hashes plus a change log. The editor does not perform full artistic re-layout, so re-render and inspect after edits. Do not flatten or redraw around a missing ID; use the derived-copy route or a real native editor.

## 6. Three audit directions

1. **Source → IR:** list every statement/data item required for the message and confirm it is represented or intentionally assigned to notes.
2. **IR → canvas:** click/inspect every visible scientific object and find its model ID and source refs. Remove orphan decorations that imply science.
3. **Canvas → message:** read only the rendered abstract, without the paper. Check that a reviewer would not infer a stronger claim, reversed direction, different group, or unsupported quantitative comparison.

Then inspect output pixels for clipping, overlap, tiny text, font replacement, line/arrow visibility, grayscale, and correct asset cropping. Verify PDF page size and PNG dimensions. Check fonts rather than claiming embedding. Re-run all checks after changes.

## 7. Versions, uncertainty, and recovery

Version the IR and artwork independently. Scientific changes require evidence; layout changes are labeled as design. Uncertainty entries identify affected object IDs, source conflict or missing data, impact on interpretation, and current status. If a central message itself is unsupported, stop at partial rather than selecting a more convenient claim.

If export fails, retain editable source and evidence maps. If the supplied native format cannot be edited faithfully with installed tools, keep the original and best editable conversion, describe losses, and do not claim a complete source-preserving edit. Never fabricate source values, software state, visual checks, scores, or reviewer confirmation.
