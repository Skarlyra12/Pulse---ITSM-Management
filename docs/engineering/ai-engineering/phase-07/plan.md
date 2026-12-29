# Phase 07: Organizational and SLA intelligence, execution plan

- Status: **Approved at the design gate** (owner, 2026-12-29, [record](g1-decision.md)): the plan of record. Its
  sections 5 and 6 are written as the owner worded the execution at approval: targeted tests wherever the sandbox
  supports them, the existing authorized commands for API work, no complete gate repeated where equivalent
  evidence exists, the benchmark script trialled before the final sitting, and two sittings of the owner.
- Date: 2026-12-29. Base: `main` at `81bfa9b`, which holds the closure of Phase 06 (pull request #21). Branch:
  `phase-07/organizational-sla-intelligence`, local only until the owner pushes it.
- The lean strategy is the owner's: seven tasks, one design gate, four integration gates, one final review by a
  security audit and an independent review, one consolidated G2 report. No sandbox or permission setting changes.

## 1. The tasks

```mermaid
flowchart LR
    G1{{G1}} --> T1[T1 ground truth] & T2[T2 pseudonymised views]
    T1 --> T3[T3 engines and rule]
    T3 --> T6a[T6 stage A: reference and checks]
    T2 & T6a --> GA{{gate A}}
    GA --> T4[T4 store, job, API]
    T4 --> GB{{gate B}}
    GB --> T5[T5 pages] & T6s[T6 stage B, first: the benchmark script]
    T6s --> W1[/owner, first sitting: backup, make up, short trial/]
    T6s --> T6b[T6 stage B: reconciliation, breaks, resource spec]
    T5 & T6b --> T6c[T6 stage B, last part: the specs, the run for gate C]
    T6c & W1 --> GC{{gate C}}
    GC --> W2[/owner, second sitting: full benchmark, pseudonymised run/]
    W2 --> T7[T7 audit and review] --> CL[closing] --> GD{{gate D}} --> G2{{G2}}
```

| Task | Role | Model, effort | Needs | Hands over |
| --- | --- | --- | --- | --- |
| This package; **owner gate G1** | architect | | Phase 06 merged | |
| [T1](tasks/t1-ground-truth.md) Fixtures and hand-written expectations | qa-engineer | Sonnet, high | G1 | Two fixture folders under `datasets/synthetic/` |
| [T2](tasks/t2-pseudonymised-views.md) Pseudonymised resource views on the existing surfaces | engineer | Sonnet, high | G1 | The platform function, two settings, one operation, three modules and three pages that use it, the test that walks every `GET` |
| [T3](tasks/t3-engines.md) The two engines and the rule document | engineer, not T1's or T6's session | **Opus, high** | T1 merged | The engine package of the new module, pure, with unit tests on the fixtures |
| [T4](tasks/t4-store-job-api.md) Store, job and API | engineer | Sonnet, high | Gate A | The migration, the sixth leased job, sixteen operations, six settings, the contracts, the recorded answers |
| [T5](tasks/t5-pages.md) Pages and end-to-end specs | engineer, T2's session where possible | Sonnet, medium | Gate B. It does not wait for the owner's first sitting | Ten pages, two sections of the dataset page, two specs |
| [T6](tasks/t6-verification.md) Verification, in two stages | qa-engineer, T1's session, never T3's | Sonnet, high | Stage A: T3 handed over. Stage B: gate B; its last part: T5 merged | A: the reference and the checks, and the run that counts for gate A. B: **first the benchmark script with its integration test, handed over and merged on its own;** then reconciliation, deliberate breaks, the resource spec, the gate table, and the run that counts for gate C |
| [T7](tasks/t7-final-review.md) Final review: security audit and independent review, side by side | security-auditor; independent-reviewer | Sonnet, medium; **Opus, high** | Gate C and the benchmark report | Two review reports, one triage |
| Closing: documents as built, fix round, acceptance report, map | architect, coordinator | Sonnet, medium | T7 | The edits of the package's section 9, the report for G2 |

**Counted plainly.** Seven task specifications, nine worker sessions (T6 runs in two stages, the second with one
handoff in its middle; T7 is two read-only sessions), and this package and the closing around them. Phase 06 had 19
tasks, 18 specifications and 7 fix tasks.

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
| **AC-2** | **Exit criterion, SLA.** On `itsm-tiny` under the three rules that ADR-0049 names and on every SLA fixture, through the API: the verdict and detail of every case, its start record, its end or last record, and the elapsed time; and the four groups (no start, does not apply, applicability not recorded, applies) add up to the cases. **A case of unknown applicability is in no other count, is not in `applicable`, and is in neither end and not in the denominator of the range;** the fixture with two starts at the first instant that differ on the condition proves it | Literal tests | T1 (fixture), T3, T4 |
| **AC-3** | **Exit criterion, pseudonyms.** With the setting on, no `GET` operation of the contract returns a text equal to a recorded resource name of its dataset; with it off, the names are where the package's section 4 says; an operation without an entry fails the test. Every page with a resource shows the notice. The end-to-end suite passes on a deployment in either mode, and no spec of this phase asserts a resource by a literal name | The walk over the OpenAPI document, in both modes: it proves that the API sends codes. Component tests of the notice, on the recorded answers with only the answer of the presentation operation switched: they prove the notice and its sentences, and assert no code, since the answers are recorded with the setting `recorded` (AC-22 (d)). One end-to-end run in each mode: the run of the owner's second sitting proves that the pages show codes | T2, T4 (its operations), T5, T6 |
| AC-4 | On every fixture and on random small logs, the engine gives what a check of every admissible order, one by one, gives: recorded places, the four classes, the two bounds of the handovers, returns per resource, every SLA verdict | Property tests against the reference | T6 |
| AC-5 | The three clean committed logs give the counts of the [budgets](budgets.md), section 1, in the engine, the reference and the script alike | Test on the committed datasets | T6 |
| AC-6 | One checksum for two computations. One checksum of the analysis for one log as CSV, JSON and XES, and one of an evaluation for the three files that the generator writes. For the same log written with another order of its same-instant events: every count and the tables of resources, pairs and cases are equal row for row; handover and SLA rows are equal but for their records | Integration tests | T4, T6 |
| AC-7 | **Every figure opens onto cases and events.** Every stored total equals a count or a sum over the stored rows. A count of cases, handovers or resources has a list of that length. A count of steps, of events that are not steps, or of pairs of a class has a list of cases with that stored length, whose rows add up to it. **One exception, named in the [data model](data-and-api.md), section 4: the steps of one resource.** They open the cases of that resource, a list of the length of the resource's count of cases, whose rows hold the steps of the case and do not add up to the figure; the page says so above that list. In its place: the steps of all resources add up to the steps that name a resource, on `itsm-tiny` and the fixtures the steps of each resource are the hand-written number, and the reconciliation counts them again in the events of its cases on the logs that it covers. Every page shows the numbers of its lists | SQL in a test; reconciliation through the API; the end-to-end specs | T4, T6, T5 |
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
| AC-19 | **Typed values.** A condition's attribute that a JSON file records as a number or a boolean is compared in its text form; a list or an object is another value; an absent one is not recorded | One named integration test on T1's two JSON fixtures (the folders `datasets/synthetic/sla-fixtures/typed-numbers/` and `datasets/synthetic/sla-fixtures/typed-other/`), through the import and the read of events | T1 (fixture), T4 (test) |
| **AC-20** | **Guardrails on workload and returns** (owner, design gate). On the pages of the analysis (the analysis, one resource, the handovers, the cases, one case): "productivity", "utilisation" or "utilization", "performance", "efficiency", "best", "worst" and "top" are not used about a resource, and "rework", "inefficient", "bounce" and "ping-pong" not for a return, in any sentence, heading, column name, label, link or accessible name. The sentence that the counts are not a measure of productivity, utilisation or individual performance, and the sentence that a return is by itself neither rework nor inefficiency, stand where the [interface](interface.md) says, and are the only places where three of those words and "rework" and "inefficiency" occur. A table ordered by a count says that it is ordered by that count and by nothing else; no column is a rank | A component test that renders each of these pages from the recorded answers and searches its text and accessible names, twice: as recorded, and with only the answer of the presentation operation switched to `pseudonymised`. The second rendering uses the same recorded answers, whose labels are names, and asserts the notice, the sentences and the absent words, never a code. That the pages show codes is proved by the end-to-end run of the second sitting and by T2's walk (AC-3) | T5 |
| **AC-21** | **Pseudonymisation is not called anonymisation** (owner, design gate). The notice, the comment beside the setting in the example environment file and the entry of the threat model each say that pseudonyms are not anonymity. "Anonymous", "anonymised", "anonymized" and "anonymisation" occur in the code, the pages and the documents of this feature only in a statement of what it is not | A component test of the notice (T2). **A search of the files that the task changed, for the four words, as a line of every handoff** (rule 16 of the tasks): each hit is quoted and is a statement of what the feature is not, or the line says "none". The same search over the whole diff of the phase at the closing | Every task, in its handoff; T2 and T5 also for the words of the pages; the closing; T7 checks it |
| **AC-22** | **The key is protected** (owner, design gate). (a) The example environment file holds the variable's name with an empty value. (b) With the setting on and no key the API does not start, and the error names the variable and never a value. (c) The log captured while the API starts, and while it answers every `GET` operation of the walk on a pseudonymised deployment, holds no key. (d) No recorded answer holds a key or a code: recorded answers are taken with the setting `recorded`. (e) The benchmark builds its key when it runs and prints none; its raw output is searched before it is committed. (f) No fixture and no report holds a key, real or made up; test keys are put together at run time. (g) The line of `compose.yaml` passes the value of the environment through, has no default, and stands under the `api` service alone. (h) The secret scan runs before each merge, and no agent reads an environment file | Unit and integration tests for (a) to (d); a search for (e) and (f); the reading of one line for (g); the scan for (h) | T2: (a), (b), (c). T4: (c) for its operations, (d). T6: (e). Every task: (f); T7 audits it. The coordinator: (g), (h) |
| **AC-23** | **Public demonstration data stay synthetic** (owner, design gate). Every data file that the phase adds, a log or a fixture of events or of rules, lies under `datasets/synthetic/` and is written by hand or generated by the committed generator. The recorded answers for the web tests are answers of the API about those committed files and hold nothing else. No log, fixture, recorded answer, test or report holds a name, a case ID or a value taken from a real system. Whichever value the public demonstration runs with (Phase 10), it holds the committed synthetic scenarios and nothing else | The handoff of every task that adds a data file names each file and how it was made. The coordinator reads the diff of every merge for a data file outside `datasets/synthetic/` and outside the folder of recorded answers, and stops the merge on one. The audit of the whole diff | T1 and T4 (the files they add), every task (none elsewhere); the coordinator, at every merge; T7, session A |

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
| `compose.yaml` | The coordinator, once, in the owner's first sitting, with the owner's approval |
| Documents of the package's section 9 | The coordinator and the closing |

## 5. Tests: who runs what

**Every setting stays as it is** (decision D13 (a); the owner at the design gate: sandbox settings and framework
permissions unchanged). In a worker's sandbox the project's Python cannot be executed, so nothing that goes through
`uv run` starts there: not `make test-unit`, `make lint`, `make typecheck` or `make contracts`, and no `pytest` on
a named file. The owner's two rules for tests follow from that:

- **Targeted tests wherever the sandbox supports them.** That is the web package, and the JSON of the fixtures.
- **For API work, the existing authorized commands only:** `make check` and `make test`, each as a command of its
  own, in a turn that the coordinator gives. `make e2e`, `make app-refresh` and `make migration-rehearsal` are the
  coordinator's.

| Work | What its worker runs | When |
| --- | --- | --- |
| Web code (T5, and the web part of T2) | `make test-web`; the lint and the type check of the web package. In the sandbox, about 35 s | As often as needed |
| Fixtures (T1) | `python3 -I -m json.tool` on each JSON file | As often as needed |
| API code (T2's API part, T3, T4, T6) | `make check`, only the runs of the table below | As that table says |
| The recorded answers for the web tests (T4) | `make test`, once: run 4 of the table below | Before T4's two runs of `make check` |
| Deliberate breaks in the engine and the API (T6) | `make test`, twice | Section 8 |
| End to end | Nothing. The coordinator runs `make e2e` at gates A, C and D, and once more in the owner's second sitting | |

**Equivalent evidence: no complete gate is run twice on one tree.**

- A complete `make check` that ended 0 on a commit whose tree is equal, outside `docs/`, to the commit that a gate
  is taken on **counts as that gate's `make check`.** The coordinator reads its result lines in the worker's
  transcript, compares the two commits (`git diff --stat` between them, without `docs/`, shows nothing), and
  records the commit and the counts in the gate table.
- So **the last task before a gate makes the run for the gate.** Before that run the coordinator merges the head of
  the phase branch into the task's branch (a worker does not merge, rule 11 of the tasks), so that the task's
  commit holds everything the gate will hold. The coordinator then does not repeat the run.
- The coordinator runs `make check` itself whenever the trees differ outside `docs/`.
- **No complete gate is run on a commit that changes documents only,** and a worker does not make a run that the
  next gate would repeat on the same tree.
- A gate keeps what it shows (section 6). Only who produces the evidence of `make check` changes.

**The whole-suite runs that remain, task by task.** Each is `make check`, but for run 4.

| Run | By | On | Counts for |
| --- | --- | --- | --- |
| 1 | T2 | Its API part: the function, the settings, the operation, the three modules, the walk. No web code that uses the new type yet | Regenerating the contracts, which nothing else can do. The run goes through lint, types and every test and **stops at its contracts step by design,** with the two regenerated files in the tree. T2 commits them, then does its web part with targeted tests, and makes no second run: gate A's run covers the whole |
| 2 | T3 | Its delivered commit | The engine's author seeing their own tests, lint and types once. It is the only way they can |
| 3 | T6, stage A | Its last commit, after the coordinator has merged T1, T2 and T3 into its branch | **Gate A** |
| 4 | T4 | Its code complete, **with `make test`** | **Yielding the recorded answers.** T4's integration tests compare each named answer with a committed file, and the files do not exist yet, so these tests fail by design and write each answer under `dist/`; every other test has to pass. T4 reads each written answer against T1's expectations, copies it into the folder of recorded answers and commits them. `make check` would stop at the same tests and never reach its contracts step, so the shorter command is enough |
| 5 | T4 | The commit with the recorded answers | Regenerating the contracts. Lint, types and every test have to pass; the run stops at the contracts step by design. T4 commits the two regenerated files on their own |
| 6 | T4 | The commit with the regenerated contracts, after the coordinator has merged the phase head into its branch if that has moved outside `docs/` | **Gate B** |
| 7 | T6, stage B, first handoff | The benchmark script and its integration test | The script having met a database, its lint and its types, before the owner's first sitting |
| 8 | T6, stage B, end | Its last commit, after the coordinator has merged T5 and the `compose.yaml` commit into its branch | **Gate C** |
| None | | The closing commit, when it differs from run 8 only under `docs/` | **Gate D** takes run 8 |

**Eight runs, all by workers, none by the coordinator:** seven of `make check` and one of `make test` (run 4),
against eleven of `make check` in the package as it was put to the owner (seven by workers and four by the
coordinator). Beside them, two runs of `make test` for the deliberate breaks, against four.

**Why T4 needs three and not two.** A test that compares an answer with a recorded file cannot pass before the file
exists, and a test that passes when its file is missing proves nothing; so the answers come from a run that fails.
The contracts are regenerated only by the last step but one of `make check`, which a failing test step never
reaches; so that is a second run. The run that counts for gate B has to end 0; that is the third. No run can be
saved without weakening the comparing tests or writing a recorded answer by hand, and neither is done. T2 has no
such step: it records no new answer, and the existing recorded answers have to stay as they are.

More runs come only from what goes wrong or changes late:

- a run that fails for a reason other than the one it fails for by design (the comparing tests in run 4, the
  contracts step in runs 1 and 5) is repeated after its fix;
- a fix round after T7 that changes code: its last task makes one run after the coordinator has merged the phase
  head into its branch, and that run counts for gate D (two runs if the fix changes a response model, and one
  more before them if it changes a recorded answer);
- a closing edit outside `docs/`. There are two candidates: the status sentence of `README.md` and, only with the
  owner's approval, the overview in `CLAUDE.md`. If neither a fix nor an earlier commit carried them into a counted
  run, the coordinator runs `make check` once on the closing commit.

**One step of `make check` reads documents.** Its first step, `agents-check`, checks the links and the backticked
paths of every markdown file under `docs/engineering/ai-engineering/`, and the numbers and status lines of the
records. A commit that changes only documents is therefore not covered by the evidence of an earlier run for that
one step. The step is the script `scripts/check_agent_config.py`, which uses the standard library only. The make
target starts it through `uv run`, which does not start in the sandbox; the coordinator starts the same script with
the system's Python (`python3 -I`), which does, and did so for this package and for the closure of Phase 06. **The
coordinator runs it on every commit that changes documents,** and the gate table records it as that script run
directly, not as `make agents-check`.

**What this means, plainly.**

- **Lint, type and import-contract errors of API code are first seen in a whole run,** not while the code is
  written. The engine's author gets one answer per run of more than 20 minutes.
- **Targeted tests in the workers are reached for the web package only.** The owner's instruction is kept as it is
  worded: wherever supported.
- One `make check` or `make test` at a time on this machine (TB-27): the coordinator hands out the turn, and gives
  none during a sitting of the owner.
- Phase 06 had a gate of the worker for each of 19 tasks and their fix rounds, about ten gates of the coordinator,
  and 25 breaks of one `make test` each.

A test that fails once and passes when run again is recorded with its name in the handoff and in TB-28. It is never
run again to make it pass, and no assertion is weakened.

## 6. Integration, gates and the owner's two sittings

The coordinator merges with merge commits, locally, in this order: T1, T2, T3, T6 stage A, T4, the benchmark script
of T6 stage B, T5, the rest of T6 stage B, the fixes. Before each merge: `git merge-tree` for conflicts, a secret
scan of the branch, and a reading of the product diff against the spec's *May edit* list and acceptance evidence.
Before the run that counts for a gate, the coordinator merges the head of the phase branch into the branch of the
task that makes the run (section 5).

**Which start waits for a gate, and which does not.**

| Start | From | Why that is enough |
| --- | --- | --- |
| T1, T2 | The phase branch at G1 | Nothing of the phase exists yet |
| T3 | The merge of T1, **before gate A** | T1 brings data files and their notes, no code. The coordinator has scanned them and the architect has compared them with the script |
| T6 stage A | The merge of T3, **before gate A** | The engine is pure: no database, no API, no other module. T3's worker ran `make check` on the delivered commit. Accepting this engine is what stage A is for, and gate A then runs on the merge that holds both |
| **T4** | **The commit that passed gate A** | The store is built on an accepted engine and on the merged contracts of T2 |
| **T5, T6 stage B** | **The commit that passed gate B.** Neither waits for the owner's first sitting | Pages and reconciliation need the gated API. They do not need the migrated stack (below) |
| The last part of T6 stage B: its edits to T5's two specs, and its run for gate C | **The merge commit of T5** on the phase branch, which the coordinator merges into T6's branch together with the `compose.yaml` commit of the first sitting | Tests only, on paths that T5 has handed over. On those paths the order is T5, then T6. The run is made on the tree that gate C is taken on |

So "no worker starts from a merge that has not passed its gate" holds for every start that builds product code on
product code: T4, T5 and T6 stage B. It does not hold, on purpose and as the table says, for T3, for T6 stage A
and for the last part of T6 stage B.

**The four gates.** Each keeps what it shows. The evidence of `make check` comes from the run named in section 5,
which the coordinator reads and records; everything else in the third column the coordinator runs itself.

| Gate | On | Evidence of `make check` | The coordinator runs | It shows |
| --- | --- | --- | --- | --- |
| **A** | The merge of T6 stage A, which holds T1, T2 and T3 | Run 3, of T6 stage A | The comparison of the two trees; `make app-refresh`; `make e2e` | The fixtures load; the engines agree with the expectations and the reference; names and pseudonyms are right in every existing answer; the existing pages and their end-to-end specs still pass with the notice in place |
| **B** | The merge of T4 | Run 6, of T4 | The comparison; `make migration-rehearsal` (one approval) | The store, the job and every operation; additions only in the contract, which T4 has regenerated and committed; the migration goes up, back and up |
| **C** | The merge of T6 stage B, which follows that of T5, after the owner's first sitting | Run 8, of T6 stage B | The comparison; `make app-refresh`; `make e2e` | The pages on the migrated stack, with the reconciliation and the accessibility checks |
| **D** | The closing commit, after the fixes | Run 8, when the closing commit differs from it only under `docs/`; otherwise the last run of the fix round, or one run of the coordinator | The comparison; `make e2e`; `npm run build`; `actionlint`; the secret scan of the whole history; contracts, migration and codebase map current | What G2 asks for, on one commit |

A gate that fails stops the tasks that wait for it. The failure goes back to the task that owns the failing path,
as one fix round; the evidence is made again on the new merge. If the trees of a gate differ outside `docs/` from
the run that was meant to count, the coordinator runs `make check` itself and says so in the gate table.

**What needs the migrated, running stack, and so waits for the first sitting.**

| Work | Needs it | Why |
| --- | --- | --- |
| T5, all of it | No | Component tests read recorded answers; its two end-to-end specs are written and not run by T5 |
| T6 stage B: reconciliation, breaks, the resource spec, its runs of `make check` and `make test` | No | The API tests create and migrate databases of their own on the running PostgreSQL, as every `make check` does; the specs are not run by T6 |
| The short trial and the full run of the benchmark | **Yes** | They run in the container, on the image built from the phase's code, as the benchmark of Phase 06 did; `make up` builds that image |
| `make app-refresh` and `make e2e` at gate C, and everything after it | **Yes** | `make app-refresh` refuses to start code whose schema the database does not have |

**The owner's first sitting, after the benchmark script of T6 is merged and before gate C.** One sitting:

1. A backup of the shared development database, validated by a restore into a database of its own, as before the
   migrations of Phase 06.
2. The approval of one edit of `compose.yaml` by the coordinator: seven lines of the new settings in the
   environment that four services share, and the key's line under the `api` service alone. The key's line passes
   the value of the environment through and has no default.
3. `make db-report`; `make up`, which rebuilds the stack and applies the one migration; `make db-report` again. The
   two reports show the schema version before and after, and that the datasets and events are the same.
4. `make app-stop`; **the short trial of the benchmark,** in the owner's terminal, on one small log
   ([budgets](budgets.md), section 5); `make app-refresh`.

A trial that fails is what the trial is for: the script goes back to T6, which corrects it before its last run,
and the second sitting then begins with the short trial again.

**The owner's second sitting, after gate C.** One sitting:

1. `make app-stop`; the full run of the benchmark, in the owner's terminal, on the commit that passed gate C;
   `make app-refresh`. The short trial comes first only if the script changed since the first sitting.
2. One start of the stack with `PULSE_RESOURCE_NAMES=pseudonymised` and a key, set by the owner in their own
   environment file, then `make e2e` by the coordinator, then the stack back as it was. The whole suite runs: the
   resource spec reads which mode the deployment is in and asserts that mode, and no other spec of this phase
   asserts a resource by a literal name (T5). No agent reads that file or sees the key.

**Nothing else asks the owner before G2** but the closing: the codebase map update, and the overview in
`CLAUDE.md` only with the owner's approval. No permission, sandbox or framework setting changes, at no point of the
phase, and no volume is removed.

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
| A gate of the coordinator after every merge | A failure of two tasks together appears at a gate where up to four tasks are merged, and has to be traced back | The merge order; `git merge-tree` before each merge; the run for a gate is made on the merged tree by its last task |
| A `make check` that the coordinator starts itself at each gate | A gate rests on a run that a worker made and reported | The coordinator reads the result lines in the worker's transcript, compares the two trees and records the commit and the counts; it runs the gate itself whenever the trees differ outside `docs/` |
| A passing run of its own for every API task | T2 hands over its web part and its regenerated contracts without a second run; a fault there shows at gate A | T2's API part passed every step before the contracts step; its web part has the targeted tests, lint and type check of the web package; gate A's run is on the merged tree |
| Three authors for fixtures, hand verdicts and reference | The expectations and the reference can share one misreading | Two authors and the script as a third reading; the disagreement rule of section 1 |
| Tasks no larger than a day's session | T4 and T5 can outlast a session's context | The two agreed places to split |
| A second migration for a correction | A fault in the tables found after gate B costs an owner decision | The data model is in the package; T4 tests every constraint; the rehearsal is before `make up` |
| Deliberate breaks at every level, one run each (25 in Phase 06) | A test that would not catch its defect stays unnoticed; two breaks in one run could hide each other | Six breaks. Four in the engine and the API in two runs of `make test`: three that share no code and no test (the network engine, the SLA engine, the labels) in one run, each caught by a named test of its own part, and the second break of the network engine in the other. Two in the pages, by `make test-web` |
| Trial runs of the benchmark, with their corrections, in a session of their own before the measured run | A fault of the script costs the full run | The script and its integration test are handed over first and make one run of `make check`; the short trial is in the owner's first sitting; the full run is in the second, and begins with the trial again only if the script changed |
| A browser test of every state | States that only a small limit shows are checked in components only | The list of what was not reached, in the acceptance report |

**Targeted tests, as the owner worded them at approval:** wherever supported. That is the web package and the
fixtures. For API code the authorized commands are whole suites, and section 5 keeps their runs to eight: seven of
`make check` and one of `make test`, beside the two runs of `make test` for the deliberate breaks.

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

Besides the two sittings and G2: a material benchmark result ([budgets](budgets.md), section 4); a disagreement that
the record's text does not settle; a new dependency; a change to an existing table, path, schema member or accepted
record; a second migration; a new exemption of the secret scan; a permission, sandbox or framework change; a gate
that cannot be passed without weakening a test; work that belongs to Phase 08, 09 or 10. Routine operations do not
stop.
