---
name: paper-to-academic-ppt
description: >-
  Use when asked to turn a research paper or fixed research materials into an editable academic PPTX for a specified audience, duration, slide limit, master/layout template, or starting deck, with slide-level claims, faithful figures/tables/citations, speaker notes, evidence locations, and rendered previews. Also use for source-preserving adaptation of such decks. Do not use for general copywriting, paper peer review or new scientific conclusions, graphical-abstract artwork, apparatus diagrams, statistical reanalysis, or a decorative presentation without paper-linked evidence.
---

# Paper to evidence-mapped academic presentation

Reorganize the paper into a speakable argument; do not paste section-by-section summaries. Each slide carries one bounded claim, every scientific claim/figure/table/formula maps to a precise paper location, citations remain faithful, and the delivered PPTX uses the actual required master/layout and remains editable. A technical file check never certifies presentation science.

## Read first

- `references/method.md`: narrative, slide, evidence, notes, template, and rehearsal method.
- `references/deck-schema.md`: deck specification and evidence-mapping invariants.
- `references/runtime-export.md`: actual runtime inputs, PPTX/PDF/PNG export, recovery, and final checks.
- `examples/README.md`: reusable generated synthetic source/template/starting deck and executable commands (never official material).
- `SUBMISSION.md`: contest submission statement and honest evidence status.

## Required workflow

1. **Inspect the actual case.** Read `/input/case.json`, `/input/task.md`, the actual paper/material files, supplied template, and starting deck. Read `environment/resources.yaml` when present. Record exact `case_id`, original `output_contract`, fixed audience, duration, slide count, create/edit/adapt mode, software/template constraints, citation style, and requested outputs. Do not infer content from labels or filenames.
2. **Inventory sources and native constraints.** Hash paper, data, template, starting deck, and assets with SHA-256. Extract the real PDF with page locators and render relevant pages to inspect figures/tables/equations. Inspect template masters/layouts/placeholders/theme/footer and starting-deck slide/object/notes structure. Preserve originals and work on copies under `/app/work`.
3. **Save a contract-valid partial early.** Run `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json` before expensive extraction. It preserves exact `case_id`, **every original `output_contract` field**, and initializes honest partial status/sources/uncertainties/changes without inventing values. Save the deck specification/evidence map and editable PPTX as soon as possible, then atomically improve them incrementally. Do not replace the original result schema with this skill's deck spec. Keep total model requests within the platform's 64-request/900-second limits; wrap expensive commands with `scripts/run_observer.py run` for measured wall time, exit status, request counts actually observed by the caller, and artifact hashes.
4. **Extract the argument before pagination.** Identify the research problem, contribution, method, key evidence, bounded conclusion, and limitations. Distinguish the paper's own results from prior work, proposed mechanisms, and schematic illustrations. Select evidence according to audience and time, not paragraph order.
5. **Design the page-level story.** Populate `/app/work/deck.json` per `references/deck-schema.md`. Use contiguous slide numbers within the fixed limit. Give each slide a claim, purpose, layout, supporting bullets, exact source refs, faithful citation, and speaker notes with transitions/qualifications rather than duplicated visible text. Preserve numbers, units, conditions, figure/table/equation IDs, and comparison direction.
6. **Map evidence atomically.** Every claim, bullet, figure, table/formula, limitation, and note needs precise source locators. Figure assets retain original label/caption, panel, units, and attribution; never present a schematic as experimental data or others' work as this paper's result. Record crop and any transformation. Use full, faithful references without invented DOI/title/authors.
7. **Validate the plan.** Run `python scripts/validate_deck.py /app/work/deck.json --assets-root /app/work`. Resolve errors and review warnings. With `--assets-root`, validation also verifies that declared source files exist and their SHA-256 hashes match. Validation checks referential structure and file identity, not semantic fidelity.
8. **Build or adapt the editable PPTX.** With an already installed `python-pptx`, use `python scripts/build_deck.py /app/work/deck.json --output /app/output/academic_presentation.pptx --template /path/to/actual_template.pptx` for new decks, or `--starting-deck /path/to/actual_start.pptx` for adaptation. Do not supply both. The builder uses unambiguous named/nonnegative indexed template layouts, native text boxes/placeholders/pictures, real bullets, alternative text, and native notes. It preserves aspect ratio before declared crops, fits complete captions and Unicode-aware text at explicit readable sizes, disables autofit, and fails on overflow/out-of-slide/object collisions (including body/citation overlap). Set `body_box`, `citation_box`, or figure geometry explicitly when automatic routing is unsuitable. For adaptation it reuses source slides and does not silently reorder/delete them; repeated builds replace only managed evidence figures/captions/citations. Build/evidence records use physical output slide positions while retaining `plan_slide` for the mapping order. Complex native edits may require an available Office-compatible editor; preserve unaffected objects and log changes.
9. **Audit and render the actual deck.** Run `python scripts/audit_pptx.py /app/output/academic_presentation.pptx --spec /app/work/deck.json --assets-root /app/work` and inspect its report. The package audit checks native text/notes/images, named and indexed layout use, managed geometry, minimum explicit fonts, and estimated overflow. Export the final PPTX itself with `python scripts/render_workflow.py export --pptx /app/output/academic_presentation.pptx --output-dir /app/output --report /app/output/render-report.json` on the first final render, or use a fresh versioned work directory for revisions. The wrapper invokes actually discovered LibreOffice/`soffice` and `pdftoppm`, records commands/logs/versions/timings, verifies PPTX/PDF/PNG counts using installed `pdfinfo` or `pypdf`, and hashes outputs; it refuses stale preview mixing. Inspect every actual PNG at legible scale for wrapping/glyphs, crop, contrast, footer/master fidelity, and reading order. Record per-slide observations bound to current PPTX/PNG hashes, then run `render_workflow.py verify --require-inspection`; the dependency-free estimate or a zero renderer exit does not replace rendered inspection.
10. **Rehearse and finalize.** Check total timing, transitions, one-claim focus, evidence support, limitations, and citation visibility against the rendered slides. Revise and rerender after corrections. Deliver PPTX, PDF, PNG preview(s), deck spec, evidence CSV/map, audit/render/version/change logs, and contract-complete result JSON under `/app/output`. Refresh hashes after final edits. Run `python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind deck`. Use `run_observer.py summarize` for observed efficiency/quality deltas only when current and baseline have identical recorded context fingerprints and the same explicit metrics; otherwise record no gain.

