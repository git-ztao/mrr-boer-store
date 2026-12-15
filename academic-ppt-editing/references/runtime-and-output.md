# Runtime, output contract, and recovery

## Discovery order

1. Parse `/input/case.json`; retain the original bytes and hash in the run log.
2. Read `/input/task.md` and actual files under `/input/materials` and `/input/resources`.
3. Run `python scripts/pptx_inspect.py <actual-start.pptx-or-template.pptx> --json /app/work/inputs/inspect.json --full` on the real starting deck/template; use its exact layout names/`global_index`, placeholder `idx`/types/geometry, stable shape IDs/names, media/chart/table inventory and notes for plans and edit selectors. Never guess indices or selectors; a malformed file fails inspect with exit 2 and must be reported as `invalid_input`.
4. Inspect `environment/resources.yaml` where provided and probe only relevant executable/library availability.
5. Locate the `output_contract` in the actual case. It may be a mapping, list, JSON string, or JSON-Schema-like object. Do not assume a fixed schema across cases. Preserve every original field name and declared type; when a contract declares `sources`/`uncertainty`/`change_records` with a non-array type, populate the declared shape instead of forcing arrays.
6. Reconcile task prose and contract. If they conflict, do not silently choose: preserve mandatory contract keys, follow explicit task constraints, and record the ambiguity.
7. Image-only slides/equations: keep the original picture, do not claim its internal text is editable, and use `pptx_engine.py edit` `add_textbox`/`set_notes` for native editable overlays; use atomic `replace_image` to swap media in place and `delete_slide` only for an explicit fixed-count reduction with a logged reason. Record the image-only boundary in evidence/uncertainties.

Never use the public challenge statement as a substitute for the case’s paper or starting deck.

## Early partial protocol

Before parsing or rendering, create `/app/work`, `/app/output`, and a partial `result.json`. The scaffold command preserves detected contract field names with null/type-compatible placeholders (including contracts that themselves declare `status`, `sources`, `uncertainty`, `change_records`, `artifacts`, or `limitations`), adds actual `case_id`, and marks the run partial. Null is an unfinished value, not a scientific claim.

After each milestone—source inventory, page plan, first editable deck, first render—atomically update the result and relevant sidecars. Write a temporary file in the same directory and replace the prior JSON only after serialization succeeds. Keep snapshots in `/app/work`; final result paths must resolve under `/app/output`. Artifact lists may contain `{path, sha256}` objects or bare path strings; both are checked for existence/hash.

Use `run_observer.py run` around real build/edit/render commands when useful. Its log records elapsed wall time, exit status, declared observed artifacts with current hashes, and only caller-observed request counts. The default 900-second budget applies across a log, and the wrapper refuses to start a command when caller-supplied observed requests would exceed 64; the platform remains authoritative for both limits. `run_observer.py summarize` computes raw current-minus-baseline metrics only for identical canonical context fingerprints; quality deltas additionally require the same numeric metric keys. This is an observation mechanism, not evidence that a baseline was run or that quality improved.

## Native render and hash-bound inspection

`render_workflow.py export` runs the selected PPTX through actually installed LibreOffice/`soffice` (PATH or common OS install locations), then `pdftoppm` (fallback: installed PyMuPDF rasterization), in a fresh versioned output directory. It saves renderer/rasterizer logs, elapsed times, commands, hashes, and count/signature/dimension/CRC checks; installed `pdfinfo`, `pypdf`, or PyMuPDF supplies PDF page counts. Missing tools or stale output collisions fail explicitly. Technical export success remains `exported_pending_inspection`, not visual approval.

If LibreOffice/`soffice` is absent in the official runtime, use actually available harness tools on the real PPTX: `office-renderer` → PDF/PNG, `pdf-render-tool` → per-slide PNG from the actual PDF, `browser-automation` only as last-resort preview. Put the actual PDF/PNG files under `/app/output` (PNG filenames ending with slide numbers) and run `render_workflow.py verify` on them; it validates counts, signatures, PNG CRCs/hashes, and inspection binding. `--allow-missing-pdf` is a last-resort flag for genuinely PDF-less fallback: it adds a warning and `pdf_status`, and that limitation must be disclosed in `result.json` and never described as a complete PDF export. If no real preview can be produced, keep the editable PPTX + structural audit and mark visual inspection incomplete as partial; do not let a missing renderer erase a valid editable deliverable.

