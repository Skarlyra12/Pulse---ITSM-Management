# Phase 07: Organizational and SLA intelligence, acceptance report (for G2)

Written by the coordinator on 2026-12-31, after the owner's second sitting.

**G2: conditional go (owner, 2026-12-31).** The owner accepted the phase on this report, with the results below
preserved as they are; the decisions and how their conditions were met are in [g2-decision.md](g2-decision.md).
The report is kept as it was put to the owner, so "awaits the owner's acceptance" and the list of section 10 read
as of that moment.

- Branch: `phase-07/organizational-sla-intelligence`, local, not pushed. Base: `81bfa9b` (the merge of the Phase 06
  closure on the remote `main`). The local `main` is stale and is not the base.
- Design approved by the owner on 2026-12-29 (D1 to D13, option (a) for D13); record:
  [g1-decision.md](g1-decision.md).
- Evidence: [gate table](evidence/gate-table.md), [security audit](evidence/security-audit.md),
  [independent review](evidence/independent-review.md), [triage](evidence/triage.md), the routes at the end of each
  task spec in `tasks/`, and the [benchmark report](../../../benchmarks/phase-07-organization.md).

## 1. Outcome

Phase 07 is implemented and awaits the owner's acceptance. One module, `organization`, with two stored computations
on the sixth leased job: the organisational analysis of a dataset (steps per resource, neighbouring pairs in four
classes, handovers with two bounds, returns, working together) and the evaluation of a dataset under an imported
SLA rule (verdict per case; met, breached, open, undetermined; not applicable and applicability not recorded kept
apart). Pseudonymised resource views are a deployment setting, applied by the API, off by default. Nine tables in
one additive migration, sixteen operations on twelve paths and the presentation operation of the platform, eight
settings, ten pages and two sections of the dataset page. No new dependency.

- Gates A, B and C passed (`d7ed82a`, `54f0bf8`, `04a6179`). Gate D: its run and its checks passed on `74ea838`;
  of the two parts of the owner's second sitting, the benchmark missed one target, which the owner accepted, and
  the pseudonymised end-to-end run failed one test, which is open. Gate D is therefore not reported as passed.
- Final review: the security audit approved with findings (1 major, 4 nits); the independent review requested
  changes (no blocker, 3 major, 5 minor, 4 nits). One fix round fixed all but three deferred points
  (TB-52 rest, TB-54, TB-55).
- Benchmark: the owner's full run ended with exit status 2 (MATERIAL). No failure of execution, every check of
  correctness passed, 42 of 43 judged values met their target. One first page of a list older than this phase
  missed the target of 100 ms; the owner accepted it on 2026-12-31 as an exception with the target unchanged
  (EX-3, TB-56; section 4).
- Pseudonymised end-to-end run: **the suite did not pass.** 70 passed, 1 failed, 2 did not run. The specs of this
  phase passed, among them `resource-names.spec.ts`; the failure is an accessibility check of a Phase 04 table that
  scrolls sideways when a code is longer than the name it replaces (TB-20, open since Phase 04.1). Not fixed: the
  owner's word was no further fix round. **Open for the owner at G2** (section 10, point 1).

## 2. Acceptance criteria

The tests behind each criterion are in the [gate table](evidence/gate-table.md). Status here is the coordinator's.

