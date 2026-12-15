# Synthetic schematic example — not a formal case result

Files:

- `synthetic-spec.json`: minimal reusable builder input with synthetic source ID `S1:synthetic`.
- `synthetic.svg`: deterministic editable illustration generated from that input; two nodes, one directed edge, one group, and a legend.

Run from the installed skill root:

```bash
python scripts/build_schematic.py \
  --spec examples/synthetic-spec.json \
  --output /app/output/schematic.svg --strict
```

Expected observed builder counters for this packaged input are `nodes=2`, `edges=1`, and `warnings=[]`. The SVG is the illustrative output. It is not an official answer, scientific claim, PDF/PNG export, or completed delivery. A real run must replace the synthetic evidence with actual case sources and add provenance, real renders, validation, and contract-compliant `result.json`.

For a source-preserving edit, copy an actual source SVG to work and use `scripts/edit_svg.py` as documented in `SKILL.md`; do not rebuild the whole source merely to change one leaf label.