After actually viewing every final PNG, create an inspection JSON containing a `slides` array. Each record needs `slide_number`, `status` (`pass`, `repaired`, or `issues`), `findings`, `observer`, `observation`, `inspected_at`, `pptx_sha256`, and `png_sha256` from the current render report. `render_workflow.py verify --require-inspection` rejects missing coverage, duplicate pages, blank observations, stale hashes, and issue statuses without findings. Its `metrics` object records slide/PDF/PNG counts, inspected pages, issue pages, and technical/inspection errors without assigning a scientific or official quality score. Optional audits (`pptx_audit.py`, `specialized_check.py`, `run_observer.py`) must not block a valid deliverable; record unresolved findings honestly. Author tests (`python -m unittest discover -s tests`) are maintenance-only and not required during official case execution.

## Evidence map shape

Unless the original contract prescribes another schema, use:

```json
{
  "schema_version": "1.0",
  "pages": [
    {
      "page_id": "p01",
      "slide_number": 1,
      "claim_ids": ["c01"],
      "claims": [
        {
          "claim_id": "c01",
          "text": "Actual source-backed wording",
          "status": "directly_stated",
          "sources": [
            {
              "source_id": "S1",
              "path": "/input/materials/actual.pdf",
              "locator": "PDF page 4, Results, paragraph 2",
              "excerpt": "Short exact supporting excerpt"
            }
          ]
        }
      ],
      "objects": [
        {
          "object_id": "observed shape or generated stable ID",
          "kind": "text|image|table|chart|notes",
          "claim_ids": ["c01"],
          "transformation": "none|crop_whitespace|redrawn_from_supplied_data"
        }
      ],
      "uncertainty": []
    }
  ]
}
```

Decorative objects need no scientific source but should be labeled `decorative`. A title/agenda page may have no scientific claim; its `claims` may be empty with role recorded. Do not create fake locators to satisfy the validator.

## Result metadata

Always preserve all original `output_contract` field names and the exact `case_id`. Also include, where not already specified differently:

- `status`: `complete`, `partial`, or `failed`;
- `main_result`: selected editable artifact and concise actual outcome;
- `sources`: actual input inventory with hashes and locators as appropriate;
- `artifacts`: final relative paths and observed hashes;
- `uncertainty`: scientific and extraction uncertainties, each with affected pages and resolution state;
- `limitations`: missing material, unmet constraints, unavailable software, and uninspected aspects;
- `change_records`: actual revisions and validation outcomes, or a delivered path to the complete record;
- `rendering`: observed renderer/tool, PDF/PNG paths, page count, per-page visual inspection status.

If the contract uses other names, populate those names rather than duplicating arbitrary aliases. Do not add score, rank, baseline improvement, or unobserved runtime fields.

## Failure taxonomy

| Code | Meaning | Required response |
|---|---|---|
| `missing_material` | Required source/deck/template absent | Identify exactly what is absent and which outputs are blocked |
| `indeterminate` | Source exists but does not support a requested conclusion | Qualify/omit claim and identify source search scope |
| `tool_unavailable` | Required renderer/library/font not present | Record probe; retain other real artifacts; do not fake success |
| `invalid_input` | Corrupt PDF/PPTX or unreadable structure | Retain error and attempted recovery; do not overwrite original |
| `constraint_conflict` | Fixed count/time/template cannot contain required content | Explain conflict and actual tradeoff |
| `render_failed` | Export or rasterization failed | Deliver editable artifact if valid; mark visual inspection incomplete |
| `validation_failed` | Contract, package, or evidence checks fail | Keep partial delivery and exact failed checks |

A partial result states what exists, what was inspected, and what remains unresolved. A failed result still contains `case_id`, contract keys, sources actually read, errors, and change records.

## Final self-check

- Open the delivered PPTX as a ZIP and with an available presentation reader; verify slide count and editable objects.
- Verify every slide’s layout relationship and every related media part; inspect notes separately.
- Check all required source-backed claims, numbers, units, captions, and figure citations against the ledger.
- Verify PDF and PNG page counts match the deck; inspect every final PNG and record intentional geometric exceptions.
- Confirm final metadata contains no work-only paths, nonexistent artifacts, fabricated hashes, credentials, or benchmark claims.
- Run all supplied tests and validators; save their actual exit status and output in the run log.

The standard-library audit is deliberately conservative and cannot prove scientific accuracy, font availability, text fit, or visual quality.
