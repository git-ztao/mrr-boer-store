---
name: academic-presentation-organization
description: Organize existing research material into an audience-specific, time-boxed, evidence-traceable academic presentation with page-level claims, narrative transitions, speaker notes, and Q&A preparation. Use for group meetings, proposals, progress reviews, defenses, and project reviews when goals, audience, duration, or slide count govern selection and order. Do not use for de novo literature review, manuscript drafting, new figure/data creation, isolated cosmetic PPT edits, or template migration without narrative replanning.
---

# Academic presentation content organization

Turn supplied research into a deliverable argument for a specific audience and clock. The core unit is a source-backed page claim with a role in the narrative, not a compressed paper section.

## 官方运行时快速路径

The official budget is 64 requests, 900 s, and 16384 tokens/response. In official case execution the primary executable route is **`deck_engine.py` (build/edit/adapt on the actual supplied template/layouts and starting deck) → `render_audit.py` real render → `contract_guard.py`**. Author unit tests are not run during official execution, and optional validators never block delivery of a usable deck.

1. **Inspect the actual case and files.** Read `/input/case.json`, `/input/task.md`, declared materials/resources, the actual supplied template PPTX (masters/layouts/placeholders), any starting deck, and original images; read `environment/resources.yaml` when present. Before authoring the plan or edit operations, run `python scripts/pptx_inspect.py <template-or-starting-deck.pptx> --json /app/work/<name>-inventory.json --full` to obtain real slide size, layout names/indices, placeholder types/idx/geometry, slide shape IDs/names/boxes/text/media, and notes presence. Record exact `case_id`, every original `output_contract` field, fixed audience, duration, slide count, and whether the task is build/edit/adapt.
2. **Scaffold an early honest result.** `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json` preserves every original contract field with `status: "partial"`; update it in place as real artifacts appear and never overwrite supplied inputs.
3. **Write the constrained narrative plan and export sidecars** `/app/work/narrative_plan.json` (schema in `references/runtime-and-output.md`). Use the exact case values: `brief.slide_count` and `brief.duration_seconds`; exactly that many `pages` with contiguous 1-based `slide_number`, and per-page `seconds` summing exactly to the duration. Each page has one primary claim, source locators under the full-source rule (no unsupported numbers/claims; gaps recorded as uncertainties), notes, and transition. Set top-level `template` to the actual supplied PPTX and `default_layout` to an exact unique layout name or zero-based index (or per-page `layout`), plus `visible_support`/`body`, `body_placeholder`, real source `images` paths/hashes (proportional `contain`, explicit box or actual placeholder), and speaker notes. Supply answers in a separate `/app/work/qa_map.json` and set `qa_path` in the plan. Then run `python scripts/export_sidecars.py --plan /app/work/narrative_plan.json --out-dir /app/output`; it validates count/time/claim/Q&A links and deterministically writes `evidence_map.json`, `timing_summary.json`, the normalized `qa_map.json`, and `sidecar-report.json` from the same plan instead of hand-copying sidecars.
4. **Build or adapt the real editable deck with `deck_engine.py`.**
   - Build using the actual template/master/layouts: `python scripts/deck_engine.py build --plan /app/work/narrative_plan.json --output /app/output/presentation.pptx --change-log /app/output/deck-build.json --audit /app/output/pptx-audit.json --require-notes`. Build validates the plan’s exact slide count against the actual generated deck (and `brief.slide_count`/`target_slide_count` when supplied).
   - When the case supplies an actual starting deck that requires a source-preserving edit/adapt, do not rebuild. First inspect the starting deck with `pptx_inspect.py --json ... --full`; use its real slide numbers and unique shape ID/name selectors. Use `python scripts/deck_engine.py edit --source <starting.pptx> --operations <ops.json> --output /app/output/presentation.pptx --change-log ... --audit ... --require-notes` or `python scripts/deck_engine.py adapt --source <starting.pptx> --template <template.pptx> --plan <adapt-plan.json> --output /app/output/presentation.pptx --change-log ... --audit ... --require-notes`.
   - `edit` supports `replace_image` for an existing picture: it atomically copies new media into the package, replaces only that picture’s image relationship, preserves shape ID/name/alt-text and the parent picture object, applies proportional `fit: "contain"` within the existing picture frame or explicit `box_inches`, clears stale crop/link state, and records old/new media hashes and geometry. It rejects missing images, non-picture targets, unsupported fit, duplicate shape-name matches and non-finite values.
   - For a fixed target slide count, `edit` supports `delete_slide` operations plus top-level `target_slide_count`; the command fails without saving if the final count differs. `adapt` preserves source slide count and rejects a conflicting `target_slide_count`; use `edit` first to remove slides or change the plan. `delete_slide` refuses deleting the last slide, removes owned notes parts/relationships and content-type overrides, and retains potentially shared slide media/chart parts as unreferenced package parts.
   - Verify real embedded notes, images, layouts/masters and fixed slide/time constraints in the saved PPTX.
