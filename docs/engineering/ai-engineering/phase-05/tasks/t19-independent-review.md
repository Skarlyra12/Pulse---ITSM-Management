Review the integrated Phase 05 branch independently

## Role
independent-reviewer. Read `.claude/agents/independent-reviewer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Opus, high effort.

## Goal
The phase-gate review (G2): one verdict on the whole branch, from the specs, the committed diff and the decision records, never from the implementers' conversations.

Critical: yes

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T16 and T17 are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0039, ADR-0040, ADR-0041, ADR-0042, ADR-0012, ADR-0014, ADR-0018, ADR-0028, ADR-0030, ADR-0038. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. `docs/engineering/ai-engineering/phase-05/plan.md`, `docs/engineering/ai-engineering/phase-05/data-and-api.md`, `docs/engineering/ai-engineering/phase-05/interface.md`, and the specs in `docs/engineering/ai-engineering/phase-05/tasks/`.
2. `docs/engineering/ai-engineering/phase-05/g0-decision.md` and the owner's G1 decision.
3. The diff of the phase, `git diff 1139327...HEAD` (the phase base; do not use the local `main`, which is older), and its merge commits.
4. `gate-table.md` in `docs/engineering/ai-engineering/phase-05/evidence/` and the benchmark report: you run no suite.
5. `docs/engineering/ai-engineering/templates/review-report.md`.

## May edit
Nothing. Your report is the body of your `worker_done`, or your final message as a subagent.

## Must not edit
Every file and every branch.

## Constraints
- In this order. **Correctness:** engine against ADR text, on cases that the fixtures do not cover. The SQL outcome against ADR-0041. Work at least two examples out by hand.
- **Claims:** no text, field or number says more than a record allows: undetermined, error bound, clusters, shares, new and disappeared.
- **Traceability:** pick five numbers on five pages and follow each to events in the code.
- **Decisions:** D1 to D11 and the G1 decisions are met; accepted ADRs are unchanged; migrations are additive.
- **Evidence:** tests would fail if the change were wrong. The reference is independent. Benchmarks followed the method.
- **Scope:** nothing outside the plan. Findings have a severity, evidence and a scenario.

## Acceptance evidence
- A report in the template's format with a verdict, the commit you reviewed, and what you could not verify.

## Deliverable
The report. No commit.

## Escalate when
- A record contradicts another, or the plan.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: critical. Roles: architect, engineer, independent-reviewer, security-auditor, qa-engineer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
