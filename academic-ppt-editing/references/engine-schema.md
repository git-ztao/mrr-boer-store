# Executable PPTX engine

`scripts/pptx_engine.py` is a local, deterministic command-line implementation. It writes a new output and refuses to overwrite an existing one. It requires Python 3.10+ and an actually available compatible `python-pptx` with Pillow; the synthetic tests used `python-pptx` 1.0.2. Discover and record runtime versions rather than assuming them. `edit` and `adapt` use direct OPC/OOXML edits; unmodified package members retain their original bytes. `build` uses python-pptx and actual slide layouts. Every command writes a change log and structural audit. ZIP member order and timestamps are normalized for repeatable binary output.

The tool does not read papers, infer scientific claims, render slides, or verify font availability. Its text fitter is a conservative character-weight estimate, not glyph-metric or renderer certification. Use the normal evidence, rendering, and contract workflow around it.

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
      "body_fit": {"max_pt": 20, "min_pt": 16, "on_overflow": "fail"},
      "images": [{"path": "/app/work/actual-figure.png", "placeholder": "body:1"}],
      "notes": "Actual delivery notes and caveat.",
      "evidence_ids": ["c01"]
    }
  ],
  "min_font_pt": 16,
  "on_overflow": "fail",
  "allow_fallback": true
}
```

Do not use a body placeholder and an image in that same placeholder in one plan: allocate distinct containers or use `box_inches`. Layout integer selectors are zero-based; names must match exactly and uniquely. `title` maps to title/center-title, `body` to body/object, and `picture`/`pic` to picture placeholders. A picture placed by placeholder uses that placeholder's geometry but is a separate editable picture object, and the empty placeholder is removed and logged. `box_inches` is `[left, top, width, height]`. Only proportional `contain` is supported; source bitmap data are unchanged and no crop is introduced. Missing title/body placeholders produce logged editable-textbox fallbacks when `allow_fallback` is true; set it false to fail instead. If `min_pt` is omitted it equals `max_pt`, so the fitter does not invent a smaller readability threshold; with no explicit fit controls and a passing estimate, inherited template font sizing is left intact.

## Local edit

```bash
python scripts/pptx_engine.py edit --source /input/resources/actual-start.pptx --operations /app/work/edits.json --output /app/work/versions/v002.pptx --change-log /app/work/change_records.json --audit /app/work/pptx_audit.json
```

```json
{
  "operations": [
    {"op": "replace_text", "slide": 1, "shape": "Title 1", "text": "Exact revised title"},
    {"op": "fit_text", "slide": 1, "shape": "Content Placeholder 2", "max_pt": 20, "min_pt": 16, "on_overflow": "fail"},
    {"op": "add_image", "slide": 1, "path": "/app/work/actual-figure.png", "box_inches": [6.5, 1.5, 5.5, 4.0], "name": "Figure 1"},
    {"op": "set_notes", "slide": 1, "text": "Actual speaker notes."},
    {"op": "move_shape", "slide": 2, "shape": "Picture 3", "box_inches": [1, 1.5, 5, 3]},
    {"op": "remove_shape", "slide": 2, "shape": "Obsolete textbox"}
  ]
}
```

`shape` is a unique exact object name or numeric ID, never fuzzy text matching. `replace_text` replaces paragraphs in only the selected text object and retains its first-run/paragraph formatting template; inline mixed-run formatting is not retained and must be reviewed. Add `fit` plus optional `box_inches` to fit immediately after replacement. Inherited geometry needs `box_inches` for fitting. `add_image` creates a real picture and media relationship. `set_notes` edits an existing notes body or creates standard notes support parts with the installed library. `remove_shape` handles top-level objects only and deliberately retains possibly shared media relationships.

## Template adaptation

```bash
python scripts/pptx_engine.py adapt --source /input/resources/actual-start.pptx --template /input/resources/actual-template.pptx --plan /app/work/adapt-plan.json --output /app/work/versions/v001-adapted.pptx --template-map /app/work/template_map.json --deviations /app/work/layout_deviations.json --change-log /app/work/change_records.json --audit /app/work/template_audit.json
```

```json
{
  "default_layout": "Actual target layout name",
  "resize_geometry": true,
  "clear_slide_background": false,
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

Alternatively provide `layout` in each slide entry instead of `default_layout`. Adaptation starts from the source package, imports the selected target layout/master/theme dependency graph with collision-free part names, updates each slide's layout relationship, and adds the imported master to the presentation. It does not rebuild source slides, so charts, embedded workbooks, animations, notes, media, and unsupported source XML survive unless a selected operation changes them. Existing source masters remain as unused package resources where applicable. `resize_geometry` defaults true and scales explicit top-level boxes to target slide dimensions; group children stay intact under the scaled outer transform. Set it false when dimensions already match or independent repositioning is preferred.

Placeholder assignment changes the selected object's `p:ph` semantics and, for non-pictures, removes explicit geometry to inherit the target placeholder. Optional `clear_formatting` removes direct size/typeface/color while retaining emphasis and content. Image `placeholder` uses actual target geometry and proportional contain; `clear_crop` defaults false so source cropping is not silently changed. `fit_text` uses geometry from a preceding assignment when available, then explicit source geometry; `box_inches` overrides both for estimation only.

The generated deviation file marks every slide `uninspected` (or `partial` for static geometry findings), never `pass`; actual rendering and visual review are still required. Change logs list changed, unchanged, added, and removed package parts plus input/output hashes. A nonzero exit leaves no selected output PPTX on validation/constraint failure; inspect the failure change log and audit.
