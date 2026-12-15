---
name: paper-to-academic-ppt
description: >-
  Use when asked to turn a research paper or fixed research materials into an editable academic PPTX for a specified audience, duration, slide limit, master/layout template, or starting deck, with slide-level claims, faithful figures/tables/citations, speaker notes, evidence locations, and rendered previews. Also use for source-preserving adaptation of such decks. Do not use for general copywriting, paper peer review or new scientific conclusions, graphical-abstract artwork, apparatus diagrams, statistical reanalysis, or a decorative presentation without paper-linked evidence.
---

# Paper to evidence-mapped academic presentation

Reorganize the paper into a speakable argument; do not paste section-by-section summaries. Each slide carries one bounded claim, every scientific claim/figure/table/formula maps to a precise paper location, citations remain faithful, and the delivered PPTX uses the actual required master/layout and stays editable. A technical audit never certifies presentation science or quality.

## 官方运行时快速路径（Official runtime quick path，优先执行）

1. **检查实际输入。** 读取 `/input/case.json`、`/input/task.md`、真实论文/材料/图片资产、实际模板、实际起始 deck（如有）和 `environment/resources.yaml`。记录精确 `case_id`、**原始 `output_contract` 的全部字段与类型**（mapping / list / 内嵌 JSON 字符串 / JSON-Schema 风格都可能出现）、任务类型（create/edit/adapt）、契约要求的文件名、固定听众、时长、页数、引用与 full-source/uncertainty 规则。**对实际模板和实际起始 deck 运行 `python scripts/pptx_inspect.py <pptx> --json /app/work/inputs/<name>-inspect.json --full`**，从真实输出读取 slide size、全部 master/layout 的精确名称与 `global_index`、占位符 `idx`/`type`/几何、每页 shape ID/name、表格/图表/图片与 notes；不要凭文件名、标签或旧经验猜 layout 索引或 shape 选择器。检查真实文件、母版/布局/占位符/备注，不凭文件名或标签臆测。
2. **提前 scaffold 并快照输入。** 重任务之前运行 `python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json`，保留原始契约与诚实 partial；把输入复制到 `/app/work` 并记录 SHA-256，绝不修改原件。草稿放 `/app/work`，最终产物放 `/app/output`。
3. **做最小真实 deck 改动/构建。** 新建 deck 必须基于实际提供的模板（`build_deck.py --template`，模板自带示例页时先检查再用 `--remove-template-slides --template-slide-reason` 显式移除）；edit/adapt 必须基于实际提供的起始 deck（`build_deck.py --starting-deck`），不得另造通用 pptx。`deck.json` 的 `layout` 必须取自 inspect 的真实唯一名称或零基 `global_index`（多 master 按 presentation 顺序展平）；起始 deck 适配必须用 `source_slide` 一一映射，固定页数小于起始页数时只能显式写 `dropped_source_slides: [{"source_slide": N, "reason": "..."}]`（其余源页一一映射，构建器只删除被显式列出的页及其独占 notes/图表/媒体，不静默删页）。保留论文自有证据、数字/单位/图号/图注/引用、原生备注和可编辑文字/图片对象，不把整页压成位图；每个保留输出页的备注由规格中的 `notes.text` 写入标准原生备注部件并替换该页备注正文（起始页原有备注须原样写入 `notes` 才能保留；原本没有 notes 的起始页会创建标准 notes 部件），已有独立对象保持不变。若构建器的严格 deck-spec 校验阻塞交付，可用已安装 `python-pptx` 直接在同一实际模板/起始 deck 上做最小原生可编辑构建，并保留 `deck.json`/证据记录和未通过校验项。尽早把真实可编辑 PPTX 写入 `/app/output`，之后原子增量改进。
4. **渲染实际 PPTX。** 优先 `python scripts/render_workflow.py export --pptx <实际pptx> --output-dir <新的版本目录> --report ...`（LibreOffice/soffice → PDF → pdftoppm，缺 pdftoppm 时脚本会尝试 PyMuPDF 栅格化）。若环境没有 LibreOffice/soffice，改用实际可用的运行时工具：`office-renderer` 渲染实际 PPTX 为 PDF/PNG，`pdf-render-tool` 把实际 PDF 转为逐页 PNG，`browser-automation` 仅作最后兜底预览；把实际 PDF/PNG 放入 `/app/output`（PNG 文件名以页码结尾），再用 `render_workflow.py verify` 校验页数/哈希。
5. **查看真实预览并如实记录。** 以可读比例查看最终每页 PNG，记录绑定当前 PPTX/PNG SHA-256 的逐页观察（`slide_number`, `status`, `findings`, `observer`, `observation`, 带时区的 `inspected_at`, `pptx_sha256`, `png_sha256`），运行 `render_workflow.py verify --require-inspection`。发现溢出/字体/裁切/缺字/引用遮挡时优先修复；无法修复或没有渲染器时如实标 `issues`/partial 并说明限制，不伪造观察。
6. **按原始契约收尾并停止。** 把选定的最终 PPTX、PDF、逐页 PNG、deck/evidence 映射和必要日志复制到 `/app/output`，文件名遵循契约（无指定时默认 `academic_presentation.pptx`、`academic_presentation.pdf`、`slides/slide-01.png`）。用真实 `case_id`、全部原始契约字段、实际产物路径与哈希、sources、uncertainty/limitations、change_records、status 完成 `result.json`，运行 `python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind deck`。交付成立后即停止，不把 64 请求/900 秒预算耗在可选审计上。

