# Evidence-mapped academic presentation method

## 1. Fix the communication constraints

Read the organizer-frozen work order before summarizing. Audience, duration, slide count, actual master/layout template, and actual starting deck are constraints, not suggestions. Determine create versus edit/adapt. Record software/version and rendering target. A new deck must use the supplied template; adaptation must start from the supplied deck and preserve its native structures unless a change is requested.

Inventory paper/supplement/data/assets, template and starting deck with hashes. Inspect actual master and layout names, placeholders, slide dimensions, theme fonts/colors, footers, and existing notes. A theme screenshot is not a template; an image-only deck is not an editable substitute. Run `python scripts/pptx_inspect.py <actual-template-or-deck.pptx> --json <inventory.json> --full` first and use its real `layout_catalog` names/`global_index`, placeholder `idx`/`type`/geometry, per-slide shape IDs/names, media/chart/table presence, and notes; never guess layout indices or shape selectors from filenames.

## 2. Read for contributions and evidence

Extract text with page locators and inspect the real rendered paper. Build an evidence ledger of source IDs and locators for sections, pages, paragraphs, figures/panels, tables/rows, equations, and supplement items. Record short excerpts and exact numeric/unit context. Figure captions often contain conditions needed to interpret a panel; retain them.

Classify each candidate item:

- research problem or gap;
- paper-owned method/contribution;
- paper-owned experimental/observational result;
- prior work or external comparison;
- proposed mechanism/schematic;
- bounded conclusion and limitation.

Do not turn prior work into the paper's contribution or a schematic into measured data. Do not infer results that the paper did not report. If PDF extraction garbles a formula/value, use the rendered source and mark OCR uncertainty rather than guessing.

## 3. Build the narrative skeleton

Write one sentence for the paper's central contribution and one for the audience's desired takeaway. Then arrange a speakable sequence, typically context/question, gap, approach, key evidence in logical order, synthesis, limitations, and conclusion. This is not a mandatory template: follow the paper's actual argument and case requirements.

Allocate time before writing bullets. Reserve time for opening, transitions, and conclusion. Choose the minimum evidence needed to support the central contribution; relegate secondary findings to backup only if slide count and task permit. Each slide should answer one question or advance one claim. A section heading such as “Results” is not a claim.

For each slide record purpose, claim, evidence, visual, transition, and likely audience question. A following slide should resolve or extend the preceding one. If a result does not support the claim, narrow the claim or replace the evidence; never strengthen the wording to fit a desired story.

## 4. Slide-level evidence mapping

Every scientific text element and visual receives source refs. The mapping includes slide number/ID, element type/ID, visible text or asset path, source locator(s), original figure/table/equation label and panel, and transformation/crop. A slide-level source alone is insufficient when bullets come from different locations.

Figures retain original numbering, units, axis labels, group labels, and necessary caption conditions. If cropping, retain context needed to avoid misinterpretation and log the crop. Do not redraw values or beautify error bars away. Mark schematic/prior-work visuals visibly. Equations retain symbols and definitions needed for the talk; if inserted as an image, disclose that the equation is not natively editable.

Citations must match the actual paper/reference metadata. Never invent DOI, authors, title, venue, year, or URL. Use full references supplied by the case; short slide citations can coexist with full final references. Each slide should include an intelligible short citation/locator without covering template footers.

## 5. Notes that help speaking

Notes should add what the visible slide does not: transition from previous slide, emphasis, definitions, conditions/limitations, timing cue, and backup evidence for likely questions. Do not repeat the title and bullets verbatim. Keep claims in notes evidence-mapped too. Notes are not a hidden place for unsupported speculation or excess scientific claims.

Rehearse from the notes and rendered slides. If notes merely repeat the slide, revise them. If a slide cannot be explained within its allocated time, reduce content or reorganize within the fixed slide limit.

## 6. Master/layout and editable construction

For new decks, select a real layout by an unambiguous name or zero-based `global_index` from `pptx_inspect.py` (masters flattened in presentation order) for every slide. Populate placeholders where available and preserve theme fonts/colors, footer, and slide dimensions. Avoid manual per-slide styling that overrides the template without reason. Keep text in native text frames, pictures as separate movable assets, and notes in native notes placeholders. Use explicit `body_box`/`citation_box` when the automatic body-column routing or default footer band is unsuitable. The builder disables autofit, uses conservative Unicode-aware wrapping and explicit readable sizes, preserves image aspect ratio before declared crops, sizes complete captions, adds alternative text, and rejects collisions/out-of-slide geometry rather than covering template objects.

For adaptation, map every kept output slide to its `source_slide`. Reuse existing slides and layouts, change only requested objects, and preserve unaffected text, pictures, groups, notes, and master relationships. Do not silently delete/reorder slides or rebuild from screenshots. If the fixed output count is smaller than the actual starting deck, list each excluded source slide in `dropped_source_slides` with a reason; the builder verifies full coverage and prunes only that slide's exclusive notes/charts/embedded workbooks/media, keeping shared media and all remaining slides intact. Log before/after content and source object identity. `build_deck.py` intentionally refuses ambiguous duplicate source-slide mapping, uncovered source slides, or mismatched slide counts.

Complex figures, tables, and equations may require native Office editing. Generic python-pptx construction cannot guarantee preservation of SmartArt, animations, embedded workbooks, or advanced effects. Inspect output and disclose losses rather than claiming universal support.

## 7. Render, audit, rehearse

Audit the actual PPTX package for slide order, editable text, notes, named/indexed layout relationships, source-asset inclusion, managed-shape overlap/bounds, explicit minimum font sizes, and estimated text overflow (optional quality aid; do not let it block a valid deliverable). Then export to PDF and render PNG previews, using LibreOffice/soffice + pdftoppm when present or the runtime's `office-renderer`/`pdf-render-tool` fallback on the actual PPTX/PDF when absent; verify real outputs with `render_workflow.py verify`. Compare all slides at presentation size: unexpected renderer-specific wrapping, font/glyph substitution, bullet changes, crop, figure readability, citations, footers, and master fidelity. The package audit is conservative and does not measure actual font glyphs; file-open or audit success alone is insufficient.

Image-only slides or equations keep their original picture; disclose that internal content is not natively editable and overlay native text/notes where needed. Fixed slide count and time take precedence: choose minimum evidence and disclose exclusions instead of exceeding limits. Author tests are maintenance-only and not required during official case execution.

Perform three reviews:

1. **Evidence:** trace every claim and visual to its paper context; check number/unit/direction and paper-owned versus external work.
2. **Narrative:** one claim per slide, coherent transitions, appropriate emphasis, limitations, fixed timing/count/audience.
3. **Native/render:** template/layout fidelity, editable content, notes, fonts, exports, and current hashes.

Record each revision and rerun all affected checks. Technical checks support but never replace scientific/presentation judgment.

## 8. Honest recovery and effectiveness

If a figure cannot be extracted, retain an evidence-mapped textual partial and disclose the missing visual. If a template lacks placeholders, use the closest actual layout and record the adaptation; do not invent a new theme. If fixed slide count conflicts with required content, prioritize central evidence and disclose exclusions rather than exceeding the limit. If export fails, preserve PPTX/spec/evidence and mark partial.

No benchmark score or improvement is asserted by this package. Actual comparisons must use the same paper, template, software version, slide limit, and native traces from the platform. Record failures and uncertainties rather than manufacturing effectiveness evidence.
