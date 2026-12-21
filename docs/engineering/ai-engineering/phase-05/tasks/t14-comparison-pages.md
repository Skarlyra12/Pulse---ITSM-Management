Build the pages for comparisons

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
A reader can compare two filters, read what changed in plain sentences and in one table, and open every number.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T13 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0041, ADR-0039, ADR-0012. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/interface.md`, "Compare", "Comparison" and sections 3 and 4.
2. `docs/engineering/ai-engineering/phase-05/data-and-api.md`, API "Comparison".
3. The components of T13.
4. `apps/web/src/test/variants/*`: the recorded answers of the API. If one that you need is missing, ask the coordinator; do not write it yourself.

## May edit
- `apps/web/src/app/variants/[id]/compare/*`, only `page.tsx`
- `apps/web/src/app/variant-comparisons/[id]/*`, only `page.tsx`
- `apps/web/src/app/variant-comparisons/[id]/cases/*`, only `page.tsx`
- `apps/web/src/app/variant-comparisons/[id]/*`, only `page.test.tsx`: failed loads
- `apps/web/src/app/variants/[id]/*`, only `page.tsx`: the link
- `apps/web/src/components/variants/`: comparison form, sentences, table, bars and their tests
- `apps/web/src/components/variants/*`, only `variants.module.css`
- `apps/web/src/lib/api.ts`: names for the generated types
- `apps/web/src/lib/*`, only `variants.ts` and `apps/web/src/lib/*`, only `variants.test.ts`
- `tests/e2e/specs/*`, only `variants.spec.ts`
- `tests/e2e/support/models.ts`

## Must not edit
The API, the contracts, the global styles.

## Constraints
- "New" and "disappeared" only when `reads_as_change` is true. Certain and unsure common variants are two numbers, never one (G1-8). No text presents the recorded order as proven.
- **An undetermined or unchecked variant is never counted, coloured or worded as new or disappeared.**
- The bars repeat numbers that are in the row, on one scale for the whole comparison (`largest_share`).
- No red or green for a class.

## Acceptance evidence
- Component tests with the recorded responses: every class, and unsure rows; the sentence for each combination of totals; one side empty; the limit reached; `could_be` equal to the row's own variant.
- End to end: compare two periods, narrow to one class, open the cases of a side, open the comparison again from its link with the same numbers; axe at the three widths; keyboard alone.
- Unslop's checklist as in T13.
- `make check` passes; `make e2e` passes on the merged branch.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A sentence would claim more than ADR-0041 allows.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: medium. Roles: engineer, independent-reviewer.
- Skills: unslop:unslop, unslop:unslop checklist only (read-only review). The direction in [the interface specification](../interface.md) is approved with G1, so there is no checkpoint.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
