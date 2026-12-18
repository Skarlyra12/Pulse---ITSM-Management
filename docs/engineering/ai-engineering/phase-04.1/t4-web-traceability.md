Show where each waiting time starts, report failed loads truthfully, and show each result's engine version (TB-08, TB-10)

## Role
engineer. Read `.claude/agents/engineer.md` and `.claude/rules/ai-engineering.md` and follow
them, in particular "Committing", "Orca messages" and "npm in the sandbox".

## Goal
Three web corrections, each traced to its source data:
1. **TB-08.** The executions table names, for each waiting time, the earlier execution it
   was measured from (`previous_completion`, already in the contract).
2. **TB-10.** The model analytics page never states that no activity ends or starts a case
   when that list failed to load, says which load failed, and blocks the request while the
   end-activity list is unreadable.
3. **TB-02 consequence.** The model's results list shows each result's algorithm and
   version, so a 1.0.0 result and a 1.1.0 result with the same policy can be told apart.

## Base
- Branch: phase-04.1/hardening
- Commit: the phase branch head your worktree starts from, after T1 is merged; record it
  with `git rev-parse HEAD` before you change anything

## Context sources
Governed by: ADR-0012, ADR-0032, ADR-0029 (waiting), ADR-0030 (versions), ADR-0007.

1. `docs/engineering/ai-engineering/phase-04.1/plan.md`, "Design per item", TB-08, TB-10
   and TB-02 (stored results).
2. `docs/engineering/technical-backlog.md`, TB-08 and TB-10; review findings 9 and 11 in
   `docs/engineering/ai-engineering/readiness/phase-04-review.md`.
3. `docs/CODEBASE_MAP.md`, "Analytics web (Phase 04)", "Web" and "Conventions".
4. Code: `apps/web/src/app/analytics/[id]/activities/[nodeId]/ExecutionTable.tsx`,
   `apps/web/src/app/models/[id]/analytics/page.tsx`,
   `apps/web/src/app/models/[id]/analytics/RequestAnalytics.tsx`,
   `apps/web/src/components/analytics/text.ts`, `apps/web/src/lib/format.ts`,
   `apps/web/src/lib/api.ts`; the types `ExecutionView`, `EventRefView` and
   `AnalyticsResultSummary` in `packages/contracts/src/schema.d.ts` (read only).
5. Tests: `apps/web/src/components/analytics/analytics.test.tsx`,
   `tests/e2e/specs/analytics.spec.ts`.

## May edit
- `apps/web/src/app/analytics/[id]/activities/[nodeId]/ExecutionTable.tsx`
- `apps/web/src/app/models/[id]/analytics/page.tsx`
- `apps/web/src/app/models/[id]/analytics/RequestAnalytics.tsx`
- `apps/web/src/app/models/[id]/analytics/*.tsx`: one new component, if the results table
  is extracted to make it testable
- `apps/web/src/components/analytics/text.ts`
- `apps/web/src/components/analytics/analytics.test.tsx`
- `apps/web/src/app/models/[id]/analytics/*.test.tsx`: new tests next to the components
- `tests/e2e/specs/analytics.spec.ts`

## Must not edit
`packages/contracts/` (the fields exist; no contract change), the API, the explorer
(`apps/web/src/components/explorer/TimeMeasure.tsx` stays as it is), the bottleneck list
(TB-09 is not in scope), styles outside the files above, `package.json` and the lockfile.

## Constraints
- **Approved design direction (submitted with the plan for G1):** no visual redesign.
  Reuse the existing classes of the page's CSS modules; new text in the page's existing
  voice; no new colours, icons, images or sample data. Unslop's audit is limited to the
  elements this task changes; no other element is restyled.
- **Waiting cell:** the duration, then the earlier execution's activity and completion time
  (and resource when present) from `previous_completion`; nothing when there is no waiting
  time. There is no event page in the app, so add no link and no route.
- **Load failures:** each list's failure has its own message; "No activity ends a case in
  this model" (and the start variant) appears only when that list loaded and was empty;
  submission is disabled with a stated reason while the end-activity list is unreadable.
  A failed results list does not produce the activities notice.
- **Results list:** a column with `{algorithm} {algorithm_version}` per result.
- Types come from the contract (`@/lib/api`); no hand-typed copies.
- Keep the accessibility checks green (axe in the end-to-end suite); tables keep their
  header cells and the notices their roles.

## Acceptance evidence
- Vitest: a row with `previous_completion` shows its activity and time; a row without it
  shows no source; a failed end list renders the failure message, not "No activity ends a
  case", and a disabled submit; a failed results list does not render the activities
  notice; the results table renders the engine version. Each test fails on the base commit
  (quote the failing assertion).
- `make lint`, `make typecheck` and `make test-web` pass; `npm run build` passes.
- The end-to-end spec asserts, on the o2c-small data it already imports, that a waiting
  cell names its earlier execution and that the results list shows the engine version. Running it needs
  the full stack (owner-approved); if it is not up, report `make e2e` as not run (T7 runs it).
- `git diff --stat` shows no path outside *May edit*.

## Deliverable
Small commits on the task branch (`fix(web): ...`, `test(web): ...`) and a handoff report in
the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A correction needs a contract field that does not exist, an API change or a new route.
- Unslop's audit proposes changes beyond the elements listed in the goal.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-18):
- Tier: medium (product code in the web app; governed by ADRs).
- Roles: engineer, independent-reviewer.
- Skills: engineer `unslop:unslop`; independent-reviewer its checklist only (read-only).
  Rules: the checkpoint is met by the approved direction above; no generated images and
  no sample data; axe and the existing tests stay green; Unslop's snapshot and story
  scripts are not used.
- Verification: the coordinator runs the gates on the commit under review and records the
  results; the reviewer checks those results and runs nothing. QA re-runs them in T7.
- Codex: not needed.

Placement: this machine (local), set up on this machine.
