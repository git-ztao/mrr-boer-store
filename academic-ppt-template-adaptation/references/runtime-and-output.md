# Runtime, adaptation records, and recovery

## Discovery and constraints

Read `/input/case.json`, `/input/task.md`, actual `/input/materials` and `/input/resources`, and `environment/resources.yaml` when present. Identify starting deck and target template by inspecting real packages, not filenames alone: run `python scripts/pptx_inspect.py <source-or-template.pptx> --json /app/work/inputs/<name>-inspect.json --full` on both and record slide size, all master/layout exact names + `global_index`, placeholder `idx`/types/geometry, per-slide shape IDs/names, media/charts/tables, alt text and notes. Retain input hashes and package inventories. Use these observed names/indices/IDs in `adapt-plan.json`; malformed files fail inspect with exit 2 and are reported as invalid input.

Parse the actual `output_contract` before writing result fields. It may be a mapping, list, JSON string, or JSON-Schema-like object. Preserve unknown keys and declared types; when a contract declares `sources`/`uncertainty`/`change_records` with a non-array type, populate the declared shape instead of forcing arrays. Fixed slide count, source fidelity, template, fonts, notes, audience/time, and export settings in the case override generic adaptation preferences. Record contradictions instead of silently resolving them. Image-only source slides keep their original picture; use `add_textbox`/`set_notes` for native editable overlays, atomic `replace_image` (stable ID/unique name, proportional contain) to replace picture media, and `drop_slides`/`delete_slide` with explicit reasons only when a smaller fixed count is required; record the editability boundary and all drops.

## Early saves and snapshots

Create `/app/work` and `/app/output`; write an honest partial `result.json` before adaptation using `contract_guard.py scaffold` (which preserves declared non-null types, including contracts that declare `status`/`sources`/`uncertainty`/`change_records`/`artifacts`/`limitations`). Snapshot source and target packages. Save template map, first adapted deck, package audit, and first render incrementally. Serialize JSON to a same-directory temporary file and atomically replace the previous version. Keep intermediate snapshots in `/app/work`; only selected final artifacts belong in `/app/output`. Artifact lists may contain `{path, sha256}` objects or bare path strings; both are checked for existence/hash.

Use `run_observer.py run` around real adapt/render commands. Its log records elapsed wall time, exit status, observed artifact hashes, and only caller-observed request counts. The default 900-second budget applies across a log, and the wrapper refuses to start a command when caller-supplied observed requests would exceed 64; the platform remains authoritative for both limits. `run_observer.py summarize` computes raw current-minus-baseline metrics only for identical canonical context fingerprints; quality deltas additionally require identical numeric metric keys. This does not fabricate a baseline or establish improvement direction.

## Native render and hash-bound inspection

`render_workflow.py export` runs the selected PPTX through actually installed LibreOffice/`soffice` (PATH or common OS install locations), then `pdftoppm` (fallback: installed PyMuPDF rasterization), in a fresh versioned output directory. It saves renderer/rasterizer logs, elapsed times, commands, hashes, and count/signature/dimension/CRC checks; installed `pdfinfo`, `pypdf`, or PyMuPDF supplies PDF page counts. Missing tools or stale output collisions fail explicitly. Technical export success remains `exported_pending_inspection`, not visual approval.

If LibreOffice/`soffice` is absent in the official runtime, use actually available harness tools on the real PPTX: `office-renderer` → PDF/PNG, `pdf-render-tool` → per-slide PNG from the actual PDF, `browser-automation` only as last-resort preview. Put the actual PDF/PNG files under `/app/output` (PNG filenames ending with slide numbers) and run `render_workflow.py verify` on them; it validates counts, signatures, PNG CRCs/hashes, and inspection binding. `--allow-missing-pdf` is a last-resort flag for genuinely PDF-less fallback: it adds a warning and `pdf_status`, and that limitation must be disclosed in `result.json` and never described as a complete PDF export. If no real preview can be produced, keep the adapted PPTX + audit and mark visual verification unresolved as partial; do not let a missing renderer erase a valid editable deliverable.

