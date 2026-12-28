# Phase 06: Conformance checking, acceptance report (for G2)

- Branch `phase-06/conformance-checking`, local only. Base `43b7359` (`main`).
- Written by the closing task on 2026-12-25, at head `33490dc`, and completed on 2026-12-28, at head `9251a82`, from the
  [gate table](evidence/gate-table.md), the [reviews](evidence/reviews.md), the [triage](evidence/triage.md), the
  [orchestration facts](evidence/orchestration.md), the [budgets](budgets.md), the
  [benchmark report](../../../benchmarks/phase-06-conformance.md), the
  [exceptions](../../exceptions-and-release-blockers.md) and the git history.
- **Exact commit.** Head when completed: `9251a82ac3af25bb6d2502d361c7567d5b9ddf37`, with the closing documents not yet
  committed. The last change to product code under `apps/` is in `94f7365` or before. After the gated head `33490dc` the
  branch changed one line of `compose.yaml` (`55452c4`), the two end-to-end specs (`14e89b0`, `57ca4c0`), the benchmark
  script (`b34db40`) and documents.
  **The final gates ran on `eca6cea35670219486c3dadf627c59c899a3abd9`,** the closing commit, which holds every file of
  the phase. The one commit after it records their results in this report and in two other documents, and changes
  nothing else.
- **Every gate result names its commit.** A result that does not exist yet is marked as such, and nothing is predicted.

## 1. Outcome

**G2: conditional go (owner, 2026-12-28), on this report at `2c1bd8b`.** The seven decisions and the condition are in
the [G2 decision](g2-decision.md); section 10 marks each point as decided. The condition was one correction (TB-36, the
wording of a missing step on the page of one case) and the final gates after it, which are the last rows of the table
in section 7. The rest of this section is the report as the owner read it.

As the evidence stands at `9251a82`: no blocker was found in the code, the complete gate passed on the integrated head, the
end-to-end run passed on the commit of QA part B, and three performance targets are missed and accepted by you as
exceptions (EX-2). On that evidence the closing task recommends accepting the phase.
On the closing commit `eca6cea` (section 7): `make check` passed, the secret scan of the history found no leaks, and
`make e2e` **failed once and then passed**: in the first run one test of Phase 04 that this phase did not touch waited
5 s for the explorer's drawing and did not get it, and in the second run, on the same tree, all 57 tests passed. The
recommendation stands with that failure named, and it is yours to weigh (section 10, point 1).

As of `9251a82`:

- The product tasks, the security audit, the review of the whole branch and both fix rounds are merged. The audit and the
  review approve with findings, with no blocker in the code.
- The three major findings were acted on. R-1 and S-1 with R-2 are fixed. S-2 is fixed in part; TB-39, rated Major, stays
  open for database error texts.
- **The complete gate passed on the integrated head:** `make check`, exit 0, on `33490dc` (section 7). No file under `apps/`
  changed after it.
- **Both migrations are applied to the shared development database,** after a backup that the owner reported as validated
  (section 8). It held 28 datasets and 1,344,069 events before and after.
- **End to end passed:** `make e2e`, 57 passed in 59.0 s, on `57ca4c0`, with the two conformance specs for the first time
  (QA part B). Its two findings are minor and in the backlog (TB-45, TB-46).
- **The benchmark ran** on 2026-12-28 at `9251a82`: exit status 2 (MATERIAL), no failure of execution, three targets missed,
  one of them material (section 5). You accepted the three as exceptions on 2026-12-28. They stay misses.
- **The final gates ran on the closing commit `eca6cea`** (section 7): `make check` passed; the secret scan found no
  leaks; `make e2e` failed once on a test of an earlier phase and passed in its second run on the same tree.

**Four things to know before you decide:**

1. **Two records approved at G1 were amended** (ADR-0044 and ADR-0046). You accepted the refusal of a whole check, which is
   the amendment of ADR-0046, on 2026-12-25. The amendment of ADR-0044 still needs your confirmation (section 10).
2. **The three decision records are still *Proposed*.** Accepting them is your decision.
3. **The local evidence is the only evidence.** No CI has run (EX-1), and all reviews were made by Claude.
4. **Three targets are missed.** They are recorded as exceptions (EX-2), not as met, and no target was changed.

## 2. Scope delivered

Pulse can now check a dataset against a reference model that a person declares.

| What | Built |
| --- | --- |
| Reference models: import as a document, refusals, identity, deletion | Yes |
| A verdict per case over every admissible order: conforming, deviating, undetermined with its reason | Yes |
| The mark "may be incomplete" on a deviating case | Yes |
| Least-cost alignments, deviations per case and per activity, two fitness figures | Yes |
| Stored, immutable results with drill-downs to cases and events | Yes |
| The check as the fifth leased job | Yes |
| Three noisy synthetic logs with change labels and hand verdicts | Yes |
| Limit on deviation rows (added at G2) | Yes, 500,000. The benchmark measured two shapes at the limit in the container, and the value stands (section 5) |

