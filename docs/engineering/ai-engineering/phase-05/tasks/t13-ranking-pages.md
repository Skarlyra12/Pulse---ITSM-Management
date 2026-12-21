Build the pages for variants: ranking, filter, one variant and cases

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
From a dataset, a reader can find its variants, filter them, open one, and follow every number to its cases and events.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T5 and T10 are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0039, ADR-0041, ADR-0012, ADR-0027. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/interface.md`, whole. **Its direction is approved with G1**, so work through Unslop's passes without stopping.
2. `docs/engineering/ai-engineering/phase-05/data-and-api.md`, section 3.
3. `apps/web/src/app/models/[id]/analytics/`, `apps/web/src/app/analytics-jobs/`, `apps/web/src/app/analytics/[id]/cases/`, `apps/web/src/lib/usePaged.ts` and `apps/web/src/lib/format.ts`: the patterns.
4. `tests/e2e/specs/analytics.spec.ts` and `tests/e2e/support/models.ts`.
5. `apps/web/src/test/variants/*`: the recorded answers of the API. If one that you need is missing, ask the coordinator; do not write it yourself.

## May edit
- `apps/web/src/app/variants/[id]/*`, only `page.tsx`
- `apps/web/src/app/variants/[id]/cases/*`, only `page.tsx`
- `apps/web/src/app/variants/[id]/variants/[number]/*`, only `page.tsx`
- `apps/web/src/app/variant-jobs/[id]/*`, only `page.tsx`
- `apps/web/src/app/variants/[id]/*`, only `page.test.tsx` and `apps/web/src/app/variants/[id]/cases/*`, only `page.test.tsx`: failed loads
- `apps/web/src/components/variants/`: the trace line, filter form, ranking, case table and their tests
- `apps/web/src/components/variants/*`, only `variants.module.css`
- `apps/web/src/components/JobState.tsx`: the labels of the new job
- `apps/web/src/app/datasets/[id]/page.tsx`: the section "Variants" and the `case` parameter
- `apps/web/src/app/datasets/[id]/EventsTable.tsx`: an initial case
- `apps/web/src/app/datasets/[id]/*`, only `RequestVariants.tsx`
- `apps/web/src/app/models/[id]/page.tsx`: one link
- `apps/web/src/lib/api.ts`: names for the generated types
- `apps/web/src/lib/*`, only `variants.ts` and `apps/web/src/lib/*`, only `variants.test.ts`: the address of a filter, and a share below 0.1%
- `tests/e2e/specs/*`, only `variants.spec.ts`
- `tests/e2e/support/models.ts`: request a grouping

## Must not edit
The API, the contracts, the global styles, the explorer and analytics pages.

## Constraints
- Real data only. A missing field in the contract goes to the coordinator, never into a workaround.
- The address holds the filter. An unreadable value loads nothing, and the message does not repeat it.
- A list that failed to load is never shown as an empty list (the lesson of TB-10).
- The shared `share` in `format.ts` stays as it is, because analytics and the explorer use it. These pages get their own function for "<0.1%".
- The job page links to the result of all three kinds of job, because T14 and T15 do not edit it.

## Acceptance evidence
- Component tests with the recorded responses: every state of section 3 of the interface specification; exclusions shown when they are not zero and hidden when they are (AC-11).
- End to end: import, find variants, filter, open a variant, a case and its events, by keyboard alone; a copied filter link; axe on every state at 1440, 390 and 320; no sideways scroll at 320.
- Unslop's checklist, item by item, as section 4 of the interface specification asks.
- `make check` passes; `make e2e` passes on the merged branch, with the stack that the owner allowed.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- The specification and the real data do not fit together.
- A number has no list to open.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: medium. Roles: engineer, independent-reviewer.
- Skills: unslop:unslop, unslop:unslop checklist only (read-only review). The direction in [the interface specification](../interface.md) is approved with G1, so there is no checkpoint.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
