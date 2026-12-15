# Runtime, plan schema, and recovery

## Official runtime fast path

The official budget is 64 model requests, 900 s, and 16384 tokens per response. In official case execution the primary executable route is **`deck_engine.py` → `render_audit.py` → `contract_guard.py`**:

1. inspect `/input/case.json`, `/input/task.md`, actual materials/resources, the supplied template PPTX (masters/layouts/placeholders), any starting deck, images, and the original `output_contract`; run `pptx_inspect.py <file> --json <inventory.json> --full` to capture real layout names/indices, placeholder types/idx/geometry, slide shape IDs/names/boxes/text/media and notes presence;
2. `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json` for an early honest `partial` result preserving every contract field;
3. write the constrained narrative plan (exact audience, fixed slide count, exact duration sum, one claim per page, source locators, notes, transitions, actual template/layout, real images) and the Q&A map; run `python scripts/export_sidecars.py --plan ... --out-dir /app/output` to validate the plan and export `evidence_map.json`, `timing_summary.json`, normalized `qa_map.json`, and `sidecar-report.json`;
4. `python scripts/deck_engine.py build --plan ... --output /app/output/presentation.pptx --change-log ... --audit ... --require-notes` using the actual template/layouts, or after `pptx_inspect.py` on the starting deck use `deck_engine.py edit` / `adapt` when an actual supplied starting deck must be preserved. `edit` supports atomic `replace_image` and `delete_slide` with `target_slide_count` enforcement; `build`/`adapt` reject a conflicting target count;
5. `python scripts/render_audit.py render /app/output/presentation.pptx --output-dir /app/output --work-dir /app/work/render --log /app/output/render-log.json --inspection-template /app/work/inspection.json` for real LibreOffice/`pdftoppm` PDF + per-slide PNGs (or an honest failure log when tools are absent);
6. open the actual PNGs, then record attributed per-slide observations in the inspection JSON (keep `not_reviewed` if not actually inspected), optionally run `render_audit.py check`;
7. fill every original contract field and current hashes, set truthful status, optionally run `contract_guard.py validate`, and stop.

Author unit tests are maintenance checks and are not run during official case execution. Optional validators (`specialized_check.py`, `pptx_audit.py --strict-geometry`, `render_audit.py check`, `contract_guard.py validate`) are supporting checks: a failure must not block or delete usable artifacts—keep them, disclose the gap, and remain `partial`.

## Actual-input discovery

Read `/input/case.json` and `/input/task.md`; enumerate actual `/input/materials` and `/input/resources`; inspect `environment/resources.yaml` when available. Preserve source bytes and hashes. The public challenge description is not a source of case-specific scientific facts.

Parse the case’s actual `output_contract` before writing `result.json`. It may be a mapping, field list, JSON string, or JSON-Schema-like structure. Do not drop unknown keys or rename them by convention. Reconcile explicit audience/time/page requirements in `task.md` with the case and record any contradiction.

## Early and incremental saves

Create `/app/work` and `/app/output`; run `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json` to write an honest partial result before extraction. Save source inventory, claim inventory, narrative plan, Q&A map, first editable deck, and first renders as soon as each exists. Update JSON atomically using a same-directory temporary file and replacement. Keep version snapshots in `/app/work` and copy only selected final artifacts to `/app/output`. `contract_guard.py scaffold` refuses to overwrite an existing result; edit the scaffold in place.

## Narrative plan schema

Unless the original contract specifies another structure:

```json
{
  "schema_version": "1.0",
  "case_id": "actual case identifier",
  "brief": {
    "audience": "actual audience",
    "goal": "actual observable goal",
    "duration_seconds": 600,
    "slide_count": 8,
    "assumptions": []
  },
  "pages": [
    {
      "page_id": "p01",
      "slide_number": 1,
      "role": "opening",
      "primary_claim": "Actual source-bounded claim or descriptive title-page role",
      "evidence_strength": "direct",
      "source_locators": [
        {"source_id": "S1", "path": "/input/materials/actual.pdf", "locator": "PDF page 1, section, paragraph"}
      ],
      "visual_source_ids": [],
      "transition": "Reason the next page follows",
      "notes": "Actual speaker-note objective/content",
      "seconds": 30,
      "question_ids": []
    }
  ]
}
```

