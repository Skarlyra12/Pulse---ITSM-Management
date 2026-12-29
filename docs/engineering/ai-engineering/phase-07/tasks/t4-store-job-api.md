Store organisational analyses and SLA evaluations, run both as the sixth leased job, and serve them through the API

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
An analysis of a dataset and an evaluation of a dataset under an imported rule can be requested, are computed by the worker as one leased job of two kinds, are stored immutably in nine new tables, and are read through sixteen operations whose lists are bounded in rows, time and bytes.

Critical: yes

## Base
- Branch: phase-07/organizational-sla-intelligence
- Commit: the head your worktree starts from, after gate A. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0050, ADR-0047, ADR-0048, ADR-0049, ADR-0043, ADR-0009, ADR-0012, ADR-0013, ADR-0040, ADR-0046. Read each whole.

1. `docs/engineering/ai-engineering/phase-07/data-and-api.md`, whole. It is the specification of this task.
2. `docs/engineering/ai-engineering/phase-07/tasks/README.md`: the fixed interface of the engines.
3. `apps/api/src/pulse/modules/conformance/`: `models.py`, `identity.py`, `jobs.py`, `pipeline.py`, `tasks.py`, `service.py`, `schemas.py`, `api.py`, and its two migrations: the pattern of an imported document, a job on `LeasedPipeline`, stored results and keyset lists. `apps/api/src/pulse/modules/variants/pipeline.py` and `jobs.py`: one job table for several kinds.
4. `apps/api/tests/integration/test_job_runner_parity.py`, `test_job_runner_limits.py`, `test_resource_names.py` (T2).
5. `docs/CODEBASE_MAP.md`: "Add a background job type", "Conventions", "Gotchas".

## May edit
- `apps/api/src/pulse/modules/organization/`: the new files models.py, identity.py, jobs.py, pipeline.py, tasks.py, service.py, schemas.py and api.py. Not its `engine` package
- `apps/api/src/pulse/modules/event_logs/service.py`: the two new read functions and their two names in `__all__`, nothing else
- `apps/api/src/pulse/migrations/versions/`: one new file
- `apps/api/src/pulse/worker.py`: the task module and its reconciler
- `apps/api/src/pulse/config.py`, `.env.example`: the six settings
- `apps/api/src/pulse/main.py`: the router, and the body limit of the rule import
- `apps/api/pyproject.toml`: the import contracts of the new module
- `apps/api/tests/integration/`: only new files, test_organization.py, test_sla.py and test_sla_rules.py
- `apps/api/tests/integration/test_job_runner_parity.py`, `apps/api/tests/integration/test_job_runner_limits.py`, `apps/api/tests/integration/test_migrations.py`, `apps/api/tests/integration/test_worker.py`
- `apps/api/tests/integration/`: the test of T2 that walks every `GET` operation, test_resource_names.py: the entries of the new operations only
- `apps/api/tests/unit/test_config.py`, `apps/api/tests/unit/test_http_guards.py` (the expected list of model modules and tables only)
- `apps/web/src/test/`: only a new folder with the recorded answers of this task
- `packages/contracts/openapi.json`, `packages/contracts/src/schema.d.ts` (generated)

## Must not edit
The `engine` package, `apps/api/src/pulse/leasing.py`, the platform file of T2 for pseudonyms, every other module, `compose.yaml`, anything under `apps/web/src/` but the recorded answers.

