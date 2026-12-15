---
name: academic-ppt-editing
description: Generate and iteratively edit evidence-traceable academic PowerPoint decks from actual papers, research materials, and an optional starting deck/template. Use for slide generation, compression/expansion, audience or language edits, figure/table insertion, speaker notes, local revisions, version diffs, and render repair. Do not use for de novo literature review, scientific writing without source material, data-visualization algorithm research, or a task whose only request is audience/time narrative planning or wholesale migration to a new master/layout.
---

# Academic PPT generation and editing

Produce a real editable deck whose scientific statements remain traceable through every revision. Optimize page-level claims and local editability, not paragraph transfer or decorative novelty.

## Trigger boundary

Trigger on requests such as “make a slide deck from this paper,” “shorten slide 4 without changing the result,” “insert Figure 2 with its original caption,” or “repair this deck after PDF export.” A starting `.pptx` is edited in place through snapshots; no starting deck is required for new generation.

Nearby non-triggers:

- Only choosing what to present for a particular audience, fixed duration, and Q&A: use a presentation-organization workflow.
- Only migrating an existing deck to a target master/theme/layout: use a template-adaptation workflow.
- Inventing results, redrawing an unavailable dataset, reviewing literature, or developing PowerPoint itself: outside scope.

If a request combines categories, satisfy the actual case contract while retaining this Skill’s evidence and revision controls.

## Runtime and dependencies

The evaluator installs this Skill at `/skills/weekly-skill`. Resolve every resource relative to the installed `SKILL.md`; do not depend on this authoring checkout. Work only in `/app/work` and place final deliverables in `/app/output`.

Required at run time:

- Read `/input/case.json` and `/input/task.md` in full.
- Inspect actual `/input/materials`, `/input/resources`, the provided starting deck/template, and `environment/resources.yaml` when present. Do not infer a paper, figure, or domain from filenames or labels.
- Python 3.10+ standard library runs the supplied validators. The supplied executable engine uses direct OPC/OOXML for local edits and an actually available compatible `python-pptx` with Pillow for building/images; the synthetic tests used `python-pptx` 1.0.2. Discover and record runtime versions rather than assuming them. PDF text/render, OCR, font discovery, and Office rendering may use only tools actually listed or discovered in the environment.
- Do not install globally, use credentials, upload files, or claim unavailable software. Record tool names and versions only after observing them.

`python-pptx` does not provide complete support for every notes, master, chart, or OOXML feature. Preserve unsupported parts through package-level editing or another available editor; never silently discard them.

## Executable engine: use it for actual PPTX objects

Do not stop at a page plan or validator report. After reading the actual materials, translate the source-backed `page_plan.json` into the engine's JSON plan and invoke `scripts/pptx_engine.py`. Read [references/engine-schema.md](references/engine-schema.md) for all selectors, fit controls, limitations, and complete plan examples, and [examples/README.md](examples/README.md) for a generated reusable synthetic source/template/starting deck. Paths below are resolved from this installed Skill root.

For new generation or a source-backed rebuild, run:

```bash
python scripts/pptx_engine.py build --plan /app/work/build-plan.json --output /app/work/versions/v001.pptx --change-log /app/work/change_records.json --audit /app/work/pptx_audit.json --require-notes
```

For targeted edits to a starting deck, run:

```bash
python scripts/pptx_engine.py edit --source /app/work/versions/v000-input.pptx --operations /app/work/edits.json --output /app/work/versions/v001.pptx --change-log /app/work/change_records.json --audit /app/work/pptx_audit.json --require-notes
```

The builder applies real template layouts/placeholders, writes editable text/pictures and embedded notes, proportionally contains bitmaps, rejects collisions with populated objects and duplicate picture names, supports alternative text and explicit title/body boxes, and performs bounded text-fit estimation. Existing template sample slides are never silently discarded: build fails unless `remove_template_slides` and a specific reason are explicitly supplied, while a true starting deck uses `edit`/`adapt`. The editor changes only selected shape/notes XML plus necessary media relationships/content types; untouched slide, chart, master/layout/theme, and notes parts retain their original bytes. It supports exact-name/ID text replacement, bounded fit estimation, picture insertion, shape movement/removal, and notes creation/update. Each run writes actual input/output hashes and detailed change records; deterministic ZIP metadata supports repeatability checks. Strict JSON, duplicate ZIP-member, and duplicate numeric-shape-ID checks reject ambiguous inputs.

