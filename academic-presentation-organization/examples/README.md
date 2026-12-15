# Minimal synthetic narrative-to-deck invocation

This example is not an official case, scientific presentation, prepared answer, or benchmark result. It uses two synthetic pages totaling 120 seconds, one tiny synthetic bitmap, embedded notes, actual built-in slide layouts, and a bounded Q&A record.

From the installed Skill root, prepare runtime inputs without changing the packaged fixtures:

```bash
mkdir -p /app/work/example /app/output
cp examples/narrative_plan.json examples/qa_map.json /app/work/example/
python -c "import base64,pathlib; pathlib.Path('/app/work/example/synthetic-image.png').write_bytes(base64.b64decode(pathlib.Path('examples/synthetic-image.png.b64').read_text()))"
python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json
python scripts/specialized_check.py /app/work/example/narrative_plan.json --slides 2 --seconds 120 --qa /app/work/example/qa_map.json
python scripts/export_sidecars.py --plan /app/work/example/narrative_plan.json --out-dir /app/output
python scripts/deck_engine.py build --plan /app/work/example/narrative_plan.json --output /app/output/presentation.pptx --change-log /app/output/deck-build.json --audit /app/output/pptx-audit.json --require-notes
python scripts/pptx_audit.py /app/output/presentation.pptx --json /app/output/final-pptx-audit.json --require-notes --strict-geometry
python scripts/pptx_inspect.py /app/output/presentation.pptx --json /app/work/example/deck-inventory.json --full
```

The builder requires the locally available `python-pptx` and Pillow (tested here with python-pptx 1.0.2); do not install them during a case. `export_sidecars.py` also writes `evidence_map.json`, `timing_summary.json`, and `sidecar-report.json`; it resolves `qa_path` from the plan, cross-checks question IDs against pages, and refuses to overwrite the supplied Q&A input. To use a supplied template, first run `pptx_inspect.py` on that template, then set top-level `template` to its actual path and select a layout by its exact unique name or zero-based index from `layout_catalog`. `pptx_inspect.py` also reports real per-slide shape IDs/names, picture pixel sizes, placeholders and notes presence for a starting deck.

For source-preserving starting-deck work, inspect first, then use `deck_engine.py edit` or `adapt` instead of rebuilding. To exercise an atomic picture-media replacement on a copy of the built example without touching `/app/output/presentation.pptx`:

```bash
cp /app/output/presentation.pptx /app/work/example/starting.pptx
python scripts/deck_engine.py edit --source /app/work/example/starting.pptx --operations examples/edit-operations.json --output /app/work/example/edited.pptx --change-log /app/work/example/edit-log.json --audit /app/work/example/edit-audit.json --require-notes
python scripts/pptx_inspect.py /app/work/example/edited.pptx --json /app/work/example/edited-inventory.json --full
```

`examples/edit-operations.json` replaces the example picture named `Synthetic source image` with `/app/work/example/synthetic-image.png`, using proportional `contain` inside the original box, and enforces `target_slide_count: 2`. Its change log records old/new media hashes, geometry, preserved shape ID/name/alt-text and audit status. To enforce another fixed slide count, add sequential `delete_slide` operations and the exact `target_slide_count`; edit fails without saving when the final count differs. See `references/runtime-and-output.md` for the operation schema and limitations.

Render and audit only with tools actually present:

```bash
python scripts/render_audit.py render /app/output/presentation.pptx --output-dir /app/output --work-dir /app/work/render --log /app/output/render-log.json --inspection-template /app/work/inspection.json
```

Inspect every generated PNG. In the inspection JSON, record the actual reviewer, `reviewed` status, current PNG hashes, and any defects. Then run:

```bash
python scripts/render_audit.py check --log /app/output/render-log.json --inspection /app/work/inspection.json
```

If LibreOffice or `pdftoppm` is unavailable, the renderer writes an honest failure log; retain the PPTX/plan and mark the case partial rather than simulating previews or inspection. Complete the original `result.json` with `contract_guard.py` and actual artifact hashes, then optionally validate:

```bash
python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output
```

Author unit tests (`python -m unittest discover -s tests -v`) are maintenance checks only and are not required during official case execution; optional checks never block delivery of a usable deck.
