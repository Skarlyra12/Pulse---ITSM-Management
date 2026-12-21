# Phase 05: task specifications

One file per task of the [plan](../plan.md), section 9, in the framework's
[template](../../templates/task-spec.md). The owner approved G1 on 2026-12-21 ([decision](../g1-decision.md)). The rules below hold for every task; a
spec only adds to them.

## Rules for every task

1. **Read** the ADRs that your spec names, whole. While they are *Proposed*, their approved text at G1 still binds this phase.
2. **Stay in your list.** *May edit* is complete. A file that you need and that is missing from it is a question for the coordinator.
   A file that does not exist yet is written as its folder and its name: "`apps/web/src/lib/*`, only `variants.ts`" allows that one file.
3. **No new dependency,** no change to an existing table, API path or schema member, no change of a limit or budget, no
   framework, permission or sandbox change. Each of these is an owner decision (GX).
4. **Independence of the reference.** If your spec says so, do not open
   `variants_reference.py` in `apps/api/tests/unit/`, the tests that import it, or the two scripts in
   `docs/engineering/ai-engineering/phase-05/evidence/`. Say in the handoff that you did not.
   A failing check against the reference is described to you in terms of the ADR, not with its code.
5. **Correct in two ways.** Test expected values that were worked out by hand, not values copied from the program's own output.
6. **Data.** Only `datasets/synthetic/` and generated logs. No activity name, case ID or other log value in an error, a log line or a
   metric.
7. **Gates.** In your sandbox, `make lint`, `make typecheck`, `make test-unit`, `make contracts` and `make migration` fail, because
   uv's Python is out of reach (AER-23). Do not work around that. What works is **`make check`** (or `make test`), as a command of
   its own: it runs the linters first, so mistakes in style show within seconds, then every test, then the generated files. Two
   things also run inside the sandbox: `make test-web`, and Ruff itself, for example
   `apps/api/.venv/bin/ruff format apps/api scripts`. In a new worktree that folder may not exist before the first `make check`.
   - It needs PostgreSQL and Redis, and **only one run at a time on this machine.** Ask the coordinator for the turn, and say when
     you are done.
   - `make e2e` needs the whole stack and is run by the coordinator or by QA.
   - A gate that did not run is reported as not run, with the reason.
8. **Commits.** `git add` and `git commit` alone, message in quoted `-m` arguments. No push, no merge, no rewriting.
9. **Secret scan.** The coordinator scans every task branch before its merge, because the scanner is not part of a worktree. A
   finding is reported to the owner, never allow-listed by an agent.
10. **If a rule of an ADR turns out to be ambiguous or wrong, stop and ask.** Do not choose.

## Files

| Task | Spec |
| --- | --- |
| T2 to T5 | [Fixtures](t02-fixtures.md), [reference](t03-reference.md), [grouping engine](t04-grouping-engine.md), [shared fixes](t05-shared-fixes.md) |
| After T4, T8 and T9 | [Checks against the reference](checks-against-the-reference.md) |
| T6, T7 | [Store and serve groupings](t06-grouping-service.md), [benchmark](t07-benchmark-grouping.md) |
| T8 to T12 | [Comparison engine](t08-comparison-engine.md), [cluster engine](t09-cluster-engine.md), [comparisons](t10-comparison-service.md), [clusters](t11-cluster-service.md), [benchmark](t12-benchmark-comparison-clusters.md) |
| T13 to T15 | [Ranking](t13-ranking-pages.md), [comparison](t14-comparison-pages.md), [similar variants](t15-similar-variants-page.md) |
| T16 to T20 | [Documents](t16-documents.md), [QA](t17-qa.md), [security audit](t18-security-audit.md), [independent review](t19-independent-review.md), [closing](t20-closing.md) |

## Who owns a file, when two tasks need it

Tasks that share a file never run at the same time. The order is the order of ownership.

| File | Tasks, in order |
| --- | --- |
| `apps/api/pyproject.toml` (import contracts only) | T4, T6, T10 |
| `apps/api/src/pulse/modules/variants/` outside `engine/`; `test_variants.py` in `apps/api/tests/integration/` | T6, T10, T11 |
| `apps/api/src/pulse/config.py`, `.env.example`, `compose.yaml` | T6, T10, T11 |
| `packages/contracts/` and the migrations folder | T6, T10, T11 |
| `apps/web/src/test/variants/` (recorded answers) | T6, T10, T11 |
| `benchmark_variants.py` in `scripts/`; `docs/benchmarks/phase-05-variants.*` | T7, T12 |
| `apps/web/src/components/variants/`; `page.tsx` in `apps/web/src/app/variants/[id]/`; `apps/web/src/lib/api.ts`; `variants.spec.ts` in `tests/e2e/specs/` | T13, T14, T15 (then T17, tests only) |
| `apps/web/src/app/datasets/[id]/` | T5, T13 |
| `docs/engineering/technical-backlog.md` | T5, T20 |