> 作者测试（`python -m unittest discover -s tests`）仅供 Skill 维护，官方 case 执行时不是必需步骤。`validate_deck.py`、`audit_pptx.py`、`run_observer.py` 及高级校验属于可选质量增强：若某个可选检查失败或会阻塞有效交付，记录未解决项后继续交付真实 PPTX/PDF/PNG/result.json，不因可选工具而放弃有效产物。

## Trigger boundary

Use when the task turns actual paper/research material into an evidence-mapped academic deck, or makes a source-preserving slide revision/adaptation under fixed audience, duration, slide count, template, and starting-deck constraints. Do not use for literature review, peer review, new scientific conclusions, graphical abstracts, statistical reanalysis, or decorative decks without paper evidence.

## Runtime, inputs, and outputs

- Read `/input/case.json`, `/input/task.md`, actual `/input/materials` and `/input/resources`, and `environment/resources.yaml` when present. Resolve all skill resources relative to the installed `SKILL.md` (evaluator installs at `/skills/weekly-skill`); do not rely on authoring paths.
- Work in `/app/work`; final artifacts and `result.json` belong in `/app/output`. Never install globally, use credentials, upload, or claim unobserved software.
- `output_contract` may be a mapping, list, JSON string, or JSON-Schema-like object. Preserve every original field name and declared type; never replace the case result schema with the deck spec.
- Default outputs unless the contract overrides: `result.json`, `academic_presentation.pptx`, `academic_presentation.pdf`, `slides/slide-01.png` onward, `deck.json`, `evidence.csv`, optional audit/render/change logs.

## Core quality rules（完成标准）

- **Narrative:** one bounded claim per slide, ordered as a speakable argument selected for the fixed audience/time; not paragraph transfer.
- **Evidence:** each claim, bullet, figure/table/equation, limitation and note carries precise paper/data locators (page/section/figure/panel/table row) and short excerpts. Keep numbers, units, conditions, comparison direction, and figure labels intact.
- **Ownership:** distinguish paper-owned results from prior work, proposed mechanisms and schematic illustrations; never present a schematic as measured data or others' work as this paper's result.
- **References:** faithful citations from supplied metadata; never invent DOI/title/authors/venue; each slide carries a short intelligible citation/locator.
- **Editable + template fidelity:** use real template layouts/placeholders or the actual starting deck; text stays native text, figures stay separate pictures, speaker notes stay native and add transitions/qualifications instead of repeating bullets.
- **Fixed constraints:** exact slide count; allocated seconds sum within duration; if content conflicts with fixed count/time, prioritize central evidence and disclose exclusions rather than exceeding limits.
- **Uncertainty:** record unreadable PDFs, image-only equations/slides, missing figures, missing fonts, placeholder mismatch, or export failure explicitly; never redraw data or invent missing values.

## Optional advanced tools (use when useful, never block delivery)

| Tool | Purpose |
|---|---|
| `scripts/pptx_inspect.py` | Read-only structural inventory of the actual template/starting deck: slide size, every master/layout name + `global_index`, placeholder idx/type/geometry, per-slide shape IDs/names/boxes, tables/charts/pictures, alt text and notes. Run before planning; it does not certify fit or science. |
| `scripts/validate_deck.py` | Structural/evidence validation and source SHA-256 check; strict schema, optional before build. |
| `scripts/build_deck.py` | Real `python-pptx` builder with explicit text fit, aspect-preserving figures, alt text, native notes, template layouts (global index across all masters) and starting-deck adaptation; rejects overflow/collisions. Supports explicit template sample-slide removal and explicit `dropped_source_slides` for a smaller fixed count. |
| `scripts/audit_pptx.py` | Package audit: native text/notes/images, named/indexed layouts, bounds, overlap/overflow estimates. |
| `scripts/render_workflow.py` | Real PPTX→PDF→PNG export; `verify` checks external/own PDF+PNG counts, hashes, and hash-bound per-slide inspection; `--allow-missing-pdf` only for genuinely PDF-less fallback. |
| `scripts/contract_guard.py` | `scaffold` early contract-preserving partial; `validate` final contract/artifact/hash check. |
| `scripts/check_result.py` | Checks exact case ID, original contract fields/types, provenance, and real `.pptx/.pdf/.png` signatures. |
| `scripts/run_observer.py` | Optional measured wall time/exit status/hashes/request counts and matched-context summaries; never an official score. |

