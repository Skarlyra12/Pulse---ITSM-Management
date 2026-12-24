# Phase 06: task specifications

One file per task of the [plan](../plan.md), section 10, in the framework's
[template](../../templates/task-spec.md). They are **proposed** with the G1 package; no task starts before the owner
approves G1. The rules below hold for every task; a spec only adds to them.

## Rules for every task

1. **Read** the ADRs that your spec names, whole. They are *Proposed*; their text as approved at G1 binds this phase.
2. **Stay in your list.** *May edit* is complete. A file that you need and that is missing from it is a question for
   the coordinator. In these specs a path in backticks exists today. **A file or folder that does not exist yet is
   named in plain words after the existing folder it goes into:** "`apps/api/tests/unit/`: only the new file
   test_conformance_model.py" allows that one file.
3. **No new dependency,** no change to an existing table, API path or schema member, no change of a limit or budget,
   no framework, permission or sandbox change. Each of these is an owner decision.
4. **Independence.** If your spec says "do not open" a file, do not open it, and say in the handoff that you did not.
   This holds for the hand verdicts, the reference and the evidence scripts of this phase. A failing check is
   described to you in terms of the ADR, never with the other side's code or reasoning.
5. **Correct in two ways.** Test expected values that were worked out by hand, not values copied from the program's
   own output.
6. **If a rule of an ADR turns out to be ambiguous or wrong, stop and ask.** Do not choose. The plan, section 8,
   says how a disagreement is settled.
7. **Data.** Only `datasets/synthetic/` and generated logs. No activity name, case ID or other value of a log or a
   model in an error, a log line or a metric.
8. **Gates.** `make check` as a command of its own, and **only one run at a time on this machine**: ask the
   coordinator for the turn, and say when you are done. It takes 7 to 8 minutes. `make test-web` runs alone inside
   the sandbox. A gate that did not run is reported as not run, with the reason. If a test fails that you did not
   touch, keep the whole output and report the test's name (TB-28); do not run it again to make it pass.
9. **The stack.** `make app-refresh`, `make app-stop` and `make db-report` need no approval. `make
   migration-rehearsal` asks the owner once and is the rehearsal of a migration. `make up`, `make down` and every
   direct Compose command ask the owner; a worker does not run them. No volume is ever removed.
10. **Worktrees.** The disk is short. Start in a finished worktree that the coordinator names, on a new branch from
    the head of `phase-06/conformance-checking`; do not create a worktree of your own.
11. **Commits.** `git add` and `git commit` alone, message in quoted `-m` arguments. No push, no merge, no rewriting.
12. **Secret scan.** The coordinator scans every task branch before its merge, new datasets and fixtures included.
    A finding is reported to the owner, never allow-listed by an agent.
13. **Route.** The coordinator runs `scripts/agent_routing.py` on your spec when the task starts and records the
    result in it. Until then the section "Route" is empty on purpose.

## Files

| Task | Spec |
| --- | --- |
| T2 to T5 | [Fixtures](t02-fixtures.md), [models, generator and noisy logs](t03-models-generator-noisy-logs.md), [hand verdicts](t04-hand-verdicts.md), [reference](t05-reference.md) |
| T6 to T8 | [Model document](t06-model-document.md), [engine](t07-engine.md), [checks](t08-checks.md) |
| T9 to T12 | [Models: store and serve](t09-models-service.md), [results: store and serve](t10-results-service.md), [benchmark](t11-benchmark.md), [pages](t12-pages.md) |
| T13 to T17 | [Documents](t13-documents.md), [QA](t14-qa.md), [security audit](t15-security-audit.md), [independent review](t16-independent-review.md), [closing](t17-closing.md) |

## Who may not see what

| Task | Does not open |
| --- | --- |
| T2 | The two evidence scripts of this phase. The engine and the reference do not exist yet |
| T4 | The engine package, the reference, the evidence scripts |
| T5 | The engine package, the hand verdicts, the evidence scripts |
| T6, T7 | The hand verdicts, the reference and its tests, the evidence scripts |
| T8 | It reads everything, and edits tests only |

T4 and T5 are merged into the phase branch only after T7 is handed over (plan, section 10).

## Who owns a file, when two tasks need it

Tasks that share a file never hold it at the same time. The order is the order of ownership; the later task starts
from, or rebases onto, the earlier one's merge before its last gate.

| File | Tasks, in order |
| --- | --- |
| `datasets/synthetic/README.md` | T2, T3 |
| `apps/api/tests/unit/test_analytics_engine.py` (the expected set of its test over every committed dataset, only if a new log needs listing) | T2, T3 |
| The noisy dataset folders | T3 (generated files), T4 (the verdict file only) |
| `apps/api/pyproject.toml` (import contracts only) | T6, T9, T10 |
| The engine folder of the new module, and its `__init__.py` | T6, T7 |
| The new module outside its engine folder | T9, T10 |
| `apps/api/src/pulse/config.py`, `.env.example`, `compose.yaml`, `apps/api/src/pulse/main.py` | T9, T10 |
| `packages/contracts/`, the migrations folder, the recorded answers for the web tests | T9, T10 |
| `apps/api/tests/integration/test_migrations.py`, `apps/api/tests/unit/test_config.py`, `apps/api/tests/unit/test_http_guards.py` | T9, T10 |
| `docs/operations/resource-budget.md` | T11, T13 |
| The new web folders and `apps/web/src/lib/api.ts`; the new end-to-end spec | T12 (then T14, tests only) |
| `docs/engineering/technical-backlog.md`, `docs/roadmap.md` | T13, T17 |
