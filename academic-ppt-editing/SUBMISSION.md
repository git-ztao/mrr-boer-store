# Submission note

## 好任务

This Skill addresses evidence-safe generation and local iteration of academic slides. It targets copied paragraphs, drifting numbers and figure references, non-editable slide images, accidental master changes, and render-only defects while keeping restorable revisions and an honest early partial.

## 好作品：implemented behavior

`contract_guard.py scaffold` preserves the exact case identity, every original contract field, and declared non-null result types. `run_observer.py` measures actual command wall time/exit status/artifact hashes, accepts only caller-observed request counts, enforces the remaining 900-second budget, and refuses a new command if supplied observations would exceed 64 requests. Matched-context summaries expose raw deltas only; they do not invent a baseline, causal gain, or official score.

The self-contained `pptx_engine.py` still provides real `build`, `edit`, and `adapt` commands. The builder uses actual template layouts/placeholders, editable text/pictures and native notes, proportional image containment, alternative text, explicit title/body boxes, and bounded text-fit estimates. It rejects negative/non-finite geometry, image collisions with populated objects, duplicate picture names, and non-string alternative text. Existing template sample slides are never silently deleted: a build fails unless boolean `remove_template_slides: true` and a nonempty reason are explicitly supplied, and the removal is logged. A real starting deck uses edit/adapt instead.

The direct-OOXML editor preserves unaffected package-member bytes, including charts, masters/layouts/themes, notes, and unsupported source XML, while changing only selected objects and required relationships/content types. Strict JSON rejects duplicate keys and NaN/Infinity; duplicate ZIP members and duplicate numeric shape IDs are rejected. Cross-aspect adaptation uniformly contains every top-level picture and whole groups, so unlisted and nested pictures are not stretched. Logs identify actual changes, retained parts, hashes, fallbacks, and estimates.

`render_workflow.py` invokes actually installed LibreOffice/`soffice` and `pdftoppm`, records both version logs and command timings, uses installed `pdfinfo` or `pypdf` for real PDF pages, checks PPTX/PDF/PNG counts plus PNG dimensions/CRCs, and refuses stale preview mixing. `verify --require-inspection` requires a complete timezone-stamped per-slide observation record bound to current PPTX/PNG hashes; blank, malformed, stale, missing, or unresolved-issue records fail. Export success is explicitly pending visual inspection.

`examples/make_synthetic.py` generates all synthetic Markdown, bitmap, template, starting deck, notes, and plans at runtime. No binary fixture, official case material, prepared answer, credential, or hidden-feedback claim is included.

## Observed tests and limitations

- Final environment on 2026-12-15: Python 3.14.3, `python-pptx 1.0.2`, Pillow 12.2.0, pypdf 6.21.1; no packages were installed.
- Final command `python -m unittest discover -s tests -p "test_*.py" -v`: **29/29 tests passed**, unittest 1.857 seconds; outer parallel PowerShell wall measurement 2.865 seconds. Coverage includes editable build/edit/adapt, notes, actual layout inheritance, deterministic output, unaffected-part byte preservation, charts, explicit sample-slide removal, duplicate names/JSON/ZIP/shape IDs, non-finite input, contract types/schema metadata, alt text, transactional overflow/collision failures, top-level and grouped cross-aspect pictures, double-digit PNG ordering, CRC/stale/inspection failures, missing renderer, process exit codes, request limits, and matched/mismatched observations.
- `pdftoppm 26.02.0` was present; `soffice`/`libreoffice` were absent. Therefore **native PPTX→PDF export and actual visual inspection were not observed**. Pillow-generated PDFs/PNGs in tests are schema/hash fixtures only, not native-render or quality evidence.
- Text fit remains an estimate. Whole-slide rendering, scientific fidelity, font substitution, and presentation quality are not certified. `replace_text` retains a paragraph/first-run formatting template but not arbitrary mixed inline runs; unsupported object-specific edits must be disclosed or handled in an Office-compatible editor.

## 好效果

The public rubric is addressed with evidence rather than projected points: actual effect 40 (editable output/evidence/render inspection), usage gain 25 (early partials and measured matched-context efficiency), innovation 15 (package-preserving local edits and hash-bound review), reliability 10 (strict transactional tools and synthetic failure tests), ecosystem 10 (self-contained OOXML plus installed library/renderer interoperability), and valid GitHub bonus 5 (platform verification only). **No official case, baseline Agent comparison, official score, bonus, or observed quality/efficiency improvement is claimed.** Any gain must come from platform-generated matched runs under the official three-case, three-repetitions-per-case protocol.