Title/agenda pages may have empty scientific sources only when their text is purely logistical. Mark such roles clearly; never supply a dummy locator. All result, method, limitation, and conclusion claims require locators. `seconds` must be nonnegative integers and slide numbers contiguous from 1.

For executable deck construction, top-level fields also support `template` (actual PPTX path), `default_layout`, `qa_path`, `min_font_pt`, and `on_overflow`. Each page supports `layout`, `title`, `visible_support` (string array), `body_placeholder`, `title_fit`, `body_fit`, and `images`. An image record contains a real `path`, `fit: "contain"`, and either `box_inches: [left, top, width, height]` or an actual `placeholder`. Relative template/image/Q&A paths resolve against the narrative plan, not the caller's working directory. The builder turns `primary_claim` into the title unless `title` is present and appends evidence, transition, seconds, and `page_id` to embedded notes. `deck_engine.py build` validates this interface and writes a change log and OOXML audit. For source-preserving starting decks, use `edit`/`adapt`; `build` intentionally removes template example slides and is not a preservation claim.

## Starting-deck inspection and edit operations

Run `pptx_inspect.py` on every supplied template and starting deck before constructing a plan or operations file. Its JSON records `/app/work`-local source path/hash/bytes, slide size/aspect, every master/layout with zero-based layout index, exact layout name, placeholder `idx`/`type`/`name`/geometry, and per-slide layout/master, shape `id`/`name`/type/box/text/table/chart/picture/placeholder info and notes presence. Use unique shape IDs first and names only when unique; layout selectors use exact unique names or zero-based indices from the actual catalog. The inventory is structural only and does not certify rendered fit or science.

`deck_engine.py edit` takes an object with `operations` and optional `target_slide_count` (positive integer). Operations may include the existing text/fit/move/add-image/remove/notes operations plus:

```json
{
  "target_slide_count": 2,
  "operations": [
    {
      "op": "replace_image",
      "slide": 1,
      "shape": "Unique picture name or numeric shape ID",
      "path": "/app/work/new-figure.png",
      "fit": "contain",
      "box_inches": [1.0, 1.5, 4.0, 4.0],
      "reason": "Source-attributed figure replacement",
      "source_ids": ["S1"]
    },
    {
      "op": "delete_slide",
      "slide": 3,
      "reason": "Fixed eight-slide target requires removing backup slide",
      "source_ids": ["S1"]
    }
  ]
}
```

`replace_image` requirements and behavior:

- Target must be an existing picture (`p:pic`) selected by a unique ID or name. Missing paths, non-picture targets, duplicate-name matches, unsupported fit, non-finite/overflowing box values and unreadable images fail before any package mutation.
- Only proportional `fit: "contain"` is supported; crop/fill/stretch are rejected instead of applied silently. The contain box is explicit `box_inches` when provided, otherwise the picture’s existing frame. `crop` reports whether a stale `srcRect` was removed (always cleared to avoid silently cropping new media); a linked-image attribute is removed in favor of the new embedded media.
- The new bitmap is copied to a collision-free `ppt/media/...` part with a new relationship; only this picture’s `a:blip/@r:embed` changes. The `p:pic` element, its parent/group, shape ID, name, alt-text (`descr`/`title`), and the old media part (for other references) remain. The change record includes `old_media_part`/`old_media_sha256`, `new_media_part`/`new_media_sha256`, old/new relationship IDs, `original_box_emu`, `container_emu`, `fitted_box_emu`, fit/crop state and preserved identity fields.
- On any failure the in-memory package is restored, so the command writes no partial PPTX.

`delete_slide` removes one 1-based slide from presentation order and its presentation relationship. It refuses deleting the last slide, removes owned notes-slide parts/relationships and `[Content_Types]` overrides for deleted XML parts, and refuses if another non-notes part still references the slide. Media/chart/embedded parts that may be shared are retained as unreferenced package parts rather than risking removal of live assets. `target_slide_count` is checked after all operations; a mismatch fails before saving. Operations are sequential, so later `slide` numbers refer to the deck after earlier deletions. `adapt` never adds/deletes slides; a conflicting `target_slide_count` is rejected. `build` validates the generated slide count against plan slides and `brief.slide_count`/`target_slide_count`.

## Q&A and evidence mapping

