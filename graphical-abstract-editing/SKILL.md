---
name: graphical-abstract-editing
description: >-
  Use when asked to create, revise, or adapt a single-page scientific graphical abstract from a paper, experiment record, source figure, or research description, especially when claims, mechanisms, data encodings, legends, editability, and PDF/PNG export must remain traceable. Do not use for apparatus engineering or technical-roadmap diagrams, full paper writing, statistical analysis, experimental design, slide decks, or a decorative infographic not bound to one scientific message.
---

# Source-bound graphical abstract editing

Compress **one source-supported scientific message** into a coherent question → method → result → conclusion visual narrative. Retain the conditions, population/material/system, comparators, directionality, units, uncertainty, and limitations that make that message true. Do not introduce a stronger causal claim, a new mechanism, or an unsupported number for visual appeal.

## Read first

- `references/method.md`: message selection, evidence mapping, visual encoding, layout, and editing.
- `references/abstract-schema.md`: scientific intermediate representation (IR) and invariants.
- `references/runtime-export.md`: case/runtime contract, real exports, failure recovery, and self-check.
- `examples/README.md`: executable synthetic create/edit example with source data and a reusable vector asset; never an official case or prepared answer.

## Required workflow

1. **Read the actual task and sources.** Read `/input/case.json`, `/input/task.md`, all case-declared materials/resources, and any starting graphical abstract. Read `environment/resources.yaml` when present. Capture the exact `case_id`, original `output_contract`, create/edit/adapt mode, target size/format, and required source version. Inspect actual document pages and native artwork; never infer scientific content from filenames or labels.
2. **Inventory and preserve inputs.** Hash each source with SHA-256. Work on copies under `/app/work`; never overwrite supplied originals. Extract PDF text with page locators and inspect relevant pages/figures visually. For figure03 work, use the primary biological sources. For chart-like elements, use actual supplied source data, not guessed or visually invented values. Mark OCR/digitization uncertainty.
3. **Save partials early.** Create `/app/output/result.json` immediately with exact `case_id`, **all original `output_contract` fields** and their intended types, plus honest status/sources/uncertainties/changes using original equivalent fields where provided. Save the IR and editable source as soon as usable. Never replace the original result contract with this skill's IR.
4. **Select the message before the layout.** Write one sentence in `message.text` and cite it. Separate direct findings from interpretation. Record qualifiers and limitations explicitly. Build four panels or clearly labeled regions for question, method, core result, and conclusion; when the source does not support an element, mark it `not_reported` and disclose the gap rather than filling it.
5. **Populate the IR.** Use `/app/work/abstract.json` and `references/abstract-schema.md`. Every scientific entity, relation, claim, qualifier, encoding, and reused asset needs source locators. Preserve entity hierarchy and spatial/causal/temporal relations. Distinguish correlation/comparison from causation. Keep numeric values, inequalities, units, sample groups, and conditions unchanged.
6. **Design data encodings and legends together.** For every color, length, area, brightness, position, shape, or line encoding, record its data reference, scale/domain/range where relevant, unit, and legend ID. Use only values from actual source data. Do not decorate with a fake gradient, quantitative arrow, extra molecule/cell, or unlabeled axis. Ensure color and grayscale/line-style redundancy where needed. For generic entity marks, optional `entities[].encoding` links one entity to an encoding and a matching legend `value`; the same entry drives mark and swatch. This link is limited to color/shape/line/brightness—render length/area/position marks explicitly from source data rather than pretending a resized icon is a validated chart.
7. **Validate before rendering.** Run `python scripts/validate_abstract.py /app/work/abstract.json`. Resolve errors and review warnings. The validator rejects duplicate/non-finite JSON, bad references, unsupported encoding links, explicit canvas/panel/entity overflow and overlap, and malformed change records; it does not certify that the message is scientifically faithful.
8. **Create or preserve editable artwork.** For a new abstract, `python scripts/build_svg.py /app/work/abstract.json --embed-assets --output /app/output/graphical_abstract.svg` creates a deterministic layered scaffold with editable text and stable IDs. It fits English/CJK/long-token text, fails on unreadable overflow, deterministically places omitted geometry, routes around unrelated entities, checks explicit corridors, uses portable inline styles, and inline-embeds verified SVG assets with namespaced IDs. Enrich it with source-grounded scientific shapes/data marks as required. For targeted SVG label/style changes, use `python scripts/edit_svg.py --source /app/work/source.svg --operations /app/work/edits.json --output /app/output/graphical_abstract.svg --change-log /app/output/edit-log.json`; it retains IDs/text and records evidence and fit. For other native edit/adapt tasks, edit a copy in the actual native structure, retaining layers, groups, editable text, linked assets, and object IDs whenever possible. Do not deliver only a raster screenshot or substitute a redraw for a required source-preserving edit.
9. **Render and inspect actual output.** Export the final editable source to real PDF and PNG using an available renderer, at the requested canvas/resolution/color settings. Record actual tool versions and font checks. Inspect at intended viewing size for overflow, tiny labels, incorrect arrows, legend/data mismatch, missing glyphs, and altered source assets. In `render-log.json`, record final editable `source.path`/`sha256`, every PDF/PNG `artifacts[].path`/`kind`/`sha256`, and attributed `visual_inspection.status`/`reviewer`; refresh after every edit. Export validity is not scientific validation.
10. **Finalize and recheck.** Deliver final native/editable SVG source, PDF, PNG, IR/evidence map, source/change records, and validation/render logs in `/app/output`. Refresh hashes after the last change. Run `python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind diagram --require-current-export`. Use `complete` only if all requested content, editing, evidence, and visual checks succeeded; otherwise use `partial`/`failed` and state the exact limitation.

