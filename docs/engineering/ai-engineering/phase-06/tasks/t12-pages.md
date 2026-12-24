Build the conformance pages and their end-to-end suite

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
A reader can import a model, check a dataset against it, read the three verdicts with their denominators, and follow every number to its cases, every deviation to its record.

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T10 is merged and the owner has applied both migrations with `make up`. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0045, ADR-0044, ADR-0046, ADR-0012, ADR-0026. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/interface.md`, whole. **It is approved with G1**: work through it without stopping for the direction.
2. `docs/engineering/ai-engineering/phase-05/interface.md`, sections 1 and 4: the direction and the rules that still hold.
3. `docs/engineering/ai-engineering/phase-06/data-and-api.md`, section 4.
4. `apps/web/src/components/variants/` and the pages under `apps/web/src/app/variants/`: the patterns, the trace line among them. `apps/web/src/lib/usePaged.ts` and `apps/web/src/lib/format.ts`.
5. `tests/e2e/specs/variants.spec.ts` and `tests/e2e/support/models.ts`.
6. The recorded answers of the API that T9 and T10 committed under `apps/web/src/test/`. If one that you need is missing, ask the coordinator; do not write it yourself.

## May edit
- `apps/web/src/app/`: only the new folders reference-models, conformance and conformance-jobs, with their pages and page tests
- `apps/web/src/components/`: only the new folder conformance, with its components, their tests and one style module
- `apps/web/src/components/JobState.tsx`: the labels of the new job
- `apps/web/src/app/datasets/[id]/page.tsx`: the section "Conformance"
- `apps/web/src/app/datasets/[id]/`: only the new file RequestConformance.tsx
- `apps/web/src/lib/api.ts`: names for the generated types
- `apps/web/src/lib/`: only the new files conformance.ts and conformance.test.ts
- `tests/e2e/specs/`: only the new file conformance.spec.ts
- `tests/e2e/support/models.ts`: import a model and request a check

## Must not edit
The API, the contracts, the global styles, `apps/web/src/components/variants/` and every other page.

## Constraints
- Real data only. A missing field in the contract goes to the coordinator, never into a workaround.
- **The words of the interface specification, section 3, exactly.** The three verdicts are always shown together, zero counts included. An undetermined case is never counted or shown as conforming. A verdict is a word, never a colour or an icon alone.
- Every list of deviations carries the sentence that another explanation can be equally short.
- A figure is its two whole numbers. A population that is empty shows the sentence, never a number.
- The address holds the state. An unreadable value loads nothing, and the message does not repeat it. A case ID is a query parameter.
- A list that failed to load is never shown as an empty list.
- The trace line of the variants pages is not edited. The form line and the alignment line are components of their own that follow its markup and rules.
- End-to-end runs use `make app-refresh`; the coordinator or QA runs `make e2e`.

## Acceptance evidence
- Component tests with the recorded responses: every state of the interface specification, section 4; each verdict, reason and mark with its sentence; the verdict paragraph and both fitness figures, also with an empty population; a refused model for each rule; a deviating form with and without an alignment (AC-11).
- End to end: import a model, check a dataset, open the result, a form, the cases of a verdict, one case and its events, by keyboard alone; a copied link; the read-only demo; axe on every page and state at 1440, 390 and 320; no sideways scroll at 320 (AC-15).
- The checklist that closes the Phase 05 interface specification, item by item.
- `make check` passes; `make e2e` passes on the merged branch.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- The specification and the real data do not fit together.
- A number has no list to open.
- A sentence of section 3 cannot be shown as written.

## Route
Obtained with `scripts/agent_routing.py` when the task starts, and recorded here then.

Placement: this machine (local), set up on this machine.
