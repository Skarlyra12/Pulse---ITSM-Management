# Phase 07: Organizational and SLA intelligence, execution plan

- Status: **Proposed**, part of the [design package](design-package.md). It becomes the plan of record when the
  owner approves the package at the design gate (G1).
- Date: 2026-12-29, corrected the same day after the independent review of the package. Base: `main` at `3fb5b6b`
  with the closure commit of Phase 06. Branch: `phase-07/organizational-sla-intelligence`, local only until the
  owner pushes it.
- The lean strategy is the owner's, approved in principle at G2 of Phase 06: about seven tasks, one design gate,
  targeted tests in the workers, consolidated integration gates, one benchmark window, one final review. Section 5
  says where this plan does not reach "targeted tests in the workers", and why.

## 1. The tasks

```mermaid
flowchart LR
    G1{{G1}} --> T1[T1 ground truth] & T2[T2 pseudonymised views]
    T1 --> T3[T3 engines and rule]
    T3 --> T6a[T6 stage A: reference and checks]
    T2 & T6a --> GA{{gate A}}
    GA --> T4[T4 store, job, API]
    T4 --> GB{{gate B}} --> W1[/owner: backup, make up/]
    W1 --> T5[T5 pages] & T6b[T6 stage B: reconciliation, benchmark script]
    T5 --> T6c[T6 stage B, last part: the specs]
    T6b --> T6c
    T6c --> GC{{gate C}} --> W2[/owner: benchmark/]
    W2 --> T7[T7 audit and review] --> CL[closing] --> GD{{gate D}} --> G2{{G2}}
```

| Task | Role | Model, effort | Needs | Hands over |
| --- | --- | --- | --- | --- |
| This package; **owner gate G1** | architect | | Phase 06 merged | |
| [T1](tasks/t1-ground-truth.md) Fixtures and hand-written expectations | qa-engineer | Sonnet, high | G1 | Two fixture folders under `datasets/synthetic/` |
| [T2](tasks/t2-pseudonymised-views.md) Pseudonymised resource views on the existing surfaces | engineer | Sonnet, high | G1 | The platform function, two settings, one operation, three modules and three pages that use it, the test that walks every `GET` |
| [T3](tasks/t3-engines.md) The two engines and the rule document | engineer, not T1's or T6's session | **Opus, high** | T1 merged | The engine package of the new module, pure, with unit tests on the fixtures |
| [T4](tasks/t4-store-job-api.md) Store, job and API | engineer | Sonnet, high | Gate A | The migration, the sixth leased job, sixteen operations, six settings, the contracts, the recorded answers |
| [T5](tasks/t5-pages.md) Pages and end-to-end specs | engineer, T2's session where possible | Sonnet, medium | Gate B and the owner's first window | Ten pages, two sections of the dataset page, two specs |
| [T6](tasks/t6-verification.md) Verification, in two stages | qa-engineer, T1's session, never T3's | Sonnet, high | Stage A: T3 handed over. Stage B: gate B; its last part: T5 merged | A: the reference and the checks. B: reconciliation, deliberate breaks, the benchmark script, the resource spec, the gate table |
| [T7](tasks/t7-final-review.md) Final review: security audit and independent review, side by side | security-auditor; independent-reviewer | Sonnet, medium; **Opus, high** | Gate C and the benchmark report | Two review reports, one triage |
| Closing: documents as built, fix round, acceptance report, map | architect, coordinator | Sonnet, medium | T7 | The edits of the package's section 9, the report for G2 |

**Counted plainly.** Seven task specifications, nine worker sessions (T6 runs in two stages; T7 is two read-only
sessions), and this package and the closing around them. Phase 06 had 19 tasks, 18 specifications and 7 fix tasks.

**Two agreed places to split.** T4 and T5 are each larger than any task of Phase 06. The coordinator may split T4
after "the store, the job, the requests and the two results" (the lists follow), and T5 after the pages of the
analysis (the SLA pages follow). A split adds a handoff to the same session, or a second session from the first
one's commit; it adds no gate and no owner decision.

**Side by side:** T1 and T2; then T3 with what is left of T2; then T5 and the first part of T6 stage B, which edit
no common path; then the two sessions of T7. Only one task at a time owns the generated contracts: T2, then T4. The
two specs of T5 are edited by T5 first and by T6 afterwards, never at the same time (section 6).

