# Stable editing method

## 1. Evidence ledger and atomic claims

Treat the source material as the only scientific authority. Create a source inventory before drafting:

```json
{
  "source_id": "S1",
  "path": "actual/input/path.pdf",
  "sha256": "observed hex digest",
  "kind": "paper|table|image|starting_deck|other",
  "extraction": "observed tool and version"
}
```

Split paragraphs into atomic claims. An atomic claim contains one assertion and its qualifiers, population/system, conditions, numerical values, units, and uncertainty. Map each to a locator that another reviewer can find: PDF page plus section/paragraph, table/figure number and panel, or data-table sheet/row/column. Use 1-based printed/PDF page numbers and state which convention is used when they differ.

A page mapping is insufficient when a page contains several unrelated results. Link each visible claim and each inserted visual to its own evidence IDs. Keep a short verbatim excerpt for verification, but write concise slide prose. Translation and compression may change wording, never polarity, causality, certainty, sample scope, or significant digits.

Claim status vocabulary:

- `directly_stated`: source expresses the claim explicitly.
- `faithfully_paraphrased`: wording changes but meaning and qualifiers do not.
- `computed_from_supplied_data`: formula, exact inputs, units, and code are recorded.
- `uncertain`: extraction or interpretation is unresolved; keep it off the main claim or visibly qualify it.

Do not turn association into causation, an intermediate outcome into a clinical/practical conclusion, or a reported result into a general law. Preserve negative and null results when they constrain the main conclusion.

## 2. Page architecture

Use the case’s required sequence if supplied. Otherwise build a research narrative rather than mirroring the paper’s section order:

1. Context and specific gap.
2. Research question/objective and contribution.
3. Method or experimental/design logic at the minimum depth needed to interpret evidence.
4. Results ordered by the argument, with one principal result per page where feasible.
5. Limitations, alternative explanations, and scope.
6. Conclusion whose strength does not exceed the evidence.

A page plan entry should contain `page_id`, `role`, `single_claim`, `evidence_ids`, `visual_source_ids`, `visible_text`, `notes_goal`, and `seconds`. The title should usually state the supported takeaway, not merely “Results.” Keep background only where it changes interpretation of the question or method.

## 3. Controlled content edits

Classify each instruction before modifying objects:

| Operation | Required preservation | Typical layout response |
|---|---|---|
| Compress | Claim, qualifiers, numbers, citations | Fewer words; do not delete caveat solely for space |
| Expand | Existing claim scope | Add only source-backed detail or move detail to notes |
| Change audience | Scientific facts and symbols | Adjust explanation depth and sequence, record rationale |
| Translate | Terms, notation, figure references | Use a term glossary; verify mixed-script fonts |
| Insert figure/table | Original identity, caption, units | Reserve visual container and source line |
| Reorder | Cross-references and narrative transitions | Renumber internal page references only, not original figure IDs |
| Style repair | Content and master/theme | Change target objects, not global theme by default |

Maintain a term/symbol table from the source. After editing, compare every numeric token and citation/figure reference against its evidence entry. A diff showing only changed text is not enough: check the rendered object position and dependent captions/references.

## 4. Figure and table policy

Prefer the original graphic for faithful citation. Extract it from the supplied PDF/deck at sufficient resolution, or render the exact page region. Record the extraction method and crop rectangle in page coordinates. Crop whitespace only when axes, legends, annotations, and labels remain intact.

A redraw is a transformation requiring traceability. It is permissible only with actual supplied data and task permission. Save raw input hashes, plotting script, environment details, and output. Compare axes, units, ordering, error bars, and annotations with the source. If the only source is a bitmap, digitization is an approximation: do not do it silently, and do not present estimates as source values.

Use native editable tables for small supplied tables. For large tables, select only rows/columns relevant to the claim and label the selection; retain the full source locator. Never generate a plausible-looking placeholder chart.

## 5. Editable OOXML practice

Use the JSON-driven `scripts/pptx_engine.py build` or `edit` command documented in `engine-schema.md` for actual slide objects. Run `python scripts/pptx_inspect.py <actual-start.pptx> --json <start-inspect.json> --full` first and copy exact layout names/indices, placeholder `idx`/types/geometry, and stable shape IDs/unique names into plans; do not guess selectors. Its local editor retains unmodified package-member bytes and logs the exact changes; its text-fit result remains an estimate pending rendered inspection. `replace_image` swaps one `p:pic`'s embedded media atomically (preserving shape ID/name/alt text/notes, proportional contain, old/new hashes and geometry, shared media retained); `delete_slide` removes one explicitly justified slide at OPC level and prunes only parts it exclusively owned. Both refuse unsafe/ambiguous inputs without writing an output.

A `.pptx` is an OPC ZIP package. Before editing, inventory `ppt/presentation.xml`, slide relationships, `slideLayouts`, `slideMasters`, `theme`, notes, media, and content types. Add slides through an actual target layout. A visually similar rectangle with a text box does not establish placeholder or layout inheritance.

When using a high-level library, verify that saving has not dropped notes, unsupported shapes, embedded workbooks, animations, or custom XML. If it does, use direct package editing or another available tool. Preserve relationship IDs unless updating all references, and keep content-type overrides/defaults consistent.

Editable means the delivered text, shapes, tables, and images remain separate addressable objects. An original figure may remain an image; do not claim its internal marks are editable. A chart described as editable must have real chart parts and its supplied data workbook or equivalent data relationship.

## 6. Versioning and local diffs

Use immutable snapshots: `v000-input`, then `v001`, `v002`, and so on. Each change record contains the requested operation, affected slide/object IDs, evidence IDs, before/after text or geometry, reason, snapshot paths/hashes, and checks. Never overwrite the only good copy.

For a page diff, compare:

- visible text and notes;
- object type, position, size, rotation, and z-order;
- image/chart relationship targets and crop settings;
- source/caption/reference links;
- layout/master/theme inheritance;
- before/after rendered PNGs.

Classify differences as intended, necessary propagation, or unintended. Resolve unintended changes before selecting the delivery version. Record rollback if used.

## 7. Render inspection

Render the selected PPTX itself, not a parallel mockup. Produce a PDF and one PNG per slide using LibreOffice/soffice + pdftoppm when available, or the runtime's `office-renderer`/`pdf-render-tool` fallback on the actual PPTX/PDF; verify real files with `render_workflow.py verify`. Review the entire deck as contact sheets for consistency and each slide at readable scale for local defects. Check title/body/footer boundaries, line breaks, glyph coverage, font substitution, contrast, overlaps, crop, aspect ratio, figure legibility, and slide order.

Image-only slides or equations keep the original picture; disclose that internal content is not natively editable and use `add_textbox`/`set_notes` for native overlays. Treat static audits as optional aids; they never block a valid deliverable. Fixed slide count and time take precedence over extra content.

OOXML bounds checks cannot detect all text overflow because font metrics, autofit, line breaking, and renderer behavior vary. Conversely, an element extending beyond slide bounds may be an intentional background. Treat static findings as leads, then decide from rendered evidence and record intentional exceptions.

When a defect appears, change one controlled factor, snapshot, re-render, and compare. If a font is unavailable, record requested and observed fonts. Do not assert visual parity solely because page counts match or a renderer returned zero. Author unit tests (`python -m unittest discover -s tests`) are maintenance-only and not required during official case execution.
