Store conformance results and run the check: migration 2, the fifth leased job, the request and the result

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
A check of a dataset against a model can be requested, computed by the worker as a leased job and stored immutably, and its job and its result, with every total, can be read through the API. The lists behind the totals are T10b's.

Critical: yes

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T8 has accepted the engine and T9 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0046, ADR-0045, ADR-0044, ADR-0043, ADR-0009, ADR-0012, ADR-0013, ADR-0021, ADR-0040. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/data-and-api.md`: sections 1 to 3; in section 4 the shapes, "Checks and results (T10a)", the errors, the job failures and the stage names; sections 5 and 6.
2. `docs/engineering/ai-engineering/phase-06/plan.md`, sections 3 and 7.
3. `apps/api/src/pulse/leasing.py`, and `apps/api/src/pulse/modules/variants/`: `jobs.py`, `pipeline.py`, `identity.py`, `tasks.py`, `service.py` are the pattern of a job on `LeasedPipeline`.
4. `apps/api/tests/integration/test_job_runner_parity.py` and `apps/api/tests/integration/test_job_runner_limits.py`: what a new job type must add.
5. `docs/CODEBASE_MAP.md`: "Add a background job type", "Conventions" and "Gotchas".

## May edit
- `apps/api/src/pulse/modules/`: in the conformance folder, models.py, service.py, schemas.py and api.py of T9, and the new files identity.py, jobs.py, pipeline.py and tasks.py
- `apps/api/src/pulse/migrations/versions/`: one new file
- `apps/api/src/pulse/worker.py`: the task module and its reconciler
- `apps/api/src/pulse/config.py`: the seven settings of a check
- `.env.example`: the same
- `compose.yaml`: the same, under the shared API environment. The file is protected: the edit asks the owner. If it is refused, stop and report; do not write the file in any other way
- `apps/api/pyproject.toml`: the module's new files in its import contracts
- `apps/api/tests/integration/`: only the new file test_conformance.py
- `apps/api/tests/integration/test_job_runner_parity.py`: the new subject, its stage names and its task
- `apps/api/tests/integration/test_job_runner_limits.py`: the new subject
- `apps/api/tests/integration/test_migrations.py`
- `apps/api/tests/integration/test_worker.py`
- `apps/api/tests/integration/`: test_conformance_models.py of T9, for the two refusals of a deletion
- `apps/api/tests/unit/test_config.py`
- `apps/api/tests/unit/test_http_guards.py`: the expected list of model modules and tables only
- `apps/web/src/test/`: the folder conformance of T9, with the recorded answers of the five operations of this task
- `packages/contracts/openapi.json` (generated)
- `packages/contracts/src/schema.d.ts` (generated)

## Must not edit
The engine folder of the module, `apps/api/src/pulse/leasing.py`, `apps/api/src/pulse/modules/event_logs/` and every other module. The seven operations under "Lists and drill-downs (T10b)" are not written here, not even as stubs.

## Constraints
- **Five operations, and the whole store.** The request of a check, the job, the result, and the two lists of results (of a dataset, of a model). All seven tables exist after this task and every column of the data model is filled, so that T10b adds reads and no column.
- **A fifth leased job, nothing more.** The pipeline sets `jobs`, `logger`, `events`, `failure` and `subject`, implements `_claim` and `_process`, keeps a one-line `_heartbeat` that calls `_beat`, and its task uses `**LEASED_TASK`. Add it to the parity test in your first commit, with its log events, failure texts and the nine stage names of the data model.
- **The lease is renewed between forms and inside a form**, through the engine's `progress`. Test a computation longer than its lease, one whose single form is longer than its lease, and a lost lease that stores nothing.
- **A failed job stores the fixed text of its code.** Test that no activity name, case ID or value of the model is in it or in the job's row.
- The budgets are those of the request, stored in the job, not the worker's settings of the moment.
- Publication is one transaction: fenced renewal, the dataset and the model row `FOR KEY SHARE`, the result, the five tables by `COPY`, the job completed. Nothing is stored while `violations` returns a line.
- **Every total is stored, none is counted per request** (ADR-0046): the counts of cases and of forms per verdict, mark, reason and scope; the cases and forms that a budget left out; the cases with events that are not steps; the activities that only the log or only the model has. The pipeline writes them from the engine's result, and a test recounts each one from the stored rows.
- A recomputed result must have the stored checksum; otherwise the job fails with `checksum_mismatch` and nothing is overwritten.
- Additive migration, as specified, reversible, written by hand, **rehearsed with `make migration-rehearsal`** before the handoff. It is the phase's second and last: a third is an owner decision.
- The two reads of this task that are lists run under `PULSE_PROVENANCE_TIMEOUT_MS` with scoped cursors and a total order. No generic `dict` in a response.
- A figure is sent as its whole numbers. No answer, failure text or log line holds an activity name or a case ID.
- The service is the only public interface.

## From the tasks before this one (coordinator, 2026-12-24)

These come from the handoffs and reviews of T6, T7 and T9. They bind this task like its constraints.

- **Building the model in the worker.** The store keeps the canonical document, which has no name, and `read_document` refuses it. Use `read_canonical(document, name)` of the engine: it reads stored bytes under no limit and gives the model of the import. It is for bytes from the store only.
- **The stages, in this order,** so that each can be timed: `forms(events, model.machine().activities)` from `pulse.modules.conformance.engine.forms` (the second argument is needed); `progress()`; `check_forms(found, model, budgets, progress)`; `align_forms(found, checks, model, budgets, progress)`; `assemble(found, checks, alignments, model, budgets)`; `violations(result, model, events=..., cases=...)`. Let go of the events frame after the first stage.
- **Pass the dataset's own counts** of events and cases to `violations`. Without them the result is only checked against itself, and events lost before the engine would not be seen.
- **Renew the lease at each stage boundary** as well. `assemble`, `violations` and `checksum()` call no `progress`, and the checksum walks the case and deviation rows.
- **A job cannot appear during a model's deletion** (review of T9, R-3). `conformance_job.model_id` has no foreign key, so the deletion's lock on the model row does not stop a new job by itself. The request of a check locks the model row `FOR KEY SHARE` in the transaction that inserts the job, and a test shows it: a deletion that holds the row makes the request wait, and a request that holds it makes the deletion answer 409 or wait, never a job whose model is gone without a refusal. Then the deletion's docstring is true again.
- **The two usage queries** of a deletion go into `_usage` in `service.py`; `delete_model` already locks the row before it counts. Replace the stand-in of T9's test with real rows.
- **Migration 2 revises `e5a1c7b4d920`** and reuses the function `pulse_reject_conformance_update`.
- **Import contracts:** add identity.py, jobs.py, pipeline.py and tasks.py to the forbidden list of the pure engine's contract.

## Acceptance evidence
- **AC-2:** the clean logs under their scenario's model: the totals of the stored result (ITSM 70 conforming and 30 undetermined for order; the other two 100 conforming; no deviating case).
- **AC-1, as counts only:** for each noisy log, the result's counts per verdict, mark and reason equal the counts of the hand verdicts. The comparison set against set needs the list of cases and is T10b's.
- **AC-4, first half:** two computations give one checksum; one log as CSV, JSON and XES gives one checksum.
- **AC-6:** a result at a small budget stores the scopes of ADR-0046 and the left-out counts of cases and forms; another budget is another result with another ID.
- **AC-8:** the parity test with the fifth subject; lease renewal; a lost lease; a stale attempt; concurrent identical requests share one job; `algorithm_version_mismatch`.
- **AC-9, AC-12, AC-13:** immutability of the five tables; a result beside a newer version; cascade with the dataset; the model's deletion refused while a result or a live job names it; a job whose model is gone; demo mode refuses the request of a check and serves the job and the result; migration tests from the head of T9 with data, and the rehearsal's output.
- **AC-5, the stored half: every stored total equals a count over the stored rows**, one assertion per column of the result that is a count, written in SQL in the test and not through the service.
- Each invariant failure stores nothing; what the drift test misses (every check constraint and the triggers); forged and foreign cursors on the two lists; the timeout.
- `openapi.json` has additions only, and the second `make check` finds nothing to regenerate.
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`. The report names every recorded answer that it committed for the web tests, so that T12a can start from it.

## Escalate when
- A column, index or response member differs from the specification, or a total that a page shows has no column.
- `pulse.leasing` would have to change, or the parity test cannot hold the new job without changing an existing assertion.
- The counts of a noisy log differ from the hand verdicts although T8 passed.
- The regenerated contract changes an existing schema.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier critical (declared; a migration, the contracts, `compose.yaml`); architect (the plan), engineer, the Claude independent-reviewer, the security-auditor (T15 audits the phase; the reviewer of this task reads the new surface) and QA (T14). The script marks a Codex review as due for this tier; Codex stays deferred by the owner, so the Claude independent-reviewer reviews it. No skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit.

Open with the owner when this task started: a fifth budget, on the deviation rows of a result (review of T7). If it is approved, it reaches this task as an instruction or a follow-up: one more setting, three stored counts and one more scope value, in this task's migration, which is not applied to any shared database before the task is merged.

Placement: this machine (local), set up on this machine.