**Roles and independence.** Nothing enforces what an agent reads; the rules are in the specs, and each handoff
states that they were followed.

| Rule | Where |
| --- | --- |
| The expectations (T1) and the reference (T6) are written by a QA session that never writes engine code | Roles above |
| The engine's author (T3) may read T1's fixtures, which are its specification by example. They never open the measurement script of this package, nor the reference and its tests | T3 |
| T1 opens neither the measurement script nor its two outputs. The architect compares T1's expectations with the script before they are merged, and reports a difference in terms of the record, never with code | T1 |
| The reference's author never opens the engine package, and writes the reference before reading any result of the engine | T6 |
| **A disagreement** between expectations, reference, engine and script is never settled by a side changing itself. The finder describes the case in terms of the record. The architect works it out from the record's text. If the text allows both readings, or is wrong, the task stops and the owner decides | All |

## 2. Acceptance criteria

| # | Criterion | Proved by | Task |
| --- | --- | --- | --- |
| **AC-1** | **Exit criterion, handovers.** On `itsm-tiny` and on every organisational fixture, through the API: the four counts of neighbouring pairs, each with its cases, the handovers of every ordered pair of resources, and each handover with its case and its two records, as written by hand | Literal tests | T3 (engine), T4 (API) |
| **AC-2** | **Exit criterion, SLA.** On `itsm-tiny` under the three rules that ADR-0049 names and on every SLA fixture, through the API: the verdict and detail of every case, its start record, its end or last record, and the elapsed time; and the four groups (no start, does not apply, applicability not recorded, applies) add up to the cases | Literal tests | T3, T4 |
| **AC-3** | **Exit criterion, pseudonyms.** With the setting on, no `GET` operation of the contract returns a text equal to a recorded resource name of its dataset; with it off, the names are where the package's section 4 says; an operation without an entry fails the test. Every page with a resource shows the notice. The end-to-end suite passes on a deployment in either mode, and no spec of this phase asserts a resource by a literal name | The walk over the OpenAPI document; component tests; one end-to-end run in each mode | T2, T4 (its operations), T5, T6 |
| AC-4 | On every fixture and on random small logs, the engine gives what a check of every admissible order, one by one, gives: recorded places, the four classes, the two bounds of the handovers, returns per resource, every SLA verdict | Property tests against the reference | T6 |
| AC-5 | The three clean committed logs give the counts of the [budgets](budgets.md), section 1, in the engine, the reference and the script alike | Test on the committed datasets | T6 |
| AC-6 | One checksum for two computations. One checksum of the analysis for one log as CSV, JSON and XES, and one of an evaluation for the three files that the generator writes. For the same log written with another order of its same-instant events: every count and the tables of resources, pairs and cases are equal row for row; handover and SLA rows are equal but for their records | Integration tests | T4, T6 |
| AC-7 | **Every figure opens onto cases and events.** Every stored total equals a count or a sum over the stored rows. A count of cases, handovers or resources has a list of that length. A count of steps, of events that are not steps, or of pairs of a class has a list of cases with that stored length, whose rows add up to it. Every page shows the numbers of its lists | SQL in a test; reconciliation through the API; the end-to-end specs | T4, T6, T5 |
| AC-8 | Each limit refuses at one above its value and accepts at its value, stores nothing when it refuses, and answers with the limit: resources, pairs, pairs summed over the cases, events. Each refusal rule of a rule document at and above its limit, with the rule, the limit or count and a position, and never a submitted value | Unit and integration tests | T3, T4 |
| AC-9 | The sixth leased job: the parity test pins the log events, failure texts and stage names of both kinds; the lease is renewed during a computation longer than it; a lost lease and a stale attempt store nothing; identical requests share one job | Integration tests | T4 |
| AC-10 | A stored result is immutable, opens unchanged beside a newer version and leaves with its dataset; a rule cannot be deleted while a result or a live job names it, and the answer under a held lock is 409 | Integration tests | T4 |
| AC-11 | Demo mode refuses the four writes and serves the thirteen reads | The test that enumerates every state-changing operation; integration tests | T2, T4 |
| AC-12 | The migration is additive and reversible, is rehearsed, and leaves existing rows unchanged | Migration tests from the previous head with data; `make migration-rehearsal` at gate B; `make db-report` before and after `make up` | T4, coordinator |
| AC-13 | No list answer is above 1,048,576 bytes, with names of the greatest length in every text of a row; every list read stops at the statement timeout; a cursor holds only for its list and parameters | Integration tests | T4 |
| AC-14 | A code is the same in every answer about one dataset and differs between two datasets; a missing resource stays missing; no name is in an address, a cursor, an error, a job text or a log line of Pulse's own; the API does not start with the setting on and no key, and the worker does; with the setting off, every existing recorded answer is unchanged | Unit and integration tests | T2, T4 |
| AC-15 | The pages use the words of the [interface](interface.md); the sentences on handovers, least numbers, returns, verdicts and time are shown where it says; no page shows a breach beside a resource; an empty population shows no figure | Component and end-to-end tests | T5 |
| AC-16 | Every page and state passes axe at 1440, 390 and 320 CSS pixels, works by keyboard alone and does not scroll sideways at 320 | End-to-end specs | T5, T6 |
| AC-17 | The targets of the [budgets](budgets.md), section 3, are measured and reported as they are | Benchmark report | T6, the owner |
| AC-18 | No existing test is weakened, skipped or changed in what it expects, and every existing suite passes at every gate | The gates | Coordinator |
| AC-19 | **Typed values.** A condition's attribute that a JSON file records as a number or a boolean is compared in its text form; a list or an object is another value; an absent one is not recorded | One named integration test on T1's JSON fixture, through the import and the read of events | T1 (fixture), T4 (test) |

