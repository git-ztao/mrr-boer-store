# Synthetic schematic example — not a formal case result

Files:

- `synthetic-spec.json`: minimal reusable builder input with synthetic source ID `S1:synthetic`.
- `synthetic.svg`: deterministic editable illustration generated from that input; two nodes, one directed edge, one group, and a legend.

Run from the installed skill root:

```bash
python scripts/build_schematic.py \
  --spec examples/synthetic-spec.json \
  --output /app/output/schematic.svg
```

Official runtime omits `--strict` so layout warnings are recorded rather than blocking; `--strict` remains available for author checks and returns exit 2 on warnings after writing the SVG. To render the exact SVG with observed metadata in a real environment:

```bash
python scripts/render_svg.py \
  --svg /app/output/schematic.svg --pdf /app/output/schematic.pdf --png /app/output/schematic.png \
  --provenance /app/output/provenance.json --report /app/output/render-report.json --dpi 300
```

`render_svg.py` auto-detects PyMuPDF, CairoSVG, Inkscape, rsvg-convert, then Playwright-Chromium; it needs an existing provenance JSON with `exports: []` (or prior records). The package intentionally contains no rendered PDF/PNG.

Expected observed builder counters for this packaged input are `nodes=2`, `edges=1`, and `warnings=[]`. The SVG is the illustrative output. It is not an official answer, scientific claim, PDF/PNG export, or completed delivery. A real run must replace the synthetic evidence with actual case sources and add provenance, real renders, validation, and contract-compliant `result.json` validated with `contract_guard.py`.

For a source-preserving edit, copy an actual source SVG to work and use `scripts/edit_svg.py` as documented in `SKILL.md`; do not rebuild the whole source merely to change one leaf label.