5. **Render real PDF and per-slide PNGs.** `python scripts/render_audit.py render /app/output/presentation.pptx --output-dir /app/output --work-dir /app/work/render --log /app/output/render-log.json --inspection-template /app/work/inspection.json` discovers actual local LibreOffice and `pdftoppm`, records versions/commands/counts/current hashes, and writes every inspection page as `not_reviewed`. If renderers are absent it writes an honest failure log: keep the usable PPTX, disclose, and use `partial`.
6. **Inspect the actual previews.** Open every generated slide PNG and record per-slide `status: "reviewed"`, actual `reviewer`, current `source_png_sha256`, and `defects` in the inspection JSON only after actually inspecting. Otherwise leave `not_reviewed` and disclose it. Then optionally run `python scripts/render_audit.py check --log /app/output/render-log.json --inspection /app/work/inspection.json`.
7. **Finalize the exact contract and stop.** Fill every original contract field with artifact paths/current hashes, refresh hashes after the last edit, and set `status` truthfully. Optionally run `python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output`. Optional checks (`specialized_check.py`, `pptx_audit.py --strict-geometry`, `render_audit.py check`) must not block a usable deck: if one fails or inspection/render is incomplete, keep real artifacts, disclose the gap, and remain `partial`.

## Trigger boundary

Trigger on “organize this paper for a 12-minute defense,” “adapt this group meeting for reviewers,” “decide which results belong on the main path,” or “prepare notes and likely questions with source locations.”

Nearby non-triggers:

- A purely local wording/figure/render edit with the page plan already fixed: use a PPT-editing workflow.
- Only applying a new master, theme, font system, or layouts to an existing deck: use a template-adaptation workflow.
- Inventing a study, performing a literature review, writing a manuscript, or generating scientific data/figures: outside scope.

When deck construction is also requested, finish the organization first and then produce the real editable presentation required by the case.

## Runtime and dependencies

The evaluator installs this Skill at `/skills/weekly-skill`. Resolve all resources relative to the installed `SKILL.md`. Use `/app/work` for intermediates and `/app/output` for final deliverables.

At run time:

- Read `/input/case.json` and `/input/task.md` completely; inspect actual `/input/materials`, `/input/resources`, any starting deck/template, and `environment/resources.yaml` when present.
- Treat the actual source files, not topic labels, as scientific authority. Read the case’s `output_contract` before authoring result fields.
- Python 3.10+ standard library runs supplied checks, including `scripts/contract_guard.py` (scaffold/validate with strict JSON, original contract fields, declared types, and artifact hashes) and `scripts/export_sidecars.py` (validated evidence/timing/Q&A sidecar export from the narrative plan). `scripts/deck_engine.py` is copied/adapted into this Skill and has no cross-Skill runtime reference. Its build command requires already available `python-pptx` and Pillow (locally tested with python-pptx 1.0.2); direct OOXML edit/adapt retains unaffected package parts and uses Pillow for bitmap dimensions. `scripts/pptx_inspect.py` requires already available `python-pptx` and leaves the inspected file unmodified. Use available PDF/OCR/render/font/Office tools. Do not install globally, use credentials, upload, or invent tool availability.
- Record observed tools/versions and their limitations. High-level PPTX libraries may not preserve notes, masters, charts, or all package parts; verify rather than assume. `scripts/render_audit.py` uses real LibreOffice/`pdftoppm` executables when present and otherwise writes a failure log instead of simulating previews.