After actually viewing every final PNG, create an inspection JSON containing a `slides` array. Each record needs `slide_number`, `status` (`pass`, `repaired`, or `issues`), `findings`, `observer`, `observation`, `inspected_at`, `pptx_sha256`, and `png_sha256` from the current render report. `render_workflow.py verify --require-inspection` rejects missing coverage, duplicate pages, blank observations, stale hashes, and issue statuses without findings. Its `metrics` object records slide/PDF/PNG counts, inspected pages, issue pages, and technical/inspection errors without assigning a scientific or official quality score. Only after that review may matching `layout_deviations.json` records become `pass`/`repaired` with final preview paths. Optional audits (`pptx_audit.py`, `specialized_check.py`, `run_observer.py`) must not block a valid deliverable; record unresolved deviations honestly. Author tests (`python -m unittest discover -s tests`) are maintenance-only and not required during official case execution.

## Template audit and map

The audit should include slide size/count, slide → layout → master → theme chains, placeholder types/indices/geometry, explicit and theme typefaces, color schemes, notes/media/chart parts, shape counts, out-of-bounds candidates, and missing relationships. Hashes support before/after comparison but are not correctness scores.

The map binds every final slide to its source slide/content and target layout. Record fallback shapes separately from inherited placeholders. The evidence map independently binds scientific text and visuals to original paper/deck locations. Template compliance never substitutes for evidence fidelity.

## Per-page deviation schema

Unless the original contract specifies another schema:

```json
{
  "schema_version": "1.0",
  "case_id": "actual case identifier",
  "slides": [
    {
      "slide_number": 1,
      "source_slide": "ppt/slides/slide1.xml",
      "target_layout": "ppt/slideLayouts/actual.xml",
      "static_findings": [],
      "render_findings": [],
      "content_changes": [],
      "intentional_exceptions": [],
      "repair": "none or actual repair",
      "status": "pass",
      "preview": "previews/slide-001.png"
    }
  ]
}
```

Include one record per final slide. Use `pass` only after both relevant static checks and visual inspection. Use `repaired` with before/after evidence, `partial` for unresolved defects, and `uninspected` when no actual render review occurred. Preview paths must refer to the same final deck version.

## Result requirements

Always retain exact `case_id` and all original contract field names. Unless the contract specifies differently, include `status`, `main_result`, `sources`, `artifacts`, `uncertainty`, `limitations`, `change_records`, and `rendering`. Sources should distinguish paper/materials, starting deck, and target template. Artifacts should include observed hashes and final relative paths.

Record requested versus observed fonts, actual renderer/export commands, source/output slide counts, real inheritance evidence, and uninspected features. Never claim master/layout preservation, embedded notes, font fidelity, or visual parity based solely on intentions or process exit codes. Never add benchmark scores or baseline gains.

Statuses:

- `complete`: all mandatory content, inheritance, editability, exports, and whole-deck inspections are satisfied.
- `partial`: actual adapted artifacts exist but named gaps remain.
- `failed`: no adapted main artifact can be delivered; retain actual sources, errors, and changes.

## Failure taxonomy and recovery

- `missing_material`: specify missing starting deck, target template, paper, figure, or data.
- `invalid_input`: preserve corrupt package and exact parser error; do not overwrite original.
- `constraint_conflict`: explain fixed layout/count/font/readability conflict and actual tradeoff.
- `tool_unavailable`: record actual probe; do not fabricate rendering or font state.
- `unsupported_feature`: identify notes/charts/macros/animation/custom XML at risk and actual preservation result.
- `render_failed`: deliver valid editable PPTX and audits if available; mark PDF/PNG inspection unresolved.
- `validation_failed`: retain exact failed relationships, contract keys, or per-page records and last-known-good snapshot.

## Final self-check

- Open the output as OPC ZIP and with an available reader; verify all slides and related parts.
- Confirm every final slide’s layout/master/theme chain and mapping; explain fallback objects and changed shared parts.
- Compare scientific text, numbers, units, figure IDs/captions, references, notes, and source evidence with the input.
- Verify object editability and media/chart integrity; no whole-slide flattening.
- Match PPTX/PDF/PNG counts and inspect every final PNG; ensure one deviation record per slide.
- Check final contract fields, actual case ID, existing final paths, hashes, sources, uncertainty, and changes.
- Run synthetic success/failure tests and save actual outcomes. Technical validation does not certify science or visual quality.
