Build the pages for reference models, the check and its result, with the first part of the end-to-end suite

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
A reader can import a model, see why one is refused, check a dataset against a model, follow the job, and read the result: the three verdicts with their denominators, both fitness figures, what is not assessed and which limits were reached. The forms table and the pages below the result are T12b's.

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T10a is merged and the owner has applied both migrations with `make up`. Record it with `git rev-parse HEAD`. T10b may be running beside you: you do not need its operations and do not wait for it.

## Context sources
Governed by: ADR-0045, ADR-0044, ADR-0046, ADR-0012, ADR-0026. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/interface.md`, whole. **It is approved with G1**: work through it without stopping for the direction. Its opening says which pages are yours.
2. `docs/engineering/ai-engineering/phase-05/interface.md`, sections 1 and 4: the direction and the rules that still hold.
3. `docs/engineering/ai-engineering/phase-06/data-and-api.md`, section 4: the shapes, "Reference models (T9)", "Checks and results (T10a)", the table "Every number of the interface, and where it comes from" (the rows Dataset, Models, One model, Result and Job), and the errors.
4. `apps/web/src/components/variants/` and the pages under `apps/web/src/app/variants/` and `apps/web/src/app/variant-jobs/`: the patterns. `apps/web/src/lib/usePaged.ts` and `apps/web/src/lib/format.ts`.
5. `tests/e2e/specs/variants.spec.ts` and `tests/e2e/support/models.ts`.
6. The recorded answers of the API that T9 and T10a committed under `apps/web/src/test/`. If one that you need is missing, ask the coordinator; do not write it yourself.

## May edit
- `apps/web/src/app/`: only the new folders reference-models, conformance-jobs and conformance; in conformance only the result page and its test
- `apps/web/src/components/`: only the new folder conformance, with its components, their tests and one style module
- `apps/web/src/components/JobState.tsx`: the labels of the new job
- `apps/web/src/app/datasets/[id]/page.tsx`: the section "Conformance"
- `apps/web/src/app/datasets/[id]/`: only the new file RequestConformance.tsx
- `apps/web/src/lib/api.ts`: names for the generated types of T9 and T10a
- `apps/web/src/lib/`: only the new files conformance.ts and conformance.test.ts
- `tests/e2e/specs/`: only the new file conformance.spec.ts
- `tests/e2e/support/models.ts`: import a model and request a check

## Must not edit
The API, the contracts, the global styles, `apps/web/src/components/variants/` and every other page. The pages of one form, activities, cases and one case, and the forms table of the result page, are not written here.

## Constraints
- **Your pages:** the dataset's section "Conformance" and the request; the list of models with the import and its refusals; one model with its outline and its deletion; the job; the result page, sections 1 to 5 of the interface ("the question" down to "limits that were reached").
- **Links that lead to T12b's pages** (cases, forms, activities) are written here with the addresses that the interface fixes, and every number that the interface makes a link is one. Their pages arrive with T12b; your end-to-end part does not follow them.
- Real data only. A missing field in the contract goes to the coordinator, never into a workaround. **Every number you show is a member of an answer** (the table of the data design); none is counted in the browser from a list.
- **The words of the interface specification, section 3, exactly.** The three verdicts are always shown together, zero counts included. An undetermined case is never counted or shown as conforming. A verdict is a word, never a colour or an icon alone.
- A figure is its two whole numbers. A population that is empty shows the sentence, never a number.
- **A refusal** shows the sentence of its rule with the limit, the count and the position that the API sent, and never a name from the document. For the last rule the sentence follows `exceeded`. A body over the limit shows the platform's own sentence.
- The address holds the state. An unreadable value loads nothing, and the message does not repeat it.
- A list that failed to load is never shown as an empty list.
- The outline of a model is nested lists with words. It is not a diagram.
- End-to-end runs use `make app-refresh`; the coordinator or QA runs `make e2e`.

## Acceptance evidence
- **AC-11, your pages.** Component tests with the recorded responses: every state of the interface specification, section 4, that these pages have; the verdict paragraph with every denominator and with zero counts; the sentence on what a verdict says (owner, G1); both fitness figures, also with an empty population and with deviating cases left out, with the rate over the decided cases and the possible range as two statements, also when no case is undetermined; each line of "what is not assessed"; each budget sentence by scope; a refused model for each rule, both sentences of the last rule, and the body limit; the outline; the refused deletion.
- **AC-15, your pages.** End to end, part 1: import a model and a refused one, check the noisy ITSM dataset against its scenario's model, follow the job to the result, read the verdict paragraph, open the model and meet the refused deletion, by keyboard alone; the read-only demo; axe on every page and state of this task at 1440, 390 and 320; no sideways scroll at 320.
- The checklist that closes the Phase 05 interface specification, item by item, for these pages.
- `make check` passes; `make e2e`, the whole suite, passes on the merged branch.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`. The report lists the components and helpers that T12b is to reuse.

## Escalate when
- The specification and the real data do not fit together.
- A number has no member in an answer.
- A sentence of section 3 cannot be shown as written.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier medium; engineer with the Unslop skill, then the Claude independent-reviewer with Unslop's checklist; Codex not needed; retrieval off (this spec names its ADRs). **The direction is approved:** the interface specification carries the direction of Phase 05 unchanged and was approved with G1, so the engineer does not stop for Unslop's direction step and uses the skill's passes and checklist on the new pages only. No generated image, no sample data, no snapshot or story script. The coordinator runs the gates on the delivered commit.

Started from the merge of T10a before the migrations were applied to the shared database (coordinator, 2026-12-24): the component work needs no stack. The end-to-end part is written in this task and run by the coordinator after the owner's `make up`.

Placement: this machine (local), set up on this machine.