| Criterion | Status | Note |
| --- | --- | --- |
| AC-1 Handovers | Met | run 8 (`c204a4f`) and the run for gate D |
| AC-2 SLA, unknown applicability outside every count of the rule | Met | engine, database check, API, pages; reconciliation test |
| AC-3 Pseudonyms | **Not met in one part.** Met: the API walk in both modes, the notice on every page with a resource, the end-to-end suite with recorded names, and `resource-names.spec.ts` on a pseudonymised deployment. Not met: "the end-to-end suite passes on a deployment in either mode": pseudonymised, 70 passed, 1 failed, 2 did not run | the failed test is of Phase 04 (`analytics.spec.ts`, axe `scrollable-region-focusable` on the executions table at 1440 px); TB-20; section 4a |
| AC-4 Every order | Met | reference by another author than the engine's |
| AC-5 Clean logs | Met | |
| AC-6 One checksum | Met | also in the benchmark: one checksum over three runs for every log |
| AC-7 Every figure opens | Met, with the one named exception (steps of one resource) | links inside sentences asserted since the fix round; two lists opened by no browser test (TB-54) |
| AC-8 Limits | Met | the text of the summed-pairs refusal reworded (TB-52); the benchmark refused one over each limit at the first attempt with no row left |
| AC-9 Sixth leased job | Met | |
| AC-10 Immutable results | Met | |
| AC-11 Demo mode | Met | |
| AC-12 Migration | Met | rehearsal PASS; shared database: `a3d8f1c6b2e9` to `c9b4e2d7a1f5`, 28 datasets and 1,344,069 events before and after |
| AC-13 Bounded lists | Met for the five lists behind a result; the three summary lists are bounded by rows (at most 100), not by bytes: a reading of D10 reported in section 6 | largest answer measured: 1,046,239 bytes, under 1,048,576 |
| AC-14 Codes | Met | the walk now also searches the captured log for recorded names (fix round, F-4) |
| AC-15 Words of the pages | Met after the fix round | the review found the sentence on handovers missing on the page of one case (R-3), fixed |
| AC-16 Accessibility and widths | Met | first run failed at 390 (layout defect), fixed; no manual assistive-technology pass (RB-9 stands) |
| AC-17 Targets measured and reported as they are | Met; one target missed and reported as missed | section 4 |
| AC-18 No test weakened | Met | T6's reading of the diff of earlier test files; one component test of this phase corrected, not weakened (R-7) |
| AC-19 Typed values | Met | |
| AC-20 Workload and returns | Met | reviewer: kept on every page |
| AC-21 Not called anonymisation | Met | search at gate D over code, tests, data and contracts: negations only, and three older lines (a comment on the demo in `config.py`, the README of the synthetic data, one line of `scripts/engineering_rag.py`) |
| AC-22 The key | Met (a) to (h) | (g): the line has an explicit empty default, `${...:-}`, no value; (h): `gitleaks` over the whole history found no leak; the benchmark's output names neither the key nor its variable |
| AC-23 Synthetic data | Met | audit: every data file under `datasets/synthetic/` or the recorded answers; the benchmark generates its logs |

## 3. The owner's guardrails

| Guardrail | Where it is kept | Checked by |
| --- | --- | --- |
| Workload is not productivity, utilisation or individual performance | The sentence under the resources table, the matrix, the pairs and on one resource; orders are stated; no rank | AC-20 tests in both modes; independent review |
| A return is not rework or inefficiency | The sentence on every page that counts or names a return | same |
| Uncertainty of handovers kept | Two bounds, "at least", least numbers; the sentence on what a handover is, now on all three pages with a list of handovers | review (R-3 fixed) |
| Uncertainty of SLA evaluations kept | Open, undetermined, the range; the Elapsed cell no longer reads as its limit when a case is breached (R-1 fixed) | review |
| Unknown SLA applicability outside the denominator, reported separately | Engine, database check, API, pages, with a sentence of its own | AC-2; review |
| Pseudonymisation is not anonymisation | Notice, `.env.example`, threat model B13 with the full list of what is not protected; the benchmark report says it in its first paragraph | AC-21; audit |
| The key is protected | `SecretStr`, read in two places, `api` service only, never logged; test and benchmark keys made at run time; the key of the pseudonymised run was made in the owner's shell for one start | AC-22; audit |
| Demonstration data synthetic | AC-23 | audit; coordinator at every merge |

## 4. Targets against results

The owner's full run of `scripts/benchmark_organization.py` on 2026-12-31, on the code of the fix round (the report
names `e60f3a5`, which differs from `74ea838` under `docs/` only): exit status 2, verdict MATERIAL, about eight
minutes. Report and raw file: [docs/benchmarks](../../../benchmarks/phase-07-organization.md). Trial of 2026-12-30 on
`cbe87e6`: verdict PASS, no target judged.

