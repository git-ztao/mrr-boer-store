# Stable template and format adaptation method

## 1. Three-deck evidence model

Keep three distinct inventories: source deck/content, target template, adapted output. Hash all supplied files and never overwrite them. The source establishes scientific content and original object identities; the target establishes design/inheritance rules; the output is the only delivery candidate.

Inventory OPC package parts: presentation/slide size, slides and relationships, layouts, masters, themes, notes, media, charts, embedded workbooks, fonts, and content types. Record actual part names rather than assuming `slideLayout1.xml` is the desired layout. Run `python scripts/pptx_inspect.py <source.pptx-or-template.pptx> --json <inspect.json> --full` on both decks and use its exact master/layout names + `global_index`, placeholder `idx`/types/geometry, stable shape IDs/names, and media/chart/table inventory to plan adaptation; never guess layout indices or object selectors.

For every source slide, preserve a content signature: visible scientific text, notes, figure/table identities, image relationship targets, source citations, and editable object counts. Compare it after migration. Text extraction order is not necessarily reading order, so use shape coordinates and visual inspection as well.

## 2. Real inheritance and layout mapping

Use `scripts/pptx_engine.py adapt` with the schema in `engine-schema.md` for the actual migration. It imports target dependency graphs and rewires source-slide layout relationships without rebuilding unrelated source objects. Inspect its emitted map/audit and augment them with content/evidence roles; a command does not replace rendered review. To replace figure media atomically use `edit` with `replace_image` (stable `p:pic` ID/unique name, proportional contain, preserved ID/name/alt text/notes, hashes and geometry recorded) before or after `adapt`. When a smaller fixed slide count is required, list excluded source slides in `drop_slides` with reasons (or run `edit` `delete_slide` on the adapted snapshot); deletion is OPC-level and prunes only parts exclusively owned by dropped slides, keeping shared media and remaining slides/notes intact.

A valid slide normally relates to a slide layout, which relates to a slide master, which relates to a theme. Record this chain from relationship files. Creating similarly colored text boxes does not establish inheritance.

Map placeholders by semantic type (`title`, `body`, `picture`, and others as observed) and `idx`, with geometry as a secondary clue. Placeholder inheritance can derive position, size, font, and color from layout/master; avoid unnecessary direct overrides. Multiple same-type placeholders require explicit mapping, not arbitrary document order.

Recommended `template_map.json` entry:

```json
{
  "slide_number": 1,
  "source_slide": "ppt/slides/slide1.xml",
  "target_layout": "ppt/slideLayouts/actual.xml",
  "target_master": "ppt/slideMasters/actual.xml",
  "placeholder_map": [
    {"role": "title", "target_type": "title", "target_idx": 0, "source_object": "observed ID"}
  ],
  "fallback_objects": [],
  "reason": "Observed semantic fit",
  "exceptions": []
}
```

When a placeholder is missing, use the nearest permitted layout or add a separate editable object within the target content region. Label it as a fallback, not an inherited placeholder. Do not modify the target master unless the task permits and the change is necessary; a shared change requires whole-deck re-render.

## 3. Theme, fonts, and color

Theme fonts and colors live in theme parts and may be referenced by scheme tokens. Preserve those tokens where possible. Inventory explicit typefaces and sizes too, because direct formatting can override the theme. Distinguish requested typeface from installed and rendered typeface; only font discovery/render observation can support the latter.

Use the target’s hierarchy for title, body, caption, footer, and emphasis. Do not impose a universal point-size minimum when the case/template provides one. If no minimum is stated, preserve target styles and report readability concerns rather than inventing a compliance threshold.

Check mixed Latin/CJK glyphs, math symbols, superscripts/subscripts, and bold/italic after rendering. A missing-glyph box or font substitution requires a record and repair. Maintain contrast using theme-aware colors; do not judge contrast from OOXML alone when background images or transparency are involved.

## 4. Geometry and text fit

Use slide EMU dimensions and shape transforms to identify likely out-of-bounds objects. Group transforms, rotations, decorative backgrounds, and intentional bleed complicate static analysis; treat audit findings as candidates and inspect the render.

For each content container, establish left/top/right/bottom bounds from the actual target. Align repeated titles, bodies, captions, and footers to the same layout geometry. Preserve intentional exceptions with reasons.

Resolve text overflow in this order, subject to task constraints:

1. Remove redundant non-scientific wording or use the intended placeholder/autofit behavior.
2. Rewrap and adjust internal spacing within the template hierarchy.
3. Rebalance content across existing pages or move detail to notes/backup when allowed.
4. Use a source-safe concise rewrite with evidence-linked change record.
5. Report constraint conflict if readable fit remains impossible.

Never silently delete caveats, reduce to unreadable text, set misleading “fit” flags, or certify fit from shape bounds alone. Actual fit depends on renderer, font metrics, line breaks, margins, and autofit.

## 5. Scientific figure fitting

For source width `w`, height `h`, and container width `W`, height `H`, contain scale is `min(W/w, H/h)` with one scale for both axes. Center the result. Fill scale `max(W/w, H/h)` necessarily crops and is not default for scientific figures.

Use original figures unless the task explicitly permits and supplies data for redrawing. Preserve figure identity, panel labels, axes, ticks, units, legends, annotations, and source attribution. Do not crop to improve appearance if it removes evidence. Record crop rectangles and aspect-ratio calculations.

Vector formats are preferable only when the Office renderer supports them reliably; otherwise use a sufficiently resolved faithful image and record the conversion. Do not claim vector editability after rasterization. Native charts require underlying supplied data and valid chart/workbook parts; images of charts remain images.

## 6. Batch consistency and deviations

Process every slide, including title, dividers, conclusion, and backup pages. Compare repeated properties: layout/master chain, title geometry, text hierarchy, margins, footer/page number, figure treatment, and source/caption style. Use page/object IDs for exceptions.

`layout_deviations.json` should cover every final slide, including slides with no issues. Each record includes slide number, static findings, render findings, content/evidence changes, intentional exceptions, repair, status (`pass`, `repaired`, `partial`, `uninspected`), and preview paths. An empty file or a list containing only defective slides is not whole-deck evidence.

Separate:

- **intentional adaptation**: required by target layout and explained;
- **inherited target behavior**: observed in target, not introduced by migration;
- **unresolved deviation**: remains visible or unverified;
- **scientific content change**: separately justified and source-linked.

## 7. Render comparison and release

Render source, target examples, and output when available. Use the same renderer/settings for meaningful comparisons and record observed versions/commands. When LibreOffice is unavailable, render the actual PPTX/PDF with the runtime's `office-renderer`/`pdf-render-tool` fallback and verify with `render_workflow.py verify`; optional audits never block a valid deliverable. Compare PDF/PNG page count with PPTX slides. Inspect a whole-deck contact sheet and each slide at readable scale. Image-only slides preserve their original picture; overlay native text only with explicit logging and disclose non-editable internal content.

Package hash differences are diagnostic, not a visual equivalence score. Theme part reuse should be demonstrated by actual part hashes/relationships where expected; intentional changes need logs. Output opens successfully, page counts match, and no static bounds errors still do not prove scientific or visual correctness.

Release only the selected snapshot. Save final package/media/theme/layout inventories, all per-page inspections, remaining uncertainties, and final file hashes. Re-render after every subsequent change; never attach previews from an earlier version. Author unit tests are maintenance-only and not required during official case execution.
