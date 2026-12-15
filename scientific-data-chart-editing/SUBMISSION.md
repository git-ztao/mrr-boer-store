# Submission notes — scientific-data-chart-editing

Challenge: `challenge-1bd90d8a` (`source_value_chart`). This directory contains the Skill and reusable development resources only; it contains no official answers, whiteboards, credentials, formal case outputs, or benchmark scores.

## Implemented runtime scope

- One-panel linear bar, line, and scatter charts from actual UTF-8 CSV, with categorical/numeric x as documented and optional supplied nonnegative symmetric errors.
- Deterministic estimated text measurement, word/CJK wrapping preserving spaces between words, flowed legends, reserved title/axis/tick/footnote regions, and explicit failure instead of clipping impossible layouts.
- Exact physical CSV start/end-line mapping, including quoted multiline records; verbatim plus parsed x/y/error values, current source hashes, stable mark IDs, and automatic bidirectional `data-mapping.json` generation.
- Explicit series/category coverage, duplicate-bar rejection, configurable source/x line order, and shared source-value geometry for bars, points, error paths, and line polylines.
- Sparse source-preserving leaf-text/attribute SVG editing with original preservation and before/after hashes.
- `render_svg.py` (preferred render command) real PDF/PNG rendering of the exact SVG with observed metadata through auto fallback order PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium; updates `data-mapping.json` exports, writes `render-report.json`, and preserves all mapping fields. `render_chart.py` now also integrates PyMuPDF into `--renderer auto` (PyMuPDF → CairoSVG → Inkscape) and explicit `--renderer pymupdf`, retains explicit no-shell `--renderer command`, supports `--png-width/--png-height` in PyMuPDF mode, atomically outputs files, removes stale records, and records actual attempt counters in `export-report.json`.
- `contract_guard.py` stdlib contract scaffold/validator: preserves declared fields/types, initializes standard arrays/status honestly, refuses to overwrite an existing result, and checks artifact existence/optional SHA-256 on final validation.
- Official runtime quick path (`SKILL.md`): inspect case/contract, scaffold partial result, preserve source or build from actual CSV, render with `render_svg.py --provenance --report` (or `render_chart.py --renderer auto`), inspect previews, finalize exact contract. Warnings/advanced validator failures are recorded rather than blocking usable deliverables; author unittests are not an official-case gate.
- Contract types, current source hash, exact values, mark geometry, line order, legend alignment, provenance coverage, PNG/PDF structure, current exports, and honest complete-status validation.

The builder does **not** implement statistics, boxplots, heatmaps, pie charts, log transforms, asymmetric errors, or multi-panel layouts. Unsupported requested capabilities must use another actual implementation with equivalent evidence or remain an honest partial result.

## Reusable synthetic example

`examples/synthetic-data.csv` and `examples/synthetic-spec.json` are inputs; `examples/synthetic.svg` and `examples/synthetic-mapping.json` are explicitly synthetic illustrative outputs. `examples/README.md` provides build/render/edit commands and observed counters. The mapping has `exports=[]`; no packaged PDF/PNG or formal delivery is claimed.

## Local verification

On 2026-12-15, `python -m unittest discover -s tests -v` from this directory completed **25 tests successfully** (17 existing + 8 new runtime tests, 0 skipped with local PyMuPDF 1.28.2). Coverage includes deterministic builder/example rebuilds, physical multiline-row mapping and XML whitespace round-trips, malformed/missing/nonfinite/negative data failures, duplicate/unused categories and series, long-label success/failure, word-spacing wrap regression, line order/geometry, mapping counters/hashes, sparse edits, custom-renderer success/failure, missing renderer handling, contract types, real PNG/PDF structure, value/geometry corruption, stale exports, honest complete-status rejection, contract_guard scaffold/validate success and failure (unknown/missing artifact, wrong type/SHA, embedded JSON/list/object-status contracts), render_svg preferred chart mapping/export update + validate_chart end-to-end, missing SVG/provenance honesty, and PyMuPDF `render_chart.py --renderer auto` with explicit 400×300 PNG dimensions + validate_chart end-to-end. Renderer-dependent tests skip cleanly when no supported renderer exists; test PDF/PNG files are real local renderer outputs but remain synthetic fixtures, not formal case outputs.

Renderer tests use an explicitly named synthetic custom command in existing cases and real local PyMuPDF in new cases; they do not claim CairoSVG/Inkscape availability, visual rendering quality, or official-case output. No baseline-Agent comparison was run locally, and no quality/efficiency/score gain is self-assigned.

## Dependencies and limits

Python 3.9+ standard library runs the bundled code and `contract_guard.py`. `render_svg.py`/`render_chart.py` require an actual renderer for real exports and never install one; local verification used PyMuPDF 1.28.2. Auto fallback availability and font metrics can differ by backend, so inspect actual previews. Text fit is estimated, not font-metric based. `contract_guard.py` is structural only (contract fields/types, status, artifact paths/hashes), not statistical or visual validation. Structural checks do not establish font embedding, DPI metadata, RGB/CMYK, transparency, visual quality, statistical validity, or journal compliance. Annotation source locators and independent scientific/visual review remain required. Official case execution does not require author unittest runs.

See `SKILL.md` and `references/method.md` for complete interfaces and failure handling. `GITHUB.TXT` and `GITHUB_URL.txt` are unchanged.