Use stable question IDs in both page plan and Q&A map. A Q&A record must include source-bounded answer points, locators, main-page links, and explicit unknowns. Backup-page references must exist. Page evidence maps must identify claim IDs, source IDs, precise locators, and visual transformation. Notes sidecars must use the same page IDs and claim wording. Run `scripts/export_sidecars.py --plan <narrative_plan.json> --out-dir /app/output` after validation: it exports `evidence_map.json`, `timing_summary.json`, a normalized copy of the supplied `qa_map.json` (adding `referenced_by_page_ids` derived from page `question_ids`), and `sidecar-report.json` with validation/count warnings and output hashes. The exporter refuses to overwrite supplied plan/Q&A inputs; it does not invent answers or locators. If the plan references question IDs but no Q&A sidecar exists, it fails clearly.

Record editorial decisions (`main`, `backup`, `notes`, `omit`) with reasons and evidence IDs. This exposes selection tradeoffs without treating omission as a scientific error.

## Executable render and inspection audit

Run `render_audit.py render` with the final PPTX, `/app/output`, a separate `/app/work/render` directory, and explicit log/template paths. The script discovers actual LibreOffice and `pdftoppm`, records executable versions/commands, checks PPTX slide count against generated PNG count, and stores current source/PDF/PNG hashes. It writes every inspection page as `not_reviewed`; this is not a visual pass.

After opening each PNG at intended viewing size, record per-slide `status: "reviewed"`, actual `reviewer`, current `source_png_sha256`, `defects`, and notes. Leave pages `not_reviewed` when they were not actually inspected and disclose that limit. `render_audit.py check` rejects stale/missing artifacts, missing attribution, unreviewed pages, unresolved defects, and inspection hashes that do not match current PNGs; treat it as an optional supporting check that must not block delivery of the real PPTX/plan. A successful check is current-file plus recorded-inspection evidence, not scientific or rhetorical certification. Missing renderers or export failure produce an honest failure log and require `partial` when previews were mandatory.

## Result requirements

Preserve exact `case_id` and every original contract field. Unless specified otherwise, provide `status`, `main_result`, `sources`, `artifacts`, `uncertainty`, `limitations`, `change_records`, and `rendering`. Include actual audience/time/count compliance and delivered narrative/Q&A paths in the appropriate contract fields. Final artifact paths must exist under `/app/output`; do not return `/app/work` paths as final artifacts. `python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output` is the optional supporting contract check: it parses common contract encodings (mapping, field list, JSON-Schema-like, embedded JSON string), preserves every original field and declared type, rejects duplicate/non-finite JSON, and checks artifact existence, containment, and declared SHA-256 hashes. A failure must not delete usable outputs; fix real contract gaps when possible, otherwise disclose and remain `partial`.

Status rules:

- `complete`: mandatory deck, plan, evidence, notes/Q&A, render previews, and inspection satisfy the actual contract.
- `partial`: real results exist but named requirements are unresolved.
- `failed`: no requested main result could be produced; errors and actual sources remain available.

Do not claim a baseline gain, score, successful font retention, embedded notes, or visual inspection without observation.

## Failure taxonomy and recovery

- `missing_material`: identify missing paper, template, figure, or brief field; distinguish it from unsupported inference.
- `indeterminate`: report exactly which source sections were searched and why a claim remains unsupported.
- `constraint_conflict`: show slide/time arithmetic and the conflicting mandatory requirements.
- `tool_unavailable`: record actual probe and continue with available real artifacts.
- `invalid_input`: preserve corrupted input and error; do not overwrite it.
- `render_failed`: retain PPTX and planning artifacts; mark PDF/PNG and visual inspection unresolved.
- `validation_failed`: retain exact validator errors and last-known-good snapshot.

## Final self-check

- Recompute page count and time sum; verify contiguous page IDs and all Q&A links.
- Check every substantive page against its sources and evidence-strength label; compare notes and Q&A terminology.
- Audit slide/layout/master/media relationships and editable objects.
- Match PPTX/PDF/PNG counts; inspect every slide and record defects and intentional exceptions.
- Confirm all contract fields, actual `case_id`, source/change/uncertainty records, and existing output paths.
- During official case execution do not run the author unit-test suite; reserve the budget for the deck_engine → render → contract guard route. After maintenance, run synthetic success/failure tests and save actual results. Static validation never proves scientific or rhetorical quality.
