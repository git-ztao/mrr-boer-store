# Submission note

## Official basis and scoring context

Revised in place against the complete public statement at `https://play.bohrium.com/api/challenges/challenge-9034312d` (read 2026-12-15). The public rubric weights actual effect 40, usage gain 25, innovation 15, reliability 10, ecosystem/reusability 10, plus a GitHub bonus 5. No hidden rubric, official answer, case-specific output, feedback, or self-assigned score is used or claimed.

## Implemented contribution

- Preserves the deterministic evidence-bound IR, DAG dependency model, strict source locators, uncertainty ledger, and exact output-contract handling.
- Adds deterministic text fitting/layout and orthogonal obstacle routing, rejects explicit waypoint routes through unrelated nodes, keeps operation badges clear of first-line labels, and emits portable inline SVG fills/strokes alongside stable IDs/classes.
- Integrates `scripts/render_svg.py` and `scripts/contract_guard.py` into a concise “官方运行时快速路径” near the top of `SKILL.md`: inspect actual case/resources/contract → scaffold early honest `partial` result → preserve supplied native source or build actual editable diagram → render real PDF/PNG with `render_svg.py --render-log ... --report ...` → inspect actual preview and record honest observations → finalize exact contract and stop. Author unit tests are explicitly maintenance-only, not part of official case execution.
- `render_svg.py` auto-detects a real local SVG renderer (PyMuPDF, CairoSVG, Inkscape, `rsvg-convert`, Playwright), checks PDF/PNG structure and current source/artifact hashes, writes observed renderer/version/command, and leaves `visual_inspection.status` as `unreviewed` unless an agent actually inspects the preview. `contract_guard.py` scaffolds and validates all common contract shapes while preserving every original field and declared type.
- Optional validators (`validate_model.py`, `validate_abstract.py`, `contract_guard.py validate`, `check_result.py --require-current-export`) are supporting checks and never block or delete usable, honestly disclosed `partial` outputs. `GITHUB.TXT` and `GITHUB_URL.txt` are unchanged; no link validation is implied.

## Observed synthetic evidence

On 2026-12-15 in the local Windows/Python 3.14.3 environment, all 20 tests passed in 0.150 s. The suite now includes `RendererTests` (invalid PDF/PNG rejection, real render producing PDF/PNG plus render-log/report with `visual_inspection.status: "unreviewed"`, strict current-export requiring an actual `reviewed` entry, and honest failure report for a missing SVG) and `ContractGuardTests` (scaffold field/status preservation, CLI overwrite refusal, declared-type/hash validation failures). A documented fast-path smoke run outside the skill directory produced a 325-byte partial scaffold, the deterministic 6,445-byte example SVG, and via real PyMuPDF 1.28.2 at 150 dpi a 67,811-byte PDF and an 1,875×1,250, 86,435-byte PNG; the render log stayed `unreviewed`. These are executable regression/reproducibility observations, not an official-case result, scientific validation, font-embedding certificate, measured human time saving, or base-Agent quality comparison.

Tests include successful IR/SVG/current-export checks and failures for bad references/ports, cycles, non-finite geometry, overlap/canvas overflow, missing uncertainty, duplicate/non-finite JSON, wrong contract types, missing previews, stale export hashes, and explicit-route collisions. `examples/README.md` reproduces the synthetic workflow without an official case.

## Dependencies, maintenance, and limits

The model builder and validators/contract guard use the Python standard library; `render_svg.py` requires one of the already available local backends (here PyMuPDF 1.28.2), and a machine without one skips the real-render test and gets an honest nonzero render failure report rather than simulated output. Visual inspection is not automated: `render_svg.py` cannot judge clipping, glyph substitution, arrows, or legend agreement, so the agent must open the preview and replace `unreviewed` only when it truly inspected; otherwise the honest status remains `partial`. Run `python -m unittest discover -s tests -v` only after maintenance and rerender/reinspect the current example after geometry or style changes. The generic layout engine does not verify that an apparatus is safe or scientifically correct, infer missing ports/parameters, or replace source/native/LLM review. Approximate text metrics and renderer font substitution still require actual pixel inspection. No resources were uploaded or submitted.
