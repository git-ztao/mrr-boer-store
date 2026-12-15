# Deck specification and evidence schema

`deck.json` is UTF-8 JSON. It is a planning/build interface, not the case's result contract. Source refs point to IDs or locator IDs declared in `sources`.

## Top level

```json
{
  "case_id": "exact original identifier",
  "sources": [{"id": "S1", "path": "paper.pdf", "sha256": "...", "locators": {"P1": {"page": 1, "section": "...", "excerpt": "..."}}}],
  "paper": {"title": "...", "citation": "full faithful citation", "doi": "optional", "source_refs": ["P1"]},
  "audience": {"background": "...", "needs": "..."},
  "duration_minutes": 12,
  "slide_count": 8,
  "slides": [],
  "references": [],
  "uncertainties": [],
  "changes": []
}
```

`paper.title`, `paper.citation`, audience background/needs, positive duration, and positive slide count are required. Do not invent metadata. `references` contains objects with unique `id`, `full_citation`, `source_refs`, and optional actual `doi`/`url`. At least one reference is required and the paper citation should have a corresponding entry. When validation/build receives `--assets-root` (or the builder's spec directory), every declared source path must exist and any declared SHA-256 must match the actual bytes.

## Slides

Each slide has:

- `id`, contiguous integer `number` from 1 through `slide_count`;
- `title`, `purpose`, and `claim`, where claim is `{ "text": "...", "source_refs": ["P2"] }`;
- `layout`: actual template layout name or zero-based index for new decks;
- `source_refs` for slide-level context;
- `bullets`: list of `{ "id": "...", "text": "...", "source_refs": ["P3"] }`;
- `figures`: visual evidence objects described below;
- `citations`: nonempty list of `{ "text": "short faithful citation/locator", "source_refs": ["P3"] }`;
- `notes`: `{ "text": "transition, emphasis, conditions, backup", "source_refs": ["P3"] }`;
- optional `limitations`: list of evidence-mapped text objects;
- optional `seconds` for rehearsal allocation, `body_box` and `citation_box` (`x`, `y`, `width`, `height`, nonnegative inches with positive sizes) for deterministic layout;
- `source_slide`: one-based source slide index, required for starting-deck adaptation.

One slide has one central claim. Titles and claims must be nonempty. Notes must be nonempty and are checked for exact visible-text duplication; semantic duplication still needs manual review. The sum of supplied `seconds` should fit duration; validator warns when it exceeds.

## Figures, tables, equations, and schematics

Each item in `figures` has:

- unique `id`, real `asset_path`, and `kind`: `experimental_data`, `observational_data`, `table`, `equation`, `schematic`, `prior_work`, or `other`;
- `label`: original figure/table/equation identifier and panel where applicable;
- `paper_locator`: a declared locator ID, also included in `source_refs`;
- `source_refs`, `caption`, `attribution`;
- numeric `x`, `y`, `width`, `height` in inches for builder placement;
- optional `crop` and `transformation` records.

Do not label a schematic or prior-work asset as paper-owned data. `caption` and `attribution` should make this distinction visible where needed. A missing asset blocks a complete build; no placeholder rectangle should masquerade as the source figure. Image equations remain image assets and their limited native editability must be disclosed.

## Uncertainty and changes

Uncertainty records have `id`, `kind`, `description`, `impact`, optional `affected_ids` and `source_refs`. Change records have `id`, `target_id`, `before`, `after`, `reason`, `source_refs`, and `kind` (`claim`, `evidence`, `citation`, `figure`, `notes`, `layout`, `template`, `export`, or `repair`). Adaptation records should include source slide/object identity in `target_id` or a dedicated metadata field.

## Builder behavior and evidence CSV

For new decks, `build_deck.py` adds slides using the selected actual layout. A template with existing sample slides is rejected by default; after inspecting them, pass `--remove-template-slides --template-slide-reason "<actual reason>"` to remove them explicitly (logged in the build report), or use `--starting-deck` only when the task truly requests adaptation. For adaptation, every output slide maps one-to-one to an existing source slide, slide count must match, and the builder does not reorder/delete source slides. Mapping records may be authored in a different order, but the build report and evidence CSV use physical output slide positions and preserve `plan_slide` to make that distinction auditable. Full-bleed decorative backgrounds and image-only starting-slide canvases are treated as non-obstacles so native editable title/body/citation text can be layered over them without discarding the original picture.

The builder places claim and bullets in a native body text frame, figures as native picture shapes, citations in a small native text box, and notes in native notes. It preserves other starting-deck objects where possible. Figure boxes are aspect-preserving before any declared crop; captions receive deterministic fitted height and alternative text. The builder routes the body around visual columns, disables automatic font shrinking, sets explicit fitted sizes, and fails on unreadable overflow, body/citation overlap, out-of-slide geometry, or object collisions. `citation_box` resolves footer/citation conflicts without covering objects. Repeated adaptation replaces only its own managed figure/caption/citation objects. It writes a CSV with slide/element/source locator rows for claims, bullets, figures, citations, limitations, and notes.

## Beyond automated checks

The validator cannot establish that a citation is real beyond supplied evidence, that a figure supports a claim, that wording preserves nuance, that timing is realistic, or that a layout is visually sound. The PPTX audit cannot certify scientific correctness. Manually verify source context, paper ownership, units, figure kind, reference metadata, notes quality, audience fit, and every rendered slide.