## Procedure

### 1. Establish the communicative brief

Extract the exact audience, occasion, desired decision/understanding, prior knowledge, duration, fixed slide count, language, template, required sections, and Q&A constraints. Translate the goal into an observable outcome, such as “reviewers can identify the supported innovation and its boundary,” without inventing results.

If any brief field is absent, use a clearly labeled conservative planning assumption only when the task permits; otherwise record it as missing. Fixed constraints override defaults. Create `/app/work/run_log.json`, an early honest partial `/app/output/result.json` via `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json`, and input hashes before expensive processing.

### 2. Build a claim-and-evidence inventory

Read the actual paper and materials. Assign source IDs and record PDF page/section/paragraph, figure/table/panel, or data-table locators. Extract the research question, method, results, limitations, alternative explanations, and exact numbers/units/qualifiers.

For each candidate claim, record `claim`, `evidence_strength`, `source_locators`, `audience_relevance`, `likely_question`, and `main_or_backup`. Use `direct`, `limited`, `indirect`, `speculative`, or `uncertain` only with a stated basis. Never upgrade evidence strength to make a cleaner story. A visually compelling but irrelevant result does not earn a main-path page.

See [references/organization-method.md](references/organization-method.md) for audience models, claim calibration, timing, narrative patterns, and Q&A derivation.

### 3. Design the narrative and time budget

Create `/app/work/narrative_plan.json` before constructing slides. Give each page exactly one primary claim, a narrative role, supporting evidence IDs, a visual source, a transition from the prior page, speaker-note objective, and seconds. Include explicit opening and closing roles.

Select and order pages for the audience’s decision needs rather than paper order. Allocate time by argumentative importance and expected difficulty. Ensure the sum fits the stated duration with any mandated reserve; never assume a universal seconds-per-slide rule. Respect exact slide count, including title, conclusion, and any required Q&A/backup pages. If backup slides would violate a fixed count, keep Q&A in a sidecar and notes instead.

Every main-path result claim must have supporting evidence on the same page or an explicitly linked visual/page. Preserve caveats beside the claim they limit. Plan distinct notes that add interpretation, transition, and qualifications rather than repeat visible text.

### 4. Pre-mortem and Q&A map

Derive questions from actual evidence gaps and audience concerns: mechanism, data provenance, controls/baselines, statistics/assumptions, generalizability, limitations, and next steps. For each, record a source-bounded response outline, the main page that establishes context, supporting source locator, and optional existing backup page.

Do not prepare a confident response unsupported by the source. Use “the supplied material does not establish…” where appropriate. Keep terminology and claim strength identical across slides, notes, and Q&A.

### 5. Realize the editable deck

Use the supplied template’s actual layouts, placeholders, theme, and font hierarchy. Set top-level `template` and `default_layout` (exact unique layout name or zero-based index), or per-page `layout`. Add `visible_support`/`body`, `body_placeholder`, `title_fit`/`body_fit`, and real source `images` with `box_inches` or an actual placeholder. Images use proportional `contain` with no silent crop. The narrative builder validates page/time/Q&A structure, turns `primary_claim` into the editable title unless `title` is supplied, embeds notes with evidence/transition/timing cues, and writes a real PPTX:

```bash
python scripts/deck_engine.py build --plan /app/work/narrative_plan.json --output /app/output/presentation.pptx --change-log /app/output/deck-build.json --audit /app/output/pptx-audit.json --require-notes
```

