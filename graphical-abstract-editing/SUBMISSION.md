# Submission note

## Official basis and scoring context

Revised in place against the complete public statement at `https://play.bohrium.com/api/challenges/graphical-abstract-7030fff2` (read 2026-12-15). The public rubric weights actual effect 40, usage gain 25, innovation 15, reliability 10, ecosystem/reusability 10, plus a GitHub bonus 5. No hidden rubric, official answer, case-specific output, feedback, or self-assigned score is used or claimed.

## Implemented contribution

- Replaces the generic scaffold with deterministic panel/entity layout, conservative English/CJK/long-token fitting, orthogonal obstacle routing, explicit-corridor collision rejection, stable object IDs, portable inline styles, and editable message/qualifier/legend artwork.
- Adds shared encoding-entry behavior: one linked legend value supplies a generic entity mark and visible swatch; quantitative length/area/position still requires explicit source-data-driven artwork.
- Adds `edit_svg.py` for evidence-attributed text replacement with reflow/fit and allowlisted layout-only attribute edits. It preserves IDs and editable objects and emits a change/preservation log.
- Adds strict JSON/geometry/reference/change validation and `--require-current-export` for current source/PDF/PNG hashes plus attributed reviewed inspection without unresolved recorded defects. `--embed-assets` verifies asset hashes and inlines SVG vectors with namespaced IDs for portable rendering.
- Adds a reusable synthetic paper/source-data/vector-asset/build/edit example and success/failure tests. `GITHUB.TXT` and `GITHUB_URL.txt` are unchanged; no link validation is implied.

## Observed synthetic evidence

On 2026-12-15, all 13 tests passed in 0.025 s. One hundred repeated embedded-asset example builds were byte-identical (9,114-byte SVG), averaging 0.98 ms per in-memory build. Targeted editing retained IDs and produced a visible Chinese label replacement. A real PyMuPDF 1.28.2 export of the edited example produced a 1,771,105-byte PDF and an 1,800×1,050, 78,147-byte PNG. Native-model inspection confirmed the four panels, inline vector asset, linked legend swatches, relation label, and edited CJK label were visible without clipping in the example; the real files also passed the strict current-export CLI with matching hashes and attributed review. This is synthetic execution evidence, not scientific certification, an official-case result, measured human time saving, or a base-Agent comparison.

Tests cover deterministic CJK fitting, unreadable-overflow refusal, obstacle routing and explicit-route collision, shared encoding/legend values, bad data/geometry/uncertainty, targeted-edit success/failure, contract failures, and stale current exports. `examples/README.md` gives the executable create/edit workflow.

## Dependencies, maintenance, and limits

Builders/editors/validators use the Python standard library; real PDF/PNG output requires an available renderer. Run `python -m unittest discover -s tests -v` after changes, then rerender/reinspect the edited example. The builder does not invent scientific icons, infer unsupported causality, generate a quantitative chart from CSV automatically, or certify scientific correctness. Arbitrary native formats beyond targeted SVG require their real editor/export path. Text fitting is approximate and font substitution/asset fidelity still require pixel review. No resources were uploaded or submitted.