## Dependencies

Validators and the SVG scaffold builder require only Python 3 standard library. Use already available local tools for PDF extraction/rendering, OCR, font discovery, SVG/PDF/PNG export, and native editing. Suitable tools may include Inkscape, `rsvg-convert`, CairoSVG, LibreOffice, and installed PDF utilities, but check availability/version rather than assuming. No global installation or network access is required. If no suitable tool exists, preserve honest partials and disclose the missing export/edit capability.

## Inputs and outputs

Inputs are the original case/task, scientific documents and source data, optional native starting abstract, and output constraints. Outputs always include contract-complete `result.json`; complete runs include a real editable native/SVG abstract, real PDF/PNG previews, machine-readable evidence and encoding maps, and source/version/change/render records. Runtime artifacts may be binary and are separate from the text-only skill submission.

## Limitations and failure handling

- The generic builder lays out panels/entities/relations and encoding metadata; it does not invent scientific icons, reconstruct biological structures, generate data, perform statistics, or prove scientific correctness.
- Visual simplification must not erase a condition that changes the conclusion. If all detail cannot fit, move secondary detail to a caption/notes file while retaining the central qualifiers on the canvas.
- Conflicting sources remain conflicting: cite both and record impact. Distinguish missing material, ambiguous source, unsupported message, missing data, and tool failure.
- If a native editor or renderer is unavailable, do not claim native fidelity, font embedding, or successful preview. Keep editable partial source and logs and use `partial`.
- Structural checks and literal excerpts cannot replace source-bound scientific review; organizer scientific judgment remains native/LLM judgment.

## Self-check

Run `python -m unittest discover -s tests -v` from the skill root. Tests contain only synthetic success/failure interface fixtures. Before finalizing, ask: Is there exactly one supported central message? Are question/method/result/conclusion and their qualifiers retained? Does every entity/arrow/number/encoding have precise evidence? Are causality and direction overstated anywhere? Do legend and actual marks agree? Is every label/shape editable and every source asset preserved? Are PDF/PNG real and visually inspected? Are contract fields, case ID, status, uncertainty, changes, and current hashes complete and truthful?

## Minimal invocation — illustrative only, not an official case or output

User: “Create a graphical abstract from the supplied paper and edit the provided source without flattening it; keep one central conclusion and evidence for every visual element.”

Agent, from the installed skill directory:

```bash
python scripts/validate_abstract.py /app/work/abstract.json
python scripts/build_svg.py /app/work/abstract.json --embed-assets --output /app/output/graphical_abstract.svg
# For an actual targeted SVG edit, use the copied source and an operations JSON:
python scripts/edit_svg.py --source /app/work/source.svg --operations /app/work/edits.json --output /app/output/graphical_abstract.svg --change-log /app/output/edit-log.json
python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind diagram --require-current-export
```

The builder command is only a new-artwork scaffold. A source-preserving edit must modify the supplied native copy and use a real available exporter; record rather than simulate those steps.
