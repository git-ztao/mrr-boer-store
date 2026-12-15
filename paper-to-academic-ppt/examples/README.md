# Reusable synthetic example (not an official case or answer)

`make_synthetic.py` generates a short synthetic source, a real bitmap, a zero-slide target template, a two-slide starting deck with notes, `case.json`, `deck.json`, build/edit/adapt plans, and an observed-context record. All values are arbitrary interface fixtures; the scientific-looking statements must never be reused as evidence.

```bash
python examples/make_synthetic.py /app/work/synthetic
python scripts/contract_guard.py scaffold --case /app/work/synthetic/case.json --result /app/work/synthetic/result.partial.json
python scripts/pptx_inspect.py /app/work/synthetic/synthetic-template.pptx --json /app/work/synthetic/template-inspect.json --full
python scripts/pptx_inspect.py /app/work/synthetic/synthetic-start.pptx --json /app/work/synthetic/start-inspect.json --full
python scripts/validate_deck.py /app/work/synthetic/deck.json --assets-root /app/work/synthetic
python scripts/build_deck.py /app/work/synthetic/deck.json --template /app/work/synthetic/synthetic-template.pptx --output /app/work/synthetic/presentation.pptx --evidence /app/work/synthetic/evidence.csv --build-report /app/work/synthetic/build.json
python scripts/audit_pptx.py /app/work/synthetic/presentation.pptx --spec /app/work/synthetic/deck.json --assets-root /app/work/synthetic --report /app/work/synthetic/audit.json
```

The inspect JSON shows the real template layout `Synthetic Academic Content` (zero-based `global_index`) and the starting deck's layout, shape IDs/names, picture and native notes, so plan/edit/adapt selectors use observed names instead of guesses. Starting-deck adaptation keeps the fixed slide count by mapping every source slide to `source_slide`; if a smaller fixed count is required, list excluded slides in `dropped_source_slides` with reasons so the builder can prune them explicitly and log the removal.

For a real native export, use a new empty version directory and discovered tools:

```bash
python scripts/render_workflow.py export --pptx /app/work/synthetic/presentation.pptx --output-dir /app/work/synthetic/rendered --report /app/work/synthetic/rendered/render.json
```

If LibreOffice/soffice is unavailable, render the actual PPTX with the runtime's `office-renderer` (and `pdf-render-tool` for PDF→PNG), place the real PDF/PNG files in `/app/work/synthetic/rendered` (PNG names ending in slide numbers), and verify them with the `verify` command below. Use `--allow-missing-pdf` only when no PDF can be produced, and record that limitation.

After actually viewing every PNG, write an inspection JSON with one record per slide containing `slide_number`, `status` (`pass`, `repaired`, or `issues`), `findings`, `observer`, `observation`, `inspected_at`, `pptx_sha256`, and `png_sha256` from the render report. Then run:

```bash
python scripts/render_workflow.py verify --pptx /app/work/synthetic/presentation.pptx --pdf /app/work/synthetic/rendered/presentation.pdf --png-dir /app/work/synthetic/rendered/previews --inspection /app/work/inspection.json --require-inspection --report /app/work/synthetic/rendered/final-check.json
```

Wrap real commands with `run_observer.py run --log ... --stage ... --context /app/work/synthetic/observation-context.json -- <command>` to record wall time, exit status, and artifact hashes. `summarize` calculates deltas only for matching context fingerprints and explicit observed metric files; it does not calculate official scores. Author tests are for maintenance only and are not required during official case execution.
