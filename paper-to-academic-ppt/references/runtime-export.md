# Runtime, native export, and recovery contract

## Paths and early result

The skill is installed under `/skills/weekly-skill`, while all internal resources are referenced relatively. At execution read actual `/input/case.json`, `/input/task.md`, paper/materials/resources, template, starting deck, and `environment/resources.yaml` when supplied. Use `/app/work` for scratch and copies and `/app/output` for final artifacts. Never use authoring-machine paths in runtime results.

Create `/app/output/result.json` before expensive work with `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json`. Preserve exact `case_id`, every original `output_contract` field and type, and honest status/sources/uncertainties/changes (using original equivalent fields where defined). Do not substitute the deck specification for the required result. Save spec, evidence map, and PPTX partials early and revise incrementally with same-directory temporary files and atomic replacement. Wrap expensive commands with `run_observer.py run` to enforce the remaining 900-second wall budget, reject caller-supplied observed request totals above 64 before starting a command, and record actual elapsed time, exit status, request counts, and artifact hashes; the platform remains authoritative and model requests must never be estimated.

Suggested names unless overridden: `academic_presentation.pptx`, `academic_presentation.pdf`, `slides/slide-01.png` (or a required contact sheet plus previews), `deck.json`, `evidence.csv`, `audit.json`, and `render-log.json`. Runtime binary artifacts are allowed even though the submission package is text-only.

## Native template and starting deck

Inspect and record actual slide size, masters, layout names, placeholders, theme fonts/colors, footers, source slides, notes, and hashes. A new deck must use the actual required template. An edit/adapt task must load the actual starting deck and map each output slide to `source_slide`; never replace it with a generic new deck.

`build_deck.py` requires already installed `python-pptx`. It records package version and source/template hashes. It does not delete/reorder source slides, overwrite masters/footers, or rasterize the deck. A new deck built from a template that contains inspected sample slides requires explicit `--remove-template-slides --template-slide-reason "<reason>"` (logged); otherwise the build refuses. Starting-deck adaptation layers editable title/body/citation text over full-bleed background or image-only slide canvases without discarding the original picture. It can preserve many existing objects but cannot guarantee SmartArt, animations, macros, embedded workbooks, equations, or advanced effects. Inspect and disclose conversion losses. Do not use a `.pptx` extension to disguise another format.

Keep all scientific text editable in native text frames, pictures separately movable/croppable, and notes native. A figure that was originally raster remains a picture; that does not make the entire slide uneditable. Image-only equations should be disclosed as such.

## Real rendering and visual inspection

Discover available PowerPoint/LibreOffice rendering and PDF rasterization tools; record executable and actual version/arguments. Do not install globally. `render_workflow.py export` implements a LibreOffice/`soffice` → PDF → `pdftoppm` PNG workflow on the final PPTX (with common OS install-path discovery and a PyMuPDF rasterization fallback when `pdftoppm` is absent), writes process logs and elapsed times, uses installed `pdfinfo`, `pypdf`, or PyMuPDF for actual PDF pages, checks all counts/signatures/dimensions/PNG CRCs, and hashes outputs. Use a fresh versioned output directory so stale previews cannot be mixed with a new deck. Never claim an export based only on a file name; if a required executable/library is unavailable, the command fails and the result remains partial.

If LibreOffice/`soffice` is unavailable in the runtime, use the tools actually exposed there: `office-renderer` to render the actual PPTX to PDF/PNG, `pdf-render-tool` to rasterize the actual PDF to per-slide PNGs, or `browser-automation` only as a last-resort preview. Place those real files under `/app/output` (PNG names ending in the slide number), then run `render_workflow.py verify --pptx ... --pdf ... --png-dir ... --inspection ... --require-inspection` to check counts, hashes, and observations. `--allow-missing-pdf` exists only for genuine PDF-less fallback: it records a warning/`pdf_status` and must be disclosed as a limitation, never presented as a complete PDF export.

Check PDF page count against slide count and PNG dimensions/nonzero content. Inspect every slide for text overflow/autofit, tiny labels, missing Chinese/math glyphs, font substitution, bullet changes, crop, image distortion, overlap, citation/footer visibility, contrast, and master/layout fidelity. Compare adaptation output to starting deck where preservation is required. Record fonts as unknown/not checked if no tool can verify them; never fabricate embedding or substitution results. After actual viewing, write one inspection record per slide with status/findings, observer, observation, timestamp, and current PPTX/PNG hashes; `render_workflow.py verify --require-inspection` rejects stale, missing, duplicate, or blank records. Its numeric metrics are observations, not an official score.

## Validators and their limits

- `validate_deck.py`: checks fixed count/order, atomic source mapping, figure kind/locator/crop totals, placement boxes, notes/citations, references, changes, and timing using strict JSON. Treat as an optional strict aid: if it blocks an otherwise valid deliverable under the 64-request budget, record unresolved schema issues and continue delivering the real deck.
- `audit_pptx.py`: opens the PPTX ZIP, follows presentation relationships for slide order, checks expected native text/notes, named and indexed masters/layouts, slide size, matching source image bytes, managed-object bounds/overlap, explicit minimum font sizes, and conservative text-height overflow. Optional; never let it block a valid deliverable.
- `check_result.py`: rejects duplicate/non-finite JSON and checks common output-contract shapes (mapping, list, embedded JSON string, JSON-Schema-like), declared field types, exact case ID, status/provenance, and nonempty PPTX/PDF/PNG signatures. Null contract fields are tolerated for `partial` scaffolds; `complete` requires every original contract field resolved.

All explicitly report that scientific/presentation quality is not certified. Source-bound native/LLM review remains required. No literal quote or export pass substitutes for that judgment. Author unit tests (`python -m unittest discover -s tests`) are for Skill maintenance and are not required during official case execution.

## Failure classes and partial delivery

Use `missing_material`, `encrypted_or_unreadable_pdf`, `missing_figure`, `image_only_equation`, `template_placeholder_mismatch`, `missing_font`, `slide_overflow`, `slide_count_conflict`, `missing_dependency`, `tool_failure`, or `validation_failure` as appropriate. Explain affected slides, missing/degraded artifacts, and impact.

Keep the latest usable PPTX/spec/evidence even when rendering fails. Use `partial` for usable but incomplete native/content/export results and `failed` when no requested result can be produced. Do not silently exceed/reduce fixed slide count, replace a missing figure with invented content, or fabricate a citation, tool version, score, test, or human review.

## Final manifest and resource limits

Refresh hashes after final edits; ensure strict UTF-8 JSON without NaN/Infinity and files physically inside `/app/output`, without symlinks. The submitted skill has at most 50 UTF-8 text files, 500 KB each, 2 MB total, no symlinks. The platform records actual model/case/runtime/budget/native traces; do not add invented benchmark scores. Effectiveness comparisons require same paper, template, software version, and slide limit and are left to actual platform runs.
