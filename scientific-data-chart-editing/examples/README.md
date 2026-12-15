# Synthetic chart example — not a formal case result

Files:

- `synthetic-data.csv`: four invented records with two conditions, two series, and supplied symmetric errors.
- `synthetic-spec.json`: deterministic grouped-bar specification. No statistic is calculated.
- `synthetic.svg`: editable vector illustration generated from the exact CSV/specification.
- `synthetic-mapping.json`: generated bidirectional physical-row/field ledger; `exports=[]` because no packaged PDF/PNG is claimed.

Run from the installed skill root:

```bash
python scripts/build_chart.py \
  --data examples/synthetic-data.csv --spec examples/synthetic-spec.json \
  --output /app/output/chart.svg --mapping /app/output/data-mapping.json

python scripts/render_svg.py \
  --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png \
  --provenance /app/output/data-mapping.json --report /app/output/render-report.json --dpi 300

python scripts/render_chart.py \
  --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png \
  --provenance /app/output/data-mapping.json --report /app/output/export-report.json \
  --renderer auto --dpi 300
```

Official runtime omits `--strict` on the builder so layout warnings are recorded rather than blocking; `--strict` remains available for author checks (returns 2 on warnings after writing SVG/mapping). `render_svg.py --renderer auto` tries PyMuPDF, CairoSVG, Inkscape, rsvg-convert, then Playwright-Chromium; `render_chart.py --renderer auto` now tries PyMuPDF, CairoSVG, then Inkscape (and retains explicit `--renderer command`). Either actual renderer creates real runtime exports and updates `data-mapping.json`; the package intentionally contains no rendered PDF/PNG.

Expected observed builder counters for this packaged input are `source_rows=4`, `marks=4`, `series=2`, and `warnings=[]`. The synthetic error values demonstrate mapping only and are not evidence for any scientific or statistical conclusion.

Illustrative sparse edit operations:

```json
[
  {"id":"title-text","attribute":"fill","value":"#222222","reason":"synthetic style edit","source_ids":[],"actor":"agent"}
]
```

Apply them with:

```bash
python scripts/edit_svg.py --source /app/work/original.svg \
  --operations /app/work/edits.json --output /app/output/chart.svg \
  --report /app/output/edit-report.json
```

Do not edit source values or mark geometry as a style operation. Update data in a new source version and rebuild instead. Real case delivery additionally requires annotation source locators, current export records, validation, and exact `output_contract` fields in `result.json`.
