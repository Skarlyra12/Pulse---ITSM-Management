Build the page for similar variants

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
A reader can group near-identical variants, sees how each differs in words, and cannot mistake what the grouping guarantees.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T11 and T14 are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0042, ADR-0012. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/interface.md`, "Similar variants" and sections 3 and 4.
2. `docs/engineering/ai-engineering/phase-05/data-and-api.md`, API "Clusters".
3. The components of T13 and T14.
4. `apps/web/src/test/variants/*`: the recorded answers of the API. If one that you need is missing, ask the coordinator; do not write it yourself.

## May edit
- `apps/web/src/app/variant-clusterings/[id]/*`, only `page.tsx`
- `apps/web/src/app/variant-clusterings/[id]/*`, only `page.test.tsx`: failed loads
- `apps/web/src/app/variants/[id]/*`, only `page.tsx`: the link or button
- `apps/web/src/components/variants/`: groups, differences, scope and their tests
- `apps/web/src/components/variants/*`, only `variants.module.css`
- `apps/web/src/lib/api.ts`: names for the generated types
- `tests/e2e/specs/*`, only `variants.spec.ts`
- `tests/e2e/support/models.ts`

## Must not edit
The API, the contracts, the global styles.

## Constraints
- The guarantee and the scope are visible without a click, at every width.
- A test fails if the page says "same", "identical", "equivalent" or "all within" about the members of a group (AC-10).
- Differences are fetched when a group is opened, not for the whole page.

## Acceptance evidence
- Component tests with the recorded responses: every threshold; two members at twice the threshold; both reasons for unavailable; variants left out for both reasons.
- End to end: group the variants, change the threshold by its link, open a difference and a member; axe at the three widths; keyboard alone.
- Unslop's checklist as in T13.
- `make check` passes; `make e2e` passes on the merged branch.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- The scope or a difference cannot be shown from the contract.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: medium. Roles: engineer, independent-reviewer.
- Skills: unslop:unslop, unslop:unslop checklist only (read-only review). The direction in [the interface specification](../interface.md) is approved with G1, so there is no checkpoint.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
