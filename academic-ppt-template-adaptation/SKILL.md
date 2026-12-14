---
name: academic-ppt-template-adaptation
description: Adapt academic presentations to a supplied PowerPoint master/layout/theme while preserving scientific content, evidence mappings, editable objects, and batch consistency. Use for template application, placeholder/layout mapping, font/color hierarchy, overflow repair, aspect-preserving figure fitting, footer/page-number normalization, and PPTX-to-PDF/PNG verification. Do not use for creating a research narrative from scratch, audience-specific content selection as the sole task, scientific data/figure invention, literature review, or purely local copy editing without template adaptation.
---

# Academic PPT template and format adaptation

Migrate or build the requested content within the **actual target template**, preserve scientific meaning, and prove the result through package relationships and rendered inspection. Changing colors on slide objects is not template inheritance.

## Trigger boundary

Trigger on “apply this university template,” “move this deck to 16:9 without clipping,” “normalize all title/body/footer styles,” or “fit the original figures into these layouts and verify PDF export.” An adaptation task normally supplies both a starting deck/content and a target template; inspect both.

Nearby non-triggers:

- Planning which claims to present for a new audience or clock: use a presentation-organization workflow.
- Only rewriting a claim, inserting one cited figure, or iterating local content: use a PPT-editing workflow.
- Creating new scientific evidence, reconstructing data from an unreadable bitmap, or redesigning a template when a target is mandatory: outside scope.

If content organization is also required, preserve the approved content/evidence baseline and separately record every content change forced by layout.

## Runtime and dependencies

The evaluator installs this Skill at `/skills/weekly-skill`. Resolve resources relative to the installed `SKILL.md`; never rely on this authoring path. Use `/app/work` for snapshots/audits and `/app/output` for final artifacts.

At run time:

- Read `/input/case.json` and `/input/task.md` fully. Inspect actual `/input/materials`, `/input/resources`, starting deck, target template, and `environment/resources.yaml` when present.
- Read the actual `output_contract` before choosing artifact names or result fields. Fixed page count, template, audience/time, full-source, and uncertainty requirements override generic style rules.
- Python 3.10+ standard library runs the supplied OOXML and contract validators. Use only available PPTX/OOXML, PDF, OCR, font-discovery, and Office-rendering tools. Do not install globally, use credentials, upload, or claim unobserved software state.
- High-level PPTX libraries can lose masters, notes, charts, embedded workbooks, animations, or unsupported XML. Compare package inventories after saving and use direct OOXML or another available editor when necessary.

## Procedure

### 1. Snapshot and inventory both decks

Copy no original over another. Save `/app/work/versions/source-input.pptx` and `target-template.pptx` snapshots plus SHA-256 hashes. Create `/app/work/run_log.json`, change records, and an early honest partial `/app/output/result.json`.

Audit slide size, masters, layouts, placeholder types/indices/geometry, theme fonts/colors, explicit run formatting, background, footers/page numbers, media, charts, notes, and editable objects. Build a source-content inventory with per-page claim/evidence and figure references before changing layout. Identify unsupported features and missing fonts with actual probes.

Follow [references/adaptation-method.md](references/adaptation-method.md) for inheritance mapping, geometry, typography, figures, batch controls, and render comparison.

### 2. Create an explicit layout mapping

Write `/app/work/template_map.json`: for every source/new page, record content role, chosen target master/layout part, placeholder mapping by type/index, fallback objects if no suitable placeholder exists, and required exceptions. Use actual target layouts rather than visually recreating them with unrelated text boxes.

Preserve target theme and master/layout relationships. Do not replace theme colors/fonts with hard-coded approximations unless the case explicitly requires exact direct formatting and no theme route exists. Record any fallback and why it is necessary. If no layout fits, choose the nearest permitted layout and document added editable objects; do not silently modify the target master.

### 3. Transfer content without scientific drift

Reuse source-backed text and figures from the actual materials. Preserve numbers, units, symbols, captions, figure/table numbering, reference links, notes, caveats, and uncertainty. Maintain an evidence map from each final page/object to the original paper/deck location. Do not “improve” scientific prose during adaptation unless requested; if reflow forces a content edit, log before/after and evidence IDs.

Keep text, shapes, tables, and charts separately editable. An original figure can remain an image, but never flatten a whole slide. Editable charts require actual chart parts and supplied data; do not label a raster screenshot as an editable chart.

### 4. Apply deterministic geometry and typography rules

Respect the target slide size and layout-defined content region. Map title/body/footer placeholders by semantic type and index, not merely position. Preserve theme font and color hierarchy; discover actual font availability and record requested versus observed/rendered substitution.

