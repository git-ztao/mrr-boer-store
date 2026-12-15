# Minimal synthetic invocation

This is an interface example, not an official case, scientific protocol, prepared answer, or benchmark result. `source.txt` is the only evidence for `model.json`; its SHA-256 is recorded in the model.

From the installed Skill root:

```bash
python scripts/validate_model.py examples/model.json --report /app/work/example-validation.json
python scripts/build_svg.py examples/model.json --output /app/work/example-a.svg
python scripts/build_svg.py examples/model.json --output /app/work/example-b.svg
```

The two SVG files should be byte-identical. The example contains explicit geometry, port-level material flow, an operation, a measurement control, roadmap dependencies, and a legend. Inspect the actual SVG and render it with a locally available renderer before treating any output as usable.

For a real case, replace the example IR with source-derived content, save early partials under `/app/output`, render final PDF/PNG, record current hashes and attributed visual inspection in `render-log.json`, then run:

```bash
python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind diagram --require-current-export
```

The current-export option rejects stale source/preview hashes and missing inspection attribution; it still does not certify science or aesthetics.
