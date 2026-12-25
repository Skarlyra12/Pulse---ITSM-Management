Audit the security of the conformance module

## Role
security-auditor. Read `.claude/agents/security-auditor.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
One report on the whole integrated branch: what an anonymous visitor, a hostile model document, a hostile log or a stale worker can do through the new surface.

Critical: yes

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T13 and T14 are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0044, ADR-0046, ADR-0009, ADR-0013, ADR-0021, ADR-0043. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. The diff of the phase, `git diff 43b7359...HEAD` (the phase base).
2. `docs/security/threat-model.md`, with T13's new section, and the two halves of the proposed entry in ADR-0044 and ADR-0046.
3. `docs/engineering/ai-engineering/phase-06/data-and-api.md`, `docs/engineering/ai-engineering/phase-06/budgets.md` and `docs/engineering/ai-engineering/phase-06/plan.md`, section 12.
4. The gate table that T14 wrote in the evidence folder of this phase, and the benchmark report: you run no suite.

## May edit
Nothing. Your report is the body of your `worker_done`, or your final message as a subagent.

## Must not edit
Every file and every branch.

## Constraints
- Check in this order. **The model document:** every refusal rule against a document built to slip past it: size, nesting, duplicate and unknown members, numbers, names with NUL, surrogates and other scripts, empty blocks, repetitions of something empty, and models whose states multiply. What the import costs at each limit, and whether it can hold the API's event loop.
- **Exhaustion by requests that are each allowed:** the worker (a model at the states limit with a log that puts many steps at one instant; the four budgets and their ceilings; the lease during a long computation), the database and the disk (results per dataset and model; nothing removes them), the API (lists, the timeout, pages in bytes).
- **Echo** of a name, a case ID or any other submitted value in an error, a failure text, a log line or a metric.
- **Demo mode** and a foreign `Origin` for the three writes. **Deletion and races:** a model deleted while a job runs; a dataset deleted during publication.
- Cursors, parameters that cannot be combined, the settings in `compose.yaml`, the frontend's handling of names, dependencies (none expected).
- Each finding has a severity, evidence and a scenario. Say what you could not check.

## Acceptance evidence
- A report in the format of `docs/engineering/ai-engineering/templates/review-report.md`, with a verdict on the commit you audited.
- Each control of T13's section B12: true, partly true or not true of the code.

## Deliverable
The report. No commit.

## Escalate when
- A secret or a release blocker is found.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-25: tier critical (declared in the spec; governed by architecture decisions); the security-auditor, read-only. The script marks a Codex review as due for this tier; Codex stays deferred by the owner. No skill; retrieval off (this spec names its ADRs). The auditor runs no suite: the gates are the qa-engineer's, in the gate table.

Started after T13 (rounds 1 to 3, first part) and T14 part A were merged. Not there yet when the audit starts, and to be reported as not run: the benchmark report, `make e2e`, and the migration of the shared database (the owner's windows). ADR-0044 carries an amendment of 2026-12-25 (rule 11 also bounds the size of one expression), made under the owner's instruction of that day and to be confirmed at G2. The two rows of B12 marked "Accepted for local use" (TB-38, TB-39) are to be rated independently.

Placement: this machine (local), set up on this machine.
