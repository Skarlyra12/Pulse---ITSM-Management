Audit the security of the variants module

## Role
security-auditor. Read `.claude/agents/security-auditor.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
One report on the whole integrated branch: what an anonymous visitor, a hostile log or a stale worker can do through the new surface.

Critical: yes

## Base
- Branch: phase-05/variant-explorer
- Commit: the head your worktree starts from, after T16 and T17 are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0009, ADR-0013, ADR-0020, ADR-0021, ADR-0040, ADR-0041. Read each whole. The owner's G1 decision, `docs/engineering/ai-engineering/phase-05/g1-decision.md`, binds this task.

1. The diff of the phase, `git diff 1139327...HEAD` (the phase base; do not use the local `main`, which is older).
2. `docs/security/threat-model.md`, with T16's new section.
3. `docs/engineering/ai-engineering/phase-05/data-and-api.md` and `docs/engineering/ai-engineering/phase-05/plan.md`, section 11.
4. `gate-table.md` in `docs/engineering/ai-engineering/phase-05/evidence/`: you run no suite.

## May edit
Nothing. Your report is the body of your `worker_done`, or your final message as a subagent.

## Must not edit
Every file and every branch.

## Constraints
- Check in this order: input (filters, cursors, numbers, dates, body size); SQL built from filters; exhaustion of the API, the worker, the database and the disk by requests that are each allowed; echo of log values in errors, logs and metrics; demo mode; deletion and races; the settings in `compose.yaml`; the frontend's handling of names; dependencies (none expected).
- Each finding has a severity, evidence and a scenario. Say what you could not check.

## Acceptance evidence
- A report in the format of `docs/engineering/ai-engineering/templates/review-report.md`, with a verdict on the commit you audited.
- Each control in T16's section: true, partly true or not true of the code.

## Deliverable
The report. No commit.

## Escalate when
- A secret or a release blocker is found.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-21):
- Tier: critical. Roles: architect, engineer, independent-reviewer, security-auditor, qa-engineer.
- Skills: none.
- Codex: deferred; the Claude reviewer reviews.

Placement: this machine (local), set up on this machine.
