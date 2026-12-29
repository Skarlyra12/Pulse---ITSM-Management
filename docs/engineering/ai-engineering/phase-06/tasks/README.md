# Phase 06: task specifications

One file per task of the [plan](../plan.md), section 10, in the framework's
[template](../../templates/task-spec.md). The owner approved them with the G1 package on 2026-12-24
([record](../g1-decision.md)), which binds every task. The rules below hold for every task; a spec only adds to them.

## Rules for every task

1. **Read** the ADRs that your spec names, whole. Their status line says *Proposed* until the end of the phase; the
   owner approved their text at G1, and it binds this phase.
2. **Stay in your list.** *May edit* is complete. A file that you need and that is missing from it is a question for
   the coordinator. In these specs a path in backticks exists today. **A file or folder that does not exist yet is
   named in plain words after the existing folder it goes into:** "`apps/api/tests/unit/`: only the new file
   test_conformance_model.py" allows that one file.
3. **No new dependency,** no change to an existing table, API path or schema member, no change of a limit or budget,
   no framework, permission or sandbox change. Each of these is an owner decision.
4. **Independence.** If your spec says "do not open" a file, do not open it, and say in the handoff that you did not.
   This holds for the hand verdicts, the reference and the **four** evidence scripts of this phase:
   `docs/engineering/ai-engineering/phase-06/evidence/g0_measurements.py`, and beside it `g1_measurements.py`,
   `g1_corrections.py` and `g1_import_bound.py`. Their saved outputs, the text files of the same folder, hold
   results that the records already quote, and may be read. A failing check is described to you in terms of the ADR, never with the other
   side's code or reasoning.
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
11. **Commits.** `git add` and `git commit` alone, message in quoted `-m` arguments. No push, no merge, no rebase
    and no other rewriting. When your branch needs a later head of the phase branch, the coordinator merges it in
    (this phase's choice; the workflow would also let a later task rebase).
14. **Protected files.** An edit of `compose.yaml`, the `Makefile`, `infrastructure/docker/` or `scripts/stack/` asks
    the owner. Only T9 and T10a have `compose.yaml` in their lists. If an edit is refused, stop and report.
12. **Secret scan.** The coordinator scans every task branch before its merge, new datasets and fixtures included.
    A finding is reported to the owner, never allow-listed by an agent.
13. **Route.** The coordinator runs `scripts/agent_routing.py` on your spec when the task starts and records the
    result in it. Until then the section "Route" is empty on purpose.

## Files

| Task | Spec |
| --- | --- |
| T2 to T5 | [Fixtures](t02-fixtures.md), [models, generator and noisy logs](t03-models-generator-noisy-logs.md), [hand verdicts](t04-hand-verdicts.md), [reference](t05-reference.md) |
| T6 to T8 | [Model document](t06-model-document.md), [engine](t07-engine.md), [checks](t08-checks.md) |
| T9 to T10b | [Models: store and serve](t09-models-service.md), [results: store, job and result](t10a-results-store-and-job.md), [results: lists and drill-downs](t10b-results-lists.md) |
| T11 to T12b | [Benchmark](t11-benchmark.md), [pages: models, check and result](t12a-pages-models-and-result.md), [pages: forms, activities and cases](t12b-pages-forms-and-cases.md) |
| T13 to T17 | [Documents](t13-documents.md), [QA](t14-qa.md), [security audit](t15-security-audit.md), [independent review](t16-independent-review.md), [closing](t17-closing.md) |

There are 19 tasks and 18 specs: T1 is the G1 package and has none. T10 and T12 of the first plan are two tasks
each, numbered with a letter so that no other task changed its number.

## Who may not see what

"The evidence scripts" are the four of rule 4.

| Task | Does not open |
| --- | --- |
| T2 | The four evidence scripts. The engine and the reference do not exist yet |
| T4 | The engine package, the reference, the four evidence scripts |
| T5 | The engine package, the hand verdicts, the four evidence scripts |
| T6, T7 | The hand verdicts, the reference and its tests, the four evidence scripts |
| T8 | It reads everything, and edits tests only |

T4 and T5 are merged into the phase branch only after T7 is handed over (plan, section 10). From then on the phase
branch holds them, so in a fix round after T8 the engine's author works from a case described in terms of the ADR,
in a worktree that has them, and still does not open them; the handoff says so.

## Who owns a file, when two tasks need it

Tasks that share a file never hold it at the same time. The order is the order of ownership; the later task starts
from the earlier one's merge. Where a later task has started before that merge, the coordinator merges the phase
branch into its task branch before its last gate (rule 11); nothing is rebased.

| File | Tasks, in order |
| --- | --- |
| `datasets/synthetic/README.md` | T2, T3 |
| `apps/api/tests/unit/test_analytics_engine.py` (the expected set of its test over every committed dataset, only if a new log needs listing) | T2, T3 |
| The noisy dataset folders | T3 (generated files), T4 (the verdict file only) |
| `apps/api/pyproject.toml` (import contracts only) | T6, T9, T10a |
| The engine folder of the new module, and its `__init__.py` | T6, T7 |
| The new module outside its engine folder | T9, T10a, T10b (T10b: service, schemas and API only) |
| `apps/api/src/pulse/config.py`, `.env.example`, `compose.yaml` | T9, T10a |
| `apps/api/src/pulse/main.py` | T9 |
| The migrations folder | T9, T10a |
| `packages/contracts/`, the recorded answers for the web tests | T9, T10a, T10b |
| `apps/api/tests/integration/test_migrations.py`, `apps/api/tests/unit/test_config.py`, `apps/api/tests/unit/test_http_guards.py` | T9, T10a |
| `docs/operations/resource-budget.md` | T11, T13 |
| The new web folder for the result pages and its components, `apps/web/src/lib/api.ts`, the new files in `apps/web/src/lib/` | T12a, T12b |
| The result page | T12a (sections 1 to 5), T12b (the forms table and its links) |
| The two new end-to-end specs | T12a its own, T12b its own (then T14, tests only) |
| `docs/engineering/technical-backlog.md`, `docs/roadmap.md` | T13, T17 |

T10b and T12a may run side by side: T10b edits the API and regenerates the contracts, T12a edits the web application
and reads the contracts as T10a left them. Neither edits a file of the other.
