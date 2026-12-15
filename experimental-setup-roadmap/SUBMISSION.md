# Submission note

## Official basis and scoring context

Revised in place against the complete public statement at `https://play.bohrium.com/api/challenges/challenge-9034312d` (read 2026-12-15). The public rubric weights actual effect 40, usage gain 25, innovation 15, reliability 10, ecosystem/reusability 10, plus a GitHub bonus 5. No hidden rubric, official answer, case-specific output, feedback, or self-assigned score is used or claimed.

## Implemented contribution

- Preserves the deterministic evidence-bound IR, DAG dependency model, strict source locators, uncertainty ledger, and exact output-contract handling.
- Adds deterministic text fitting/layout and orthogonal obstacle routing, rejects explicit waypoint routes through unrelated nodes, keeps operation badges clear of first-line labels, and emits portable inline SVG fills/strokes alongside stable IDs/classes.
- Adds `check_result.py --require-current-export`: for a complete result, editable-source/PDF/PNG hashes must match current files and visual inspection must be attributed, reviewed, and free of recorded unresolved defects.
- Adds a runnable synthetic source/model example, documented recovery behavior, success/failure tests, and a truthful `partial`/`failed` path. `GITHUB.TXT` and `GITHUB_URL.txt` are unchanged; no link validation is implied.

## Observed synthetic evidence

On 2026-12-15 in the local Windows/Python environment, all 14 tests passed in 0.021 s. One hundred repeated builds of the packaged example were byte-identical (6,445-byte SVG), averaging 1.20 ms per in-memory build. A real PyMuPDF 1.28.2 export produced a 67,811-byte PDF and a 1,350×900, 60,196-byte PNG. Native-model inspection of that PNG confirmed visible node text, nonoverlapping step badge/label, distinct flow/dependency encodings, and no clipping in the example; the real files also passed the strict current-export CLI with matching hashes and attributed review. These are executable regression/reproducibility observations, not an official-case result, scientific validation, font-embedding certificate, measured human time saving, or base-Agent quality comparison.

Tests include successful IR/SVG/current-export checks and failures for bad references/ports, cycles, non-finite geometry, overlap/canvas overflow, missing uncertainty, duplicate/non-finite JSON, wrong contract types, missing previews, stale export hashes, and explicit-route collisions. `examples/README.md` reproduces the synthetic workflow without an official case.

## Dependencies, maintenance, and limits

The model builder and validators use the Python standard library; PDF/PNG creation requires an actual renderer chosen in the runtime. Run `python -m unittest discover -s tests -v` after maintenance and rerender/reinspect the current example after geometry or style changes. The generic layout engine does not verify that an apparatus is safe or scientifically correct, infer missing ports/parameters, or replace source/native/LLM review. Approximate text metrics and renderer font substitution still require actual pixel inspection. No resources were uploaded or submitted.
