# Stable organization method

## 1. Communicative brief and audience model

Represent the brief explicitly:

```json
{
  "occasion": "observed occasion",
  "audience": "observed audience",
  "goal": "observable understanding or decision",
  "duration_seconds": 0,
  "slide_count": 0,
  "language": "observed language",
  "prior_knowledge": ["only stated or clearly labeled assumptions"],
  "decision_criteria": ["what this audience must evaluate"],
  "fixed_requirements": ["template, sections, figures, Q&A, other"],
  "assumptions": []
}
```

Do not stereotype audiences. Derive emphasis from the actual brief: a progress meeting may need risks and next decisions; a defense may need contribution, method validity, and boundaries; a review may need evidence strength and alternatives. The same evidence can support different sequences, but not different facts.

Define the main takeaway in one calibrated sentence. If that sentence cannot be sourced, stop and revisit the material rather than polishing it.

## 2. Claim inventory and evidence calibration

Create atomic claims with exact source locators. Preserve study system/population, conditions, comparison, numerical precision, units, and qualifiers. Record contrary and null evidence that limits interpretation.

Use evidence-strength labels as planning metadata, not numerical scores:

- `direct`: the supplied evidence explicitly supports the bounded claim.
- `limited`: support exists but sample, design, scope, or uncertainty materially limits it.
- `indirect`: the claim depends on related rather than direct evidence; name the inferential step.
- `speculative`: explicitly identified hypothesis or future interpretation, not a result.
- `uncertain`: extraction/interpretation unresolved; exclude from firm main-path conclusions.

Do not average these labels into a score. A page title should not be stronger than its linked evidence. Keep limitations near the relevant result instead of isolated only at the end.

## 3. Selection by marginal communicative value

For each candidate page ask:

1. Does its claim advance the stated goal?
2. Can the audience interpret it with the planned prior pages?
3. Is the supporting visual/table directly tied to the claim?
4. Is it worth its presentation time compared with alternatives?
5. Does it introduce a question better handled in notes or backup?

Classify material as `main`, `backup`, `notes`, or `omit`, with reason and source IDs. Omission is a documented editorial decision, not evidence deletion. Never omit a caveat while retaining the claim it qualifies.

A typical argument is context/gap → question/contribution → method logic → ordered evidence → boundary → calibrated conclusion. Deviate when the audience and goal justify it; for example, progress reviews may foreground status and risk before detailed methods. Do not mechanically reproduce Abstract/Introduction/Methods/Results headings.

## 4. Page contracts and transitions

Each main page contract contains:

- stable `page_id` and intended slide number;
- narrative role (`opening`, `question`, `method`, `evidence`, `boundary`, `synthesis`, `close`, or `backup`);
- one primary claim and evidence-strength label;
- evidence IDs and exact visual source;
- minimal visible support;
- transition sentence explaining why the next page follows;
- notes objective and anticipated question IDs;
- allocated seconds.

The title is usually the primary claim, not a generic topic. Avoid pages with two independent “primary” results. If one visual supports two claims, distinguish them explicitly and decide whether one page can still make a single coherent point.

Transitions carry logic: “Because the comparison requires X, the next page explains the control,” not “Next I will discuss methods.” The opening establishes why the question matters; the close answers the opening at the same evidence strength.

## 5. Time and count budgeting

Use the exact case values. Build a nonnegative integer budget in seconds. Sum all main pages, including title and closing. Include Q&A separately unless the case explicitly includes it in the presentation duration. Any reserve must be explicit and included in the arithmetic.

Allocate time according to claim complexity and audience need, then test feasibility by drafting notes. Do not apply a fixed minutes-per-slide formula. If over budget, first remove redundant background and duplicated evidence, then move detail to notes/backup, then rebalance page count only if flexible.

When slide count is fixed, title, section dividers, conclusion, and backup pages all count unless the case says otherwise. Avoid empty section dividers that consume time without advancing the argument. If required content cannot fit readably, report the constraint conflict rather than pretending the plan is feasible.

For executable decks, enforce that count at the artifact boundary as well as in the plan: `build` checks generated slides against the plan's pages and `brief.slide_count`/`target_slide_count`; `edit` accepts `delete_slide` operations plus `target_slide_count` and refuses to save a mismatch; `adapt` preserves source slide count and rejects a conflicting target. Inspect the actual starting deck with `pptx_inspect.py` before choosing slides or shape selectors, and keep a snapshot because deletions/replacements change the package.

## 6. Speaker notes and Q&A

Notes should contain a short spoken opening, explanation of the evidence, caveat/uncertainty, transition, and timing cue. They should not be a second wall of text or an exact duplicate of visible bullets. Numbers and terms must match the slide.

Derive Q&A from actual vulnerabilities and audience criteria. A Q&A entry includes `question_id`, `question`, `why_likely`, `bounded_answer_points`, `source_locators`, `main_page_ids`, optional `backup_page_ids`, and `unknowns`. Never fabricate a response to fill a category.

Useful categories include mechanism, data origin, controls/comparators, assumptions/statistics, robustness, limitations/generalizability, and next step. Link backup pages only when they exist in the delivered deck. Otherwise put backup detail in the Q&A sidecar and label it not presented.

## 7. Closed-loop review

Trace both directions:

- Every main page has a goal-related role and supports the final takeaway.
- Every scientific claim, number, figure, and Q&A response has an actual source locator.
- Every important limitation is represented where it affects interpretation.
- Every expected high-priority audience concern has a main-page, notes, or Q&A treatment.
- Every page’s time and visual load are feasible, and the sum is exact.

After rendering, review the deck as an audience member: can each title be understood, does the visual prove the title at the stated strength, and does the next page answer the question just raised? Record actual changes and rerender affected pages. Structural checks do not certify narrative quality.
