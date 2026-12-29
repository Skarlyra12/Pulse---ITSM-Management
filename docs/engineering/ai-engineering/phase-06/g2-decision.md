# Phase 06: the owner's G2 decisions

Two decisions of 2026-12-28, in the order they were given. The evidence they rest on is the
[acceptance report](acceptance-report.md) and the [benchmark report](../../../benchmarks/phase-06-conformance.md).

## The benchmark: three exceptions accepted (owner, 2026-12-28)

The full benchmark ended with no failure of execution and three missed targets, one of them material by the
[plan](plan.md), section 9. The owner approved all three as documented exceptions
([EX-2](../../exceptions-and-release-blockers.md); [budgets](budgets.md), section 9):

| # | Decided |
| --- | --- |
| 1 | The latency of another request during the import of a model is a known limitation of v1.0, for local single-user operation and the read-only demo. RB-8 is preserved, and the import isolation improvement is registered in the backlog (TB-47) |
| 2 | The requirement to lower the model states limit is waived. The current limits are preserved, and the import miss is documented |
| 3 | The measured storage miss is accepted without a schema change |

With them: the original targets are preserved in the evidence; the exceptions are recorded explicitly and a missed
target is not relabelled as passed; the interpreter's settings are not changed, the engine is not redesigned, no
migration is added and the benchmark is not run again.

## G2: conditional go (owner, 2026-12-28)

The owner approved the G2 report at `2c1bd8b`, with seven decisions.

| # | Decided | Where it is kept |
| --- | --- | --- |
| 1 | ADR-0044, ADR-0045 and ADR-0046 are accepted, including the amendment of ADR-0044 on the size of one expression | Their status lines and the [index](../../../adr/README.md) |
| 2 | The documented departures of the implementation, the backlog of the phase and the EX-2 exceptions are accepted | [Acceptance report](acceptance-report.md), section 10; [backlog](../../technical-backlog.md); EX-2 |
| 3 | **TB-36 is fixed now**, restricted to truthful wording of the interface and targeted regression tests: nothing may imply an order of events that the log does not record. No redesign of the engine | [Interface](interface.md), "Made exact", the sentence of one case; TB-36 in the backlog, closed |
| 4 | The rest of TB-39, row data in logged database error texts, is a mandatory blocker of the public release, to be resolved in Phase 09, before any public deployment | RB-10 in the [register](../../exceptions-and-release-blockers.md); TB-39; the [roadmap](../../../roadmap.md), Phase 09 |
| 5 | The end-to-end result is accepted with its recorded intermittent failure. It is investigated in Phase 09. Both results stay on record and no test is weakened | TB-28, part (d); the acceptance report, section 7 |
| 6 | The original local benchmark evidence is preserved, and what was taken out of the published raw file is documented accurately | The preface of the [benchmark report](../../../benchmarks/phase-06-conformance.md), with the SHA-256 of the two original files |
| 7 | The database backup and all existing data are preserved | Nothing was removed; the [acceptance report](acceptance-report.md), section 11, lists what is left |

**The condition.** After the correction of TB-36: the targeted tests, then the final complete quality gate and the
end-to-end suite, and the publication commands for the owner. No further improvement of Phase 06, and the engineering
framework stays frozen.

**Phase 07.** The leaner execution is approved in principle: about seven tasks, one design gate at the start,
targeted tests in the workers, consolidated integration gates, one benchmark window and one final G2 review.
Implementation does not begin until Phase 06 is merged and the design package of Phase 07 is approved.

## How the condition was met

Recorded by the coordinator on 2026-12-28, after the gates.

- **The correction** (`74869ad`). The page of one case gets two record numbers for a missing step and cannot tell
  whether they share an instant; it knows whether the case has steps that share one. Where it has, the sentence is now
  "missing: X, next to record *a* and record *b*", with no word of order. Where every step has an instant of its own,
  the two records are in a recorded order and "between record *a* and record *b*" stays. The engine, the API and the
  page of a form are unchanged.
- **Its limit.** The page knows this per case, not per pair. In a case with a shared instant it writes "next to" also
  for two records that are in a recorded order: less exact, never an unrecorded order. The exact form needs the
  instants of the two records from the API and is not built.
- **Targeted tests.** `make test-web`: 562 passed in 35 files, six of them new ("a deviation of one case"), with two
  expectations of the component tests changed to the new sentence.
- **The final gates.** `make check` passed on `7ab20f9`, the final tree: 2,415 API tests, 562 web tests, 17 import
  contracts, mypy clean. `make e2e` **failed once, because of the correction**, and then passed: a test that reads
  every deviation sentence of a result did not know the new word; the spec was corrected and now expects the new
  sentence on a case of the noisy ITSM log (`ddfacd7`), and the run after it passed with 57 of 57. The secret scan of
  the history found no leaks in 496 commits. The rows are in the [acceptance report](acceptance-report.md), section 7.
- **Kept as decided.** Both results of the end-to-end run before G2 stay in the report and in TB-28. The original
  benchmark files, the two trials and the database backup are where they were, and the shared database holds what it
  held: 28 datasets and 1,344,069 events at schema `a3d8f1c6b2e9` (`make db-report` after the last run; the end-to-end
  runs import and delete datasets of their own).

## The merge

The owner pushed the branch, opened pull request #20 and merged it on 2026-12-29 with a merge commit (`3fb5b6b`),
and confirmed the acceptance of G2. The check of the merge and the state after the phase are in the
[closure report](closure-report.md).