## 3. Ground truth before the engine

Two new folders under `datasets/synthetic/`, written by hand by T1 before any engine code exists. Each fixture is
a small log with an expected file that has the reasoning in words beside each value. A log is CSV, like
`itsm-tiny`. **The fixtures for typed values are JSON,** in the format that the import already reads, because a
CSV file records every value as text.

| Folder | Fixtures |
| --- | --- |
| For the organisational analysis | `tiny` (the expectations for the committed `itsm-tiny`, whose folder is not changed); two resources at one instant; one resource twice at one instant, and an instant without any resource; the case A, then A and B at one instant, then A (every order holds one handover each way, and none is counted), and one whose middle instant holds two other resources (the orders hold different handovers); a step without a resource at the start, between two resources and at the end; a case of one resource, of one step, and without a step; a start and a complete of one activity by one resource, and by two; lifecycle values that are not steps; a return over three instants; a return past two other resources; the same resource before and after a step without a resource; a possible return inside one instant; two instants that both hold the same two resources (every order returns, and to no named resource); two teams in parallel; three resources in common cases; the numbering by first appearance, with two resources that first appear at one instant; records written out of time order |
| For SLA rules | `tiny` (the three rules of ADR-0049 on `itsm-tiny`, of which two give a breach); a limit met exactly and passed by one microsecond; no end and later records beyond the limit, with two events at the latest timestamp; no end and no record beyond the limit, also with the last record exactly at the limit; an end only before the start; several starts; an end at the start's instant with the next end in time, with the next end late, and with none; two starts at the first instant that differ on the condition; a value that changes after the start in a case the rule applies to, and in one it does not apply to; another value on an event at the start's instant, which is no change; a value not recorded; a case without a start; a start that is only a `start` event. **In JSON:** a value as a number, as a number with a fraction, as a boolean, as a list and as an object. About twenty rule documents: one accepted at each limit, and one refused by each rule, at one above its limit, with the expected answer |

**What only fixtures prove.** No committed log shows, at its recorded precision, a possible return, an SLA verdict
that depends on an order, a start that is not unique, or an attribute that changes. The three clean logs show no
neighbouring pair whose order is not recorded, no breach without a recorded end and no open case either; the noisy
logs show a few of each (2 such pairs in one ITSM case; 2 to 5 breaches without an end and 3 to 6 open cases under
the example rules), because a change removed a step.

**The script of this package is a third reading,** by the architect: it classifies by the rule and by trying every
order, and agreed with itself on 882 cases. It is not the specification, and neither T1 nor T3 opens it.

## 4. What each task may edit