## Constraints
- **One migration, additive,** written by hand, revising `a3d8f1c6b2e9`: nine tables, their indexes, one function, eight triggers. Its downgrade drops exactly what it created. The coordinator rehearses it at gate B; you do not run it against the shared database.
- **A sixth leased job, of two kinds, nothing more.** One pipeline that sets `jobs`, `logger`, `events`, `failure` and `subject`, implements `_claim` and `_process`, keeps a one-line `_heartbeat`, and whose task uses `**LEASED_TASK`. Add both kinds to the parity test in your first commit, with their log events, failure texts and stage names.
- **The lease is renewed** at every stage boundary and through the engine's `progress`. Test a computation longer than its lease and a lost lease that stores nothing.
- **Publication is one transaction:** fenced renewal, the dataset held against deletion, for an evaluation also the rule row, the result, its tables by `COPY`, the job completed. Nothing is stored while a `violations` function returns a line. A recomputed result must have the stored checksum.
- **Every total is stored, none is counted per request.** A test recounts each count column from the stored rows, in SQL.
- **Every figure opens onto cases and events,** in one of the two ways of the data model's section 4. The narrowings that make it so are part of this task: the cases by class of pairs, by a step without a resource and by events that are not steps, each row with its own count; the cases a resource may return to; the handovers that a resource gives and that it receives; the SLA cases by whether the rule applies. A test shows for each that the list has the stored length, and for the counts of steps, events and pairs that the rows add up to the figure.
- **Four groups of an evaluation, never mixed** (ADR-0049): `applicable` is met plus breached plus open plus undetermined for an order, and a case that is undetermined for the attribute is in none of them. The check constraint and a test pin the sum.
- **Typed values are yours.** The read of attributes gives the text form of a number and of a boolean, gives a list or an object as recorded without a text, and an absent attribute as not recorded. One test, named for the rule, imports T1's JSON fixture and compares each case with its expectation (AC-19).
- **A resource leaves the API through `pulse.pseudonyms` only,** as a `ResourceRef` of number and label. No operation takes or returns a name in a path, a query or a cursor. Add every new `GET` operation to the walk of T2's test.
- **No index and no constraint on a resource name.**
- **Bounded answers:** keyset pages with scoped cursors under `PULSE_PROVENANCE_TIMEOUT_MS`. No answer is above 1,048,576 bytes: a page ends before the row that would pass it, and the largest row, a case with three lists of at most 10 labels, is below it. A test builds that row with every text of the greatest length.
- **The deletion of a rule** locks its row without waiting and answers 409 when a publication holds it; the request of an evaluation locks the rule row `FOR KEY SHARE` in the transaction that inserts the job.
- **A failed job stores the fixed text of its code.** An answer, a failure text and a log line hold no resource name, activity name, case ID or attribute value.
- **The two reads of events** are additions to the public service of Event Log Management. Attribute names reach SQL as parameters.
- No generic `dict` in a response. A figure is its whole numbers. The service is the module's only public interface.
- The six settings go into `config.py` and `.env.example`. `compose.yaml` is not yours. The worker never needs the key of T2 and never reads it.

## Acceptance evidence
- **AC-1 and AC-2 through the API:** every fixture of T1, value for value, and `itsm-tiny` under its three rules.
- AC-3 for the new operations, in both modes; AC-14 for labels in the new lists.
- AC-6, first half: one checksum for two computations; one checksum of the analysis for a log as CSV, JSON and XES; one checksum of an evaluation for the three files that the generator writes.
- AC-7, the stored half and the API half: each total against its rows, each list against its total, each sum over rows against its figure.
- AC-19: the named test on the JSON fixture.
- AC-8: each limit at and above its value, with nothing stored above it; each refusal of a rule document.
- AC-9, AC-10, AC-11, AC-13.
- AC-12: the migration test from the previous head with data in it; every check constraint and trigger tested directly.
- `git diff --numstat` of `openapi.json` against the base, with additions only.
- The recorded answers that you committed for the web tests, each named in the handoff.

## Tests you run
- **The whole `make check`, twice, each alone, before the handoff,** in a turn that the coordinator gives. The first run goes through your tests and stops at its contracts step with the regenerated files in the tree. Commit those two files on their own and run `make check` again; this run has to pass. Report the result line and the commit of each.
- Nothing through `uv run` starts in your sandbox: not `make lint`, `make typecheck` or `make contracts`, and `make test` does not regenerate the contracts. Lint, type and import-contract errors first show in the first run. If it fails before the contracts step, fix and ask for another turn.
- Not `make e2e`, and not `make migration-rehearsal`: the coordinator runs both.

## Deliverable
Small local commits on the task branch, the regenerated contracts in a commit of their own, and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A column, index or response member has to differ from the data model, or a number that a page shows has no column.
- `pulse.leasing` would have to change, or the parity test cannot hold the new job without changing an existing assertion.
- Event Log Management needs more than the two reads.
- The regenerated contract changes an existing schema.
- The task will not fit one session: say so at "the store, the job, the requests and the two results", which is the agreed place to split.

## Route

Placement: this machine (local), set up on this machine.
