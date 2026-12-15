# Synthetic chart examples — not formal case results

## 1. Simple builder example (stdlib)

Files:

- `synthetic-data.csv`: four invented records with two conditions, two series, and supplied symmetric errors.
- `synthetic-spec.json`: deterministic grouped-bar specification. No statistic is calculated.
- `synthetic.svg`: editable vector illustration generated from the exact CSV/specification.
- `synthetic-mapping.json`: generated bidirectional physical-row/field ledger; `exports=[]` because no packaged PDF/PNG is claimed.

## 2. Multi-panel matplotlib adapter example (synthetic)

Files:

- `synthetic-multipanel-data.csv`: 29 invented records (15 columns including a `panel` tag column) covering four panels via explicit `row_filter` selections: grouped bars with supplied symmetric errors (`a`), kinetics line with log y and supplied errors (`b`), grouped boxplots (`c`), and a 3×3 long-form heatmap (`d`).
- `synthetic-multipanel-spec.json`: deterministic 2×2 multi-panel specification (shared figure title, panel titles/labels/units, log y with limits, annotations, panel legends, error labels, heatmap colorbar/value labels, synthetic footnote). Clearly marked `"metadata": {"synthetic": true}`.
- `style-profile-example.json`: clearly labeled synthetic reusable style defaults (font, palette, markers, linestyles, figure defaults); explicit chart-spec style keys override it.
- Generated outputs are **not packaged** because SVG/PDF/PNG bytes depend on the local matplotlib/font versions; running the adapter writes them plus the source-to-artist mapping at runtime.

Run from the installed skill root:

```bash
# 2a. Simple linear single-panel builder path:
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

# 2b. Multi-panel box/heatmap/log/line/bar/errorbar adapter path (requires matplotlib+numpy):
python scripts/matplotlib_chart.py \
  --data examples/synthetic-multipanel-data.csv \
  --spec examples/synthetic-multipanel-spec.json \
  --style-profile examples/style-profile-example.json \
  --svg /app/output/chart.svg --pdf /app/output/chart.pdf --png /app/output/chart.png \
  --mapping /app/output/data-mapping.json
```

`--style-profile` is optional; the same defaults may instead be referenced by a spec `style_profile` path. The mapping's `style_profile` object records profile SHA-256, inherited keys, and keys overridden by explicit spec values.

Official runtime omits `--strict` on the builder so layout warnings are recorded rather than blocking; `--strict` remains available for author checks (returns 2 on warnings after writing SVG/mapping). `render_svg.py --renderer auto` tries PyMuPDF, CairoSVG, Inkscape, rsvg-convert, then Playwright-Chromium; `render_chart.py --renderer auto` tries PyMuPDF, CairoSVG, then Inkscape (and retains explicit `--renderer command`). Either actual renderer creates real runtime exports and updates `data-mapping.json`; the package intentionally contains no rendered PDF/PNG.

Expected observed builder counters for `synthetic-data.csv` are `source_rows=4`, `marks=4`, `series=2`, and `warnings=[]`. Expected observed adapter counters for `synthetic-multipanel-data.csv` (matplotlib 3.11.2 / numpy 2.5.3 locally) are `source_rows=29`, `panels=4`, `marks=12`, `lines=2`, `cells=9`, `boxes=4`, `annotations=1`, `notes=3`, `pixel_dimensions=[2000, 1600]` (10×8 in at 200 dpi), with deterministic SVG/PDF/PNG hashes across repeated runs. Its mapping keys include `sources`, `panels`, `marks`, `lines`, `cells`, `boxes`, `annotations`, `notes`, `outputs`, `hashes`, `exports`, `changes`, and honest `limitations` (box summaries derived from source values, matplotlib styling not journal certification, preview inspection needed, log/error/heatmap/annotation caveats). The synthetic error values demonstrate mapping only and are not evidence for any scientific or statistical conclusion.

Illustrative sparse edit operations (existing SVG flow: inventory first with `svg_inspect.py`, optionally creating a derived ID-labelled working copy):

```bash
python scripts/svg_inspect.py --source /app/work/original.svg \
  --report /app/work/svg-inventory.json --output-with-ids /app/work/working.svg
```

```json
[
  {"id":"title-text","attribute":"fill","value":"#222222","reason":"synthetic style edit","source_ids":[],"actor":"agent"}
]
```

Apply them with:

```bash
python scripts/edit_svg.py --source /app/work/working.svg \
  --operations /app/work/edits.json --output /app/output/chart.svg \
  --report /app/output/edit-report.json
```

Do not edit source values or mark geometry as a style operation. Update data in a new source version and rebuild instead (for matplotlib charts change spec/data and rerun `matplotlib_chart.py`). Real case delivery additionally requires annotation source locators, current export records, validation, and exact `output_contract` fields in `result.json`.
