# Submission note

## Official basis and scoring context

Revised in place against the complete public statement at `https://play.bohrium.com/api/challenges/challenge-20870c35` (read 2026-12-15). The public rubric weights actual effect 40, usage gain 25, innovation 15, reliability 10, ecosystem/reusability 10, plus a GitHub bonus 5. No hidden rubric, official answer, case-specific output, fabricated feedback, or self-assigned score is used or claimed.

## Implemented contribution

- Closes the narrative-to-artifact execution gap with the local `scripts/deck_engine.py`, copied/adapted into this Skill with no cross-Skill runtime dependency. `build` maps the narrative plan to real template layouts/placeholders, editable titles/support, proportionally fitted source images, and embedded notes containing evidence, transition, timing, and page IDs.
- `edit` performs targeted direct-OOXML edits while retaining unaffected package parts; `adapt` applies actual template layouts. Build intentionally removes template example slides and never calls that operation source preservation.
- Adds `render_audit.py`: real LibreOffice-to-PDF and `pdftoppm`-to-PNG discovery, version/command/count/hash records, a `not_reviewed` inspection template, and `check` for current artifacts plus attributed per-slide review. Missing tools produce an honest failure log, never simulated previews.
- Retains strict contract, source/timing/Q&A, OOXML package, notes, and geometry checks. Adds an executable synthetic source/plan/image/Q&A example and success/failure tests. `GITHUB.TXT` and `GITHUB_URL.txt` are unchanged; no link validation is implied.

## Observed synthetic evidence

On 2026-12-15, all 12 tests passed in 0.452 s with `python-pptx 1.0.2`. Five repeated two-slide builds plus audits were byte-identical (36,104-byte PPTX), with two embedded notes parts and one embedded image. Build/audit runs took 0.0380–0.2738 s (0.0867 s mean; first run includes cold initialization). A targeted OOXML test changed only the requested text and preserved unaffected package parts. Failure tests demonstrate refusal of missing images, text overflow, broken internal relationships, geometry errors, absent renderers, stale render hashes, and missing/invalid inspection. These are deterministic regression observations, not an official-case result, base-Agent comparison, measured human time saving, scientific certification, or presentation-quality score.

`examples/README.md` reproduces plan validation, PPTX building, notes/image/package inspection, and the renderer-unavailable path. No local LibreOffice executable was available, so no real PPTX-to-PDF/PNG export or visual PPT inspection is claimed. The render/audit path is implemented and failure-tested but still requires execution in an environment with the declared renderers.

## Dependencies, maintenance, and limits

Plan/contract/package checks use the Python standard library. PPTX building requires already available `python-pptx` and Pillow; direct OOXML editing uses the standard library plus Pillow for bitmap dimensions. Rendering requires real LibreOffice and `pdftoppm`; nothing is installed by the Skill. Run `python -m unittest discover -s tests -v` after maintenance, rerun `examples/README.md`, and execute the actual renderer/inspection workflow where available. Static checks cannot certify scientific correctness, narrative quality, exact glyph fit, font substitution, rendered visual quality, or unsupported PPTX features. No resources were uploaded or submitted.
