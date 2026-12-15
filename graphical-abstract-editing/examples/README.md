# Minimal synthetic create/edit invocation

These files exercise only the interface. They are not an official case, research finding, prepared answer, or benchmark output. `source.txt`, `source-data.csv`, and `asset.svg` are deliberately synthetic and hashed in `abstract.json`.

From the installed Skill root:

```bash
python scripts/validate_abstract.py examples/abstract.json --report /app/work/example-validation.json
python scripts/build_svg.py examples/abstract.json --embed-assets --output /app/work/example.svg
python scripts/edit_svg.py --source /app/work/example.svg --operations examples/edit-operations.json --output /app/work/example-edited.svg --change-log /app/work/example-edit-log.json
```

The builder fits CJK/long-token text, routes around unrelated entities, embeds the verified vector asset, and uses the same legend entry for the entity mark and legend swatch. The editor retains SVG IDs and editable text, reflows the changed label, and refuses unknown IDs or unreadable overflow. Quantitative length/area/position charts require explicit source-data-driven artwork; the generic entity style link is limited to color/shape/line/brightness.

For a real case, use the actual sources and requested native edit workflow, render final PDF/PNG, and record current source/export hashes plus attributed visual inspection in `render-log.json`. Finish with:

```bash
python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind diagram --require-current-export
```

A passing technical check never certifies scientific faithfulness or visual quality.