**Size.** One new module (`conformance`), seven tables in two additive migrations, sixteen API operations, eight pages,
twelve settings (eleven approved at G1 and one added at G2) and no new dependency.

**Not in this phase:** models discovered from a log, token-based replay, precision, Petri nets and BPMN, comparing results,
editing a model in the browser ([plan](plan.md), section 2).

**What the exit criterion proved, and what it did not.** In three synthetic logs of 100 cases each, the deviating and
undetermined cases through the API are exactly those of 106 hand verdicts, with the same mark and reason, and every other
case with a completed activity is conforming. The classes that occurred:

| Log | Listed verdicts | Deviating, cannot be completed | Deviating, may be incomplete | Undetermined, order | Conforming although changed or with a shared instant |
| --- | ---: | ---: | ---: | ---: | ---: |
| ITSM | 48 | 21 | 6 | 20 | 1 |
| Order-to-cash | 31 | 25 | 3 | 0 | 3 |
| Onboarding | 27 | 22 | 3 | 0 | 2 |

- The undetermined class, and a deviating case with same-instant steps, are proved on ITSM only: the other two logs have no
  shared instants.
- It says nothing about logs from real systems, larger logs, coarse clocks or a verdict ended by a limit. Fixtures and the
  independent reference cover rules that these logs do not.
- The hand verdicts and the engine agree. That both are right rests also on the fixtures and the reference, all written by
  agents of one vendor from the same records.

## 3. Acceptance criteria

The [gate table](evidence/gate-table.md) names the test of each. Its API and web tests passed in `make check` on `396ecaf`
(2,355 API, 552 web). The two fix rounds changed code after that. Their gates passed on `b17a792` (2,357, 556) and on
`58733a6` (2,415, 556).

`make check` then passed on the integrated head `33490dc` (2,415 API, 556 web), which holds every change to product code.
The end-to-end run is that of QA part B on `57ca4c0`. The gates on the final commit are in section 7.

| Criterion | Evidence so far | Still missing |
| --- | --- | --- |
| AC-1 The noisy logs give the hand verdicts | Passed on `396ecaf`, engine and API | |
| AC-2 The clean logs | Passed on `396ecaf` | |
| AC-3 Fixtures agree with the engine and the reference | Passed on `396ecaf`: 92 fixtures (15 logs, 77 documents) | |
| AC-4 One checksum per log; another written order | Passed on `396ecaf` | |
| AC-5 Every number equals its list | API half passed on `396ecaf`. The pages were reconciled with their lists in `make e2e` on `57ca4c0` (`conformance-forms.spec.ts`) | The states and the shortest run of a model and the pairs of a check have no list |
| AC-6 The four budgets | Passed on `396ecaf` | |
| AC-7 Refusals of a model | Passed on `396ecaf`, with the third count of rule 11 | |
| AC-8 The fifth leased job | Passed on `396ecaf` | |
| AC-9 Immutable results and deletion | Passed on `396ecaf` | |
| AC-10 Agreement with every order tried one by one | Passed on `396ecaf` | |
| AC-11 The words of the pages | Component tests passed on `b17a792`. The end-to-end half passed in `make e2e` on `57ca4c0`, both specs | |
| AC-12 Demo mode | Passed on `396ecaf` | |
| AC-13 Additive, reversible, rehearsed migrations | Migration tests passed on `396ecaf`; both rehearsals passed in T9 and T10a. Applied to the shared database by the owner's `make up` on 2026-12-25: `make db-report` gave schema `b7d3f9a2c6e1` before and `a3d8f1c6b2e9` after, with 28 datasets and 1,344,069 events both times | The owner reported that the backup script ended PASS. The coordinator saw the dump, not that line |
| AC-14 Datasets byte-identical and regenerable | Passed on `396ecaf` | |
| AC-15 Accessibility at three widths, keyboard, no sideways scroll | Passed in `make e2e` on `57ca4c0`: axe found no violation and no page scrolled sideways at 1440, 390 and 320 pixels, on the states reached; the keyboard paths are in the gate table | The states that QA did not reach (section 8). Automated and by keyboard only (RB-9) |
| AC-16 The targets measured | Measured by the benchmark on 2026-12-28 at `9251a82` (section 5). Three targets are missed and accepted by the owner as exceptions (EX-2); the others are met | What the benchmark did not measure (section 5) |

## 4. Your G1 decisions

