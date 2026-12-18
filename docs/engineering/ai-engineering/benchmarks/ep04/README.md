# EP-04: PULSE engineering pilot

One genuine engineering task through the complete framework, run on 2026-12-18 under the
accepted [ADR-0037](../../../../adr/0037-adaptive-orchestration-and-engineering-retrieval.md),
on the owner's existing subscriptions. Pilot commits `bd2de0b` and `11eb02d`, on local branch
`Skarlyra12/ep04-eng`, from the verified base `5f0c2bb`. Not pushed, not merged.

## Summary

| | Result |
| --- | --- |
| Task | Unit-test the layout worker's contract: ADR-0024 says "Unit tests cover each of these" for its failure modes, and `layout.worker.ts` had 0% coverage |
| Route | *medium*: Engineer + independent Reviewer; governed by ADR-0024; no skill (Unslop correctly not applied: a test file is not UI); Codex not needed |
| Outcome | One new file, 7 tests, `layout.worker.ts` 0% → 100% of lines; no product code, dependency or lockfile changed |
| Architectural compliance | Every ADR-0024 worker obligation proved by a failing test: **8 of 8 mutants caught** at the final commit (6 of 8 before the review) |
| Independent review | Approve with findings: 2 minor, 1 nit. R-2 (a real gap, confirmed by two surviving mutants) fixed in one round |
| Quality gates | `make check` exit 0 at `11eb02d`: agent configuration, Ruff, import boundaries, ESLint, mypy, `tsc`, 113 web tests, 330 API tests, contracts, notices |
| Agent time | 5 min 22 s from the Engineer's first message to the fix report (Engineer 67 s, Reviewer 208 s, fix 23 s) |
| Human interruptions | **1**: the Reviewer's report command, written with a command substitution and a heredoc, asked for approval (allowed), then failed in the sandbox and was resent |
| Retrieval | Disabled for the workers (0 uses); a shadow pack was generated and not given to anyone |
| Spending | None beyond the subscriptions; Codex not used |

## Task selection and isolation

- **Why this task.** [ADR-0024](../../../../adr/0024-graph-layout-elk-in-a-worker.md) (accepted)
  decides that "a worker that throws answers with the error", that "answers carry the
  request's id", that superseded requests are skipped, and that "unit tests cover each of
  these". The page side (`useLayout`) was tested; the worker side was not (0% coverage in
  `make check`). It is small, genuine, needs no dependency, and stays in Phase 03's scope.
- **Phase 04.** The new file (`layout.worker.test.ts` in `apps/web/src/lib/`, on the pilot branch) is not touched by
  the Phase 04 branch; applied alone, the change merges cleanly.
- **Verified source commit.** Base `5f0c2bb` (the engineering branch with ADR-0037
  accepted). Its product code equals `main` at `8709b0d`; the only difference under the
  product paths is the `Makefile`'s `agents-check` gate. The pilot worktree (`ep04-eng`)
  and the Reviewer's (`ep04-rev`, from the Engineer's branch) were new Orca child worktrees
  with `--setup skip`, so the agents ran under the project's permission policy and sandbox.

## The workflow, step by step

1. **Explicit references and knowledge routing.** The spec ([`specs/spec-eng.txt`](specs/spec-eng.txt))
   names ADR-0024 (`Governed by: ADR-0024`, read whole) and, for code navigation, the map's
   explorer section and the exact code files. The knowledge router sends the task's two
   questions to exactly those sources: "where does the layout worker live" → navigation →
   the map; "what must the worker do when a layout fails" → decision → the named ADR.
2. **Adaptive routing** ([`results/route-eng.json`](results/route-eng.json)): *medium*,
   Engineer + independent Reviewer, `governed_by: ADR-0024`, no skills, Codex not needed.
3. **Engineer** (Claude Sonnet, medium effort, Orca worker): read ADR-0024 and the code,
   installed the web dependencies (`npm ci`, adapting the npm cache to the sandbox), wrote
   6 tests, ran the web tests, lint and typecheck, committed `bd2de0b`
   ([handoff](results/handoff-eng.txt)).