Preserve text, shapes, tables, and charts as editable objects where supported. Use original figures when underlying data are absent; preserve figure/table IDs, captions, units, axes, and reference numbering. Never fabricate a chart or use a placeholder as delivered evidence. Before any required source-preserving starting-deck edit, run `pptx_inspect.py <starting.pptx> --json <inventory.json> --full` and select real slide numbers, layouts, placeholder idx/type, and unique shape IDs/names. For a required source-preserving edit, use `deck_engine.py edit` with targeted operations (`replace_text`, `fit_text`, `move_shape`, `add_image`, `replace_image`, `remove_shape`, `set_notes`, `delete_slide`) or `adapt` with the actual source/template; do not rebuild and call that preservation. `replace_image` changes one existing `p:pic` media reference without recreating the picture; use its explicit `box_inches` when the original intended container is known, otherwise the existing picture frame is the contain box. `delete_slide` plus JSON-level `target_slide_count` enforces a fixed count; `edit` validates the final count before saving. Verify embedded notes in the saved package. If the actual tooling cannot embed required notes, deliver a clearly named notes sidecar, disclose the limitation, and remain partial when embedding was mandatory. Keep the starting deck snapshot and log every substantive selection/reordering change with reason and source IDs. See `examples/README.md` for a synthetic executable plan/image/replace-image/fixed-count example.

### 6. Render and test the delivery, not only the file

Export the selected PPTX to PDF and every slide to PNG using an available renderer. The portable workflow discovers real LibreOffice and `pdftoppm`, checks PPTX/PDF/PNG counts and current hashes, and emits a `not_reviewed` inspection template:

```bash
python scripts/render_audit.py render /app/output/presentation.pptx --output-dir /app/output --work-dir /app/work/render --log /app/output/render-log.json --inspection-template /app/work/inspection.json
```

Inspect all pages for overflow, clipping, overlap, font/glyph substitution, distorted or cropped figures, contrast, page order, and template consistency. Confirm that each slide visibly supports its single claim and that timing and transitions remain feasible after edits. Record an actual reviewer, per-slide `reviewed` status, current PNG hashes, and defects; never return the unedited template as proof of review. Leave pages `not_reviewed` if you could not actually inspect them and disclose that limit. Once inspected, run `python scripts/render_audit.py check --log /app/output/render-log.json --inspection /app/work/inspection.json` as an optional supporting check; its failure must not delete or block the usable PPTX/plan.

Repair by changing selection, splitting/recombining within the fixed count, moving detail to notes/backup, or reflowing. Never shrink text below the template’s readable minimum merely to force fit. Re-render affected pages, reinspect, and refresh hashes. If rendering is unavailable, keep the real PPTX/plan and failure log and mark the delivery partial.

### 7. Finalize and preserve the audit trail

Deliver the actual selected deck and previews, the narrative plan, page-level evidence map, Q&A map, timing summary, change records, and run log. In `result.json`, preserve the exact `case_id` and **every original `output_contract` field**, plus actual main-result/artifact paths, sources, status, uncertainties, limitations, and change records. Use `python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output` as the optional final supporting check.

Use `complete` only when mandatory editable artifacts, notes/notes fallback disclosure, evidence mapping, and rendered inspection satisfy the case. Use `partial` when a usable artifact exists but specified gaps remain. Use `failed` when no main result can be produced. Missing source material, an unsupported scientific inference, and a software failure are different states and must be described separately.

## Outputs

Unless the original contract specifies other names:

- `presentation.pptx`: real editable deck using the supplied template.
- `presentation.pdf` and `previews/slide-001.png` onward: actual final renders.
- `narrative_plan.json`: audience/goal, exact page count, per-page claims, transitions, evidence strength, and timing.
- `evidence_map.json`: each scientific page claim and visual to precise source locators, exported from the plan.
- `qa_map.json`: anticipated questions, bounded response points, source locators, main/backup page links, and derived `referenced_by_page_ids`; preserved from the supplied Q&A map.
- `timing_summary.json` and `sidecar-report.json`: page-by-page start/end seconds, declared-vs-actual count/duration, exported sidecar hashes, and count/QA linkage warnings.
- `change_records.json` and `run_log.json`: selection decisions, revisions, tool/render commands, hashes, and inspection results.
- `deck-build.json`, `pptx-audit.json`, `render-log.json`, and actual inspection JSON: executable build/package evidence and current-render audit; no score or scientific certification.
- `result.json`: original contract fields and honest execution metadata.

