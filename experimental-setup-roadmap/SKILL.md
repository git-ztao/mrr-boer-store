---
name: experimental-setup-roadmap
description: >-
  Use when asked to turn apparatus lists, assembly instructions, methods, process descriptions, or research plans into a source-traceable experimental setup, numbered procedure, material/energy/information-flow diagram, or technical roadmap with editable artwork and rendered previews. Also use for source-preserving edits to such diagrams. Do not use for data analysis or numerical fitting, judging whether an experimental design is scientifically sound, a paper graphical abstract, paper-to-slide conversion, or journal manuscript formatting.
---

# Experimental setup and technical roadmap

Build the drawing from a checked scientific intermediate representation (IR), not from visual intuition. Preserve component identity and quantity, port-level connectivity, material/energy/information direction, operation order, branches/recycles/termination, parameters and units, controls, and roadmap dependencies. A polished picture with an inferred connection or reversed arrow is a failure.

## Read first

- `references/method.md`: extraction, reconciliation, layout, editing, and review method.
- `references/model-schema.md`: IR fields and semantic invariants.
- `references/runtime-export.md`: runtime contract, rendering, provenance, recovery, and final checks.
- `examples/README.md`: executable synthetic create/recheck example with hashed source evidence; never an official case or prepared answer.

## Required workflow

1. **Inspect the actual case.** Read `/input/case.json` and `/input/task.md`; inspect the real files under the case-declared `materials`, `resources`, and any starting-artwork paths. Read `environment/resources.yaml` when present. Do not infer content from a filename or domain label. Record the exact `case_id`, original `output_contract`, requested operation (create/edit/adapt), target dimensions/formats, and source versions.
2. **Establish provenance.** Copy only needed inputs to `/app/work` without modifying originals. Hash each source with SHA-256. Extract text from the actual PDF/document and render relevant pages for visual inspection; OCR only when necessary and label OCR-derived evidence. For existing artwork, inspect its native layers, groups, text, and linked assets before editing.
3. **Save an honest partial immediately.** Create `/app/output/result.json` with the original `case_id` and **every field in the original `output_contract`**, retaining each field's intended type. Add or maintain honest `status`, `sources`, `uncertainties`, and `changes` records as permitted by the contract; never discard an original field to make a simpler schema. Save the IR and any editable source under `/app/output` as soon as they exist, then improve them incrementally.
4. **Extract before drawing.** Populate `/app/work/model.json` using `references/model-schema.md`. Every scientific component, connection, step, control, parameter, stage, and dependency needs a precise source reference (file, page/section/table/line or XML/object ID, and a short supporting excerpt). Keep verbatim values and units. Mark conflicting or ambiguous items `uncertain`; do not silently select one reading. Layout coordinates are design choices, not scientific claims, and need no source excerpt.
5. **Reconcile semantics.** Distinguish parallel units with stable IDs; map same-named parts and aliases explicitly. Check each arrow from outlet to inlet, each split/join/recycle/waste outlet, numbered order against the text, control target and setpoint, and every stage prerequisite. Do not add a missing tube, step, control, or dependency merely because it is typical. Put unresolved possibilities in `uncertainties` and use a visibly unresolved annotation only if the task permits it.
6. **Validate the IR.** Run `python scripts/validate_model.py /app/work/model.json` from this skill directory (or use the equivalent installed path). Errors block a `complete` status. Warnings must be reviewed and recorded; the validator checks structure, not scientific truth.
7. **Create or edit real editable artwork.** For a new diagram, optionally write explicit layout coordinates into the IR and run `python scripts/build_svg.py /app/work/model.json --output /app/output/experimental_setup.svg`. The builder deterministically places omitted nodes, fits English/CJK/long-token text, routes around unrelated nodes, keeps step badges outside first-line labels, and writes portable inline fills/strokes as well as named classes; use `waypoints` for a required corridor. It rejects unreadable text, collisions, explicit routes through unrelated nodes, and impossible routes instead of silently clipping. For an edit/adapt task, preserve the supplied native file and edit a copy in its native structure; do not flatten the whole work into a bitmap or replace a requested source-preserving edit with a redraw. The generic builder is a scaffold, not permission to omit required scientific detail. Name layers/groups, keep labels as text, use stable IDs, and include a legend for every line style/color/medium used.
8. **Render actual previews.** Produce a real PDF and at least one PNG from the final editable source using an available renderer. Follow the case's canvas, color, resolution, and font requirements. Record the executable and actual version; never claim a renderer, font embedding, or export succeeded without checking the resulting file. In `render-log.json`, record the final editable `source.path`/`sha256`, every PDF/PNG `artifacts[].path`/`kind`/`sha256`, and attributed `visual_inspection.status`/`reviewer`; refresh these after the last edit. See `references/runtime-export.md`.
9. **Review against evidence and pixels.** Perform a component-by-component and edge-by-edge comparison to the IR and sources, then inspect the rendered PNG/PDF at intended viewing size for clipped text, overlap, tiny labels, font substitution, incorrect arrows, and legend mismatch. Recheck after every correction. Technical export success does not certify scientific correctness.
10. **Finalize honestly.** Copy final editable source(s), SVG where applicable, PDF, PNG, IR, evidence map, validation/render logs, and change record to `/app/output`. Refresh all hashes after the last edit. Run `python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind diagram --require-current-export`. Set `complete` only when requested artifacts and semantic review are complete; otherwise use `partial` or `failed` and state exactly what is missing and why.

