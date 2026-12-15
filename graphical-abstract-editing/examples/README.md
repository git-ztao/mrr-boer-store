# Minimal synthetic create/edit invocation

These files exercise only the interface. They are not an official case, research finding, prepared answer, or benchmark output. `source.txt`, `source-data.csv`, and `asset.svg` are deliberately synthetic and hashed in `abstract.json`.

From the installed Skill root:

```bash
python scripts/validate_abstract.py examples/abstract.json --report /app/work/example-validation.json
python scripts/build_svg.py examples/abstract.json --embed-assets --output /app/work/example.svg
python scripts/svg_inspect.py --source /app/work/example.svg --report /app/work/example-inventory.json
python scripts/edit_svg.py --source /app/work/example.svg --operations examples/edit-operations.json --output /app/work/example-edited.svg --change-log /app/work/example-edit-log.json
```

The builder fits CJK/long-token text, routes around unrelated entities, embeds the verified vector asset, and uses the same legend entry for the entity mark and legend swatch. `svg_inspect.py` records the real text/shape/group IDs before editing; for an input SVG whose targets lack IDs, create an explicit derived copy with `--output-with-ids /app/work/source-with-ids.svg`, use its `derived_copy.assigned_ids`, and pass that copy to `edit_svg.py --source`. The original is never overwritten; keep both hashes. The editor retains existing SVG/tspan IDs and editable text, reflows the changed label, and refuses unknown IDs or unreadable overflow. Quantitative length/area/position charts require explicit source-data-driven artwork; the generic entity style link is limited to color/shape/line/brightness.

For an actual source-data result chart panel, the bundled adapter can create an editable SVG plus source mapping before embedding:

```bash
python scripts/matplotlib_chart.py \
  --data examples/source-data.csv --spec examples/chart-spec.json \
  --svg /app/work/result-chart.svg --pdf /app/work/result-chart.pdf \
  --png /app/work/result-chart.png --mapping /app/work/result-chart-mapping.json
```

Then add `/app/work/result-chart.svg` to `abstract.json` as a `vector` asset inside the result panel, set `source_refs` to the data locator, and include `data_mapping` with the actual `data_path`, `data_sha256`, `mapping_path`, `chart_type`, and `used_source_rows`. `build_svg.py --embed-assets` inlines the chart and records its data provenance attributes. The CSV, chart spec, and mapping are synthetic interface fixtures only; never label a chart as evidence without source rows and units.

To produce real PDF/PNG previews and a current render log from the edited example SVG:

```bash
python scripts/render_svg.py --svg /app/work/example-edited.svg --pdf /app/work/example-edited.pdf --png /app/work/example-edited.png --dpi 150 --render-log /app/work/example-render-log.json --report /app/work/example-render-report.json
```

For a real case, use the actual sources and requested native edit workflow, scaffold `/app/output/result.json` with `contract_guard.py scaffold`, render final PDF/PNG with `render_svg.py --render-log ... --report ...`, and record current source/export hashes plus attributed visual inspection in `render-log.json` (leave `unreviewed` if not actually inspected). Finish with optional supporting checks:

```bash
python scripts/contract_guard.py validate --case /input/case.json --result /app/output/result.json --output-root /app/output
python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind diagram --require-current-export
```

A passing technical check never certifies scientific faithfulness or visual quality. Optional check failures never block a usable, honestly disclosed partial result.