| Measure | Target | Measured | Status |
| --- | --- | --- | --- |
| Analysis of a million events, end to end (ITSM, order-to-cash, onboarding, ITSM with dates only) | 7, 9, 11 and 7 s | 4.65, 5.81, 8.06 and 2.57 s | met |
| Analysis at 5,000 resources and 100,000 pairs exactly | 11 s | 3.36 s | met |
| Evaluation of one rule, a million events | 6 s | 2.03 to 2.46 s | met |
| Peak memory of an attempt | 1.0 GiB | 0.956 GiB at the highest (order-to-cash analysis) | met, with 45 MiB to spare |
| Peak memory of a refusal one over a limit | 1.0 GiB | 0.776 GiB at the highest | met |
| Stored analysis (ITSM, order-to-cash, onboarding) | 90, 140 and 190 MB | 80.8, 127.0 and 171.8 MB | met |
| Stored evaluation (the same three) | 50, 40 and 40 MB | 42.2, 36.2 and 29.9 MB | met |
| First page of every list and narrowing of this phase, recorded names and pseudonyms | 100 ms | 15.7 ms at most on a million events; 25.9 ms with names of 4,096 characters | met |
| Largest answer of a bounded list | 1,048,576 bytes | 1,046,239 bytes | met, with 2,337 bytes to spare |
| Import of a rule at its limits, accepted and refused | 100 ms | 4.9 and 9.5 ms | met |
| Another request during an import of a rule | 100 ms | 47.6 ms at most | met |
| **First page of the event pairs of a transition of a model (Phase 02), order-to-cash, recorded names** | 100 ms | **212.8 ms** (by run 212.8, 235.7, 3.5) | **missed, material; accepted as EX-3** |
| First page of the pairs of a transition of an analytics result (Phase 04), the same log | 100 ms | 202.8 ms (by run 202.8, 239.7, 3.8) | over the target; not judged by the script, which names the slowest page of a mode only; under EX-3 too |

Correctness in the run: no section failed; one checksum per analysis and evaluation over three runs; each server
showed names or codes as it was set to; every page answered 200; nine refusals at the first attempt with their code
and text and no row left; twenty rule documents answered as expected; all twenty throwaway databases dropped, and
the shared database unchanged (28 datasets, 1,344,069 events).

**The miss.** Both pages are older than this phase; the benchmark times them because Phase 07 gives them a label
for the resource. They were slow in the first run in both modes, slow in the second with recorded names and fast
right after it with pseudonyms, and fast in the third. That fits a query plan that changed when PostgreSQL's
automatic analyse refreshed its statistics of the freshly imported events. **The cause is not confirmed:** no plan
of these pages was recorded and nothing was run to confirm it. The owner's decision of 2026-12-31: a documented
exception ([EX-3](../../exceptions-and-release-blockers.md)), the target of 100 ms unchanged, the two pages and the
cause in the backlog for Phase 09 ([TB-56](../../technical-backlog.md)), no further fix round and no further
benchmark sitting.

Not measured: two jobs at once, a job inside a Celery worker, a container with a memory limit, more than a million
events, any ceiling of a setting, several imports of a rule at once, concurrent reads.

## 4a. The end-to-end run on a pseudonymised deployment

One run of `make e2e`, on 2026-12-31, in the owner's second sitting, on the code of the fix round. The owner started
the stack with `PULSE_RESOURCE_NAMES=pseudonymised` and a key made in their shell; the presentation operation
answered `pseudonymised` before the run. Exit 1: 70 passed, 1 failed, 2 did not run.

- **Failed:** `analytics.spec.ts`, "every figure leads to its observations: executions, pairs and cases", a test
  of Phase 04, at its axe check of the activity page at 1440 px: `scrollable-region-focusable` on the wrapper of
  the executions table. A person who uses the keyboard alone cannot scroll that table sideways.
- **Did not run:** the two later tests of that file, which run in order: the explorer's time measure, and the
  activity without start events. Their result on a pseudonymised deployment is not known.
- **Passed:** every other test, among them all of `resource-names.spec.ts`, `organization.spec.ts` and
  `sla.spec.ts`. With recorded names the whole suite passes (73 of 73 on `74ea838`).
- **Cause, a reading and not a measurement:** the Start and Complete cells of the table hold an instant and a
  resource without a line break. [TB-20](../../technical-backlog.md) records that this table had about 20 px to
  spare at 1440 px with the names of `o2c-small`, and that longer names would bring the failure back. A code is
  longer than those names. Phase 07 changed nothing in the table but the notice above it; the code in place of the
  name is what the phase adds.
- **What it means:** on a pseudonymised deployment one older table, and by the same reasoning any older table with
  a resource that still uses the old wrapper, can need sideways scrolling that the keyboard cannot do. No figure
  and no label is wrong, and no name is shown.
- **Not done:** no fix, no change of a test, no second run. The fix that TB-20 names is the shared `ScrollTable`
  wrapper, which the dataset and variant pages already use; it is a change of product code in pages of Phases 02
  and 04, with its component tests and one end-to-end run in each mode, the pseudonymised one after a start by the
  owner.

