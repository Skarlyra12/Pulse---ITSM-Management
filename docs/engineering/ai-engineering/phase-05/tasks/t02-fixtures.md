Move the hand-calculated variant fixtures into the test data

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
The fifteen approved fixtures are committed test data, before any engine exists, and every existing test still passes.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after the owner approves G1. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0039, ADR-0041, ADR-0042. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/fixtures/` (the source) and `docs/engineering/ai-engineering/phase-05/evidence/g1_spec_check.py` (how each file is read).
2. `datasets/synthetic/README.md`: how fixture folders are described.
3. `apps/api/tests/unit/test_analytics_engine.py`: one test reads every committed `events.csv`.

## May edit
- `datasets/synthetic/variant-fixtures/`
- `datasets/synthetic/README.md`
- `docs/engineering/ai-engineering/phase-05/fixtures/`: removed here, because one copy is enough
- `docs/engineering/ai-engineering/phase-05/evidence/g1_spec_check.py`: the folder path only
- `docs/engineering/ai-engineering/phase-05/plan.md`: links to the fixtures only
- `docs/engineering/ai-engineering/phase-05/evidence/README.md`: links to the fixtures only
- `apps/api/tests/unit/test_analytics_engine.py`: only if its all-datasets test needs the new folders listed

## Must not edit
Every expected value. Every other dataset. Product code.

## Constraints
- You do not take T4, T8 or T9 afterwards: you have seen the check script.
- Move with `git mv`, byte for byte.
- **If you disagree with an expected value, stop and report it.** Do not correct it yourself.
- If the all-datasets analytics test reports a case of a new fixture, work out by hand from ADR-0038 whether that is correct before you list it, and show the calculation in the handoff.

## Acceptance evidence
- `git diff -M --stat` shows pure renames for the fixtures.
- `python3 docs/engineering/ai-engineering/phase-05/evidence/g1_spec_check.py` (Python 3.12 or later) reports 0 differences.
- `make check` passes.
- The coordinator's secret scan of the branch reports nothing.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- An expected value looks wrong.
- An existing test fails for another reason than the listing above.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: medium. Roles: engineer, independent-reviewer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
