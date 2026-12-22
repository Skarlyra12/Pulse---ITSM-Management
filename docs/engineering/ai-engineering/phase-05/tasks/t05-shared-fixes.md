Make scrolling tables reachable by keyboard and refuse nested cursors (TB-20 and TB-18, in part)

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
1. **TB-20, for this phase's pages:** one shared table wrapper that is focusable and named when it scrolls sideways.
2. **TB-18, the shared half:** a deeply nested cursor is refused with 400 `invalid-cursor`, never a 500.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after the owner approves G1. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0009, ADR-0020. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/technical-backlog.md`: TB-18 and TB-20.
2. `docs/engineering/ai-engineering/phase-05/g0-decision.md`: D9 limits this task.
3. `apps/api/src/pulse/pagination.py` and its test.
4. `apps/web/src/app/ui.module.css` (`.tableWrap`) and the two tables of the dataset page.
5. `docs/engineering/ai-engineering/phase-05/interface.md`, section 4.

## May edit
- `apps/api/src/pulse/pagination.py`: `decode_cursor` only
- `apps/api/tests/unit/test_pagination.py`
- `apps/web/src/components/*`, only `ScrollTable.tsx`
- `apps/web/src/components/*`, only `ScrollTable.test.tsx`
- `apps/web/src/app/datasets/[id]/page.tsx`: use the wrapper
- `apps/web/src/app/datasets/[id]/EventsTable.tsx`: use the wrapper
- `tests/e2e/specs/ingestion.spec.ts`: one check at a narrow width, and the XES import test deletes the dataset it imports (that part of TB-16)
- `docs/engineering/technical-backlog.md`: the rows TB-16, TB-18 and TB-20, to say what is done and what stays open

## Must not edit
The other tables and lists that these two rows name. `EventCursor` and the ingestion cursor (they stay in TB-18). The contracts.

## Constraints
- **Reproduce first:** a test with a deeply nested cursor on the base commit, and its result.
- The wrapper takes a required accessible name. It is focusable only while its content is wider than itself, so that keyboard users do not stop at tables that do not scroll.
- No visual change except the existing focus outline.
- Two commits, one per item, so that either can be dropped.

## Acceptance evidence
- Unit tests: a nested cursor; the wrapper with and without overflow. Both fail on the base commit.
- `make check` passes. The end-to-end check is written and reported as not run until T13's run.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- The fix needs a change of another page or of the cursor format.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: high. Roles: architect, engineer, independent-reviewer.
- Skills: unslop:unslop, unslop:unslop checklist only (read-only review). The direction in [the interface specification](../interface.md) is approved with G1, so there is no checkpoint.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