The specifications are complete; this is the map of who owns what, in order. A file that does not exist yet is
named in plain words.

| Path | Tasks, in order |
| --- | --- |
| `datasets/synthetic/`: the two new folders, `README.md` | T1 |
| `apps/api/src/pulse/`: the new platform file pseudonyms.py | T2 |
| `apps/api/src/pulse/config.py`, `.env.example`, `apps/api/tests/unit/test_config.py` | T2, T4 |
| `apps/api/src/pulse/main.py` | T2, T4 |
| `apps/api/pyproject.toml` (import contracts only) | T2, T4 |
| `schemas.py` and `api.py` of `event_logs`, `discovery` and `analytics`; `service.py` of `discovery` and `analytics`, only for a read of the dataset of a model or of a result, if none exists | T2 |
| `apps/api/src/pulse/modules/event_logs/service.py`: two new functions only | T4 |
| `apps/api/src/pulse/modules/`: the new folder organization, its `__init__.py` and its engine package | T3 |
| The same module outside its engine package; `apps/api/src/pulse/worker.py`; the migrations folder | T4 |
| `apps/api/tests/unit/`: new files for the engines | T3 |
| `apps/api/tests/unit/`: the reference and its tests | T6 |
| `apps/api/tests/integration/`: the new test that walks every `GET`, test_resource_names.py | T2, T4 (its entries), T6 (assertions) |
| `apps/api/tests/integration/`: new files of the module, and the parity, limits, migration and worker tests | T4 |
| `apps/api/tests/unit/test_http_guards.py`: the expected list of model modules and tables | T4 |
| `packages/contracts/` (generated) | T2, T4 |
| `apps/web/src/`: the notice, `lib/api.ts`, the three existing tables and their tests | T2 |
| `apps/web/src/app/datasets/[id]/page.test.tsx`, the only test of the events table and of the dataset page | T2, then T5 |
| `apps/web/src/`: the new routes, components and library file of this phase; `lib/api.ts`; `JobState.tsx`; the dataset page | T5 |
| `apps/web/src/test/`: a new folder of recorded answers | T4 |
| `tests/e2e/specs/`: two new specs, for the analysis and for the SLA pages; `tests/e2e/support/` | T5, then T6 (tests only), from T5's merge |
| `tests/e2e/specs/`: one new spec for resource names on every page that shows one, in either mode | T6 |
| `scripts/`: one new benchmark script; its integration test | T6 |
| `docs/engineering/ai-engineering/phase-07/evidence/`: the gate table | T6 |
| `compose.yaml` | The coordinator, once, at gate B, with the owner's approval |
| Documents of the package's section 9 | The coordinator and the closing |

## 5. Tests: who runs what

**Every setting stays as it is** (decision D13). In a worker's sandbox the project's Python cannot be executed, so
nothing that goes through `uv run` starts there: not `make test-unit`, `make lint`, `make typecheck` or
`make contracts`, and no `pytest` on a named file. Only `make check`, `make test` and `make e2e` leave the sandbox,
and each is a whole suite. So this plan reaches "targeted tests in the workers" **for the web package only.**

| Work | What its worker runs | When |
| --- | --- | --- |
| Web code (T5, and the web part of T2) | `make test-web`; the lint and the type check of the web package. In the sandbox, about 35 s | As often as needed |
| Fixtures (T1) | `python3 -I -m json.tool` on each JSON file | As often as needed |
| API code that changes no response model (T3, both stages of T6) | **The whole `make check`, once, before the handoff,** in a turn that the coordinator gives | Once per handoff |
| API code that changes a response model (T2, T4) | The whole `make check`; it stops at its contracts step with the regenerated files in the tree; the worker commits them on their own and runs `make check` **again**, which has to pass. T2 does its API part first and its web part after the contracts are committed, because the web part uses the new type | Twice per handoff |
| Deliberate breaks in the engine and the API (T6) | `make test`, once for each break | Four |
| End to end | Nothing. The coordinator runs `make e2e` at gates A, C and D, and once more in the owner's second window | |

**What this means, plainly.**

- **Lint, type and import-contract errors of API code are first seen in that run,** not while the code is written.
  The engine's author gets one answer per run of more than 20 minutes.