4. **Independent Reviewer** (the guarded read-only role, from the requirements and the
   diff only): approve with findings, with a test-to-mutation map for every test
   ([report](results/review-report.txt)).
5. **Triage and one fix round** (coordinator): R-1 (the reviewer could not run the tests) is
   covered by the coordinator's runs; R-2 accepted; R-3 needs no change (ADR-0024 puts
   ignoring late answers on the page, which is tested). The Engineer added a seventh test,
   `11eb02d`.
6. **Coordinator verification** on the pilot commits, checked out detached in the
   coordinator's worktree: the test file, eight mutants, and the full `make check`.
7. **Shadow retrieval**: `engineering_rag.py pack --stage implement` on the spec, recorded
   in [`shadow/pack-implement.txt`](shadow/pack-implement.txt) and never sent to a worker.

## Architectural compliance

| ADR-0024 obligation | Mutant in `layout.worker.ts` | `bd2de0b` | `11eb02d` |
| --- | --- | --- | --- |
| Superseded requests are skipped | M1: drop the `id < latest` check | caught | caught |
| Answers carry the request's id | M2: reply without `id` | caught | caught |
| A worker that throws answers with the error | M3: drop the error message | caught | caught |
| (same, non-Error failures) | M4: do not stringify | caught | caught |
| Requests queued behind arrive first | M5: run without deferral | caught | caught |
| The newest id is kept | M6: plain assignment instead of `Math.max` | caught | caught |
| Deferral is a task, not a microtask (R-2) | M7: `queueMicrotask` | **survived** | caught |
| Deferral is immediate (R-2) | M8: a 50 ms delay | **survived** | caught |

[`mutants.py`](mutants.py) applies each mutant, runs the test file, and restores the file
([`results/`](results/)). Also: both workers read ADR-0024 (transcript audit); no product
code, dependency, lockfile or other file changed (`git diff --stat 5f0c2bb 11eb02d`: one
file, +148); retrieval was not used; Unslop was correctly not applied.

## Metrics

| Measure | Value | Source |
| --- | --- | --- |
| Agent delivery time | Engineer 66.7 s, Reviewer 207.9 s, fix 22.5 s; 5 min 22 s from the Engineer's start to the fix report | [audit](results/audit.json) (message timestamps) |
| Coordinator verification | Two mutant runs and two full gates, about 3 min each, run in the background | coordinator |
| Human approval interruptions | 1 (the Reviewer's heredoc report command) | audit; Orca approval record |
| Coordination overhead | 2 specs, 2 routing runs, 1 Orca run, 2 worker starts, 2 messages (a resend request, the fix round), 1 audit subagent | coordinator |
| Tool calls | Engineer 18, Reviewer 9, fix 7 | audit |
| Sandbox refusals | 5, none a policy problem: the npm cache under the home folder (2, worked around), the Reviewer's npm run, the heredoc send, a chained `cd && git add` (retried standalone) | audit |
| Review findings | 2 minor, 1 nit; 1 fixed, 1 covered by the coordinator, 1 no change | review |
| Tests | Web 106 → 113 (all pass); `layout.worker.ts` 0% → 100% of lines; web `lib` lines 93.6% → 97.3%; API 330 pass | `make check` |
| Context given | Engineer spec 3,587 characters; ADR-0024 8,538 (read whole); Reviewer spec 3,201. The shadow pack (5,346) was not given | file sizes |
| Subscription | Claude 5-hour window 38% → 41%, weekly 57% → 58%, including the coordinator and the audit agent; whole percents, cached readings. Codex not used | `orca account list` |
| Tokens per worker | Not exposed by Orca | — |

## Shadow retrieval

The pack held 7 passages of ADR-0024 (its decision and failure modes, including both
sentences the tests prove) and the map's row for the worker: all relevant, nothing the
named ADR did not already give the Engineer whole. It also showed that knowledge routing is
meant for questions, not whole specs: on the spec's full text the router matched four
kinds at once. It influenced nothing and stays off by default.

## The map conflict with Phase 04

- **What conflicts.** Merging this branch, or the pilot commits on it, with
  `phase-04/performance-analytics` (`8620d0c`, unchanged) conflicts in exactly one file,
  `docs/CODEBASE_MAP.md`. The pilot's own change does not conflict.
- **Provenance.** Both maps describe code from the same base (`8709b0d`, the merge base of
  `main` and Phase 04). Phase 04's map (commit `4846f98`, `last_mapped`
  2026-12-15T02:43:14Z, `phase: 04`) is newer and covers the analytics module; it already
  covers part of the Phase 03 review fixes (the layout budget, unreadable links) but not six
  details of the EP-03.2 refresh (`mainThreadBudget`, `_graph_of`, `_plain_count`, the
  readiness exception, shared-link centring, `aria-invalid`), and it has no
  `mapped_commit`.
