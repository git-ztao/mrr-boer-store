# Reusable synthetic example (not an official case or answer)

`make_synthetic.py` generates a short synthetic source, real bitmap, zero-slide target template, two-slide starting deck with notes, and source-backed interface plans. All values are arbitrary fixtures, not scientific evidence.

```bash
python examples/make_synthetic.py /app/work/synthetic
python scripts/pptx_inspect.py /app/work/synthetic/synthetic-template.pptx --json /app/work/synthetic/template-inspect.json --full
python scripts/pptx_inspect.py /app/work/synthetic/synthetic-start.pptx --json /app/work/synthetic/start-inspect.json --full
python scripts/pptx_engine.py build --plan /app/work/synthetic/build-plan.json --output /app/work/synthetic/built.pptx --change-log /app/work/synthetic/build-changes.json --audit /app/work/synthetic/build-audit.json --require-notes
python scripts/pptx_engine.py edit --source /app/work/synthetic/synthetic-start.pptx --operations /app/work/synthetic/edits.json --output /app/work/synthetic/edited.pptx --change-log /app/work/synthetic/edit-changes.json --audit /app/work/synthetic/edit-audit.json --require-notes
```

The generated build plan uses real inspected target layouts, explicit non-overlapping body/image geometry, proportional containment, native notes, and alternative text. Inspect JSON reports the starting deck's stable shape IDs/names (for example the synthetic notes and picture on slide 2), which must be used for `replace_image`/`delete_slide` operations rather than guessed names. `replace_image` swaps an existing picture's media atomically with proportional contain and preserved shape ID/name/alt text/notes; `delete_slide` (or adapt `drop_slides` with reasons) is the explicit orphan-safe way to satisfy a smaller fixed slide count. It is an executable interface example, not a formal-case output.

Export the selected PPTX itself to a fresh version directory:

```bash
python scripts/render_workflow.py export --pptx /app/work/synthetic/edited.pptx --output-dir /app/work/synthetic/rendered --report /app/work/synthetic/rendered/render.json
```

If LibreOffice/soffice is unavailable, render the actual PPTX with the runtime's `office-renderer` (and `pdf-render-tool` for PDF→PNG), place the real PDF/PNG files in `/app/work/synthetic/rendered` (PNG names ending in slide numbers), and verify them with the `verify` command below. Use `--allow-missing-pdf` only when no PDF can be produced, and record that limitation. The `edit` command also supports `add_textbox` for overlaying native editable text on image-only slides (see `references/engine-schema.md`).

After actually viewing every PNG, create an inspection JSON with one record per slide: `slide_number`, `status` (`pass`, `repaired`, or `issues`), `findings`, `observer`, `observation`, `inspected_at`, and the current `pptx_sha256`/`png_sha256` from the report. Verify with:

```bash
python scripts/render_workflow.py verify --pptx /app/work/synthetic/edited.pptx --pdf /app/work/synthetic/rendered/edited.pdf --png-dir /app/work/synthetic/rendered/previews --inspection /app/work/inspection.json --require-inspection --report /app/work/synthetic/rendered/final-check.json
```

`run_observer.py run --log ... --stage ... --context /app/work/synthetic/observation-context.json -- <command>` measures actual steps and artifact hashes. `summarize` reports only observed deltas for matching contexts and explicit numeric metric files; no score or baseline gain is inferred. Author tests are for maintenance only and are not required during official case execution; optional audits must not block a valid deliverable.
