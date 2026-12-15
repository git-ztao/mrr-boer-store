# Submission notes — biological-mechanism-pathway

Challenge: `challenge-83d4f050` (`biological_mechanism_pathway`). This directory contains the Skill and reusable development resources only; it contains no official answers, whiteboards, credentials, formal case outputs, or benchmark scores.

## Implemented scope

- Primary-source entity/edge/location/encoding evidence ledgers and exact runtime output-contract preservation.
- Deterministic editable SVG with stable IDs, selectable text, compartments/membrane constraints, explicit activation/inhibition/binding/modification/recruitment/transport/unknown semantics, and generated relation/uncertainty legends.
- Actual rounded/rect/ellipse/diamond/hexagon boundary routing, named ports/via, obstacle avoidance, and cross-compartment transport flags.
- Sparse source-span SVG text/attribute edits preserving unrelated bytes and the original file.
- Current-source PDF/PNG hash records and contract/SVG/provenance/export validation; source-preserving SVG edits can omit the builder spec for generic checks.

The recent `svg_common.py`, `edit_svg.py`, and `validate_common.py` improvements are retained. This revision corrects hexagon east/west boundary intersections to the rendered mid-vertices, adds positive-area node-overlap warnings, and allows no-spec generic validation for source-preserving edits. It does not automate biological judgment.

## Reusable synthetic example

`examples/synthetic-spec.json` is the input and `examples/synthetic.svg` is the explicitly synthetic illustrative output. `examples/README.md` gives the rebuild command and observed counters. These are not biological claims or formal case deliverables.

## Local verification

On 2026-12-15, `python -m unittest discover -s tests -v` from this directory completed **20 tests successfully**. Coverage includes deterministic builder/example rebuilds, relation/direction/binding semantics, compartment and transport failures, text fit, actual hexagon/rounded boundaries, routing, overlap/crossing warnings, uncertainty legends, sparse-edit success/failure, no-spec generic SVG checks, contract types, real PNG/PDF structure, current export hashes, and honest complete-status rejection. Test PDF/PNG files are generated synthetic structural fixtures, not formal rendered case outputs.

No baseline-Agent comparison was run locally. Builder/edit/validator counters are observations only; no quality, efficiency, innovation, or public-rubric score is self-assigned.

## Dependencies and limits

Python 3.9+ standard library runs the bundled builder/edit/validator. Real PDF/PNG rendering and font/color/DPI inspection require actual environment tools and observations. The builder does not infer mechanisms, resolve nomenclature, calculate statistics, or guarantee journal compliance. Estimated text fit and rectangular obstacle routing do not guarantee crossing-free feedback/publication membrane geometry; primary-source and rendered visual review remain essential.

See `SKILL.md` and `references/method.md` for complete runtime and failure handling. `GITHUB.TXT` and `GITHUB_URL.txt` are unchanged.
