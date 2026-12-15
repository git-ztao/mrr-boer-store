# Synthetic pathway example — not a formal case result

Files:

- `synthetic-spec.json`: minimal reusable builder input with synthetic evidence `S1:synthetic`.
- `synthetic.svg`: deterministic editable illustration generated from that input; one compartment, three protein nodes, one activation edge, one inhibition edge, and a generated relation legend.

Run from the installed skill root:

```bash
python scripts/build_pathway.py \
  --spec examples/synthetic-spec.json \
  --output /app/output/pathway.svg
```

Official runtime omits `--strict` so layout warnings are recorded rather than blocking; `--strict` remains available for author checks and returns exit 2 on warnings after writing the SVG. To render the exact SVG with observed metadata in a real environment:

```bash
python scripts/render_svg.py \
  --svg /app/output/pathway.svg --pdf /app/output/pathway.pdf --png /app/output/pathway.png \
  --provenance /app/output/provenance.json --report /app/output/render-report.json --dpi 300
```

`render_svg.py` auto-detects PyMuPDF, CairoSVG, Inkscape, rsvg-convert, then Playwright-Chromium; it needs an existing provenance JSON with `exports: []` (or prior records). The package intentionally contains no rendered PDF/PNG.

Expected observed builder counters for this packaged input are `nodes=3`, `edges=2`, `compartments=1`, and `warnings=[]`. The SVG is the illustrative output. It is not an official answer, biological claim, PDF/PNG export, or completed delivery. A real run must derive every entity/edge/location from actual primary sources and add provenance, real renders, validation, and contract-compliant `result.json` validated with `contract_guard.py`.

For a source-preserving edit without a builder spec, copy an actual source SVG to work, inspect it, and edit a working/derived copy rather than the original. The packaged `synthetic.svg` intentionally has unlabelled `<text>`/`<tspan>` elements, so it illustrates the derived-copy workflow (run on a copy in `/app/work`; do not modify packaged files):

```bash
python scripts/svg_inspect.py \
  --source examples/synthetic.svg --report /app/work/svg-inventory.json
python scripts/svg_inspect.py \
  --source examples/synthetic.svg --output-with-ids /app/work/source-with-ids.svg \
  --report /app/work/svg-inventory.json
python scripts/edit_svg.py \
  --source /app/work/source-with-ids.svg --operations /app/work/edits.json \
  --output /app/output/pathway.svg --report /app/output/edit-report.json
```

`--output-with-ids` adds deterministic IDs only to previously unlabelled selectable elements and leaves the original file untouched. `edit_svg.py` accepts leaf text/attribute edits, `"id":"__root__"` for root `<svg>` attributes (`width`/`height`/`viewBox`; never `id`), and inner-text replacement on a `<text>` containing only `<tspan>` children (preserves the `<text>` id/attributes, removes child tspans/styling, records removed child IDs and a warning). Ordinary leaf edits remain byte-preserving; inspect the edit report and re-render all exports afterward. `validate_pathway.py` accepts omission of `--spec` for generic editable-SVG/provenance/export checks, while biological review remains necessary.
