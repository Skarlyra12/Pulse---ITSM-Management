Validate the integrated Phase 04.1 branch and add the missing regression tests

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md` and `.claude/rules/ai-engineering.md` and
follow them, in particular "Committing", "Orca messages" and "npm in the sandbox".

## Goal
Establish with evidence, on the integrated phase branch, that TB-02, TB-03 and the approved
should items do what their specs say, that each new test fails on the old behaviour, and
that nothing that worked before broke; supply the gate results the reviewer (T9) and the
security auditor (T8) rely on.

## Base
- Branch: phase-04.1/hardening
- Commit: the phase branch head your worktree starts from, after T2, T3, T4 and T5 are
  merged; record it with `git rev-parse HEAD`, and the SHA each gate ran on.

## Context sources
Governed by: ADR-0038 (Proposed, T1), ADR-0028, ADR-0029, ADR-0030, ADR-0009, ADR-0012,
ADR-0032.

1. `docs/engineering/ai-engineering/phase-04.1/plan.md`, "Exit criteria" and "Review, QA and
   evidence"; the specs `t2-engine-tie-at-end.md`, `t3-unknown-activity-error.md`,
   `t4-web-traceability.md` and `t5-drilldown-bounds.md` in the same folder, and their
   handoff reports (the coordinator sends them to your Dispatch).
2. `docs/roadmap.md`, "Phase 04.1: Hardening" (exit criteria).
3. `docs/CODEBASE_MAP.md`, "Conventions" (tests) and "Gotchas".
4. `docs/engineering/ai-engineering/benchmarks/ep04/mutants.py`: the mutation method
   (mutate, run, restore in a `finally`).

## May edit
- `apps/api/tests/integration/test_analytics.py`
- `apps/api/tests/unit/test_analytics_engine.py`
- `apps/web/src/**/*.test.tsx`
- `tests/e2e/specs/analytics.spec.ts`
- `docs/engineering/ai-engineering/phase-04.1/evidence/*`: a new folder with the mutation
  script and one Markdown file, the gate table with the SHA each gate ran on, which T8 and
  T9 read

## Must not edit
Anything under `apps/api/src/` or `apps/web/src/` other than test files; fixtures'
expected values; contracts, migrations, lockfiles; ADRs and the threat model (T6, open in
parallel).

## Constraints
- Tests you add (TB-12 only where it touches this phase's changes):
  - the tie-at-end fixture through the real pipeline, in the fixture list of
    `test_stored_results_reproduce_the_hand_calculated_fixtures`;
  - a stored 1.0.0 result (inserted as Phase 04 stored it) is still listed and served
    unchanged after the version bump, and a new request with the same policy yields a new
    1.1.0 result;
  - the waiting time's `previous_completion` cites the event the engine used
    (`previous_event_id`), on the `lifecycle-pairs` analytics fixture.
- **Mutation check:** one mutant per correction, written into the tracked file and
  restored in a `finally`, as in the EP-04 kit: TB-02 (count paired same-instant
  starts again), TB-03 (put a name back into the detail), TB-05 (drop the `SET LOCAL`),
  TB-07 (drop the bound), TB-08 and TB-10 (revert the rendering branch). Each must be
  caught. `git status --short` is empty after the run.
- Run `make check` alone, never piped (AER-23).
- Stack: `make check` needs PostgreSQL and Redis (`make services`); `make e2e` needs the full
  stack (`make up`). Both need the owner's approval at the time; do not start or stop them.

## Acceptance evidence
A gate table (gate, command, result, evidence line) for:
- `python3 -I scripts/check_agent_config.py`;
- `make check` (agent configuration, Ruff, import-linter contracts, ESLint, mypy, tsc, web
  tests, API tests with coverage, contracts, notices);
- `npm run build`;
- `make e2e` (axe: 0 violations), or "not run" with the reason;
- `uv run alembic heads` in `apps/api`: one head, unchanged from the base;
- `git diff --stat <phase base>..HEAD -- packages/contracts apps/api/src/pulse/migrations apps/api/uv.lock package-lock.json THIRD_PARTY_NOTICES.md`: empty;
- the mutation results, each "caught";
- each spec's acceptance items, checked one by one, with traceability: every new figure or
  label resolves to its source events through the API (ADR-0012).

## Deliverable
Test commits on the task branch (`test(...)`), then one commit with the evidence folder
(after the gates; `python3 -I scripts/check_agent_config.py` still consistent), and a
handoff report in the format of
`docs/engineering/ai-engineering/templates/handoff-report.md` with the gate table and each
finding classified (defect with reproduction, missing test, flaky test, environment).

## Escalate when
- A defect needs a product code change (report it for an Engineer; do not fix it).
- A test can pass only by weakening an assertion, a budget or an invariant.
- A required gate cannot run here (stack, browsers); report it as not run.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-18):
- Tier: high (test code in two product areas: api:platform and web; governed by ADRs).
- Roles: architect, engineer, independent-reviewer. Here the QA Engineer fills the
  Engineer slot and edits tests only. Skills: none (test files only).
- Verification: this task is the verification for T2 to T5: its gate table goes to T8 and
  T9. The reviewer checks it and runs nothing.
- Codex: due (two product areas); deferred.

Placement: this machine (local), set up on this machine.