## Failure handling

- Missing audience/time/count: follow explicit case defaults if any; otherwise record assumption or missing constraint, never present it as given.
- Missing figure or unreadable labels: cite only verified content; keep visual unresolved rather than recreate values.
- Evidence does not support desired goal: narrow the conclusion and record the mismatch.
- Too much content for the clock: move detail to notes/backup or omit by documented priority; do not accelerate by claiming unrealistic timing.
- Template/font/export failure: preserve narrative/evidence sidecars and editable deck when valid, disclose missing render inspection, and remain partial.
- Time budget risk: save an early deck and plan, then improve high-impact pages first; retain last-known-good snapshots.
- Fixed count mismatch after `edit`: no output is written; reconcile `delete_slide` operations, `target_slide_count`, and the plan count. `delete_slide` cannot delete the last slide, and unshared media/chart parts can remain as unreferenced package parts to avoid breaking shared assets; audit still verifies relationships.
- `replace_image` refusal/failure (missing image, non-picture target, duplicate name match, unsupported fit, non-finite box, unreadable image): keep the source deck, fix the operation, or disclose a partial; never substitute a flattened screenshot.

## Self-check and illustrative invocation

`python -m unittest discover -s tests -v` is an author-maintenance check, not required during official case execution (the official budget is 64 requests / 900 s / 16384 tokens per response). Optional supporting checks may be run from the installed Skill root when time permits:

```bash
python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json
python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output
python scripts/pptx_inspect.py <template-or-starting.pptx> --json /app/work/source-inventory.json --full
python scripts/export_sidecars.py --plan /app/work/narrative_plan.json --out-dir /app/output
python scripts/specialized_check.py /app/output/narrative_plan.json --slides <required-count> --seconds <required-total-seconds> --qa /app/output/qa_map.json
python scripts/deck_engine.py build --plan /app/output/narrative_plan.json --output /app/output/presentation.pptx --change-log /app/output/deck-build.json --audit /app/output/pptx-audit.json --require-notes
python scripts/pptx_audit.py /app/output/presentation.pptx --json /app/work/final_pptx_audit.json --require-notes --strict-geometry
python scripts/render_audit.py render /app/output/presentation.pptx --output-dir /app/output --work-dir /app/work/render --log /app/output/render-log.json --inspection-template /app/work/inspection.json
python scripts/render_audit.py check --log /app/output/render-log.json --inspection /app/work/inspection.json
```

These checks cover contract completeness, timing/count arithmetic, duplicate pages, claim/source structure, Q&A references, plan-to-sidecar export (evidence map, timing summary, normalized Q&A links), narrative-to-PPTX execution, actual layouts/images/notes, target slide-count enforcement, OOXML integrity, geometry, current render hashes, and attributed inspection. `pptx_inspect.py` supplies real layout/placeholder/shape selectors; `deck_engine.py` tests cover atomic `replace_image` preservation and `delete_slide` count enforcement. They do not prove scientific correctness, audience fit, delivery quality, or glyph-level text fit; source review and visual inspection remain required. A failed optional check must not block or delete usable artifacts: keep them, disclose the gap, and use `partial`.

**Illustrative only—not a formal case or prepared answer:** for an actual 10-minute, 8-page reviewer brief, read `/input/case.json`, scaffold with `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json`, construct the source inventory and an 8-page/600-second plan only if those constraints truly appear in the case, then produce and inspect the artifacts above. The numbers here demonstrate the interface, not a prescribed answer.
