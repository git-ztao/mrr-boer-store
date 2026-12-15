# Submission notes — biological-mechanism-pathway

Challenge: `challenge-83d4f050` (`biological_mechanism_pathway`). This directory contains the Skill and reusable development resources only; it contains no official answers, whiteboards, credentials, formal case outputs, or benchmark scores.

## Implemented scope

- Primary-source entity/edge/location/encoding evidence ledgers and exact runtime output-contract preservation.
- Deterministic editable SVG with stable IDs, selectable text, compartments/membrane constraints, explicit activation/inhibition/binding/modification/recruitment/transport/unknown semantics, and generated relation/uncertainty legends. Word/CJK wrapping now preserves spaces between words, and edge labels use a plain white backing rectangle instead of `paint-order` text strokes so PyMuPDF and other renderers show clean labels without white artifacts.
- Actual rounded/rect/ellipse/diamond/hexagon boundary routing, named ports/via, obstacle avoidance, and cross-compartment transport flags.
- Sparse source-span SVG text/attribute edits preserving unrelated bytes and the original file.
- `contract_guard.py` stdlib contract scaffold/validator: preserves declared fields/types, initializes standard arrays/status honestly, refuses to overwrite an existing result, and checks artifact existence/optional SHA-256 on final validation.
- `render_svg.py` real PDF/PNG rendering of the exact SVG with observed metadata through auto fallback order PyMuPDF → CairoSVG → Inkscape → rsvg-convert → Playwright-Chromium; updates matching provenance `exports`, writes a render report, and offers optional reviewable render-log metadata. Post-render provenance failures keep real exports on disk and report `failed`, never renaming formats.
- Official runtime quick path (`SKILL.md`): inspect case/contract, scaffold partial result, preserve source or build from primary evidence, render with `render_svg.py --provenance --report`, inspect previews, finalize exact contract. Warnings/advanced validator failures are recorded rather than blocking usable deliverables; author unittests are not an official-case gate.
- Current-source PDF/PNG hash records and contract/SVG/provenance/export validation; source-preserving SVG edits can omit the builder spec for generic checks.

The recent `svg_common.py`, `edit_svg.py`, and `validate_common.py` improvements are retained. This revision integrates the new runtime renderer and contract guard into the primary workflow and adds regression coverage; it does not automate biological judgment.

## Reusable synthetic example

`examples/synthetic-spec.json` is the input and `examples/synthetic.svg` is the explicitly synthetic illustrative output. `examples/README.md` gives the rebuild/render commands and observed counters. These are not biological claims or formal case deliverables.

## Local verification

On 2026-12-15, `python -m unittest discover -s tests -v` from this directory completed **28 tests successfully** (20 existing + 8 new runtime tests, 0 skipped with local PyMuPDF 1.28.2). Coverage includes deterministic builder/example rebuilds, relation/direction/binding semantics, compartment and transport failures, text fit, word-spacing wrap regression, actual hexagon/rounded boundaries, routing, overlap/crossing warnings, uncertainty legends, sparse-edit success/failure, no-spec generic SVG checks, contract types, real PNG/PDF structure, current export hashes, honest complete-status rejection, contract_guard scaffold/validate success and failure (unknown/missing artifact, wrong type/SHA, embedded JSON/list/object-status contracts), render_svg auto PyMuPDF selection/provenance update/report/render-log, missing SVG/provenance honesty, and an end-to-end synthetic build → scaffold → render_svg → validate_pathway pass. Renderer-dependent tests skip cleanly when no supported renderer exists; test PDF/PNG files are real local renderer outputs but remain synthetic fixtures, not formal case outputs.

No baseline-Agent comparison was run locally. Builder/edit/validator/render counters are observations only; no quality, efficiency, innovation, or public-rubric score is self-assigned.

## Dependencies and limits

Python 3.9+ standard library runs the bundled builder/edit/validator/contract_guard. `render_svg.py` needs at least one available renderer from PyMuPDF/CairoSVG/Inkscape/rsvg-convert/Playwright-Chromium and never installs tools; local verification used PyMuPDF 1.28.2. Auto fallback behavior and font metrics can differ by backend, so previews must be inspected; structural PDF/PNG checks do not prove font embedding, DPI metadata, RGB/CMYK, transparency, visual quality, or journal compliance. `contract_guard.py` is structural only (contract fields/types, status, artifact paths/hashes), not biological validation. The builder does not infer mechanisms, resolve nomenclature, calculate statistics, or guarantee journal compliance. Estimated text fit and rectangular obstacle routing do not guarantee crossing-free feedback/publication membrane geometry; primary-source and rendered visual review remain essential. Official case execution does not require author unittest runs.

See `SKILL.md` and `references/method.md` for complete runtime and failure handling. `GITHUB.TXT` and `GITHUB_URL.txt` are unchanged.