## Dependencies and resource boundaries

The validators use Python 3 standard library only. The SVG builder also uses only the standard library and emits editable SVG text/groups/paths. Rendering may use an already available Inkscape, `rsvg-convert`, CairoSVG, LibreOffice, or equivalent; PDF rasterization may use an available PDF renderer. Do not install globally or assume network access. Use installed font-discovery tools and preserve required fonts lawfully. Record any unavailable dependency as a limitation and retain the best honest partial.

## Inputs and outputs

Inputs are the original case/task, scientific source documents/data, optional native starting artwork, and task-specific export constraints. Outputs always include contract-complete `result.json`; successful drawing runs include editable native/SVG source, machine-readable IR and evidence mapping, real PDF/PNG previews, and source/change/render records. Runtime artifacts may be binary even though the submitted skill is text-only.

## Limitations and failure handling

- Structural validation cannot prove that an excerpt supports a scientific relation; human/native-model review remains necessary.
- OCR, scanned figures, ambiguous labels, hidden ports, and conflicting versions require explicit uncertainty. Never invent numeric values, units, controls, or connectivity.
- The generic SVG builder's automatic placement is presentational only; it does not infer scientific connectivity, reconstruct instrument engineering drawings, generate source data, fit values, or validate scientific plausibility.
- If rendering fails, keep the editable SVG/native source and logs, set `partial`, and identify the failed exporter. If a required native editor is absent, do not claim a source-preserving native edit.
- If sources conflict, preserve both citations and the conflict; do not resolve by plausibility. If a required source is missing, distinguish `missing_material` from `ambiguous_source` and `tool_failure`.

## Self-check

Run `python -m unittest discover -s tests -v` from the skill directory. The tests use explicitly synthetic success/failure fixtures, not official cases or prepared answers. Before finalizing a case, confirm: all contract fields and exact `case_id`; no unsupported scientific element; correct ports/directions/order/parameters/controls/dependencies; no dangling arrows; traceable source locators; editable groups/text; consistent legend; actual nonempty PDF/PNG; visual inspection and current hashes; truthful status, uncertainty, and changes.

## Minimal invocation — illustrative only, not an official case or output

User: “Read the actual case and starting apparatus file, make the requested source-preserving edit, and return editable SVG plus PDF/PNG previews.”

Agent, from the installed skill directory:

```bash
python scripts/validate_model.py /app/work/model.json
python scripts/build_svg.py /app/work/model.json --output /app/output/experimental_setup.svg
python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind diagram --require-current-export
```

The SVG command is only for a newly authored generic scaffold. A real edit task must instead modify a copy of the supplied native artwork as required, render it with an actually available tool, and record the real result.
