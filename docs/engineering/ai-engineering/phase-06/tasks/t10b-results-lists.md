Serve the lists behind a conformance result: activities, forms, steps, alignments, cases and deviations

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
Every total of a stored result opens onto a list whose length is that total, every form onto its steps, its alignment and its cases, and every deviation onto the record it names. Nothing is stored or computed here: seven reads over the tables that T10a filled.

Critical: yes

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T10a is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0046, ADR-0045, ADR-0009, ADR-0012, ADR-0013, ADR-0040. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/data-and-api.md`: sections 1 and 2; in section 4 the shapes, "Lists and drill-downs (T10b)", **"Every number of the interface, and where it comes from"**, and the errors; section 6.
2. `docs/engineering/ai-engineering/phase-06/plan.md`, sections 6 and 7.
3. `apps/api/src/pulse/modules/variants/service.py` and `apps/api/src/pulse/modules/variants/api.py`: paged reads with scoped cursors, the range and surrogate checks, the timeout.
4. `apps/api/src/pulse/pagination.py`.
5. The handoff of T10a, for the recorded answers and the names it chose.

## May edit
- `apps/api/src/pulse/modules/`: in the conformance folder, only service.py, schemas.py and api.py
- `apps/api/tests/integration/`: only the new file test_conformance_lists.py
- `apps/web/src/test/`: the folder conformance of T9, with the recorded answers of the seven operations of this task
- `packages/contracts/openapi.json` (generated)
- `packages/contracts/src/schema.d.ts` (generated)

## Must not edit
The engine folder, the models, the migration, the pipeline, the jobs, the identity and the tasks of the module; the settings; `apps/api/src/pulse/pagination.py`; every other module. A column or an index that a read needs and that is missing is an escalation, not a third migration.

## Constraints
- **Seven operations, reads only:** activities, forms, one form, its steps, its alignment, cases, and the deviations of a case. No write, no setting, no table.
- **No count is computed per request.** A total comes from the result row; a list returns rows. A parameter narrows a list with the indexes of the data model.
- Every read runs under `PULSE_PROVENANCE_TIMEOUT_MS` and uses cursors scoped to the list and all of its parameters, with the range and surrogate checks of the variant lists. Every page has a total order. No generic `dict` in a response.
- **Parameters, exactly those of the data model.** On `cases`: `case_id` (one row or none, never an error for an unknown case), `verdict` with `without_steps`, `reason`, `limit_scope`, `may_be_incomplete`, `not_listed`, `with_other_events`, `form`, and `activity` with `kind`. On `activities`: `deviating`, `in_model`, `in_log`. Parameters that cannot be combined are refused with the rule, not ignored.
- No answer, failure text or log line holds an activity name or a case ID that the request did not ask for by ID. A refusal never repeats a submitted value.
- A deviation names its event by the source position that the result stores; the read adds nothing to it.
- The service is the only public interface.

## Acceptance evidence
- **AC-1 through the API:** each noisy log imported, checked against its scenario's model, and compared with the hand verdicts, set against set, with marks and reasons, read from the list of cases.
- **AC-4, second half:** a log rewritten with another order of its same-instant events gives the same totals, the same lists of activities, forms and cases row for row, and deviation rows equal in case, place, kind and activity. The test uses a log in which the event positions of a deviation do differ, and shows that only they and the checksum differ.
- **AC-5, through the API: every row of "Every number of the interface, and where it comes from".** For each row that names a list of this task, the length of the list, read to its last page, equals the member. This covers the counts of forms on the links above the forms table, the cases with events that are not steps, the activities that only the log or only the model has, and the forms and cases that a budget left out.
- `case_id`: an existing case gives one row; an unknown one gives an empty page with status 200.
- Each combination of parameters that the errors table refuses; forged and foreign cursors on every list; a cursor of one list used on another, and with another parameter; the timeout; a result of an earlier version beside a newer one.
- The alignment of a form without one answers `alignment-not-available`, and the form says why.
- Demo mode serves all seven reads.
- `openapi.json` has additions only, and the second `make check` finds nothing to regenerate.
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`. The report names every recorded answer that it committed for the web tests, so that T12b can start from it.

## Escalate when
- A list cannot be served within the timeout with the indexes of the data model.
- A number of the interface has no member or no list.
- AC-1 fails through the API although T8 passed and the counts of T10a agreed.
- The regenerated contract changes an existing schema, also one of T10a.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier critical (declared; the contracts); architect (the plan), engineer, the Claude independent-reviewer, the security-auditor (T15 audits the phase; the reviewer of this task reads the new reads) and QA (T14). The script marks a Codex review as due for this tier; Codex stays deferred by the owner, so the Claude independent-reviewer reviews it. No skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit. It runs in the session that wrote T10a, after that task's fix round was merged.

From the interface task (coordinator, 2026-12-24): the value of `not_listed` on the lists of forms and cases is the scope, `form` or `result`, as the data model's column has it.

Placement: this machine (local), set up on this machine.
