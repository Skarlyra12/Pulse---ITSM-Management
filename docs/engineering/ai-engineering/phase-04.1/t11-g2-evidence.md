Run the delivery gates on the exact Phase 04.1 delivery commit

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md` and `.claude/rules/ai-engineering.md` and
follow them, in particular "Orca messages" and "npm in the sandbox".

## Goal
The G2 evidence: every delivery gate run on the exact commit the owner will push, with
commands and result lines, and nothing changed.

## Base
- Branch: phase-04.1/hardening
- Commit: the phase branch head your worktree starts from, after T10 is merged. Record it
  with `git rev-parse HEAD` before and after the run; the coordinator checks it is the head
  the owner will push.

## Context sources
Governed by: ADR-0033, ADR-0034, ADR-0036 (the framework's gates and permissions).

1. `docs/engineering/ai-engineering/future-phases.md`, "G2: delivery evidence".
2. `docs/engineering/ai-engineering/readiness/README.md`, the gitleaks section (the verified
   local copy and its options).
3. `docs/engineering/ai-engineering/phase-04.1/plan.md`, "Review, QA and evidence".
4. `docs/engineering/exceptions-and-release-blockers.md`, EX-1 (no CI).

## May edit
Nothing. Your report is the body of your `worker_done`.

## Must not edit
Every file and every branch. Commit nothing; if a gate fails, report it and stop.

## Constraints
- Run each gate alone, never piped (AER-23): `make check` piped stays in the sandbox.
- `make check` needs PostgreSQL and Redis, `make e2e` the full stack: both need the owner's
  approval at the time. Do not start, rebuild or stop the stack yourself; never erase
  volumes.
- A gate that cannot run is reported as not run, with the reason.

## Acceptance evidence
A gate table (gate, command, result, evidence line):
- `python3 -I scripts/check_agent_config.py`: "Agent configuration: consistent.";
- `make check`;
- `npm run build`;
- `make e2e`, with the axe result;
- gitleaks 8.30.1 over the branch and full history, with `--redact`: 0 findings;
- report hygiene: a search of `git diff <phase base>..HEAD` for e-mail addresses, personal
  paths, account fields and tokens: none;
- `python3 -I scripts/engineering_rag.py map-status`: its status and the number of code
  files changed since the map (for the owner's Cartographer decision; not a gate);
- `git status --short`: empty; `git rev-parse HEAD`: unchanged.

## Deliverable
The report, as the body of one standalone `worker_done` command with plain double-quoted
arguments. The coordinator puts the gate table into the G2 gate and the pull request
description.

## Escalate when
- Any gate fails: report and stop; the fix is a new task.
- The commit moved during the run.

## Route
`python3 -I scripts/agent_routing.py` on this spec (2026-12-18):
- Tier: medium (no *May edit* paths; governed by ADRs).
- Roles reported: engineer, independent-reviewer; applied: the QA engineer alone, running
  gates and editing nothing. Skills: none.
- Verification: this task is the verification of the delivery commit.
- Codex: not needed.

Placement: this machine (local), set up on this machine.
