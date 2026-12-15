# Runtime, export, and self-check contract

## Official runtime fast path

The official budget is 64 model requests, 900 s, and 16384 tokens per response. During official case execution, use this shortest route and stop when the contract is complete or honestly partial:

1. inspect `/input/case.json`, `/input/task.md`, actual materials/resources, starting artwork, and the original `output_contract`;
2. `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json` for an early honest `partial` result preserving every contract field;
3. preserve a supplied native source on a copy under `/app/work` (for SVG: `svg_inspect.py --source ... --report ... [--output-with-ids ...]` for real IDs/derived copy, then `edit_svg.py`), or build the actual editable abstract from `/app/work/abstract.json` with `build_svg.py --embed-assets`;
4. `python scripts/render_svg.py --svg <final.svg> --pdf <final.pdf> --png <final.png> --dpi <dpi> --render-log /app/output/render-log.json --report /app/output/render-report.json` for real PDF/PNG exports with observed renderer/version and current hashes;
5. open the actual previews and record attributed observations in `render-log.json` (`visual_inspection.status` stays `unreviewed` unless actually inspected);
6. fill every original contract field, refresh hashes, set truthful status, optionally run `contract_guard.py validate` or `check_result.py --require-current-export`, and stop.

Author unit tests are maintenance checks and are not run during official case execution. Optional validators are supporting checks: a failure (for example unreviewed inspection) must not block or delete usable artifacts—keep them, disclose the limit, and remain `partial`.

## Actual inputs and portable resources

The evaluator installs the skill under `/skills/weekly-skill`; package references remain relative to the skill root. Read `/input/case.json`, `/input/task.md`, case-declared materials/resources, actual starting artwork, and `environment/resources.yaml` when available. Use `/app/work` for scratch/copies and `/app/output` for final artifacts. Do not assume any pre-extracted answer layer for PDFs.

Immediately write `/app/output/result.json` with exact `case_id`, all fields from the original `output_contract`, and honest status/source/uncertainty/change information. Retain original field names and types; use equivalent original provenance fields where supplied instead of inventing incompatible duplicates. Save editable partials early and update them incrementally. The IR is supporting evidence, not a replacement for requested result fields.

Recommended names, unless the case says otherwise: `graphical_abstract.svg` plus any required native file, `graphical_abstract.pdf`, `graphical_abstract.png`, `abstract.json`, `evidence.json`, `validation.json`, and `render-log.json`.

## Tool and source provenance

Record each input path, SHA-256, version, extraction/render tool, actual version, command/arguments, warnings, and output hash. Use only available local tools and fonts. Check availability before choosing Inkscape, `rsvg-convert`, CairoSVG, LibreOffice, PDF utilities, or native editors. No global installation or credential use is required.

For PDF sources, preserve page association between extracted text and rendered page. OCR-derived text is uncertain until checked visually. For figure03, inspect the supplied primary biological sources. For charts, use the actual supplied data and record table/row/column mappings. Do not use generic external artwork as scientific evidence.

## Editable source and real previews

The final SVG contains named layers/groups, stable scientific IDs, editable text, explicit arrows/markers, and valid asset references. Deliver supplied native editable source as required. New text/geometry must not be flattened into a screenshot. Originally raster source panels can remain raster but should remain separate movable/croppable assets with provenance; disclose any editability limits.

`build_svg.py` is deterministic for the same model bytes and inserts no fake timestamp. It fits text, routes relations, renders linked encoding swatches, and provides a scaffold for panels, entities, relations, message/qualifiers, assets, and legends. `--embed-assets` verifies bytes and inline-embeds SVG assets with namespaced IDs so simple renderers do not drop external vector references. `svg_inspect.py` inventories an existing SVG without modifying it; `--output-with-ids` writes a separate derived working copy with deterministic IDs and records assignments/hashes (no formatting whitespace is inserted into text). `edit_svg.py` then performs evidence-attributed text replacement (reflow/fit) and allowlisted layout-only attribute edits while retaining existing IDs—including tspan IDs—and editable objects. Its change log records source/output hashes, before/after values, reasons and evidence. Editing a derived copy is disclosed as such; it is not an untouched-original claim. The abstract builder itself does not draw quantitative charts from values or manufacture biological icons; a real result panel can be generated from actual data by the bundled `matplotlib_chart.py`, then embedded as a vector asset with a checked `data_mapping` record. Enrich the scaffold or edit native source using only supported content.

Export the final source itself to PDF and PNG. Respect exact canvas, pixel dimensions, resolution, and color requirements. `scripts/render_svg.py` wraps real local export for SVG sources: it auto-detects PyMuPDF, CairoSVG, Inkscape, `rsvg-convert`, or Playwright; validates PDF/PNG structure and PNG dimensions; verifies the editable SVG did not change during rendering; and records observed renderer/version/command and current hashes. `--render-log` writes `render-log.json` with `visual_inspection.status: "unreviewed"`; `--report` writes a pass/fail report. It exits nonzero with an honest report instead of simulating output. Inspect file signatures and dimensions; `check_result.py` does basic checks. Inspect actual rendering for blank pages, clipping, overlap, font substitution, Chinese/special glyphs, incorrect arrows, missing assets, and legend mismatch. Check PDF font embedding with available tools or mark it unknown/not checked. Do not infer CMYK, embedding, resolution, or software success from file extensions.

The current-export `render-log.json` has `source: {path, sha256}`, `artifacts: [{path, kind: "pdf"|"png", sha256}]`, and `visual_inspection: {status, reviewer, findings}`. Paths stay under `/app/output`; `render_svg.py` leaves status `unreviewed`, and `reviewed` requires an actual reviewer/model and completed inspection, not a template value. Rerender, reinspect, and refresh every hash after any final edit.

## Result and artifact checks

`validate_abstract.py` checks IDs, strict JSON, references, four narrative roles, relation direction/status/routes, explicit geometry, encoding/legend links, and change records. `contract_guard.py` scaffolds and validates common contract shapes (mapping, field list, JSON-Schema-like, embedded JSON string), preserving every original field and declared type; it checks exact `case_id`, `status`, required provenance arrays, artifact existence, containment under the output root, and declared SHA-256 hashes. `check_result.py` adds stricter JSON/artifact-signature checks. With `--require-current-export`, a complete result also needs `render-log.json` with current editable-source and PDF/PNG hashes plus attributed reviewed visual inspection. All can pass a scientifically wrong figure; source-bound scientific/native/LLM judgment remains necessary. Optional check failures (including unreviewed exports) never invalidate a usable, honestly disclosed `partial` result.

Use `complete` only after semantic and visual review and all requested artifacts. Use `partial` when some usable source exists but exports/native fidelity/content remain incomplete. Use `failed` when no requested result can be produced. Partial/failed records explain missing/degraded outputs and impacts. Classify `missing_material`, `ambiguous_source`, `source_conflict`, `unsupported_message`, `missing_data`, `missing_dependency`, `tool_failure`, or `validation_failure`.

## Final discipline

Refresh all output hashes after final edits. Keep artifacts within `/app/output`, avoid symlinks, and write strict UTF-8 JSON without NaN/Infinity. Never fabricate scientific data, missing fonts/software, export logs, visual inspection, benchmark scores, or human confirmation. The submitted skill remains at most 50 UTF-8 text files, 500 KB per file, 2 MB total, no symlinks; runtime binary artifacts are retained separately.