- **The count of whole-suite runs.** Workers: seven of `make check` (T2 two, T3 one, T4 two, T6 one per stage) and
  four of `make test` for the breaks. Coordinator: four of `make check`, one per gate on the merged result, and
  four of `make e2e`. Eleven runs of `make check` in all, and more only for a fix round. Phase 06 had a gate of the
  worker for each of 19 tasks and their fix rounds, about ten gates of the coordinator, and 25 breaks of one
  `make test` each.
- **Where the lean plan still saves:** seven tasks instead of nineteen, no review and no coordinator gate per task,
  six breaks instead of 25. It does not save the worker's whole-suite run on an API task; that is as in Phase 06.
- One `make check` at a time on this machine (TB-27): the coordinator hands out the turn.

**If the owner ever decides otherwise** and lets sandboxed commands run the project's Python, which is a sandbox
setting of the owner's and theirs alone to change, a worker may also run `pytest` on its own unit files, and the
lint and the type check, while it writes. Nothing in this plan assumes it, and no agent asks for it or applies it.

A test that fails once and passes when run again is recorded with its name in the handoff and in TB-28. It is never
run again to make it pass, and no assertion is weakened.

## 6. Integration, gates and the owner's two windows

The coordinator merges with merge commits, locally, in this order: T1, T2, T3, T6 stage A, T4, T5, T6 stage B, the
fixes. Before each merge: `git merge-tree` for conflicts, a secret scan of the branch, and a reading of the product
diff against the spec's *May edit* list and acceptance evidence.

**Which start waits for a gate, and which does not.**

| Start | From | Why that is enough |
| --- | --- | --- |
| T1, T2 | The phase branch at G1 | Nothing of the phase exists yet |
| T3 | The merge of T1, **before gate A** | T1 brings data files and their notes, no code. The coordinator has scanned them and the architect has compared them with the script |
| T6 stage A | The merge of T3, **before gate A** | The engine is pure: no database, no API, no other module. T3's worker ran `make check` on the delivered commit. Accepting this engine is what stage A is for, and gate A then runs on the merge that holds both |
| **T4** | **The commit that passed gate A** | The store is built on an accepted engine and on the merged contracts of T2 |
| **T5, T6 stage B** | **The commit that passed gate B,** after the owner's first window | Pages and reconciliation need the gated API and the migrated stack |
| The last part of T6 stage B: its edits to T5's two specs | **The merge commit of T5** on the phase branch, which the coordinator merges into T6's branch | Tests only, on paths that T5 has handed over. On those paths the order is T5, then T6. Gate C runs on the merge of T6 stage B, which holds both |

So "no worker starts from a merge that has not passed its gate" holds for every start that builds product code on
product code: T4, T5 and T6 stage B. It does not hold, on purpose and as the table says, for T3, for T6 stage A
and for the last part of T6 stage B.

| Gate | On | The coordinator runs | It shows |
| --- | --- | --- | --- |
| **A** | The merge of T6 stage A, which holds T1, T2 and T3 | `make check`; `make app-refresh`; `make e2e` | The fixtures load; the engines agree with the expectations and the reference; names and pseudonyms are right in every existing answer; the existing pages and their end-to-end specs still pass with the notice in place |
| **B** | The merge of T4 | `make check`; `make migration-rehearsal` (one approval) | The store, the job and every operation; additions only in the contract, which T4 has already regenerated and committed; the migration goes up, back and up |
| **C** | The merge of T6 stage B, which follows that of T5 | `make check`; `make app-refresh`; `make e2e` | The pages on the migrated stack, with the reconciliation and the accessibility checks |
| **D** | The closing commit, after the fixes | `make check`; `make e2e`; `npm run build`; `actionlint`; the secret scan of the whole history; contracts, migration and codebase map current | What G2 asks for, on one commit |

A gate that fails stops the tasks that wait for it. The failure goes back to the task that owns the failing path,
as one fix round; the gate runs again on the new merge.

**The owner's first window, after gate B.** One sitting:

1. A backup of the shared development database, validated by a restore into a database of its own, as before the
   migrations of Phase 06.
2. The approval of one edit of `compose.yaml` by the coordinator: seven lines of the new settings in the
   environment that four services share, and the key's line under the `api` service alone. The key's line passes a
   value of the environment and has no default.
