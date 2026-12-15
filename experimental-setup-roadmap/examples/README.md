# Minimal synthetic invocation

This is an interface example, not an official case, scientific protocol, prepared answer, or benchmark result. `source.txt` is the only evidence for `model.json`; its SHA-256 is recorded in the model.

From the installed Skill root:

```bash
python scripts/validate_model.py examples/model.json --report /app/work/example-validation.json
python scripts/build_svg.py examples/model.json --output /app/work/example-a.svg
python scripts/build_svg.py examples/model.json --output /app/work/example-b.svg
```

The two SVG files should be byte-identical. The example contains explicit geometry, port-level material flow, an operation, a measurement control, roadmap dependencies, and a legend. Inspect the actual SVG and render it with a locally available renderer before treating any output as usable.

To produce real PDF/PNG previews and a current render log from the example SVG:

```bash
python scripts/render_svg.py --svg /app/work/example-a.svg --pdf /app/work/example-a.pdf --png /app/work/example-a.png --dpi 150 --render-log /app/work/example-render-log.json --report /app/work/example-render-report.json
```

For a real case, replace the example IR with source-derived content, scaffold `/app/output/result.json` with `contract_guard.py scaffold`, save early partials under `/app/output`, render final PDF/PNG with `render_svg.py --render-log ... --report ...`, record attributed visual inspection in `render-log.json` (leave `unreviewed` if not actually inspected), then optionally run:

```bash
python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output
python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind diagram --require-current-export
```

The current-export option rejects stale source/preview hashes and missing inspection attribution; it still does not certify science or aesthetics. Optional check failures never block a usable, honestly disclosed partial result.