The engine refuses ambiguous shapes/layouts, unsupported image fitting, unreadable inputs, and estimated overflow at the selected minimum. On failure, keep the prior snapshot, read the failure log, revise the plan/content without changing scientific facts, and rerun with a new version path. The engine does **not** extract evidence, render slides, prove font availability/glyph fit, or certify science. Complete the evidence map and actual render inspection separately. If the requested operation exceeds the documented engine boundary, use a direct OOXML operation only when you can validate it; otherwise deliver an honest partial rather than flattening or dropping content.

## Procedure

### 1. Freeze the brief and preserve inputs

Read the case’s `output_contract` before choosing filenames or result fields. Extract requested edit operations, audience, language, duration, slide count, template, citation rules, and permitted figure transformations. Fixed constraints override generic heuristics. Copy inputs to `/app/work/inputs` only when useful; never modify originals. Record input paths, sizes, and SHA-256 hashes.

If a starting deck is supplied, snapshot it as `/app/work/versions/v000-input.pptx` and audit it. Create `/app/work/run_log.json`, `/app/work/change_records.json`, and an honest partial `/app/output/result.json` before expensive extraction or rendering; `contract_guard.py scaffold` implements the initial contract-preserving JSON. Stay within 64 model requests/900 seconds. Wrap expensive real commands with `run_observer.py run` to enforce the remaining wall-clock budget and record measured elapsed time, exit status, caller-observed request counts, and artifact hashes rather than prose estimates.

### 2. Build a source and evidence ledger

Parse the actual PDF/materials; use page-render plus OCR only for content not reliably extractable as text. Assign stable source IDs. For every candidate claim, number, unit, formula, caption, and figure, record source ID, page/section/table/figure locator, exact supporting excerpt or observed graphic region, and extraction confidence.

Distinguish `directly_stated`, `faithfully_paraphrased`, `computed_from_supplied_data`, and `uncertain`. Never round, infer, translate a symbol, or complete a missing value from memory. Computed values require inputs, formula, code, and units. A figure screenshot is evidence of the original graphic, not evidence of unseen underlying data.

Follow [references/editing-method.md](references/editing-method.md) for evidence granularity, safe rewriting, figure policy, OOXML editing, and revision diffs.

### 3. Plan pages before writing objects

Create `/app/work/page_plan.json`. Give every page one primary claim, narrative role, source-backed supporting items, visual references, notes objective, and estimated seconds. Cover research question, method, results, limitations, and conclusion insofar as the actual material supports them. Respect exact slide-count and time limits; do not add unrequested backup pages to a fixed count.

Keep one idea per page. Prefer a claim title plus a small number of evidence items over copied abstract/Results paragraphs. Each result page must bind its figure/table and caption to the same source claim.

### 4. Generate or edit a genuinely editable deck

Use the supplied template’s real slide layouts and placeholders. Keep text in text objects, tables in table objects where practical, and editable charts when source data and tooling support them. Do not flatten the whole slide into an image. Preserve master/layout/theme relationships, footer conventions, terminology, symbols, and citation numbering.

For local revision requests, change only targeted objects and necessary dependent layout. Do not rebuild unaffected slides or normalize the whole deck. After every logical revision, save a numbered snapshot and append `before`, `after`, `reason`, `source_ids`, `operator/tool`, `timestamp`, and validation outcome to the change records. Retain a restorable last-known-good snapshot.

When inserting figures:

- Reuse the original figure when no underlying data are supplied or faithful redrawing is not requested.
- Preserve figure number, caption meaning, axis labels, units, legends, and in-text references.
- Scale proportionally; never stretch. Do not crop axes, legends, significance marks, or source labels.
- Redraw only from supplied, readable data with an explicit request/permission; save the deterministic plotting code and mark the figure `redrawn_from_supplied_data`. Otherwise mark it `original_figure_excerpt` or `unavailable`.

### 5. Add notes that support delivery

Write speaker notes that explain transitions, evidence interpretation, caveats, and timing rather than duplicating visible bullets. Keep notes consistent with the page claim and source wording. Record if the available library cannot write notes; do not claim notes are embedded when they exist only in a sidecar.

### 6. Render, inspect, and repair

