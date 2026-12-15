# Submission notes — scientific-data-chart-editing

Challenge: `challenge-1bd90d8a` (`source_value_chart`). This directory contains the Skill and reusable development resources only; it contains no official answers, whiteboards, credentials, formal case outputs, or benchmark scores.

## Implemented runtime scope

- One-panel linear bar, line, and scatter charts from actual UTF-8 CSV, with categorical/numeric x as documented and optional supplied nonnegative symmetric errors.
- Deterministic estimated text measurement, word/CJK wrapping, flowed legends, reserved title/axis/tick/footnote regions, and explicit failure instead of clipping impossible layouts.
- Exact physical CSV start/end-line mapping, including quoted multiline records; verbatim plus parsed x/y/error values, current source hashes, stable mark IDs, and automatic bidirectional `data-mapping.json` generation.
- Explicit series/category coverage, duplicate-bar rejection, configurable source/x line order, and shared source-value geometry for bars, points, error paths, and line polylines.
- Sparse source-preserving leaf-text/attribute SVG editing with original preservation and before/after hashes.
- Real PDF/PNG rendering through observed CairoSVG/Inkscape or an explicit custom no-shell command; atomic outputs, stale-record removal, current source/output hashes, and actual success/failure counters.
- Contract types, current source hash, exact values, mark geometry, line order, legend alignment, provenance coverage, PNG/PDF structure, current exports, and honest complete-status validation.

The builder does **not** implement statistics, boxplots, heatmaps, pie charts, log transforms, asymmetric errors, or multi-panel layouts. Unsupported requested capabilities must use another actual implementation with equivalent evidence or remain an honest partial result.

## Reusable synthetic example

`examples/synthetic-data.csv` and `examples/synthetic-spec.json` are inputs; `examples/synthetic.svg` and `examples/synthetic-mapping.json` are explicitly synthetic illustrative outputs. `examples/README.md` provides build/render/edit commands and observed counters. The mapping has `exports=[]`; no packaged PDF/PNG or formal delivery is claimed.

## Local verification

On 2026-12-15, `python -m unittest discover -s tests -v` from this directory completed **17 tests successfully**. Coverage includes deterministic builder/example rebuilds, physical multiline-row mapping and XML whitespace round-trips, malformed/missing/nonfinite/negative data failures, duplicate/unused categories and series, long-label success/failure, line order/geometry, mapping counters/hashes, sparse edits, custom-renderer success/failure, missing renderer handling, contract types, real PNG/PDF structure, value/geometry corruption, stale exports, and honest complete-status rejection.

Renderer tests use an explicitly named synthetic custom command that generates structural PDF/PNG fixtures; they do not claim CairoSVG/Inkscape availability, visual rendering quality, or official-case output. No baseline-Agent comparison was run locally, and no quality/efficiency/score gain is self-assigned.

## Dependencies and limits

Python 3.9+ standard library runs the bundled code. `render_chart.py` requires an actual renderer for real exports and never installs one. Text fit is estimated, not font-metric based. Structural checks do not establish font embedding, DPI metadata, RGB/CMYK, transparency, visual quality, statistical validity, or journal compliance. Annotation source locators and independent scientific/visual review remain required.

See `SKILL.md` and `references/method.md` for complete interfaces and failure handling. `GITHUB.TXT` and `GITHUB_URL.txt` are unchanged.