| Decision | Applied |
| --- | --- |
| G1-1 The three records as the basis | Yes. ADR-0044 and ADR-0046 were amended since (section 6) |
| G1-2 Tables, migrations, operations, settings | As specified, plus one setting added at G2 |
| G1-3 The mark on a case that may be incomplete | Yes |
| G1-4 Deviations and cost over every admissible order | Yes |
| G1-5 A case without a completed activity is not assessed | Yes |
| G1-6 Precision deferred beyond v1.0 | Yes, TB-30 |
| G1-7 Limits, budgets and targets | Applied. The benchmark measured the targets on 2026-12-28: three are missed and accepted as exceptions (EX-2), the others are met (section 5). No limit, budget or target was changed |
| G1-8 Roadmap, dataset strategy, glossary, module map texts | Applied. The codebase map was refreshed at `b3c9acb` for `33490dc`, and by hand for `9251a82` in the closing commit. The roadmap's status of the phase ("Built", waiting for your acceptance at G2) and the README's status sentence are updated in the closing commit |
| G1-9 Ground truth | Yes |
| G1-10 Interface specification | Applied, with the alterations of section 6 |
| G1-11 Models | Opus for T7 and T16, Sonnet for the other tasks; F4 and its reviewer also Opus. One exception: the closing documents were completed on 2026-12-28 by a session on Fable 5.2, not on the route's Sonnet ([orchestration facts](evidence/orchestration.md)) |
| G1-12 The five kinds of prompt | All done: the edits of `compose.yaml`, both rehearsals, `make up` (the owner, 2026-12-25), the benchmark runs (the owner, 2026-12-28) and the map update (`b3c9acb`). One further line of `compose.yaml` was approved on its own on 2026-12-25 (`55452c4`) |
| G1-13 30 undetermined ITSM cases in 100 | Noted |

**Your clarifications of G1** are kept in the records and tested in components. One point touched them: TB-36, fixed at G2 (section 10).

## 5. Targets against results

Targets are those of the [budgets](budgets.md), sections 2, 5 and 8. Results are those of the owner's full run of
2026-12-28 at `9251a82`, in the container, three runs each ([report](../../../benchmarks/phase-06-conformance.md);
[budgets](budgets.md), section 9). The run ended with exit status 2, verdict MATERIAL: no failure of execution, three
targets missed, one of them material. **A missed target is written as missed. No target, limit or budget was changed.**

Times are medians of three runs. Memory is the highest peak of an attempt. Pages are the slowest first page, at the median.

| Log or case | Target | Result |
| --- | --- | --- |
| ITSM, 1,000,000 events, with changes: check, memory, storage, first pages | 6 s, 1.0 GiB, 60 MB, 100 ms | 4.02 s, 739.9 MiB, **65.3 MB**, 6.5 ms. **Storage missed** (8.9% over); the other three met |
| Order-to-cash, 1,000,000 events, with changes | 6 s, 1.0 GiB, 60 MB, 100 ms | 3.18 s, 703.5 MiB, 50.8 MB, 3.0 ms. Met |
| ITSM with dates only, 1,000,000 events | 20 s, 1.0 GiB, 60 MB, 100 ms | 3.34 s, 701.1 MiB, 50.5 MB, 6.7 ms. Met |
| Onboarding, 1,000,000 events, every case changed | 20 s, 1.0 GiB, 100 MB, 100 ms | 4.19 s, 801.4 MiB, 63.1 MB, 4.1 ms. Met |
| 13 parallel activities, 100,000 events, every step at one instant | 60 s, 1.0 GiB, pages 100 ms; reached budgets stated | 0.60 s, 395.1 MiB, 2.5 ms. Met. Stated: 13 forms whose deviations are not listed, for the size budget of one form |
| Import of a model at each limit, accepted and refused, with another request timed | 2 s; the other request within its page target of 100 ms | Slowest accepted document **2.177 s** (2.209, 2.177, 2.152): **missed** (8.9% over). Slowest refused document 0.69 s: met. The other request **207.7 ms at most: missed, material** |
| Deviation rows at the limit: few forms; many forms | 20 s, 1.0 GiB, pages 100 ms | 5.70 s, 765.2 MiB, 3.5 ms; 7.01 s, 720.3 MiB, 3.9 ms. Met. Stored 125.5 and 125.0 MB, reported without a target |
| The same, one deviating case past the limit | Refused at the first attempt, nothing stored, 1.0 GiB | Refused (`too_many_deviations`) at the first attempt in all three runs of both logs, after 0.46 to 1.57 s; no row left; 607.5 and 617.2 MiB at most. Met |

Also met: no case undetermined for the reason `limit`, and one checksum in every run, for each of the seven logs. Every
document at a limit was accepted or refused as expected.

**The three misses are exceptions that you accepted on 2026-12-28 ([EX-2](../../exceptions-and-release-blockers.md)). They
are not relabelled as met.**

