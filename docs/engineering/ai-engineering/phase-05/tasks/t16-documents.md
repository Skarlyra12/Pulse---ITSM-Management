Bring the threat model, module map and glossary up to date

## Role
architect. Read `.claude/agents/architect.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
The living documents describe the variants module as it was built, and nothing that was not built.

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T12 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0039, ADR-0040, ADR-0041, ADR-0042. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/plan.md`, sections 2, 8 and 11, and the merged code: where they differ, the code is described and the difference reported.
2. `phase-05-variants.md` in `docs/benchmarks/` (T7, T12).
3. The sections B8 to B10 of the threat model: the form and the test names.

## May edit
- `docs/security/threat-model.md`: a section for process variants, its assets and its boundary
- `docs/architecture/domain-modules.md`: section 6
- `docs/architecture/glossary.md`: step, sequence, variant, form, order-dependent, order-compatible, case filter, borderline case, undetermined, representative
- `docs/architecture/README.md`: if it lists the modules
- `docs/engineering/exceptions-and-release-blockers.md`: the new paths in the scope of RB-8

## Must not edit
Product code, ADRs, the roadmap and the codebase map (T20).

## Constraints
- Each control names the test that proves it, and the test exists.
- Say what is *not* covered: rate limits (RB-8), retention (TB-06), long names if T7 measured a limit.
- Measured numbers only, each with its source.

## Acceptance evidence
- `make check` passes, which includes the links, and every named test is found with `grep`.
- A list of the statements that differ from the plan.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- The code does something that an ADR forbids.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: critical. Roles: architect, engineer, independent-reviewer, security-auditor.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
