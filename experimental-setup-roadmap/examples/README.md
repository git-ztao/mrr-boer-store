# Minimal synthetic invocation

This is an interface example, not an official case, scientific protocol, prepared answer, or benchmark result. `source.txt` is the only evidence for `model.json`; its SHA-256 is recorded in the model.

From the installed Skill root:

```bash
python scripts/validate_model.py examples/model.json --report /app/work/example-validation.json
python scripts/build_svg.py examples/model.json --output /app/work/example-a.svg
python scripts/build_svg.py examples/model.json --output /app/work/example-b.svg
```

The two SVG files should be byte-identical. The example contains explicit geometry, port-level material flow, an operation, a measurement control, roadmap dependencies, and a legend. Inspect the actual SVG and render it with a locally available renderer before treating any output as usable.

To exercise the real SVG inventory/derived-ID/edit path without changing the example source SVG:

```bash
python scripts/svg_inspect.py --source /app/work/example-a.svg --report /app/work/example-inventory.json --output-with-ids /app/work/example-with-ids.svg
python scripts/edit_svg.py --source /app/work/example-with-ids.svg --operations examples/edit-operations.json --output /app/work/example-edited.svg --report /app/work/example-edit-report.json
```

`svg_inspect.py` reports actual text/shape/group IDs and adds deterministic IDs to the derived copy (`sci-text-0003` is the example pump label). `edit-operations.json` changes that label with `source_refs: ["L1"]`, adjusts one rectangle's stroke width, and confirms the root viewBox. `edit_svg.py` keeps the original and derived-copy hashes in its report, preserves all existing IDs and unrelated bytes, and refuses duplicate/overlapping/unknown targets. Omit `--output-with-ids` for a real source whose targets already have stable IDs; keep the original and derived copy when IDs had to be added.

To produce real PDF/PNG previews and a current render log from the edited or original example SVG:

```bash
python scripts/render_svg.py --svg /app/work/example-edited.svg --pdf /app/work/example-edited.pdf --png /app/work/example-edited.png --dpi 150 --render-log /app/work/example-render-log.json --report /app/work/example-render-report.json
```

For a real case, replace the example IR with source-derived content, scaffold `/app/output/result.json` with `contract_guard.py scaffold`, save early partials under `/app/output`, render final PDF/PNG with `render_svg.py --render-log ... --report ...`, record attributed visual inspection in `render-log.json` (leave `unreviewed` if not actually inspected), then optionally run:

```bash
python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output
python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind diagram --require-current-export
```

The current-export option rejects stale source/preview hashes and missing inspection attribution; it still does not certify science or aesthetics. Optional check failures never block a usable, honestly disclosed partial result.