Run the structural audit, then export the actual selected deck to PDF and every page to PNG with an available renderer. Use `python scripts/render_workflow.py export --pptx /app/work/versions/v001.pptx --output-dir /app/work/render/v001 --report /app/work/render/v001/render.json` for a fresh version; the tool invokes actual LibreOffice/`soffice` and `pdftoppm`, records process/version logs and timings, checks counts using installed `pdfinfo` or `pypdf`, and hashes the current PPTX/PDF/PNGs. It refuses to mix stale exports. A successful process exit is not visual approval. Inspect all pages at readable scale for clipping, overflow, overlaps, substituted fonts, missing glyphs, image distortion/cropping, wrong page order, and notes mismatch where inspectable. Write per-page `pass`/`repaired`/`issues` observations with observer, time, findings, and current PPTX/PNG hashes; run `render_workflow.py verify --require-inspection` on those exact files. Missing/stale/blank inspection records fail.

Repair by rewriting, reflowing, or reallocating content within the fixed page budget. Do not hide overflow by shrinking below the template’s readable minimum. Re-render every changed page and any page affected by master/theme edits. Save before/after previews and a per-page diff record.

### 7. Finalize the contract

Copy only the selected delivery version and final previews to `/app/output`. Validate `result.json` against the original contract. Include `case_id` exactly as supplied, every original `output_contract` field, main artifact paths, page-level evidence mapping, source list, status, uncertainties, and change records. Paths in final metadata must refer to delivered files, not `/app/work` snapshots.

Use `complete` only when all mandatory artifacts and rendered inspection are done. Use `partial` with explicit limitations when a real editable artifact exists but rendering, notes, evidence, or another requirement remains unresolved. Use `failed` when no requested main artifact can be produced. Separate missing material, scientific indeterminacy, and tool failure. Save observed metrics from render/audit logs. Use `run_observer.py summarize` to report current-minus-baseline time/request/quality metrics only when the canonical same-case/source/template/runtime context fingerprints and metric keys match; never infer an official score or improvement direction from raw deltas.

## Outputs

Unless the case contract specifies different names, deliver:

- `presentation.pptx`: editable selected version.
- `presentation.pdf` and `previews/slide-001.png` onward: actual final renders.
- `evidence_map.json`: page/object/claim to source locators and transformation status.
- `revision_diff.json`: page/object differences and before/after preview references.
- `change_records.json` and `run_log.json`: restorable revisions, tools, hashes, render commands, failures, and inspections.
- `render.json`, `inspection.json`, and `observation-summary.json`: actual export/inspection coverage and measured efficiency/quality records or an explicit no-baseline statement.
- `result.json`: all original contract fields plus honest run metadata.

## Failure handling

- Missing paper/figure/data: preserve a labeled unresolved item; do not substitute a stock graphic or invented curve.
- Missing template slot or font: record the issue, choose a document-supported fallback only when permitted, and inspect substitution. Never claim the original font was retained if unavailable.
- Unreadable bitmap: quote only visible labels; do not infer data. Use OCR confidence and visual verification.
- Slide/time overflow: revise selection and order, not scientific values; if constraints conflict, deliver the closest honest partial and identify the conflict.
- Export/render failure: retain the editable PPTX and structural audit, save logs, and mark PDF/PNG inspection incomplete.
- Late failure: keep the last valid snapshot and previously written partial result; never delete evidence of the failed revision.

## Self-check and illustrative invocation

Run from the installed Skill root:

```bash
python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output
python scripts/pptx_audit.py /app/output/presentation.pptx --json /app/work/final_pptx_audit.json --require-notes
python scripts/specialized_check.py /app/output/evidence_map.json --page-count <actual-count>
python scripts/render_workflow.py verify --pptx /app/output/presentation.pptx --pdf /app/output/presentation.pdf --png-dir /app/output/previews --inspection /app/output/inspection.json --require-inspection --report /app/output/render-verification.json
python -m unittest discover -s tests -p "test_*.py" -v
```

The validators detect contract omissions, broken OOXML relationships, out-of-slide geometry, missing notes parts, and evidence-map errors. They do **not** certify scientific correctness, true glyph-level text fit, template visual fidelity, or presentation quality; source comparison and rendered human/agent visual inspection remain mandatory.

**Illustrative only—not a formal case or prepared answer:** given an actual `/input/case.json`, paper, and template, read the brief and scaffold an early result with `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json`; build the evidence ledger/page plan, write `/app/work/build-plan.json` or `/app/work/edits.json`, invoke the appropriate engine command above, then copy the selected deck to `/app/output/presentation.pptx`, render and inspect it, complete the evidence/revision sidecars, and run all checks. A successful command is only a technical check, not a benchmark score.