For text overflow, first use the template’s intended autofit only if permitted, then reflow or rebalance content within fixed slide count. Do not shrink below the template/task minimum, clip text, or remove a caveat just to fit. For long titles, wrap or shorten only through a source-safe logged edit.

For each image, calculate a uniform scale from source and container aspect ratios. Use contain-by-default for scientific figures; crop only when explicitly permitted and never remove axes, legends, labels, units, significance marks, or attribution. Center within the container and preserve resolution. Do not stretch to fill. Keep figure number/caption/body references synchronized.

Apply title coordinates, body sizes, spacing, footers, page numbers, and margins across **all** slides, not only the first few. Log intentional exceptions with page/object IDs.

### 5. Verify inheritance, completeness, and editability

Audit the saved output, not just the in-memory deck. Verify each slide → layout → master → theme relationship, all media targets, content types, and slide dimensions. Compare source/output scientific text, figure identity, notes, and page order. Inventory object types to detect accidental flattening or lost editable content.

Compare target and output theme/master/layout part hashes where reuse is expected. A changed hash is not automatically wrong, but requires an observed explanation and change record. Placeholder absence, unsupported features, and deliberate exceptions must be visible in `layout_deviations.json`.

### 6. Render and inspect the entire deck

Use an available renderer to export the final PPTX to PDF and each page to PNG. Inspect every final slide at readable scale and use contact sheets for batch consistency. Check overflow, clipping, overlaps, missing glyphs/fonts, theme/color fidelity, footer/page number consistency, distorted/cropped images, chart/legend legibility, slide order, and notes displacement where inspectable.

Compare against source and target-template renders when available. Matching page count or a zero renderer exit does not establish visual equivalence. Save per-page findings, intentional differences, unresolved deviations, and before/after previews. Re-render all changed pages and any pages affected by shared master/theme changes.

### 7. Finalize the original contract

Deliver the selected editable PPTX, actual PDF/PNG previews, template/layout audit, evidence map, deviations, change records, run log, and `result.json`. Preserve the exact `case_id` and **every original `output_contract` field**; include actual source/template inventories, main artifacts, status, uncertainties, limitations, and change records. Final paths must exist under `/app/output`.

Use `complete` only when mandatory content, real inheritance, editable output, and rendered whole-deck inspection satisfy the case. Use `partial` for real output with unresolved fonts, objects, notes, rendering, or other requirements. Use `failed` when no requested adapted artifact can be produced. Separate missing inputs, unsupported scientific content, and tool failures.

## Outputs

Unless the case specifies different names:

- `presentation.pptx`: adapted, editable, template-based deck.
- `presentation.pdf` and `previews/slide-001.png` onward: final actual renders.
- `template_map.json` and `template_audit.json`: source/target/output masters, layouts, placeholders, themes, fonts, relationships, and page mapping.
- `evidence_map.json`: final page/object/claim and visual to original source locators.
- `layout_deviations.json`: per-page static/render findings, intentional exceptions, repairs, and unresolved issues.
- `change_records.json` and `run_log.json`: snapshots, hashes, actual tools/commands, font probes, diffs, and inspections.
- `result.json`: all original contract fields plus honest execution metadata.

## Failure handling

- Missing target layout/placeholder: use a documented permitted fallback; never pretend inheritance exists.
- Missing font: record requested/available fonts and rendered substitution; do not claim fidelity or install globally.
- Text overflow: reflow/rebalance within constraints; report an unavoidable conflict rather than unreadable shrinking.
- Broken image/chart source: retain original when available, otherwise mark unavailable; never invent replacement data.
- Unsupported package feature: preserve via direct package editing if possible; otherwise disclose loss and retain the source snapshot.
- Export failure: keep editable PPTX and structural audits, save logs, and mark visual verification incomplete.
- Late regression: restore last-known-good snapshot and retain failed change/audit records.

## Self-check and illustrative invocation

Run from the installed Skill root:

```bash
python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output
python scripts/pptx_audit.py /app/output/presentation.pptx --json /app/output/template_audit.json --require-notes
python scripts/specialized_check.py /app/output/layout_deviations.json --slide-count <actual-count>
python tests/test_validators.py
```

The checks cover contract omissions, OOXML relationships, page geometry, layout/theme inventory, notes parts, and deviation-record coverage. They cannot prove font availability, true text fit, scientific fidelity, visual parity, or presentation quality; inspect actual sources and final renders.

**Illustrative only—not a formal case or prepared answer:** given an actual starting deck and target template, scaffold with `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json`, audit both packages, write a layout map, adapt all slides, render and inspect them, then run the commands above. Do not infer a template or expected page count from this example.