Afterwards the stack was put back to recorded names and `make db-report` showed schema `c9b4e2d7a1f5`, 28
datasets and 1,344,069 events, as before the sitting.

## 5. Findings of the final review and the fix round

See the [triage](evidence/triage.md): no finding rejected.

- Fixed: S-1/R-2 (rule reader memory; measured 8.9 MB and 136.4 MB before, 0.63 MB and 2.5 MB after, at bodies of
  8,191 and 32,767 bytes); R-1 (Elapsed cell); R-3 (sentence on handovers on the page of one case); S-3/R-4 (notice
  when a list fails); R-5 (handovers of a case that is not in the result); R-6 unit part; R-7; S-2/R-8 (case ID in
  the web log); R-9, R-10, R-11; S-4; S-5; the wording of TB-52.
- Deferred with an owner: TB-52 the rest (owner's decision), TB-54 (QA), TB-55 (frontend).
- Fix round commits: API `0644731` (merged), web `e39f9e5` (merged), head `74ea838`.
- Gate D, its run and checks, on `74ea838`: `make check` exit 0 (3,318 API tests, 704 web tests, 21 import contracts); `make e2e` 73
  passed with recorded names; `npm run build` compiled; `actionlint` no finding; `gitleaks` over the whole history
  no leak; codebase map current. Every commit after `74ea838` changes files under `docs/` only.

## 6. Changes to approved texts, and readings

- ADR-0049, "Made exact after the design gate" (`addfb75`): an empty values list is answered by rule 4; a later
  list or object counts as a change.
- `interface.md`, made exact: the notice stands above the first table with a resource; on the handovers page the
  sentence stands above the table; "The limit is 4 h (14,400 seconds)"; the cases with a completed start of an
  evaluation are a text number; after the final review: the Elapsed cell (R-1) and the cell of a changed value
  (R-11).
- T3's readings 5 to 10 of the records, confirmed by the architect (two change stored values).
- T4's five readings: `ResourceList` carries `count` and `first_resources`; a boolean narrowing accepts `false`;
  422 for a detail that does not belong to the verdict; an unknown resource number gives no row in the resources
  list and 422 `unknown-resource` elsewhere; a failure text carries the number of its limit. The independent review
  would accept all five.
- As built against the package (architect, closing): cursors of 70,000 characters on three case lists (TB-23);
  summary lists bounded by rows only (TB-22); `pulse.pseudonyms` holds the presentation router too (ADR-0048 says
  one function); the key's line has an explicit empty default; no `result` module in the engine; RB-10 covers
  several new tables; `handovers=false` keeps the pairs without a handover; the authorship of the reference by
  another author than the engine's is recorded in the tasks and was not established by the review.
- Tests on changed recorded answers (helper `unrecorded()`), a departure from "nothing made up", on stated terms.

## 7. Departures from the plan

1. T6 stage A and stage B ran as new workers, not T1's session (sessions had ended).
2. The four deliberate breaks of the engine and labels were targeted unit runs, not two `make test`.
3. `make e2e` before the run for gate C, not after; and one extra `make e2e` (the first, failed) before T6's last
   edits.
4. A fix task under T5's spec before gate C (two layout defects), by a new engineer session.
5. The final review started before the full benchmark; the full benchmark and the pseudonymised run were made on
   the code of the fix round, not on the commit of gate C.
6. The closing documents were written before the final review, so that it could read B13; their five places for
   the measured figures were filled after the benchmark.
7. The independent reviewer's session held an excerpt of the T6 stage B handoff (context copied into a subagent
   at its start); it discounted the one point it recognised.
8. The key of the pseudonymised run was made in the owner's shell for one start, not written to the environment
   file. The coordinator tried that start line once, on the owner's word to complete the validation: the sandbox
   kept it from Docker and nothing changed; the owner ran it.
9. The unit runs of fix F-1 were made by a QA worker in another worktree: the engineer's sandbox refuses the
   project's interpreter. The finding "the virtual environment runs in a worker's sandbox" holds in one worktree
   only.