## Dependencies

`validate_deck.py`, `audit_pptx.py`, `check_result.py`, `contract_guard.py`, and `run_observer.py` use Python 3 standard library only. `build_deck.py` requires an already available `python-pptx` compatible with the runtime and checks/records its version; it does not install anything. `render_workflow.py` uses standard-library PPTX/PNG checks, an actually available LibreOffice/`soffice` plus `pdftoppm` for export, and installed `pdfinfo` or `pypdf` for page counts. Use available font discovery. No global installation, credentials, upload, or network access is part of this skill. If a dependency is missing, retain spec/evidence/editable partials and disclose exactly what could not be produced.

## Inputs and outputs

Inputs are the original case/task, real paper/research materials and assets, actual master/layout template and/or starting deck, fixed audience/time/slide constraints, and output contract. Outputs always include `result.json`; complete runs include editable PPTX, real PDF and PNG preview(s), slide-level evidence mapping with paper locations, faithful references, speaker notes, and source/version/change/render records. Runtime binary artifacts are retained independently of the text-only skill resource limit.

## Limitations and failure handling

- The generic builder cannot reproduce every advanced PowerPoint feature, SmartArt, animation, equation object, embedded workbook, or proprietary font behavior. Do not claim preservation without comparing the actual output. For unsupported native requirements, use an available capable editor or mark partial.
- `python-pptx` writes editable text/images but binary PPTX bytes are not guaranteed deterministic across runs. Reproducibility means same source/spec/tool versions and stable content/layout, not fabricated bitwise identity.
- Evidence references can be syntactically valid but semantically wrong. Native/LLM scientific review must verify each slide against the paper. Technical checks do not certify science or quality.
- Encrypted/unreadable PDFs, missing figure assets, image-only equations, insufficient placeholders, missing fonts, slide overflow, or export failure require explicit uncertainty and recovery. Never redraw data, invent references, or silently reduce slide count.
- For adaptation, do not overwrite the starting deck or discard its master/layout/notes/objects. Record before/after slide mapping and any conversion losses.

## Self-check

Run `python -m unittest discover -s tests -v`; all success/failure fixtures are synthetic interface tests, not official answers. Before completion verify: exact case ID and all contract fields; fixed audience/time/slide count; one claim per slide; paper-owned contribution and limitations; every claim/figure/citation/note mapped to precise evidence; correct figure labels/units/kinds; faithful references; nonduplicative notes; actual master/layout use; native editable text/images; real PDF/PNG rendering; legible inspected pages; truthful status, sources, uncertainties, changes, and hashes.

## Minimal invocation — illustrative only, not an official case or output

User: “Adapt the supplied starting deck for the specified 12-minute expert audience, keep exactly the requested number of slides and master, and preserve paper-level evidence for every claim and figure.”

Agent, from the installed skill directory:

```bash
python scripts/validate_deck.py /app/work/deck.json --assets-root /app/work
python scripts/build_deck.py /app/work/deck.json --output /app/output/academic_presentation.pptx --starting-deck /app/work/start.pptx
python scripts/audit_pptx.py /app/output/academic_presentation.pptx --spec /app/work/deck.json --assets-root /app/work
python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind deck
```

Use `--template` instead only for a new deck. PDF/PNG commands depend on the actually discovered renderer and must be recorded, never simulated.