- **Procedure, when integration is authorized.** Keep Phase 04's map as the base (resolve
  the conflict to its version); then one incremental Cartographer update for the
  EP-03.2 details it lacks, against the merged commit, with `mapped_commit` set to it;
  then `engineering_rag.py map-status` (expect current) and
  `benchmarks/ep032/kit/validate_map.py` (every path and new identifier resolves). Phase
  04 is not changed before then.

## Lessons

1. **The framework works for a small governed task.** One engineer, one independent
   reviewer and one fix round delivered a complete, ADR-proved change in about five minutes
   of agent time, with one human interruption.
2. **The independent review paid off again.** Reading code only, it found the one real gap
   (R-2) and predicted exactly which mutants would survive; the coordinator's mutation run
   confirmed both.
3. **Read-only reviewers cannot run web tests** (no `node_modules`, the npm cache outside
   the sandbox, a Bash guard that allows only reads). The coordinator's verification closed
   that gap here; a QA role or a prepared worktree would close it in the workflow.
4. **Heredoc report bodies still cost a human interruption.** The rules file's committing
   guidance (no `$(`, backticks or `<<`) also applies to `orca orchestration send`, but does
   not say so.
5. **npm needs its cache in `$TMPDIR` inside the sandbox**; the Engineer found this alone,
   at the cost of two failed installs.
6. **Map references are needed only when the code paths are not known.** The spec named
   the exact files, so neither worker opened the map.
7. **Retrieval added nothing** over the named ADR in shadow mode, as EP-03.2 predicted.

## Recommendation for wider adoption

Adopt the workflow for small and medium product tasks: explicit references (named ADRs
read whole), deterministic adaptive and knowledge routing, specialised roles, the
independent Claude reviewer, a coordinator verification that includes mutation checks of
the decisions a change claims to prove, and the existing gates. Retrieval stays off.

Before wider use, three small, owner-approved changes (not made here: no framework
optimisation without a confirmed blocker, and the rules file is a protected governance
file):

1. Extend the rules' "Committing" section to `orca orchestration send`: one standalone
   command, a single-quoted `--body`, no `$(`, backticks or heredoc.
2. Give web tasks a test runner in review: a QA role, or a worker worktree prepared with
   `npm ci`, so a reviewer's "tests pass" is verified, not inherited.
3. Document `npm ci --cache "$TMPDIR/npm-cache"` for workers.

Still open and unchanged (security assessment, risk register): S-07 (Codex not read-only),
AER-22 and AER-24 (managed settings), main unprotected, gitleaks, AER-23, and the pending
gate `gate_985a29816919`. The pilot added no permission exception and no dependency.

## Reproducing

From the repository root, with the pilot commit checked out:
`npm run test -w @pulse/web -- src/lib/layout.worker.test.ts`;
`python3 -I docs/engineering/ai-engineering/benchmarks/ep04/mutants.py` (restores the
worker file after each mutant); `make check` with PostgreSQL and Redis running.
