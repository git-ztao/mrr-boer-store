# Submission note

## 好任务

This Skill addresses evidence-safe generation and local iteration of academic slides. It targets copied paragraphs, drifting numbers and figure references, non-editable slide images, accidental master changes, and render-only defects while keeping restorable revisions.

## 好作品

Read the actual case and materials, create an evidence ledger and page plan, then invoke the supplied `scripts/pptx_engine.py` to generate or locally edit a real editable PPTX. The builder uses actual template layouts/placeholders, proportional image containment, bounded text-fit estimation, and embedded notes. The direct-OOXML editor preserves unaffected package parts, supports targeted text/geometry/image/notes operations, and records deterministic input/output hashes and changes. Render PDF/PNG, inspect every page, and deliver contract-preserving metadata. `SKILL.md` and `references/engine-schema.md` give explicit invocation and schemas; validators and real-PPTX synthetic success/failure tests are in `scripts/` and `tests/`.

## 好效果

No official case, baseline Agent comparison, score, or quality improvement has been run or is claimed in this submission. Reusable build/edit tools, evidence/OOXML/revision/contract checks, and generated real-PPTX synthetic tests support independent evaluation. The tests exercise editable construction, notes, proportional images, deterministic output, package preservation, and transactional failures; they are not prepared answers and do not certify rendering or scientific quality.
