# Executable PPTX engine

`scripts/pptx_engine.py` is a local, deterministic command-line implementation. It writes a new output and refuses to overwrite an existing one. It requires Python 3.10+ and an actually available compatible `python-pptx` with Pillow; the synthetic tests used `python-pptx` 1.0.2. Discover and record runtime versions rather than assuming them. `edit` and `adapt` use direct OPC/OOXML edits; unmodified package members retain their original bytes. `build` uses python-pptx and actual slide layouts. Every command writes a change log and structural audit. ZIP member order and timestamps are normalized for repeatable binary output.

The tool does not read papers, infer scientific claims, render slides, or verify font availability. Its text fitter is a conservative character-weight estimate, not glyph-metric or renderer certification. Use the normal evidence, rendering, and contract workflow around it.

## Inspect the actual deck/template first

```bash
python scripts/pptx_inspect.py /input/resources/actual-start.pptx --json /app/work/inputs/start-inspect.json --full
python scripts/pptx_inspect.py /input/resources/actual-template.pptx --json /app/work/inputs/template-inspect.json --full
```

`pptx_inspect.py` is read-only and works for zero-slide templates and real decks. Its `layout_catalog` reports every master and layout with exact `name`, per-master `index`, `global_index` (zero-based across masters in presentation order), `part` and placeholder `idx`/`type`/`name`/geometry. Its `slides` list reports each slide's layout/material chain, stable shape `id`/`name`/`type`/`box`, table dimensions/cell preview, chart type/legend, picture extension/pixel size, alt text and notes preview. Use exact layout names/indices from `layout_catalog` in build/adapt plans and unique shape IDs (preferred) or unique names from `slides` in edit/adapt selectors. Never guess layout indices or shape selectors. It cannot certify text fit, rendered similarity, or scientific content. Malformed/non-PPTX files fail with exit code 2 and a JSON error.

## Build

```bash
python scripts/pptx_engine.py build --plan /app/work/build-plan.json --output /app/work/versions/v001.pptx --change-log /app/work/change_records.json --audit /app/work/pptx_audit.json --require-notes
```

Illustrative plan only:

```json
{
  "template": "/input/resources/actual-template.pptx",
  "slides": [
    {
      "layout": "Title and Content",
      "title": "Source-backed page claim",
      "body": ["First evidence item", "Second evidence item"],
      "body_box_inches": [0.7, 1.5, 5.8, 4.0],
      "body_fit": {"max_pt": 20, "min_pt": 16, "on_overflow": "fail"},
      "images": [{"path": "/app/work/actual-figure.png", "box_inches": [7, 1.5, 5.5, 4], "alt_text": "Actual source figure label and scope"}],
      "notes": "Actual delivery notes and caveat.",
      "evidence_ids": ["c01"]
    }
  ],
  "min_font_pt": 16,
  "on_overflow": "fail",
  "allow_fallback": true
}
```

Do not use a body placeholder and an image in that same placeholder in one plan: allocate distinct containers or use `box_inches`. Layout integer selectors are nonnegative and zero-based; names must match exactly and uniquely. `title` maps to title/center-title, `body` to body/object, and `picture`/`pic` to picture placeholders. Optional `title_box_inches` and `body_box_inches` explicitly resize those objects after layout selection; use them to reserve non-overlapping evidence regions. A picture placed by placeholder uses that placeholder's geometry but is a separate editable picture object, and the empty placeholder is removed and logged. `box_inches` is `[left, top, width, height]`; all values must be finite. Only proportional `contain` is supported; source bitmap data are unchanged and no crop is introduced. The builder rejects fitted-image collisions with populated objects and duplicate picture names; optional `alt_text` is written to the picture's nonvisual description. Missing title/body placeholders produce logged editable-textbox fallbacks when `allow_fallback` is true; set it false to fail instead. If `min_pt` is omitted it equals `max_pt`, so the fitter does not invent a smaller readability threshold; with no explicit fit controls and a passing estimate, inherited template font sizing is left intact.