10. README, roadmap status and ADR statuses are left for the closure after acceptance; the overview in `CLAUDE.md`
    was not touched (it needs the owner's approval, and has not been refreshed since Phase 04).
11. T4 lost three whole-suite runs to a sleep of the machine and one to load; the coordinator granted one of them
    on a guess that the owner was present.
12. The benchmark test runs the whole trial; T6 merged the phase head into its branch on the coordinator's word.
13. The benchmark's result was material, which the plan makes a stop for the owner; the owner decided the same
    day (section 4).

## 8. What has not run

- No CI: remote runs are refused by the account's billing lock (EX-1, RB-5).
- No manual accessibility evaluation (RB-9). No visual check in the gates (TB-53); the coordinator measured the
  eleven new pages in a browser at three widths once, before and after the layout fix.
- `scripts/benchmark_organization.py` was reviewed line by line by no one; the inside of
  `organization_reference.py` was not read by the review.
- The reviews ran nothing. That the default mode leaves every existing answer unchanged byte for byte is inferred
  by the audit from the code; the walk test and the unchanged recorded answers support it.
- A cursor of 70,000 characters was not sent through the server and a proxy.
- Nothing was run to confirm the cause of the benchmark's miss (owner: Phase 09).
- On a pseudonymised deployment: two tests of `analytics.spec.ts` did not run, the suite was run once, and the
  widths behind the failed check were not measured.

## 9. Open risks and debt

- Release blockers stand: RB-5, RB-7, RB-8 (scope extended by the new paths), RB-9, RB-10 (scope extended by the
  new tables; Phase 09). TB-22 mandatory before a public demo.
- Exceptions: EX-1 and EX-2 stand; EX-3 is new (two older pages over 100 ms right after a fresh import).
- Backlog, new in this phase: TB-48 to TB-51 (design), TB-52 (reworded, open), TB-53, TB-54, TB-55, TB-56 (the
  two slow older pages and their unconfirmed cause; Phase 09) and TB-57 (the fixture walk of Phase 06 stops on a
  stray folder). Additions to TB-06, TB-22, TB-23, TB-27, TB-28, TB-31.
- TB-28, tests that failed once and passed when run again, in this phase: five web tests at load 29; one after a
  wake; `Explorer.test.tsx` at load 10; two API timing tests in a void run. No test was changed.
- TB-20, open since Phase 04.1, now fails an end-to-end test on a pseudonymised deployment (section 4a). It is
  an accessibility defect of the kind RB-9 is about, on a deployment mode that this phase introduces.
- Thin margins that are met: 45 MiB of memory under the target on the order-to-cash analysis; 2,337 bytes under
  the bound on the largest answer.
- The `api` service has no memory limit in `compose.yaml`.

## 10. Decisions for the owner at G2

1. **The failed end-to-end test on a pseudonymised deployment (section 4a; AC-3 is not met in that part).** The
   choices: accept the phase with the failure on record, as with the page of EX-3, and leave the fix to TB-20
   with a phase of the owner's choosing; or approve one small fix before the merge (the shared `ScrollTable`
   wrapper on the older tables that show a resource), with the web tests and one end-to-end run in each mode. The
   coordinator recommends the fix before any deployment that pseudonymises, and has no ground to say that it must
   come before this merge: the default mode is recorded names, where the suite passes.
2. Accept the phase; ADR-0047 to ADR-0050 to Accepted (no agent sets a status).
3. TB-52, the rest: a text or a code of its own for the summed-pairs refusal, or leave the row.
4. T4's five readings, and the as-built points of section 6.
5. The points of `interface.md` and ADR-0049 made exact after the design gate.
6. Whether the gates get a visual check of pages (TB-53).
7. Whether the overview in `CLAUDE.md` is refreshed (it stops at Phase 04).
8. The roadmap. The owner said on 2026-12-31 that Phase 08 will be Product Design and UX and that the simulation
   stays deferred to v1.1. Not yet in the roadmap: the closure writes it once the owner says whether the new Phase
   08 belongs to v1.0, which so far is phases 06, 07, 09 and 10.

Decided already: the benchmark's miss (EX-3, 2026-12-31).

## 11. Temporary resources left behind

- Databases `pulse_test_60a386332f9b`, `pulse_test_58b10776845e` (void runs of T4) and the older
  `pulse_test_9cf27409dbec`: not deleted.
- `dist/p07/backup/pulse-before-phase07.dump` (keep until G2 is closed); `dist/bench/organization/` (the trial and
  the full run, as the run wrote them); `dist/p07/evidence/` (run outputs, screenshots).
- Worker branches `Skarlyra12/p07-*` and the reused worktrees: untouched.