3. `make up`, which rebuilds the stack and applies the one migration. `make db-report` before and after shows the
   schema version and that the datasets and events are the same.

**The owner's second window, after gate C.** One sitting:

1. `make app-stop`; the benchmark's short trial, then its full run, in the owner's terminal
   ([budgets](budgets.md), section 5); `make app-refresh`.
2. One start of the stack with `PULSE_RESOURCE_NAMES=pseudonymised` and a key, set by the owner in their own
   environment file, then `make e2e` by the coordinator, then the stack back as it was. The whole suite runs: the
   resource spec reads which mode the deployment is in and asserts that mode, and no other spec of this phase
   asserts a resource by a literal name (T5).

**One more prompt of the existing settings:** the codebase map update at the closing. No permission, sandbox or
framework setting changes, at no point of the phase, and no volume is removed.

## 7. The final review, and G2

T7 is one review of the whole branch at the commit of gate C, by two read-only sessions that do not see each
other's findings: the security audit, on the new surface and on the changed serialisation of three existing
modules, and the independent review, on the diff against the records and the specifications. They run no tests; the
gate results and the benchmark report are in their specs. The architect triages every finding as fixed, rejected
with a reason, or deferred with an owner. There is **one fix round**; a second one only for a blocker.

**G2** is the owner's, on the acceptance report: every criterion of section 2 with its evidence and its commit, the
gates of D on one commit, the benchmark's targets against its results with every miss written as a miss, what did
not run, the departures from this plan, and the open risks.

## 8. What the lean plan gives up, and what it keeps

| Given up, against Phase 06 | The risk | What stands in its place |
| --- | --- | --- |
| The G0 brief and its gate: one design gate instead of two | A decision of substance is taken on one reading | The thirteen decisions on one page, each with its alternative where there is one; the independent review of the package |
| A review of every task that changes product code | A defect is found at the end, on a diff of seven tasks, and its fix is larger | The coordinator reads each product diff at its merge; one review of the whole branch; one fix round |
| A gate of the coordinator after every merge | A failure of two tasks together appears at a gate where up to four tasks are merged, and has to be traced back | Each API task's own `make check` on its delivered commit; the merge order; `git merge-tree` before each merge |
| Three authors for fixtures, hand verdicts and reference | The expectations and the reference can share one misreading | Two authors and the script as a third reading; the disagreement rule of section 1 |
| Tasks no larger than a day's session | T4 and T5 can outlast a session's context | The two agreed places to split |
| A second migration for a correction | A fault in the tables found after gate B costs an owner decision | The data model is in the package; T4 tests every constraint; the rehearsal is before `make up` |
| Deliberate breaks at every level (25 in Phase 06) | A test that would not catch its defect stays unnoticed | Six breaks: four in the engine and the API, two in the pages |
| Trial runs of the benchmark across days | A fault of the script costs the one window | The script's own integration test; a short trial at the start of the window |
| A browser test of every state | States that only a small limit shows are checked in components only | The list of what was not reached, in the acceptance report |

**Asked for by the approved strategy and not reached:** targeted tests in the workers, for API code (section 5).

**Kept from Phase 06.**

- Fixtures and hand-written expectations exist before the engine, by another author than the engine's.
- The engine is accepted against the reference before the store is built on it.
- No task that builds product code on product code starts from a merge that has not passed its gate (section 6).
- A page change that alters a sentence is checked against the end-to-end specs that read it, before the handoff.
- A limit is a property of the input, and nothing relies on a limit before the benchmark has measured it.
- Recorded answers for the web tests are real API responses, never written by hand.
- A secret scan before each merge. The benchmark's raw output is checked by it before it is committed.
- A missed target is written as missed. A test that fails once is named and not retried.
- The owner decides a new dependency, a change of an existing table, path or accepted record, a second migration, a
  change of a limit, a sandbox or permission setting, and anything outside this plan.

## 9. Stop for the owner

Besides the two windows and G2: a material benchmark result ([budgets](budgets.md), section 4); a disagreement that
the record's text does not settle; a new dependency; a change to an existing table, path, schema member or accepted
record; a second migration; a new exemption of the secret scan; a permission, sandbox or framework change; a gate
that cannot be passed without weakening a test; work that belongs to Phase 08, 09 or 10. Routine operations do not
stop.
