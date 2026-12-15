# Minimal synthetic narrative-to-deck invocation

This example is not an official case, scientific presentation, prepared answer, or benchmark result. It uses two synthetic pages totaling 120 seconds, one tiny synthetic bitmap, embedded notes, actual built-in slide layouts, and a bounded Q&A record.

From the installed Skill root, prepare runtime inputs without changing the packaged fixtures:

```bash
mkdir -p /app/work/example /app/output
cp examples/narrative_plan.json examples/qa_map.json /app/work/example/
python -c "import base64,pathlib; pathlib.Path('/app/work/example/synthetic-image.png').write_bytes(base64.b64decode(pathlib.Path('examples/synthetic-image.png.b64').read_text()))"
python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json
python scripts/specialized_check.py /app/work/example/narrative_plan.json --slides 2 --seconds 120 --qa /app/work/example/qa_map.json
python scripts/deck_engine.py build --plan /app/work/example/narrative_plan.json --output /app/output/presentation.pptx --change-log /app/output/deck-build.json --audit /app/output/pptx-audit.json --require-notes
python scripts/pptx_audit.py /app/output/presentation.pptx --json /app/output/final-pptx-audit.json --require-notes --strict-geometry
```

The builder requires the locally available `python-pptx` and Pillow (tested here with python-pptx 1.0.2); do not install them during a case. To use a supplied template, set top-level `template` to its actual path and select its exact layout name or zero-based index. For source-preserving starting-deck work, use `deck_engine.py edit` or `adapt` instead of rebuilding; see `references/runtime-and-output.md`.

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
