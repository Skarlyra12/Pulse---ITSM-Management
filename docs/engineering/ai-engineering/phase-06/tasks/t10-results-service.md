Store and serve conformance results: migration 2, the fifth leased job and the API

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
A check of a dataset against a model can be requested, computed by the worker as a leased job, stored immutably and read through the API, with every count opening onto its cases and every deviation onto its record.

Critical: yes

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T8 has accepted the engine and T9 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0046, ADR-0045, ADR-0044, ADR-0043, ADR-0009, ADR-0012, ADR-0013, ADR-0021, ADR-0040. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/data-and-api.md`, whole.
2. `docs/engineering/ai-engineering/phase-06/plan.md`, sections 3, 6 and 7.
3. `apps/api/src/pulse/leasing.py`, and `apps/api/src/pulse/modules/variants/`: `jobs.py`, `pipeline.py`, `identity.py`, `tasks.py`, `service.py` are the pattern of a job on `LeasedPipeline`.
4. `apps/api/tests/integration/test_job_runner_parity.py` and `apps/api/tests/integration/test_job_runner_limits.py`: what a new job type must add.
5. `docs/CODEBASE_MAP.md`: "Add a background job type", "Conventions" and "Gotchas".

## May edit
- `apps/api/src/pulse/modules/`: in the conformance folder, models.py, service.py, schemas.py and api.py of T9, and the new files identity.py, jobs.py, pipeline.py and tasks.py
- `apps/api/src/pulse/migrations/versions/`: one new file
- `apps/api/src/pulse/worker.py`: the task module and its reconciler
- `apps/api/src/pulse/config.py`: the seven settings of a check
- `.env.example`: the same
- `compose.yaml`: the same, under the shared API environment
- `apps/api/pyproject.toml`: the module's new files in its import contracts
- `apps/api/tests/integration/`: only the new file test_conformance.py
- `apps/api/tests/integration/test_job_runner_parity.py`: the new subject, its stage names and its task
- `apps/api/tests/integration/test_job_runner_limits.py`: the new subject
- `apps/api/tests/integration/test_migrations.py`
- `apps/api/tests/integration/test_worker.py`
- `apps/api/tests/integration/`: test_conformance_models.py of T9, for the two refusals of a deletion
- `apps/api/tests/unit/test_config.py`
- `apps/api/tests/unit/test_http_guards.py`: the expected list of model modules and tables only
- `apps/web/src/test/`: the folder conformance of T9, with more recorded answers
- `packages/contracts/openapi.json` (generated)
- `packages/contracts/src/schema.d.ts` (generated)

## Must not edit
The engine folder of the module, `apps/api/src/pulse/leasing.py`, `apps/api/src/pulse/modules/event_logs/` and every other module.

## Constraints
- **A fifth leased job, nothing more.** The pipeline sets `jobs`, `logger`, `events`, `failure` and `subject`, implements `_claim` and `_process`, keeps a one-line `_heartbeat` that calls `_beat`, and its task uses `**LEASED_TASK`. Add it to the parity test in your first commit, with its log events, failure texts and the nine stage names of the data model.
- **The lease is renewed between forms and inside a form**, through the engine's `progress`. Test a computation longer than its lease, one whose single form is longer than its lease, and a lost lease that stores nothing.
- **A failed job stores the fixed text of its code.** Test that no activity name, case ID or value of the model is in it or in the job's row.
- The budgets are those of the request, stored in the job, not the worker's settings of the moment.
- Publication is one transaction: fenced renewal, the dataset and the model row `FOR KEY SHARE`, the result, the five tables by `COPY`, the job completed. Nothing is stored while `violations` returns a line.
- A recomputed result must have the stored checksum; otherwise the job fails with `checksum_mismatch` and nothing is overwritten.
- Additive migration, as specified, reversible, written by hand, **rehearsed with `make migration-rehearsal`** before the handoff.
- Every read runs under `PULSE_PROVENANCE_TIMEOUT_MS` and uses scoped cursors with the range and surrogate checks of the variant lists. Every page has a total order. No generic `dict` in a response.
- A figure is sent as its whole numbers. No answer, failure text or log line holds an activity name or a case ID that the request did not ask for by ID.
- The service is the only public interface. Parameters that cannot be combined are refused with the rule, not ignored.

## Acceptance evidence
- **AC-1 through the API:** each noisy log imported, checked against its scenario's model, and compared with the hand verdicts, set against set, with marks and reasons.
- **AC-2:** the clean logs. **AC-4:** two computations and the three formats give one checksum. A log rewritten with another same-instant order gives the same totals, the same tables of activities, forms and cases, and deviation rows equal in case, place, kind and activity; the test uses a log in which the event positions of a deviation do differ, and shows that only they and the checksum differ.
- **AC-6:** a result at a small budget stores the scopes of ADR-0046; another budget is another result with another ID.
- **AC-8:** the parity test with the fifth subject; lease renewal; a lost lease; a stale attempt; concurrent identical requests share one job; `algorithm_version_mismatch`.
- **AC-9, AC-12, AC-13:** immutability of the five tables; a result beside a newer version; cascade with the dataset; the model's deletion refused while a result or a live job names it; a job whose model is gone; demo mode; migration tests from the head of T9 with data, and the rehearsal's output.
- Every count of the result equals the length of its list; forged and foreign cursors; the timeout; each invariant failure stores nothing; what the drift test misses.
- `openapi.json` has additions only, and the second `make check` finds nothing to regenerate.
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A column, index or response member differs from the specification.
- `pulse.leasing` would have to change, or the parity test cannot hold the new job without changing an existing assertion.
- AC-1 fails through the API although T8 passed.
- The regenerated contract changes an existing schema.

## Route
Obtained with `scripts/agent_routing.py` when the task starts, and recorded here then.

Placement: this machine (local), set up on this machine.
