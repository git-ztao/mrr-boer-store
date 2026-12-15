# SVG inventory and byte-preserving edits

Use this path for an SVG starting source or a source that must remain editable. It never replaces the supplied original.

## 1. Inspect before editing

```bash
python scripts/svg_inspect.py --source /app/work/source.svg --report /app/work/source-inventory.json
```

The report records source path/SHA-256/bytes, root dimensions/viewBox, counts, texts, shapes, groups, each group/shape `path`, existing stable IDs, and missing-ID counts. It refuses duplicate IDs and invalid/non-SVG XML.

If a required target has no ID, create an explicit derived working copy:

```bash
python scripts/svg_inspect.py --source /app/work/source.svg --report /app/work/source-inventory.json --output-with-ids /app/work/source-with-ids.svg
```

`--output-with-ids` never overwrites `--source`. It adds deterministic IDs such as `sci-text-0001` only to unlabelled selectable elements, leaves existing IDs/text/whitespace/geometry/styles intact, and records every assignment under `derived_copy.assigned_ids` (with `id`, `tag`, `path`, `text` and the derived copy's SHA-256). XML serialization/prefix formatting may differ from the original; keep the original and the derived copy. For text targets, note whether a `<text>` contains `<tspan>` children.

## 2. Apply explicit operations

```bash
python scripts/edit_svg.py --source /app/work/source-with-ids.svg --operations /app/work/edits.json --output /app/output/experimental_setup.svg --report /app/output/edit-report.json
```

`edits.json` is an object with a non-empty `operations` array. Each operation has `op`, a target (`target_id` for an element ID or `target: "root"` for root attributes), a non-empty `reason`, and optional `source_refs` (required and non-empty for text edits).

```json
{
  "operations": [
    {
      "op": "replace_text",
      "target_id": "sci-text-0003",
      "text": "P-101 pump (edited)",
      "source_refs": ["L1"],
      "reason": "Evidence-attributed label correction from source S1/L1."
    },
    {
      "op": "set_attribute",
      "target_id": "sci-rect-0001",
      "attribute": "stroke-width",
      "value": 2.4,
      "reason": "Layout-only emphasis; no scientific meaning changed."
    },
    {
      "op": "set_attribute",
      "target": "root",
      "attribute": "viewBox",
      "value": "0 0 900 600",
      "reason": "Root canvas confirmation matching the requested dimensions."
    },
    {
      "op": "remove_attribute",
      "target_id": "pump",
      "attribute": "data-layout-debug",
      "reason": "Remove stale layout annotation."
    }
  ]
}
```

Rules enforced by `edit_svg.py`:

- `replace_text` works on a leaf `text`/`tspan`/`title`/`desc` element or a `<text>` whose only children are `<tspan>` elements. For the latter, the new text is written into the first tspan and later tspans are emptied; tspan elements and IDs are retained. It refuses mixed direct text, nested markup, non-text elements, and the root element.
- `set_attribute` requires a scalar string/number value. `remove_attribute` removes the whole attribute, including quotes. `id`, `xmlns`, and `xmlns:*` cannot be changed. Known numeric attributes reject non-finite values; width/height/radius/stroke-width must be positive.
- All existing IDs must remain, and no duplicate ID may appear. Duplicate operations on the same target field, overlapping source spans, unknown IDs, malformed source/operations, and `source == output` are refused.
- `--overwrite` allows replacing an existing non-source output from an earlier edit; source is always protected.
- `tspan`-based edits do not reflow text. Inspect the render and adjust layout by a separate evidence-logged attribute edit or a native editor when needed.

## 3. Report and verification

The success report (`status: "pass"`) records `edit_mode`, `source` and `output` paths/SHA-256/byte lengths, operations-file SHA-256, each change (`before`, `after`, `reason`, `source_refs`), and preservation data (source ID list, `all_source_ids_retained`, editable text count). On any failure the CLI exits 2, writes an honest `status: "failed"` report when possible, and does not write the requested output.

After editing, always run `render_svg.py` on the output and open the real PNG/PDF. Compare component/edge semantics and inspect overflow, overlap, font substitution, legend agreement and scientific meaning; structural byte preservation cannot certify those. Refresh all output hashes in `result.json` and render logs after the last edit.
