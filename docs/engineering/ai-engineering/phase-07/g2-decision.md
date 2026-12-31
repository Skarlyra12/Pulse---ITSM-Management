# Phase 07: the owner's G2 decisions

Three decisions of 2026-12-31, in the order they were given. The evidence they rest on is the
[acceptance report](acceptance-report.md), the [gate table](evidence/gate-table.md) and the
[benchmark report](../../../benchmarks/phase-07-organization.md).

## The benchmark: one exception accepted (owner, 2026-12-31)

The full benchmark ended with exit status 2: no failure of execution, every check of correctness passed, and one
target missed, material by the [budgets](budgets.md), section 4. The owner decided:

| # | Decided | Where it is kept |
| --- | --- | --- |
| 1 | The performance miss is accepted as a documented exception | [EX-3](../../exceptions-and-release-blockers.md) |
| 2 | The original target of 100 ms stays unchanged | EX-3; the budgets are not edited |
| 3 | Both slow older pages and the unconfirmed cause are recorded in the backlog, and the investigation is assigned to Phase 09 | [TB-56](../../technical-backlog.md); the [roadmap](../../../roadmap.md), Phase 09 |
| 4 | No further fix round and no further benchmark sitting | Nothing was tuned and the benchmark was not run again |

## The roadmap (owner, 2026-12-31)

| Phase | Name |
| --- | --- |
| 08 | Product Design & UX |
| 09 | Security, Performance & Accessibility |
| 10 | Deployment & Public Release |

Process simulation, which was Phase 08 until this decision, stays deferred to v1.1. The
[roadmap](../../../roadmap.md) holds the new names. Phase 08 does not start until Phase 07 is merged and the design
brief of Phase 08 is approved; its scope and exit criteria are set by that brief and are not written before it.
Records of earlier phases that say "Phase 08" mean the simulation, and are left as they were written (for example
the last consequence of [ADR-0044](../../../adr/0044-reference-models-are-declared-block-models.md)).

## G2: conditional go (owner, 2026-12-31)

The owner accepted Phase 07 on the G2 report at `bfa7475`, under eight conditions.

| # | Decided | Where it is kept |
| --- | --- | --- |
| 1 | The actual results of gate D are preserved, including the accessibility failure on a pseudonymised deployment and the two tests that did not run | [Gate table](evidence/gate-table.md), the row of gate D and "End-to-end runs"; [acceptance report](acceptance-report.md), sections 1, 2 (AC-3) and 4a. Gate D is not reported as passed, and AC-3 is recorded as not met in that part |
| 2 | TB-20 is mandatory within Phase 08 | [TB-20](../../technical-backlog.md); the [roadmap](../../../roadmap.md), Phase 08 |
| 3 | A successful end-to-end validation in both modes of resource names is required before the public release | Release blocker [RB-11](../../exceptions-and-release-blockers.md); the roadmap, exit criteria of Phase 10 |
| 4 | ADR-0047, ADR-0048, ADR-0049 and ADR-0050 are accepted | Their status lines and the [index](../../../adr/README.md) |
| 5 | TB-52 stays in the backlog | [TB-52](../../technical-backlog.md): the rest of the row is open, with no phase |
| 6 | The documented as-built decisions are accepted | [Acceptance report](acceptance-report.md), section 6: the texts made exact after the design gate, T3's readings 5 to 10, T4's five readings and the as-built points against the package |
| 7 | TB-53 becomes part of the visual acceptance of Phase 08 | [TB-53](../../technical-backlog.md); the roadmap, Phase 08 |
| 8 | The project overview in `CLAUDE.md` is refreshed | `CLAUDE.md`, "Codebase overview": Phases 05, 06 and 07 added; nothing else in the file changed |

**With them.** Every existing release blocker, exception, benchmark evidence and security requirement is preserved.
The documentation and the publication package of Phase 07 are finalised, and the owner gets the final commit and the
publication commands. No further implementation cycle, no benchmark sitting and no redundant complete test run.

## How the conditions were met

Recorded by the coordinator on 2026-12-31.

- **Documents only.** Every commit after `74ea838`, the commit of the run for gate D, changes documentation:
  files under `docs/`, the status paragraph of `README.md` and the overview of `CLAUDE.md`. No product code, test,
  contract, migration, workflow or setting changed, so the run for gate D stands for the final tree and no complete
  gate was run again. `scripts/check_agent_config.py` passed on the final tree, and the secret scan of the whole
  history found no leak.
- **Preserved as they were.** The gate table and the acceptance report say what ran and what did not: `make check`
  exit 0 on `74ea838` (3,318 API tests, 704 web tests); `make e2e` with recorded names 73 of 73; `make e2e` on a
  pseudonymised deployment 70 passed, 1 failed, 2 did not run, once, not repeated; the benchmark with one target
  missed. No test was changed, skipped or run again to change a result.
- **Evidence kept outside the repository** (git-ignored, on the owner's machine): the benchmark's own files and the
  trial in `dist/bench/organization/`, with their SHA-256 in the preface of the published report; the files of the
  failed end-to-end run in `dist/p07/evidence/`; the database backup of the first sitting in `dist/p07/backup/`.
- **The shared stack** runs the code of `74ea838` with recorded names at schema `c9b4e2d7a1f5`; the database holds
  28 datasets and 1,344,069 events, as before the phase (`make db-report` after the last run).
- **Not done, and for the closure after the merge:** the roadmap's status of Phase 07 says "merge pending" until
  the owner has merged; the closure report records the merge, as for Phase 06.

## The merge

The owner pushed the branch, opened pull request #22 and merged it on 2026-12-31 with a merge commit (`193dbd1`).
The check of the merge and the state after the phase are in the [closure report](closure-report.md).