If the template already contains slides, build fails by default rather than silently deleting them. After inspecting the samples, a true source-backed rebuild may set `remove_template_slides: true` and a nonempty `template_slide_reason`; the removal and reason are logged. Use `edit` or `adapt` for an actual starting deck whose slides/content must be preserved.

## Local edit

```bash
python scripts/pptx_engine.py edit --source /input/resources/actual-start.pptx --operations /app/work/edits.json --output /app/work/versions/v002.pptx --change-log /app/work/change_records.json --audit /app/work/pptx_audit.json
```

```json
{
  "operations": [
    {"op": "replace_text", "slide": 1, "shape": "Title 1", "text": "Exact revised title"},
    {"op": "fit_text", "slide": 1, "shape": "Content Placeholder 2", "max_pt": 20, "min_pt": 16, "on_overflow": "fail"},
    {"op": "add_image", "slide": 1, "path": "/app/work/actual-figure.png", "box_inches": [6.5, 1.5, 5.5, 4.0], "name": "Figure 1", "alt_text": "Original Figure 1; preserve caption and units"},
    {"op": "replace_image", "slide": 1, "shape": 7, "path": "/app/work/revised-actual-figure.png", "fit": "contain", "reason": "Replace stale panel with actual source figure", "source_ids": ["F2"]},
    {"op": "add_textbox", "slide": 1, "box_inches": [1, 1.2, 5.5, 1.2], "text": "Editable overlay text", "font_pt": 20, "bold": true, "name": "Editable overlay", "alt_text": "Native overlay for an image-only slide"},
    {"op": "set_notes", "slide": 1, "text": "Actual speaker notes."},
    {"op": "move_shape", "slide": 2, "shape": "Picture 3", "box_inches": [1, 1.5, 5, 3]},
    {"op": "remove_shape", "slide": 2, "shape": "Obsolete textbox"},
    {"op": "delete_slide", "slide": 4, "reason": "Fixed slide count requires removing the duplicate backup page"}
  ]
}
```

`shape` is a unique exact object name or numeric ID, never fuzzy text matching; prefer the stable numeric ID from `pptx_inspect.py` when names repeat. `replace_text` replaces paragraphs in only the selected text object and retains its first-run/paragraph formatting template; inline mixed-run formatting is not retained and must be reviewed. Add `fit` plus optional `box_inches` to fit immediately after replacement. Inherited geometry needs `box_inches` for fitting. `add_image` creates a real picture and media relationship, rejects duplicate object names, and supports optional `alt_text`. `add_textbox` creates a native editable text box with `box_inches`, optional `font_pt`/`bold`/`alt_text` and optional `fit` (`max_pt`/`min_pt`/`on_overflow`), rejecting duplicate names and non-finite values; it is the supported way to overlay editable text on image-only slides without flattening them. `set_notes` edits an existing notes body or creates standard notes support parts with the installed library. `remove_shape` handles top-level objects only and deliberately retains possibly shared media relationships.

### Atomic `replace_image`