1. **Another request during an import** (material by the plan's section 9): 207.7 ms at most against 100 ms, judged on the
   single highest latency. Over all 539 requests sent during the 108 imports the median is 54.1 ms, the 95th percentile
   96.2 ms and the 99th 140.2 ms; 24 are over 100 ms. Alone, the request takes 0.7 ms at the median. Accepted as a known
   limitation of v1.0, for local single-user use and the read-only demo. RB-8 stays open. Building a model outside the API
   process is TB-47.
2. **The import's 2 s** (recorded): 2.177 s for the slowest accepted document. The rule of the budgets, "the states limit is
   lowered before release", is waived. The limits stay as they are.
3. **The stored result of the ITSM log** (recorded; no rule of the plan's section 9 names storage): 65.3 MB against 60 MB.
   Accepted without a change of the tables.

By the same decision the interpreter's settings were not changed, the engine was not redesigned, no migration was added and
the benchmark was not run again. The values that the benchmark task proposes in its report (2.8 s and 81.7 MB) were not
adopted.

**Before the full run** there were two trials. The first, at `04906f5`, failed on a defect of the benchmark script, not of
the product: a `generate_series` column without a name. It was corrected in `b34db40`, merged as `9251a82`. The second ran
every section with no failure of execution and missed the same two import targets.

**Not measured by the benchmark:** every ceiling, the attempts limit, two attempts at once, concurrent reads, several
imports at once, and a search for the slowest document that is accepted.

**The bare machine against the container:**

- The slowest accepted import documents found took 1.65 s and 1.88 s on the reader alone, on the bare machine. Through the
  API in the container the slowest took 2.177 s, of which the engine alone took 2.09 to 2.17 s.
- One process with 1,000,000 events and about 500,000 deviation rows in many forms peaked at 548 MiB on the bare machine
  ([measurement](evidence/g2-deviation-attempt.txt)). The attempt of that shape in the container peaked at 720.3 MiB. A
  value of 1,000,000 rows, which also fitted one process on the bare machine, was not measured in the container.

**What "met" means in two places.** The target of the dates-only log comes from a far more varied Phase 05 log, so
meeting it says little. The parallel log has one case in five lacking a step, a mix that the budgets do not name.

## 6. Changes to approved texts

| Text | Change | Commit |
| --- | --- | --- |
| ADR-0044 | **Amendment:** rule 11 also bounds the size of one expression (twice the block limit). It changes which documents are accepted | `3fe9ef4`, `b733959`, `bcaf0b9` |
| ADR-0046 | **Amendment:** a limit on deviation rows that refuses the whole check. The owner's acceptance of 2026-12-25 is recorded in it | `3fcf2fd`, `eac72ef`, `f46229a`, `040ba5b` |
| ADR-0044, ADR-0045, ADR-0046 "Made exact" | Readings settled; in ADR-0046 two departures from the letter | `86ef2ff`, `52071ef`, `64384fa`, `bcaf0b9` |
| `interface.md` | Words made exact; three alterations of approved text (section 10, point 4) | `ba4bfd2`, `9758591`, `b174a26`, `bcaf0b9` |
| `data-and-api.md` | New summary members, the new setting and failure code | `bcaf0b9`, `3fcf2fd` |
| `budgets.md` | A block count corrected (17); section 8 added; section 9 added with the measured values and the three exceptions, and no value above it changed | `89bc2a2`, `bbf9e5b`; section 9 in the closing commit |
| ADR-0044, ADR-0046 | Notes "Measured on 2026-12-28" with the benchmark's figures and the owner's exceptions. No rule, limit or value changed, and no status | The closing commit |

## 7. Findings, deviations, quality and security

**Findings.** S-1 to S-6 and the audit's notes, R-1 to R-8, N-1 to N-3 and G-1 to G-4 each have an end in the
[triage](evidence/triage.md): fixed, backlog, or rejected with a reason. Three audit notes were settled by the closing task
itself; check them there. The triage also holds what came after them: the two minor findings of QA part B (TB-45, TB-46),
the defect of the benchmark script, and the three missed targets with their exception (EX-2).

**Deviations** from the plan and the rules are listed in the [orchestration facts](evidence/orchestration.md), section
"Deviations". The ones that bear on trust in the evidence:

- The independence of the later engine changes is not shown by the repository.
- The coordinator opened two lines of a do-not-open test for an engineer.
- Several branches were merged without a full gate of their own.
- One branch was merged before its secret scan; the finding was an invented token.
- Gates were twice started out of turn.

| Gate | Commit | Result |
| --- | --- | --- |
| `make check` | `396ecaf` | Passed: 2,355 API, 552 web, 17 import contracts |
| `make check` | `58733a6` | Passed: 2,415 API, 556 web (the engineer's run) |
| `make check` | `d50846c` | Failed at `ruff format`, on one signature of the benchmark script. Corrected in `8aacf37`, merged as `33490dc` |
| `make check` | integrated head `33490dc` | Passed, exit 0: 2,415 API tests in 1,229.23 s, 556 web tests in 35 files, 17 import contracts kept, mypy clean on 169 and 14 files, contracts and notices unchanged |
| `make check` | closing commit `eca6cea` | Passed, exit 0: 2,415 API tests in 1,363.16 s, 556 web tests in 35 files, 17 import contracts kept, mypy clean on 169 and 14 files, contracts and notices unchanged. A run started on the closing commit before its amendment (the raw benchmark file still held 29 `cache_key` lines, see the secret scan below) also passed, with the same counts |
| `make e2e` | `57ca4c0` | Passed: 57 passed in 59.0 s (QA part B). Its earlier runs failed on defects of the specs ([triage](evidence/triage.md)) |
| `make e2e` | closing commit `eca6cea`, first run | **Failed:** 55 passed, 1 failed, 1 did not run. `analytics.spec.ts`, "the explorer measures time from the stored result": the first node of the drawing was not visible within 5 s. The page then said "Arranging 9 activities and 11 transitions", and the screenshot taken at the failure shows the graph drawn. The run started right after two complete gates, with five browsers at once. Neither the test nor the explorer was changed in this phase. Recorded as part (d) of TB-28; the cause was not looked for |
| `make e2e` | closing commit `eca6cea`, second run, same tree | Passed: 57 passed in 1.6 min |
| `npm run build`, `actionlint` | closing commit `eca6cea` | The build compiled and listed its 35 routes; actionlint printed nothing and ended 0 (no workflow changed in this phase). Both are in the list of EX-1 |
| Secret scan of the history | before T15 and T16, 457 commits | No leaks. Ranges of later merges were scanned before merging |
| Secret scan of the history | `33490dc`, 478 commits; `040ba5b`, 482 commits | No leaks |
| Secret scan of the history | closing commit, first as `152d933` | **29 findings, none a secret:** the lines `"cache_key": "..."` of the published raw benchmark file, each the SHA-256 identity of a result. No exception was added. The lines were taken out of the published file, and the coordinator amended its own unpushed commit, so that they are in no commit |
| Secret scan of the history | closing commit `eca6cea`, 491 commits | No leaks. Run once more on `2c1bd8b`, the commit that records these results: no leaks, 492 commits |
| **After G2: the fix of TB-36** | | The rows below are the condition of the owner's conditional go ([record](g2-decision.md)) |
| `make test-web`, and the lint and type check of the web package | the fix, before its commit `74869ad` (the engineer's run) | Passed: 562 tests in 35 files; lint and type check ended 0 |
| `make check` | `6b7889b` (the fix and the G2 records) | Passed, exit 0: 2,415 API tests in 1,369.75 s, 562 web tests in 35 files |
| `make e2e` | `6b7889b`, with the rebuilt application | **Failed, because of the fix:** 52 passed, 1 failed, 4 did not run. The reconciliation test of `conformance-forms.spec.ts` reads every deviation sentence of every deviating case and did not know the word "next to", which case INC-000015 now shows. Not the failure of TB-28: the analytics test passed |
| `make e2e` | `ddfacd7` (the spec reads "next to", and its first test expects the sentence on INC-000015) | Passed: 57 passed in 50.6 s |
| `make check` | **`7ab20f9`, the final tree** | Passed, exit 0: 2,415 API tests in 1,181.98 s, 562 web tests in 35 files, 17 import contracts kept, mypy clean on 169 and 14 files, contracts and notices unchanged |
| Secret scan of the history | `7ab20f9`, 496 commits | No leaks |
| Contracts and migrations current | `33490dc` | Current: the contracts check of `make check` found no difference. On the final commit it is part of the final `make check`, in the row above |
| Codebase map current | `b3c9acb`, then the closing commit | Refreshed for `33490dc` at `b3c9acb`. Updated by hand for `9251a82` in the closing commit: four files changed in between, none of them product code (one line of `compose.yaml`, the two end-to-end specs and the benchmark script) |
| Deliberate breaks (25) | `40b6e4e`, `2840663`, `a092202` | All caught. They predate the amendment and the fixes |
| Security audit (T15) | `f22b6ae` | Approve with findings: no blocker, two majors |
| Review of the branch (T16) | `f22b6ae`, then `d0e6b5e` | Approve with findings: no blocker, two majors; fixes closed |
| Review of F4 and F5 | `70208b0..bbf9e5b` | Approve with findings, minor and nit only |
| Benchmark | `9251a82` | Exit status 2 (MATERIAL): no failure of execution; three targets missed and accepted as exceptions (section 5) |

Two changes had no `make check` before the one on `eca6cea`, which passed with them: the end-to-end specs as QA part B
left them, and the benchmark script after `b34db40`.

**Accessibility:** automated and by keyboard. In `make e2e` on `57ca4c0`, axe (WCAG 2.2 A and AA) found no violation and no
page scrolled sideways at 1440, 390 and 320 pixels, on the states that the gate table lists. This is not a claim of
conformance (RB-9). The states that were not reached are in section 8.

## 8. What has not run

Each thing that the draft of 2026-12-25 listed here, with its state on 2026-12-28. The gates on the final commit are in
section 7.

| What | State |
| --- | --- |
| The complete gate on the integrated head | Passed: `make check`, exit 0, on `33490dc` (section 7) |
| End to end | Passed: `make e2e`, 57 passed in 59.0 s, on `57ca4c0` |
| The two migrations on the shared development database | Applied by the owner's `make up` on 2026-12-25 (`e5a1c7b4d920`, `a3d8f1c6b2e9`). `make db-report` before: schema `b7d3f9a2c6e1`, 28 datasets, 1,344,069 events. After: schema `a3d8f1c6b2e9`, the same 28 and 1,344,069 |
| The validated backup | Made by the owner before the migration. The owner reported that the backup script ended PASS. The coordinator saw the dump (59,582,001 bytes), not the script's own line |
| The benchmark | Run by the owner on 2026-12-28 at `9251a82`, after two trials (section 5) |
| Any page in a browser | Looked at by QA part B: in `make e2e` at 1440, 390 and 320 pixels, and on screenshots of some states, not of every one |
| QA part B (three widths, page reconciliation, AC-16) | Done and merged as `69823d3`, without AC-16: the benchmark ran after it |
| `docs/CODEBASE_MAP.md`, `README.md`, `docs/roadmap.md` | The map was refreshed at `b3c9acb` for `33490dc`, and by hand for `9251a82` in the closing commit. The roadmap's status of the phase and the README's status sentence are updated in the closing commit |
| The `compose.yaml` line for `PULSE_CONFORMANCE_MAX_DEVIATION_ROWS` | Added by the coordinator with the owner's approval (`55452c4`). The owner reported that `printenv` in the worker container printed 500000. The coordinator did not read the value in a container |

The line passes a value of the environment or of `.env` to the containers, with 500,000 as its default.

**Not reached by QA part B:** a waiting job and a failed job as the server first renders them, a result of an earlier
version, a pairs-limit result on the page, second pages, a line over 200 steps, the deleted-model sentence and the loading
state.

**Not measured by the benchmark:** see section 5.

## 9. Open risks and debt

| Risk | State |
| --- | --- |
| Database error texts in the log can quote row data | TB-39, Major. Release blocker RB-10 by the owner's decision at G2, for Phase 09 |
| The row limit refuses a whole check, so such a log gets no verdict | TB-44. The owner accepted the refusal and deferred TB-44 beyond v1.0 (2026-12-25) |
| While a model near the limits is imported, another request waits: 207.7 ms at most against 100 ms | Missed, material. EX-2, accepted for v1.0; TB-47; RB-8 stays open |
| The import of the slowest accepted model takes 2.177 s against 2 s | Missed. EX-2; the rule to lower the states limit is waived |
| The stored result of the ITSM log of a million events is 65.3 MB against 60 MB | Missed. EX-2; no change of the tables |
| Several imports at once, two attempts at once, concurrent reads and every ceiling were not measured. Nothing caps imports that run at the same time | RB-8 |
| Large answers: one form row of a very large form is about 2.1 to 2.8 MB; a page of cases more (by shape) | TB-22, before the public demo, with RB-8 |
| Lists and filters without an index of their own. On results of a million events every first and middle page took at most 18.0 ms at the median, several by a sequential read; larger results were not measured | TB-31, TB-32 |
| Lock stronger than documented; a possible deadlock; a transient error during the bulk insert is not retried | TB-33, TB-43, TB-34 |
| Deleting a model while a check against it is being published answers 503 after 5 s, not 409 | TB-45 |
| Names break inside a word at 390 and 320 pixels in three tables | TB-46 |
| A model name with outer whitespace never matches an imported step | TB-35 |
| A model-only long name breaks every check against that model | TB-40 |
| No `Host` validation | TB-41 |
| Long case IDs in cursors | TB-23, TB-42 (one finding, two rows) |
| Pages by place can end inside an instant; a client must hold it back | TB-37 |
| Results stay until their dataset is deleted | TB-06 |
| A database migrated by this phase does not work with older code. The shared development database is now migrated | The two migrations can be reversed |
| One web test failed once | Recorded in the gate table, "Findings", and in the TB-28 row of the backlog as its part (c); the cause was not looked for |
| One end-to-end test of Phase 04 failed in the first final run and passed in the second: the explorer's drawing was not there within 5 s | TB-28, part (d). Load is the likely trigger and not shown to be the cause; a slow arrangement of the graph under load is not ruled out |
| The published raw benchmark file is not byte for byte the run's output: 29 `cache_key` lines were taken out for the secret scan | Said in the report's preface. The unchanged file is in `dist/bench/conformance/`, git-ignored |
| Page states that QA part B did not reach (section 8) | Not seen in a browser |
| A cleanup of one end-to-end spec can delete the shared ITSM model between another test's import and its check | Read from the code by QA part B, never seen. No backlog row |
| The collation of the canonical order is caught only by the comparison with the reference | No committed fixture catches it |
| A page tells an unknown activity by the API's title text | Fragile; noted by the coordinator, no backlog row |
| No CI since the billing lock | EX-1 |

**Not verifiable:** that the engine's authors did not open the hand verdicts and the reference (their statements are not in
the repository).

## 10. Decisions for the owner at G2

Three points are decided since the draft and are marked so. The others are open.

**Decided at G2 on 2026-12-28 ([record](g2-decision.md)); the list below is as the owner read it.** Point 1: a
conditional go. Points 2 and 3: the three records are accepted, with the amendment of ADR-0044. Point 4, and points 10
and 11: the departures, the backlog and the deviations are accepted. Point 5: TB-36 is fixed now, in the wording only
(closed in the backlog). Point 6: yes, the rest of TB-39 is release blocker RB-10, for Phase 09. The end-to-end result
of section 7 is accepted with its recorded failure, which Phase 09 investigates (TB-28). Point 13 follows the final
gates.

1. **Accept the phase,** or ask for changes. The recommendation and its condition are in section 1.
2. **The status of ADR-0044, ADR-0045 and ADR-0046.** Only you set it.
3. **Confirm the two amendments.**
   - ADR-0044: rule 11 also bounds the size of one expression. It was made under your instruction of 2026-12-25, without a
     separate approval. It now refuses, among others, 10 parallel branches with one first activity, which was accepted before.
     Open.
   - ADR-0046: the limit on deviation rows refuses a whole check, although the record had rejected that for budgets.
     **DECIDED (2026-12-25):** you accepted the refusal of the whole check and deferred TB-44, the fifth budget that would
     keep the verdicts, beyond v1.0 (`040ba5b`).
4. **The departures from approved texts.**
   - ADR-0046: the lease is renewed by time (5 s or a quarter of the lease), not every 100,000 pairs.
   - ADR-0046: the dataset lock at publication renders `FOR NO KEY UPDATE`, not `FOR KEY SHARE`.
   - `interface.md`: F1 changed the summary line that G1 approved, because ADR-0045 asks for the mark and the reasons.
   - `interface.md`, "Made exact": not every number is a link (sums are text), and a shortened line now ends before an
     instant that does not fit, not after 12 steps.
   - The other "Made exact" wordings were set by the coordinator without your decision.
5. **TB-36.** The case page writes "between record a and record b" for two records of one instant. That touches your G1
   clarification that an explanation must not imply an unrecorded order. It is in the backlog; say if it must be fixed now.
6. **The rest of TB-39:** is it a release blocker? The register proposes it, without a number.
7. **The `compose.yaml` line.** **DECIDED (2026-12-25):** you approved the one line, and the coordinator added it with the
   default of 500,000 (`55452c4`). You reported that `printenv` in the worker container printed 500000.
8. **The row limit and the targets.** **DECIDED (2026-12-28), as EX-2.** The benchmark ended MATERIAL with three targets
   missed, and you accepted each as an exception:
   - another request during an import, 207.7 ms at most against 100 ms: a known limitation of v1.0, for local single-user
     use and the read-only demo;
   - the import of the slowest accepted document, 2.177 s against 2 s: the rule "the states limit is lowered before
     release" is waived, and the limits stay;
   - the stored result of the ITSM log, 65.3 MB against 60 MB: accepted without a change of the tables.

   The targets are unchanged and the misses stay misses. The interpreter's settings were not changed and the benchmark was
   not run again. TB-47 is registered, and RB-8 stays open. The row limit stays at 500,000: both shapes at the limit stayed
   under 1.0 GiB in the container.
9. **Carried from G1:** precision deferred beyond v1.0 (TB-30), Phase 08 deferred to v1.1.
10. **Confirm the backlog of this phase:** TB-22, TB-23 and TB-31 to TB-47. TB-38 is closed, TB-45 and TB-46 come from QA
    part B, and TB-47 from the benchmark. The web test that failed once is now part (c) of the TB-28 row, as that row asks
    for a failure of this kind.
11. **Accept the deviations** of the coordinator and the workers, and the three audit notes settled by the closing task.
12. **To note:** G-2 (the shape with as many forms as cases is measured, not benchmarked) and G-3 (no test varies the row
    limit against the cache key). AC-1's limits (section 2). The other figures of the scenario-model row of the budgets,
    section 1, were not counted again. The benchmark's lock between two containers on a mounted folder is untested. What
    QA part B did not reach and what the benchmark did not measure (sections 8 and 5).
13. **Push, open the pull request and merge** (below).

## 11. Temporary resources left behind

Nothing was deleted that the phase did not create.

| What | Where |
| --- | --- |
| Task worktrees (named `p05-*`, reused from Phase 05) and the local `p06-*` task branches | Orca and git; to remove after the merge. The disk is short |
| A test database from a stopped gate run, `pulse_test_9cf27409dbec` (8 MB) | Local PostgreSQL; yours to remove |
| The image `pulse-api:local`, rebuilt by the rehearsals from task branches | Docker. `make up` builds it again, and the owner ran it on 2026-12-25 |
| Coordinator's working files and the backup script | `dist/p06/`, git-ignored |
| Worker scratch files (`dist/t11-documents`, `dist/f6-*`, the TB-28 output) | `dist/` of worker worktrees, git-ignored |
| A local Orca checkpoint ref that holds the invented self-test token | Never pushed |
| The database backup of 2026-12-25 (59,582,001 bytes) | `dist/p06/backup/pulse-before-phase06.dump`, git-ignored; yours to keep or remove. No `pulse_p06_restore_check` database is left |
| The benchmark's throwaway databases (`pulse_bench_p06_*`) | All dropped: 27 names in the benchmark's ledger, none left by `make db-report`. The shared database is unchanged by the benchmark |
| The raw reports of the two trials and of the full run, and the ledger | `dist/bench/conformance/`, git-ignored. The full run is published in `docs/benchmarks/` |
| The reference model "Incident management", imported by the end-to-end runs of QA part B | The shared development database, which grew from 861 MB to 1,055 MB with those runs |
| The four application services, which were stopped for the benchmark | Started again with `make app-refresh` on 2026-12-28, before the final gates: all four healthy, schema `a3d8f1c6b2e9` unchanged |

## 12. Pull request text and commands (draft)

For the owner, after G2. No agent pushes, opens or merges it.

**Title:** Phase 06: Conformance checking

```markdown
Pulse can now check a dataset against a reference model that you declare.

- **Reference models:** sequence, choice, parallel work, repetition and optional parts, imported as a document.
- **A verdict per case** over every order that the log allows: conforming, deviating or undetermined, with the reason.
- **Explanations:** alignments, deviations per case and per activity, and two fitness figures. Counts open onto cases and events.

**Architecture.** One new module, seven tables in two additive migrations, sixteen API operations, no new dependency.
ADR-0044 to ADR-0046. Also: logged tracebacks no longer hold local variables or statement parameters.

**Evidence.** docs/engineering/ai-engineering/phase-06/acceptance-report.md. CI does not run at the moment (EX-1), so all
evidence is local.

**Performance.** docs/benchmarks/phase-06-conformance.md, on generated logs of a million events. Three targets are missed
and accepted as exceptions (EX-2): another request during the import of a model near the limits (207.7 ms at most against
100 ms), the import of the slowest accepted model (2.177 s against 2 s) and the stored result of one log (65.3 MB against
60 MB). The other targets are met.

**Upgrade.** `docker compose up --build` applies the migrations; they can be reversed, which removes only conformance data.

**Merge with a merge commit.** The secret-scan exceptions name commits, so do not squash or rebase.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

```sh
git push -u origin phase-06/conformance-checking
gh pr create --base main --head phase-06/conformance-checking --title "Phase 06: Conformance checking" --body-file <file with the body above>
```

Checked on 2026-12-28 against the benchmark and QA part B: the paragraph on performance was added. The body names no gate
result of its own and points to this report for them.

## 13. Open points: records that disagree or lag

| Point | Where |
| --- | --- |
| The gate table holds the gates on `396ecaf` and `33490dc`. It does not hold the gates of the fix rounds on `b17a792` and `58733a6` | [gate table](evidence/gate-table.md); [triage](evidence/triage.md) |
| The head and section 7 of the budgets say that there is no engine. An engine exists; section 8 rests on measurements of it, and section 9 on the benchmark | [budgets](budgets.md), sections 7, 8 and 9 |
| Section 2 of the budgets keeps the rule "the states limit is lowered before release". Section 9 records that the owner waived it | [budgets](budgets.md), sections 2 and 9 |
| TB-42 is the finding of TB-23 again | [backlog](../../technical-backlog.md) |
| The plan's role column puts T7 with T6's engineer; the records show a separate session | [plan](plan.md), section 10; the running log |
| Four routes name a task review for which there is no record (T2, T4, T5, T14) | The task specs; the running log |
