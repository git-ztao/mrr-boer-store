# Synthetic pathway example — not a formal case result

Files:

- `synthetic-spec.json`: minimal reusable builder input with synthetic evidence `S1:synthetic`.
- `synthetic.svg`: deterministic editable illustration generated from that input; one compartment, three protein nodes, one activation edge, one inhibition edge, and a generated relation legend.

Run from the installed skill root:

```bash
python scripts/build_pathway.py \
  --spec examples/synthetic-spec.json \
  --output /app/output/pathway.svg --strict
```

Expected observed builder counters for this packaged input are `nodes=3`, `edges=2`, `compartments=1`, and `warnings=[]`. The SVG is the illustrative output. It is not an official answer, biological claim, PDF/PNG export, or completed delivery. A real run must derive every entity/edge/location from actual primary sources and add provenance, real renders, validation, and contract-compliant `result.json`.

For a source-preserving edit without a builder spec, use `scripts/edit_svg.py`; `validate_pathway.py` accepts omission of `--spec` for generic editable-SVG/provenance/export checks, while biological review remains necessary.
