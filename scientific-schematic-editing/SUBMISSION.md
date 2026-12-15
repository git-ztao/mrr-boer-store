# Submission notes — scientific-schematic-editing

Challenge: `challenge-98e5a474` (`editable_relationship_schematic`). This directory contains the Skill and reusable development resources only; it contains no official answers, whiteboards, credentials, formal case outputs, or benchmark scores.

## Implemented scope

- Source-bound entity/relationship/group/encoding ledgers and exact runtime output-contract preservation.
- Deterministic editable SVG for common rectilinear/radial schematics, with selectable text, stable IDs, evidence attributes, actual shape-boundary routing, and explicit relation endpoints.
- Sparse source-span SVG text/attribute edits that retain unrelated bytes and the original file.
- Current-source PDF/PNG hash records and contract/SVG/provenance/export validation.
- Strict layout checks for text fit, node overlaps, edge/node crossings, overlong edge labels, and annotation collisions.

The recent `svg_common.py`, `edit_svg.py`, and `validate_common.py` behavior is retained. This revision adds positive-area node-overlap detection and regression coverage, plus reusable synthetic assets and observed-work guidance; it does not claim automatic scientific interpretation.

## Reusable synthetic example

`examples/synthetic-spec.json` is the input and `examples/synthetic.svg` is the explicitly synthetic illustrative output. `examples/README.md` gives the rebuild command and observed counters. These are not formal case deliverables.

## Local verification

On 2026-12-15, `python -m unittest discover -s tests -v` from this directory completed **20 tests successfully**. Coverage includes deterministic builder/example rebuilds, evidence and geometry failures, text fit, routing, overlap/crossing warnings, sparse-edit success/failure, contract types, real PNG/PDF structure, current export hashes, and honest complete-status rejection. Test PDF/PNG files are generated synthetic structural fixtures, not formal rendered case outputs.

No baseline-Agent comparison was run locally. Builder/edit/validator counters are observations only; no quality, efficiency, innovation, or public-rubric score is self-assigned.

## Dependencies and limits

Python 3.9+ standard library runs the bundled builder/edit/validator. Real PDF/PNG rendering and font/color/DPI inspection require actual environment tools and observations. The builder does not provide arbitrary illustration, automatic source interpretation, semantic scientific verification, or guaranteed journal compliance. Estimated text fit and rectangular obstacle routing still require rendered visual review.

See `SKILL.md` and `references/method.md` for the complete runtime procedure and failure handling. `GITHUB.TXT` and `GITHUB_URL.txt` are unchanged.
