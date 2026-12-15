# Reusable synthetic example (not an official case or answer)

`make_synthetic.py` generates a synthetic source, real bitmap, zero-slide target template, two-slide starting deck with notes, and interface plans. All values are arbitrary fixtures, not scientific evidence.

```bash
python examples/make_synthetic.py /app/work/synthetic
python scripts/pptx_engine.py adapt --source /app/work/synthetic/synthetic-start.pptx --template /app/work/synthetic/synthetic-template.pptx --plan /app/work/synthetic/adapt-plan.json --output /app/work/synthetic/adapted.pptx --template-map /app/work/synthetic/template-map.json --deviations /app/work/synthetic/layout-deviations.json --change-log /app/work/synthetic/adapt-changes.json --audit /app/work/synthetic/adapt-audit.json --require-notes
python scripts/specialized_check.py /app/work/synthetic/layout-deviations.json --slide-count 2
```

The example exercises actual target layout/master/theme inheritance, exact placeholder assignment, bounded text fitting, native notes preservation, and per-page uninspected deviations. It is not a formal-case result.

Export the selected PPTX itself to a fresh version directory:

```bash
python scripts/render_workflow.py export --pptx /app/work/synthetic/adapted.pptx --output-dir /app/work/synthetic/rendered --report /app/work/synthetic/rendered/render.json
```

After actually viewing every PNG, create an inspection JSON with one record per slide: `slide_number`, `status` (`pass`, `repaired`, or `issues`), `findings`, `observer`, `observation`, `inspected_at`, and the current `pptx_sha256`/`png_sha256` from the report. Verify with:

```bash
python scripts/render_workflow.py verify --pptx /app/work/synthetic/adapted.pptx --pdf /app/work/synthetic/rendered/adapted.pdf --png-dir /app/work/synthetic/rendered/previews --inspection /app/work/inspection.json --require-inspection --report /app/work/synthetic/rendered/final-check.json
```

`run_observer.py run --log ... --stage ... --context /app/work/synthetic/observation-context.json -- <command>` measures real steps and artifact hashes. `summarize` reports only observed deltas for matching contexts and explicit numeric metric files; no score or baseline gain is inferred.