`replace_image` replaces the media of one existing `p:pic` without rebuilding the slide. Required fields: `slide` (1-based), `shape` (unique ID or name of the picture) and `path` (actual readable PNG/JPEG/GIF/BMP/TIFF). Optional: `fit` (only `"contain"`, the default; any other value fails rather than stretching/cropping), `box_inches` (explicit replacement container `[left, top, width, height]`; default is the picture's original explicit xfrm container), plus free metadata `reason`, `source_ids`, `timestamp`.

Behavior: validates file existence/readability and finite positive container geometry before mutating; copies the new bytes into a new collision-free `ppt/media/imageN.<ext>` part; ensures the extension's content type (Default, or part Override if a conflicting Default exists); adds a new image relationship and updates the picture's `a:blip r:embed`; removes any stale `a:srcRect` crop so the replacement is not silently cropped; sets `p:spPr/a:xfrm` to the centered proportional contain box inside the container; and preserves the picture's shape ID, name, alt text (`descr`), notes, slide layout, and all unrelated shapes/parts. If the old relationship is no longer referenced, it is removed; the old media part is removed only when no remaining relationship references it (shared media is retained). The change record includes `shape_id`, `shape_name`, `alt_text`, `alt_text_preserved`, `old_media_part`, `old_media_sha256`, `old_pixel_size`, `old_box_emu`, `new_pixel_size`, `image_sha256`, `media_part`, `relationship`, `container_emu`, `container_source` (`original_shape` or `box_inches`), `fitted_box_emu`, `fit: "contain"`, `crop: "none"`, `removed_source_crop`, `old_media_shared`, `old_media_removed`, and relationship removal flags. Missing files, non-picture targets (text/table/chart/group), unsupported fit, non-finite/invalid geometry, missing relationship, or ambiguous/missing selectors fail transactionally with exit code 2, no output PPTX, and a failed change log.

### Atomic `delete_slide`

`delete_slide` removes one current 1-based slide at OPC level (`{"op": "delete_slide", "slide": 4, "reason": "..."}`). Operations apply in order, so after a deletion the remaining slides are renumbered for subsequent operations. It removes the slide's `p:sldId` entry and presentation relationship, cleans matching optional section/custom-show references, then computes package reachability before/after deletion and removes only parts that the deleted slide exclusively owned (slide XML/rels, notes slide/rels, charts, embedded workbooks, exclusive media, content-type overrides). Parts shared with remaining slides or reachable from presentation masters/layouts/themes are kept. It refuses to delete the last remaining slide, duplicate/out-of-range indices, and any deletion that would leave a remaining relationship targeting a removed part. The change record lists `deleted_slides`, `removed_slide_parts`, `removed_parts`, `removed_notes_parts`, `removed_media_parts`, `removed_chart_parts` and `remaining_slide_count`. Remaining slide XML, notes, charts, media, and package integrity stay intact; audit checks no orphan slide parts remain.

## Template adaptation

```bash
python scripts/pptx_engine.py adapt --source /input/resources/actual-start.pptx --template /input/resources/actual-template.pptx --plan /app/work/adapt-plan.json --output /app/work/versions/v001-adapted.pptx --template-map /app/work/template_map.json --deviations /app/work/layout_deviations.json --change-log /app/work/change_records.json --audit /app/work/template_audit.json
```

```json
{
  "default_layout": "Actual target layout name",
  "resize_geometry": true,
  "clear_slide_background": false,
  "drop_slides": [
    {"slide": 4, "reason": "Fixed slide count requires omitting the duplicate summary page"}
  ],
  "slides": [
    {
      "slide": 1,
      "placeholders": [
        {"shape": "Title 1", "placeholder": "title"},
        {"shape": "TextBox 2", "placeholder": "body:1", "clear_formatting": true}
      ],
      "images": [{"shape": "Picture 3", "box_inches": [6.5, 1.5, 5.5, 4.0], "clear_crop": false}],
      "fit_text": [{"shape": "TextBox 2", "max_pt": 20, "min_pt": 16, "on_overflow": "fail"}],
      "notes": "Optional replacement notes; omit to preserve original notes bytes."
    }
  ]
}
```

Alternatively provide `layout` in each slide entry instead of `default_layout`. Use `pptx_inspect.py` layout catalog to choose exact target layout names/zero-based indices from the actual target and exact source shape IDs/unique names for mappings. Adaptation starts from the source package, imports the selected target layout/master/theme dependency graph with collision-free part names, updates each slide's layout relationship, and adds the imported master to the presentation. It does not rebuild source slides, so charts, embedded workbooks, animations, notes, media, and unsupported source XML survive unless a selected operation changes them. Existing source masters remain as unused package resources where applicable. `resize_geometry` defaults true and scales explicit top-level boxes to target slide dimensions; whole groups are uniformly contained so nested pictures and other grouped content inherit a uniform outer transform while their child coordinate systems remain intact. Every top-level picture, including one not listed in `images`, is also uniformly contained within its scaled box so cross-aspect migration cannot stretch it. Set `resize_geometry` false when dimensions already match or independent repositioning is preferred.

`drop_slides` is optional and explicit: each entry needs a unique 1-based source `slide` and nonempty `reason`. Dropped slides are skipped during adaptation (do not also list them in `slides`), at least one slide must remain, and the same orphan-safe OPC delete used by `delete_slide` runs after kept slides are rewritten. `template_map.json` / change logs include `dropped_slides` plus `deletion` part lists, and kept slides are renumbered sequentially in `slides[].slide_number`/`source_slide_number` while `deviations` covers only final output slides. Missing reasons, dropping every slide, or conflict with `slides` fails transactionally with no output PPTX. Without explicit `drop_slides`/`delete_slide`, exact slide count is preserved. To replace picture content, run `edit` with `replace_image` on the source snapshot before `adapt` (or on the adapted snapshot); media replacement keeps the slide/layout/notes chain valid either way.

Placeholder assignment changes the selected object's `p:ph` semantics and, for non-pictures, removes explicit geometry to inherit the target placeholder. Optional `clear_formatting` removes direct size/typeface/color while retaining emphasis and content. Image `placeholder` uses actual target geometry and proportional contain; `clear_crop` defaults false so source cropping is not silently changed. `fit_text` uses geometry from a preceding assignment when available, then explicit source geometry; `box_inches` overrides both for estimation only.

The generated deviation file marks every slide `uninspected` (or `partial` for static geometry findings), never `pass`; actual rendering and visual review are still required. Change logs list changed, unchanged, added, and removed package parts plus input/output hashes. A nonzero exit leaves no selected output PPTX on validation/constraint failure; inspect the failure change log and audit. JSON plans reject duplicate keys and non-finite numbers; packages with duplicate ZIP member names are rejected. The audit also rejects duplicate numeric shape IDs even when their names differ.

## Actual export, inspection, and observed efficiency

Use `scripts/render_workflow.py export` on the selected PPTX with a fresh `--output-dir` and `--report`. It discovers LibreOffice/`soffice` (PATH or common OS install locations), invokes `pdftoppm` or falls back to installed PyMuPDF, saves process logs and elapsed times, checks PPTX/PDF/PNG counts, and hashes every result. Page counting uses installed `pdfinfo`, `pypdf`, or PyMuPDF; absence is an explicit failure. The command never marks visual quality as approved. If LibreOffice is unavailable in the runtime, render the actual PPTX/PDF with the available `office-renderer`/`pdf-render-tool` tools, place real PDF/PNG files under `/app/output`, and run `render_workflow.py verify` (add `--allow-missing-pdf` only when no PDF is genuinely obtainable and disclose it). After actually viewing all final PNGs, bind per-slide observations to current PPTX/PNG hashes and run `render_workflow.py verify --require-inspection`; stale, missing, or blank observations fail. Optional audits never block a valid deliverable; record unresolved findings honestly.

Use `scripts/run_observer.py run --log /app/work/run-log.json --stage build --context /app/work/observed-context.json --artifact /app/work/versions/v001.pptx -- python scripts/pptx_engine.py ...` when measured wall time/exit status/hashes are useful. The 900-second wall budget and supplied observed-request total (maximum 64) gate wrapped commands; model-request accounting remains platform/caller observed input via `--request-count`, never guessed. `summarize` supports `--baseline-log`, `--quality`, and `--baseline-quality`; comparisons require identical canonical context fingerprints and metric keys, and output raw current-minus-baseline deltas rather than an official score or assumed improvement direction. See `examples/README.md` for executable synthetic assets and commands. Author unit tests are maintenance-only and not required during official case execution.
