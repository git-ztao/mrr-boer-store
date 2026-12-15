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

For a source-preserving edit without a builder spec, use `scripts/edit_svg.py`; `validate_pathway.py` accepts omission of `--spec` for generic editable-SVG/provenance/export checks, while biological review remains necessary.