References: `references/method.md` (narrative/evidence/template/rehearsal method), `references/deck-schema.md` (spec, inspect-first layout index, explicit dropped source slides, and evidence invariants), `references/runtime-export.md` (runtime, external renderer fallback, recovery), `examples/README.md` (synthetic reusable fixture, never official material), `SUBMISSION.md` (submission statement).

## Realistic failure handling

- **No LibreOffice/soffice:** use `office-renderer` / `pdf-render-tool` / `browser-automation` as in quick path step 4; verify real files with `render_workflow.py verify`. If neither PDF nor PNG can be produced, keep the editable PPTX and mark rendering unresolved as partial.
- **Image-only slides/equations:** preserve the original image, do not claim its internal marks are editable; overlay native text/notes when needed and disclose image-only content in evidence/uncertainties.
- **Template has sample slides:** inspect them; for a new deck remove only with explicit `--remove-template-slides --template-slide-reason` (logged), never silently.
- **Template has multiple masters or duplicate layout names:** use `pptx_inspect.py` layout catalog; builder layout indices are zero-based `global_index` across masters in presentation order, and duplicate names are rejected as ambiguous so use `global_index`.
- **Starting deck has full-bleed background / image-only canvas:** the builder preserves it and layers editable text/citations; log any intentional overlap.
- **Starting deck has no notes or fewer/more slides than the fixed count:** missing notes are created as standard native notes for kept slides; extra source slides are never dropped silently — only explicit `dropped_source_slides` with reasons are removed (and their exclusive notes/charts/media pruned), otherwise fix the plan or preserve mode and disclose the conflict.
- **Missing font/placeholder/figure:** use documented fallback, record requested vs observed font and layout exceptions; never invent the missing asset.
- **Output-contract variation:** accept mapping/list/JSON-string/schema-like contracts; keep unknown keys and declared types; honor contract filenames first, defaults second.
- **Fixed slide/time count conflict:** never silently exceed or reduce slide count; trim secondary detail to notes/backup only when permitted, otherwise disclose the conflict.
- **Late failure:** keep last valid snapshot and partial result; never delete evidence of a failed attempt.

## Self-check for maintainers (not required during official case execution)

`python -m unittest discover -s tests -v` runs synthetic interface tests only. Before claiming completion in an actual run, confirm: exact case ID and contract fields; fixed audience/time/slide count; paper-owned claims vs prior work/schematics; every claim/figure/citation/note evidence-mapped; faithful references; native editable objects and notes; actual template/starting deck used; real PDF/PNG rendered and inspected or honestly recorded as unresolved; truthful status/sources/uncertainties/limitations/changes/hashes.

## Minimal invocation — illustrative only, not an official case or output

```bash
python scripts/contract_guard.py scaffold --case /input/case.json --result /app/output/result.json
# Inspect the actual template and/or starting deck first (read-only, real structure):
python scripts/pptx_inspect.py /input/resources/template.pptx --json /app/work/inputs/template-inspect.json --full
python scripts/pptx_inspect.py /input/resources/start.pptx --json /app/work/inputs/start-inspect.json --full
# New deck from the actual supplied template (use exact inspected layout name or global_index):
python scripts/build_deck.py /app/work/deck.json --template /input/resources/template.pptx --output /app/output/academic_presentation.pptx
# Or adapt the actual starting deck (one-to-one source_slide; explicit dropped_source_slides only if fixed count is smaller):
python scripts/build_deck.py /app/work/deck.json --starting-deck /input/resources/start.pptx --output /app/output/academic_presentation.pptx
python scripts/render_workflow.py export --pptx /app/output/academic_presentation.pptx --output-dir /app/work/render/v001 --report /app/work/render/v001/render.json
python scripts/render_workflow.py verify --pptx /app/output/academic_presentation.pptx --pdf /app/output/academic_presentation.pdf --png-dir /app/output/slides --inspection /app/output/inspection.json --require-inspection --report /app/output/render-verification.json
python scripts/check_result.py --case /input/case.json --output-dir /app/output --kind deck
```

Any renderer command depends on tools actually discovered at runtime and must be recorded; never simulate a render.
