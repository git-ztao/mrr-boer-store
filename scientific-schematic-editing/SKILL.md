---
name: scientific-schematic-editing
description: Create or edit source-bound scientific process, structural, conceptual, and relationship schematics from supplied papers, notes, tables, or editable artwork. Use for 科研示意图、实验流程、结构层级、概念关系、SVG 图稿修改、实体关系溯源和期刊导出检查; not for statistical analysis, data-chart method selection, posters, artistic illustration, or manuscript writing.
---

# Scientific schematic editing

Build a checkable chain **actual source → entity/relationship ledger → editable SVG → real PDF/PNG exports**. Scientific fidelity and traceability take priority over decoration.

## Trigger boundary

Trigger for a requested experiment workflow, apparatus/structure diagram, concept map, mechanism/flow schematic, or a source-preserving edit to one. A nearby **non-trigger** is choosing a statistical test, recalculating significance, designing an experiment, writing a literature review, or beautifying a poster; use another skill for those. A chart whose primary purpose is numerical data encoding belongs in the data-chart skill.

## Runtime contract (mandatory)

1. Read the actual `/input/case.json`, `/input/task.md`, every supplied material/artifact, and `environment/resources.yaml` when present. Do not infer scientific content from filenames, domain labels, this skill, or challenge examples. The source files are truth.
2. Read `case.json.output_contract` before producing results. Create `/app/work` and `/app/output`. Copy `case_id` exactly and preserve **every original output_contract field with its expected type** in `/app/output/result.json`; never replace the contract with a fixed personal schema.
3. Save an honest partial `result.json` and the evidence ledger as soon as the contract and inputs are understood. Update them atomically as artifacts improve. Use `complete`, `partial`, or `failed` truthfully; distinguish missing material, ambiguous science, unsupported software, and export failure.
4. Final results belong in `/app/output`; intermediate extraction, specifications, and render logs belong in `/app/work`. Include sources and locators, uncertainty, change records, tool/runtime facts actually observed, and export checks. Do not invent data, software state, human confirmation, scores, or benchmark results.
5. Deliver real editable SVG plus genuinely rendered PDF and PNG previews, even if other formats are requested as additions. Never rename one format into another. Keep all runtime artifacts even if later JSON validation fails.

The installed skill root is normally `/skills/weekly-skill`; resolve resources relative to the actual skill root rather than an author machine. Detailed rules are in [references/method.md](references/method.md).

## Inputs and dependencies

- Required: actual case/task files and their referenced source material; requested edit/export constraints.
- Optional: existing SVG/PPTX/draw.io artwork, tables, PDFs, target journal/template settings.
- The two scripts use Python 3.9+ standard library only. SVG construction needs no third-party package.
- PDF/PNG rendering and font inspection require an actually available renderer listed by the environment, such as CairoSVG, Inkscape, or an Office renderer. Discover versions and fonts at runtime; do not claim they exist without checking. Do not install globally or fetch credentials.

## Procedure

1. **Inventory and fingerprint.** Record each source path, bytes, SHA-256, available version, and parser/tool version. Extract PDF text/layout from the actual PDF; use OCR only when necessary and flag it. Keep page/figure/table/row/cell locators.
2. **Preserve an edit.** For existing editable art, copy it to `/app/work`, change only requested objects, and retain unrelated IDs, labels, geometry, groups, and style. Record before/after values. Do not redraw an entire figure merely because a label edit was requested. A PDF/PNG alone is not an editable source; disclose reconstruction limits.
3. **Make the evidence ledger.** List every scientific entity, attribute, value/unit, relation, group boundary, visual encoding, and required annotation. Each item gets a stable ID and source locator. Separate explicit facts, calculations allowed by the task, layout decisions, and unresolved interpretations. No unsupported gene names, concentrations, times, units, or causal links.
4. **Choose graphic semantics.** Use containers for containment, separate siblings for parallel items, directed connectors for direction/causation/sequence, and distinct endpoints for inhibition or uncertainty. Do not turn inclusion into a flow arrow or an ambiguous noun list into a network. Preserve relative scale only when supported; otherwise label diagrams “not to scale.”
5. **Build deterministically.** Create a JSON specification and run `scripts/build_schematic.py`, or edit existing SVG directly with stable IDs. The builder emits editable text/shapes, named groups, source-evidence attributes, and embedded provenance. Inspect its warnings. Data-driven labels or legends must map exactly to their source categories and values.
6. **Render and inspect.** Export PDF and PNG using requested dimensions, DPI, color settings, and fonts. Inspect the rendered previews for clipping, overlap, accidental crossings, wrong endpoints, tiny text, missing glyphs, and legend mismatch. Fix the source and rerender; never patch only the preview.
7. **Finalize provenance.** Record source version, spec/artwork hashes, every manual/scientific/style/export change, renderer command/version, font availability/embedding observations, dimensions/DPI/color checks, unresolved uncertainties, and any required human confirmation.

## Output set

Use contract-required names first. Unless the case says otherwise, provide:

- `schematic.svg`: layered, editable source with selectable text and stable object IDs;
- `schematic.pdf` and `schematic.png`: real renders from that exact source;
- `schematic-spec.json`: deterministic rebuild input when the builder is used;
- `provenance.json`: sources, element/relationship locators, mappings, versions, changes, and checks;
- `validation.json`: actual automated check report;
- `result.json`: exact case contract fields, `case_id`, main artifact paths, honest status, sources, uncertainty, and change records.

## Failure handling

- **Missing source:** produce the partial ledger/contract shell, identify exactly what is absent, and do not fill from memory.
- **Conflicting sources:** retain both locators and versions; follow explicit case precedence, otherwise mark the affected objects unresolved instead of silently choosing.
- **Ambiguous relation/direction:** use a labeled unknown/ambiguous connector only if useful, otherwise omit it; state the decision and uncertainty.
- **Missing font or renderer:** keep the valid editable source, report the unavailable capability, use an environment-approved fallback without pretending font equivalence, and mark missing exports as failed checks.
- **Crowding/contradictory constraints:** preserve science first, then use panels or callouts; disclose any unmet size/font constraint. Never solve crowding by deleting required evidence.

## Self-check

Run the standard-library validator on the final delivery:

```bash
python "$SKILL_ROOT/scripts/validate_delivery.py" \
  --case /input/case.json --result /app/output/result.json \
  --svg /app/output/schematic.svg --pdf /app/output/schematic.pdf \
  --png /app/output/schematic.png --provenance /app/output/provenance.json \
  --report /app/output/validation.json
```

Run `python -m unittest discover -s tests -v` from the installed skill root for synthetic builder success/failure tests. Then independently compare every object and connector with the ledger, view both previews, verify a label remains editable, and confirm that unchanged source objects survived an edit. An export pass alone is not scientific validation.

## Minimal invocation — illustrative only, not a formal result

```bash
SKILL_ROOT=/skills/weekly-skill
python "$SKILL_ROOT/scripts/build_schematic.py" \
  --spec /app/work/schematic-spec.json --output /app/output/schematic.svg
```

Here `schematic-spec.json` must be derived from the current case and contain real source IDs. The command illustrates only the interface; it is not a prepared answer or an official test output.

## Limitations

The builder supports common rectilinear/radial schematic primitives, not arbitrary illustration, automatic scientific interpretation, semantic verification, or guaranteed journal compliance. Straight/polyline routing and text wrapping may need manual SVG adjustment. Automated checks cannot establish that an extracted relation is scientifically correct; visual and source review remain necessary.
