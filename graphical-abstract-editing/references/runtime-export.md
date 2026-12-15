# Runtime, export, and self-check contract

## Actual inputs and portable resources

The evaluator installs the skill under `/skills/weekly-skill`; package references remain relative to the skill root. Read `/input/case.json`, `/input/task.md`, case-declared materials/resources, actual starting artwork, and `environment/resources.yaml` when available. Use `/app/work` for scratch/copies and `/app/output` for final artifacts. Do not assume any pre-extracted answer layer for PDFs.

Immediately write `/app/output/result.json` with exact `case_id`, all fields from the original `output_contract`, and honest status/source/uncertainty/change information. Retain original field names and types; use equivalent original provenance fields where supplied instead of inventing incompatible duplicates. Save editable partials early and update them incrementally. The IR is supporting evidence, not a replacement for requested result fields.

Recommended names, unless the case says otherwise: `graphical_abstract.svg` plus any required native file, `graphical_abstract.pdf`, `graphical_abstract.png`, `abstract.json`, `evidence.json`, `validation.json`, and `render-log.json`.

## Tool and source provenance

Record each input path, SHA-256, version, extraction/render tool, actual version, command/arguments, warnings, and output hash. Use only available local tools and fonts. Check availability before choosing Inkscape, `rsvg-convert`, CairoSVG, LibreOffice, PDF utilities, or native editors. No global installation or credential use is required.

For PDF sources, preserve page association between extracted text and rendered page. OCR-derived text is uncertain until checked visually. For figure03, inspect the supplied primary biological sources. For charts, use the actual supplied data and record table/row/column mappings. Do not use generic external artwork as scientific evidence.

## Editable source and real previews

The final SVG contains named layers/groups, stable scientific IDs, editable text, explicit arrows/markers, and valid asset references. Deliver supplied native editable source as required. New text/geometry must not be flattened into a screenshot. Originally raster source panels can remain raster but should remain separate movable/croppable assets with provenance; disclose any editability limits.

`build_svg.py` is deterministic for the same model bytes and inserts no fake timestamp. It fits text, routes relations, renders linked encoding swatches, and provides a scaffold for panels, entities, relations, message/qualifiers, assets, and legends. `--embed-assets` verifies bytes and inline-embeds SVG assets with namespaced IDs so simple renderers do not drop external vector references. `edit_svg.py` performs evidence-attributed text replacement and layout-only attribute edits while retaining IDs and editable objects. The builder does not draw quantitative charts from values or manufacture biological icons. Enrich the scaffold or edit native source using only supported content.

Export the final source itself to PDF and PNG. Respect exact canvas, pixel dimensions, resolution, and color requirements. Inspect file signatures and dimensions; `check_result.py` does basic checks. Inspect actual rendering for blank pages, clipping, overlap, font substitution, Chinese/special glyphs, incorrect arrows, missing assets, and legend mismatch. Check PDF font embedding with available tools or mark it unknown/not checked. Do not infer CMYK, embedding, resolution, or software success from file extensions.

The current-export `render-log.json` has `source: {path, sha256}`, `artifacts: [{path, kind: "pdf"|"png", sha256}]`, and `visual_inspection: {status, reviewer, findings}`. Paths stay under `/app/output`; `reviewed` requires an actual reviewer/model and completed inspection, not a template value. Rerender, reinspect, and refresh every hash after any final edit.

## Result and artifact checks

`validate_abstract.py` checks IDs, strict JSON, references, four narrative roles, relation direction/status/routes, explicit geometry, encoding/legend links, and change records. `check_result.py` checks common output-contract shapes and declared types, exact case ID, status/provenance, and nonempty SVG/PDF/PNG artifacts. With `--require-current-export`, a complete result also needs `render-log.json` with current editable-source and PDF/PNG hashes plus attributed reviewed visual inspection. All can pass a scientifically wrong figure; source-bound scientific/native/LLM judgment remains necessary.

Use `complete` only after semantic and visual review and all requested artifacts. Use `partial` when some usable source exists but exports/native fidelity/content remain incomplete. Use `failed` when no requested result can be produced. Partial/failed records explain missing/degraded outputs and impacts. Classify `missing_material`, `ambiguous_source`, `source_conflict`, `unsupported_message`, `missing_data`, `missing_dependency`, `tool_failure`, or `validation_failure`.

## Final discipline

Refresh all output hashes after final edits. Keep artifacts within `/app/output`, avoid symlinks, and write strict UTF-8 JSON without NaN/Infinity. Never fabricate scientific data, missing fonts/software, export logs, visual inspection, benchmark scores, or human confirmation. The submitted skill remains at most 50 UTF-8 text files, 500 KB per file, 2 MB total, no symlinks; runtime binary artifacts are retained separately.
