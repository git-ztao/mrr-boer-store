# Submission note

## 好任务

This Skill addresses verifiable migration of academic content into a target PowerPoint template. It targets false visual-only “template application,” broken master/layout inheritance, unreadable overflow fixes, distorted figures, partial-deck formatting, lost editability, and uninspected export defects.

## 好作品

Inventory source and target packages, then invoke the supplied direct-OOXML `scripts/pptx_engine.py adapt` command on every slide. It imports real target layout/master/theme relationships, preserves source objects and notes at package level, maps exact objects to target placeholders, applies bounded text-fit estimates and proportional image containment, and emits template maps, deviations, audits, hashes, and change records. Render PDF/PNG and inspect every page before changing any deviation to `pass`. `SKILL.md` and `references/engine-schema.md` provide explicit invocation and schemas; contract, OOXML, and deviation checks plus generated real-PPTX success/failure tests are included.

## 好效果

No official case, baseline Agent comparison, score, or quality improvement has been run or is claimed. Synthetic tests use generated editable decks with real layouts, notes, pictures, and charts to exercise actual inheritance, byte-level preservation of unaffected parts, deterministic output, and failure paths. They are not prepared answers and do not certify rendering, fonts, scientific fidelity, or presentation quality.
