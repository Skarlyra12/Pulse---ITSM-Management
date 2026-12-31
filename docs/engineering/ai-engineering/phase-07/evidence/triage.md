# Triage: the findings of the final review (T7), Phase 07

- By: architect, 2026-12-31, under the [plan](../plan.md), section 7: every finding is fixed, rejected with a
  reason, or deferred with an owner; one fix round, a second only for a blocker.
- Inputs: the [security audit](security-audit.md) (S-1 to S-5) and the [independent review](independent-review.md)
  (R-1 to R-12, and its remark on TB-52).
- Product code read at the head `db33a5c`, which differs from the reviewed `04a6179` in the T7 spec only.
  **Nothing was run for this triage.** "Read" means that I found it in the code myself; "inferred" is marked.
- **No blocker, so one fix round,** in two tasks side by side (section 3). No finding is rejected. No fix adds a
  dependency or changes a limit, a table, a path, a schema member or a record, and none weakens a test.

## 1. Decisions

| Finding | Severity | Decision | Reason |
| --- | --- | --- | --- |
| S-1 with R-2: the rule reader builds text that grows with the square of the body | major | **Fix, API** | Read: `rule.py:254` builds one pointer text per item of a list before it looks at any, so the code contradicts ADR-0049 ("Nothing is built from it that grows faster than its bytes") and the control that B13 states; the figures of both reviews follow from the code by arithmetic and are not measured |
| R-1: a breached case can show an elapsed time equal to its limit | major | **Fix, web** | Read: `duration` rounds to the minute from 1 h and to the hour from 1 d, so the cell can contradict the verdict beside it; all four cases of `limit-boundary` read "1 h of 1 h" |
| R-3: the page of one case lists handovers without the sentence on what a handover is | major | **Fix, web** | Read: `case/page.tsx:122-127` has no `HANDOVER_SENTENCE`; `interface.md`, section 3, says "above every list of handovers, always", and the sentence carries the owner's guardrail on handovers |
| S-3 with R-4: the notice of pseudonyms goes when the list that carries it fails | minor | **Fix, web** | Read: `PagedRows.tsx:41-43` returns the failure before `above`; three pages are affected: the analysis, one resource, the handovers (ADR-0048, "Every page that shows a resource") |
| R-5: the handovers page states handovers of a case that the result does not have | minor | **Fix, web** | Read: `handovers/page.tsx:64-66` puts the submitted value into the title without looking the case up; the page of one case already answers "This result has no such case" |
| R-6: most links inside the sentences are tested by nothing | minor | **Fix** the unit part, web tests; the browser part **deferred**, QA engineer, new row TB-54 | The addresses are right today (the reviewer's reading); asserting them is cheap. Opening the two lists in a browser needs `tests/e2e/`, which no fix task holds |
| R-7: the component test of a verdict's cases accepts the wrong rows | minor | **Fix, web test** | Read: `sla.test.tsx:120-129` asks for `verdict=met` and asserts INC-000028, which the recorded answer holds as breached |
| S-2 with R-8: a failed read writes the case ID to the web server's log | minor | **Fix, web** | Read: both `console.error` lines of `apiGet` (`api.ts:137`, `:142`) hold the path with its query; rule 7 of the phase's tasks forbids a case ID in a log line |
| R-9: "1 of its events is … and take no part" | nit | **Fix, web** | Read: `organization.ts:434-436`; one word |
| R-10: a deletion that meets a held lock answers "named by 0 results and 0 jobs" | nit | **Fix, API** | Read: `service.py:432-435`; the refusal is right and its text gives no reason. The members of the answer do not change |
| R-11: the cell of a changed value lacks the sentence on a list or an object | nit | **Fix, web** | Read: `CHANGED_CELL`; `interface.md`, section 3, adds that sentence "so that the sentence stays true", and the same reason holds in the cell |
| R-12: two changed answers contradict themselves | nit | **Deferred**, QA engineer, new row TB-54 | A coherent state needs many members changed by hand, or a recorded answer of a fixture, which needs the running stack; neither test is evidence for a criterion |
| S-4: the walk captures the log and does not search it for resource names | nit | **Fix, API test** | Read: `test_resource_names.py:467-468` asserts the key only. One more assertion, no product change |
| S-5: the AC-21 row of the gate table is out of date | nit | **Fix, coordinator**, `docs/` only | Read: `gate-table.md:85` says "pending"; B13 says "This is pseudonymisation and not anonymisation" |
| Remark on TB-52: the failure text of the summed-pairs limit can be false | minor, as its row | **Fix the wording now, API;** the row stays open for the rest | Read: with one pair of resources the job says "more pairs of resources than the limit of 100". One reworded text keeps "a fixed text for its code" (ADR-0050); the tests and the benchmark compare through the constant |

## 2. The fixes

**F-1 (S-1, R-2), `engine/rule.py`.** In `_first_repetition`, each entry of `waiting` holds its value, its place and
a link to its parent's entry with its own index or member name, and no pointer text. The JSON Pointer is rendered
from that chain once, for the one position that is returned. The order of the walk, every position and every answer
stay as they are; line 263 only follows the format's own members (at most seven of an object, three levels) and takes
the same link.
*Test, `apps/api/tests/unit/test_sla_rule.py`:* a deep and wide body, `[` d times, then w items `0` with commas, then `]` d
times, with d = w, at two sizes: 8,191 bytes (d = w = 2,048) and 32,767 bytes (d = w = 8,192), under a byte limit of
262,144. Both are refused as `wrong_shape` at `""`. The peak of `tracemalloc` over `read_rule` at the larger size is
less than 8 times the peak at the smaller (a linear reader gives about 4, the present one about 14 by arithmetic),
and less than a bound in bytes per byte of the body that the engineer sets at no more than four times what the fixed
reader measured. **The test is run once on the present reader and has to fail there;** the handoff quotes both
results. It is not made at the ceiling: a regression there would take about 8.6 GB on the machine that runs it. One
more case in the table of positions pins a rendered chain of six parts, by ADR-0049, "Array indexes count as the
format's own": a repeated member in `/applies_to/0/values/0/0/0`.

**F-2 (TB-52), `organization/pipeline.py`.** The one text of `too_many_resource_pairs` becomes: "the log has more
pairs of resources, or more of them summed over its cases, than the limit of {limit}". It is true for either bound.
No second text and no second code.
*Test:* `test_the_job_bounds_the_pairs_summed_over_the_cases` compares the detail with this sentence written out for
the limit of 100, beside the constant.

**F-3 (R-10), `organization/service.py`.** When the deletion met a held lock, the detail is: "A request or a
publication of an evaluation holds the rule at this moment. The rule is named by {results} results and {live_jobs}
jobs that are pending or running." Every other refusal keeps its text, and the two members stay.
*Test:* `test_a_deletion_that_meets_a_held_rule_is_refused_at_once` also asserts the first sentence and both counts
as 0.

**F-4 (S-4), `apps/api/tests/integration/test_resource_names.py`.** After the assertion on the key: no name of
`recorded_names()` is in `logged`. If this fails in the run for the gate, a recorded name stands in a log line of a
pseudonymised deployment: that stops for the owner, and the assertion is not removed.

**F-5 (R-1), `lib/format.ts` and `lib/organization.ts`.** `duration` does not change. A new `exactDuration`
writes every unit of d, h, min, s, ms and µs that is not zero, largest first, with `count` and the unit signs of
`duration`; zero is "0 s". **The rule of the Elapsed cell,** with E the elapsed microseconds and L the limit in
microseconds:

1. No end decided the verdict: empty, as now.
2. `duration(E)` and `duration(L)` are different texts: "`duration(E)` of `duration(L)`", as now.
3. They are the same text: "`exactDuration(E)` of `exactDuration(L)`".

So the two sides read the same only when the elapsed time equals the limit, which is within it. `duration` never
writes a longer time as a shorter one (read in `format.ts`, for times from 1 s), so in every other row the larger
side reads larger. The start and end cells stay cut to the second. `elapsedWords` takes
`Pick<SlaCase, "elapsed_us">`.
*Tests:* `lib/format.test.ts`, `exactDuration`: 3,600,000,001 is "1 h 1 µs"; 3,599,999,999 is "59 min 59 s 999 ms
999 µs"; 14,420,000,000 is "4 h 20 s"; 260,940,000,000 is "3 d 29 min"; 5,430,000,000 is "1 h 30 min 30 s"; 0 is
"0 s". `lib/organization.test.ts`, `elapsedWords`, with the values of `sla-fixtures/limit-boundary/expected.json`
and a limit of 3,600 s: B1 and B3 "1 h of 1 h", B2 "1 h 1 µs of 1 h", B4 "59 min 59 s 999 ms 999 µs of 1 h"; with
14,400 s: 14,420,000,000 gives "4 h 20 s of 4 h", 14,380,000,000 gives "3 h 59 min 40 s of 4 h", 18,974,000,000
still gives "5 h 16 min of 4 h"; with 259,200 s: 260,940,000,000 gives "3 d 29 min of 3 d"; with 5,430 s:
5,445,000,000 gives "1 h 30 min 45 s of 1 h 30 min 30 s". One component test in `changed-answers.test.tsx`, state
"a case breached by 20 seconds": the recorded row of INC-000028 with its end time and elapsed time changed together
reads "Breached" and "4 h 20 s of 4 h".
*Note for `interface.md`, section 5, row "Durations and limits" (the coordinator's edit):*

> (made exact on 2026-12-31, after the final review, R-1: in the Elapsed cell of a case, when `duration` writes the
> elapsed time and the limit as the same text, both are written exactly, by `exactDuration` of `lib/format.ts`:
> every unit of d, h, min, s, ms and µs that is not zero, largest first, as in "1 h 1 µs of 1 h" and "3 d 29 min of
> 3 d". `duration` rounds to its smaller unit, so a breached case could read "4 h of 4 h". The two sides now read the
> same only when the elapsed time equals the limit, which is within it (ADR-0049). In that cell the limit stands
> without its seconds, as the example of section 2 writes it.)

**F-6 (R-3), `case/page.tsx`.** `HANDOVER_SENTENCE` stands in the section "Handovers", under its heading and above
the sentence on least numbers, the notice and the list, always.
*Test, `analysis.test.tsx`:* the sentence is asserted on the page of one case and on the handovers page (by a pair
and by a case), and on both it comes before the list in the document.

**F-7 (S-3, R-4), `PagedRows.tsx`.** The failure branch renders `above` and then the failure. This covers the three
pages, and the notice keeps its place above the first table with a resource.
*Test, `analysis.test.tsx`, with the presentation answered `pseudonymised`:* every list read fails, and the notice
and the failure sentence both stand, on the analysis, one resource and the handovers; and on the analysis, with
only the resources read failing, the notice stands while the pairs show their labels.

**F-8 (R-5), `handovers/page.tsx` and `components/organization/read.ts`.** A `readCase(resultId, caseId)` in
`read.ts`, as `readResource`: the row of the case, none (also when the API answers that the case ID cannot be read,
as the page of one case treats it today), or unreachable. With `case` in the address the handovers
page reads it first: without a row it shows the title "Handovers" and "This result has no such case", and loads no
list; the title and the list's query take the case ID from the row. The page of one case uses the same function.
*Test, `analysis.test.tsx`:* `?case=nothing` gives that sentence, the text of the page does not hold "nothing", and
`callApi` is not called.

**F-9 (R-6), `lib/organization.test.ts`.** For `countedParts`, `returnsParts`, `resourceFacts`, `verdictParts`,
`changedParts` and `complianceParts`: the list of addresses, compared with addresses written out by hand from the
data model, section 4, on recorded answers (`evaluation-changes.json` and `evaluation-applicability.json` for the
parts that only they show). No product change.

**F-10 (R-7), `sla.test.tsx`.** The mock answers a request that holds `verdict` or `detail` with the rows of the
recorded list that have them, unchanged (selected, as `analysis.test.tsx` does). The test asserts that the request
holds `/cases?verdict=met`, that the row INC-000035 reads "record 201, 2026-01-06 06:13:59" and "2 h 36 min of 4 h"
(9,351 s), that no row INC-000028 stands there, and under `verdict=breached&detail=end_recorded` the row
INC-000028 with "5 h 16 min of 4 h".

**F-11 (S-2, R-8), `lib/api.ts`.** Both log lines of `apiGet` write the path without its query. The error object
stays; for a refused connection or a timeout its text holds no address (inferred from Node's texts, not run).
*Test, new `lib/api.test.ts`:* with `fetch` answering 503, and with `fetch` failing, a read of
`…/cases?case_id=INC-1` logs a line that holds the path and neither "INC-1" nor "case_id".

**F-12 (R-9, R-11), `lib/organization.ts`.** "takes no part" for one event. `CHANGED_CELL` is followed by
`LIST_OR_OBJECT`. *Tests:* `organization.test.ts` for both numbers of events; `sla.test.tsx` asserts the three
sentences of the cell on `evaluation-changes-cases.json`.
*Note for `interface.md`, section 2, "Evaluation, and its cases" (the coordinator's edit):* "(made exact on
2026-12-31, after the final review, R-11: the sentence of a changed value in the verdict cell is followed by 'A
value that is a list or an object is not compared and is counted as a change.', as section 3 says of the two
sentences of the evaluation page)".

**The web task also** writes the new text of F-2 into the changed answer of `changed-answers.test.tsx:255-258`.

**F-13, the coordinator, `docs/` only.** The two notes in `interface.md`; in the gate table the AC-21 row (S-5) and a
line on AC-15 (R-3, fixed); in B13 the new test of F-1 beside "no test of its own", and the clause on TB-52; the
backlog rows of section 4.

## 3. The two fix tasks

They share no file. Base of both: the head of the phase branch once the two reports and this triage are committed
(product code as at `04a6179`).

| | Fix task A: API | Fix task B: web |
| --- | --- | --- |
| Fixes | F-1, F-2, F-3, F-4 | F-5 to F-12 |
| Role | engineer | engineer |
| May edit | `apps/api/src/pulse/modules/organization/engine/rule.py`, `apps/api/src/pulse/modules/organization/pipeline.py`, `apps/api/src/pulse/modules/organization/service.py`, `apps/api/tests/unit/test_sla_rule.py`, `apps/api/tests/integration/test_organization_reconciliation.py`, `apps/api/tests/integration/test_sla_rules.py`, `apps/api/tests/integration/test_resource_names.py` | `apps/web/src/lib/format.ts`, `format.test.ts`, `organization.ts`, `organization.test.ts`, `api.ts` and a new `api.test.ts` beside it; `apps/web/src/app/organization/[id]/case/page.tsx`, `apps/web/src/app/organization/[id]/handovers/page.tsx`; `apps/web/src/components/organization/PagedRows.tsx`, `read.ts`, `analysis.test.tsx`, `sla.test.tsx`, `changed-answers.test.tsx` |
| Must not edit | Everything else: no schema, model, migration, setting, contract or fixture; `apps/web/`, `scripts/`, `docs/` | Everything else: the recorded answers in `apps/web/src/test/`, `packages/contracts/`, `tests/e2e/`, `apps/api/`, `docs/` |
| Runs | First, from the virtual environment of `apps/api`: the unit tests of `apps/api/tests/unit/test_sla_rule.py`, once before the fix (the new test fails) and after it (all pass). Then **one `make check`, alone, on the merged tree:** the coordinator merges task B and the head of the phase branch into this task's branch, and the run on that commit counts for gate D (plan, section 6). F-2, F-3 and F-4 are first run there. The tree stays clean after the contracts step | `make test-web`, and the lint and the type check of the web package, as often as needed. No `make check`, no `make e2e` |
| Handoff also names | The two peaks and the bound of F-1; the result lines and the commit of the run | Every end-to-end spec and component test that reads a changed sentence (rule 14 of the phase's tasks). Read for this triage: `sla.spec.ts:199` and `:208` assert "2 h of 4 h" and "2 h of 1 h 30 min", which rule 2 of F-5 keeps; no spec opens the handovers of a case (a search, so inferred) |

`make e2e` at gate D is the coordinator's and reads the changed pages.

## 4. Open after the fix round, for the G2 report

**Deferred, with an owner**

| Row | What stays open | Owner |
| --- | --- | --- |
| TB-52, reworded by the coordinator | The job does not say which of the two bounds refused the log, and the number of the summed bound is no setting. A text or a code of its own is **the owner's decision:** two texts for one code leave ADR-0050 ("a fixed text for its code"), and a second code is an addition to the contract | The owner decides; then a backend engineer |
| TB-54, new | Evidence of the page tests. R-12: two changed answers contradict themselves (no resources beside 396 attributed steps; no decided case beside 3 met). R-6: the lists for `applies=not_recorded` and for a changed value are opened by no browser test | QA engineer |
| TB-55, new, from this triage | `duration` writes 999.5 ms to under 1 s as "1000 ms" (read in `format.ts:52`, not run). Older than the phase; F-5 does not depend on it | Frontend engineer |

**For the owner. Named here, decided by no agent.**

1. **S-1 with R-2.** At the commit of gate C the reader does not keep a sentence of ADR-0049 that B13 states as a
   control. F-1 restores it and changes no record. If F-1 or its test does not hold, the other way out, correcting
   both sentences and lowering the ceiling of 262,144, changes a record and a limit.
2. **The second sitting** (the full benchmark and the pseudonymised end-to-end run) is planned "on the commit that
   passed gate C" (plan, section 6). The fix round changes product code after it: the rule reader, a job text that
   the benchmark compares through the code's constant, and pages that the run reads. It should run on the merge of
   the fix round; that departs from the plan's wording.
3. **Two texts of `interface.md` are made exact** after the review (F-5 and F-12). The interface was approved at the
   design gate; the notes follow its earlier ones and are listed at G2.
4. **The five readings of T4:** the independent review would accept all five as they stand; they are readings of
   the approved specification, for the owner's acceptance at G2.
5. **The `api` service has no memory limit in `compose.yaml`;** only the worker has one (read). F-1 removes the
   cause that R-2 names; nothing caps imports at the same time (RB-8).

**Not checked by the reviews, and worth stating**

- **Nothing was run,** by either review or by this triage. The memory figures of S-1 and R-2 are arithmetic; F-1's
  test is their first measurement.
- **`scripts/benchmark_organization.py` was reviewed line by line by no one.** The audit read the lines that handle
  the key; the review only searched the file. The owner runs it in the second sitting.
- **The inside of `organization_reference.py` was not read** by the review, only how it is used. It is the
  independent reading that the engine was accepted against at gate A.
- **The security audit did not read line by line** `engine/sla.py`, `engine/invariants.py`, `jobs.py`, `tasks.py`,
  `models.py`, most web components and most new tests, nor the text of ADR-0047 and ADR-0050. The independent review
  read the engines, the store and the job against the records.
- **No `gitleaks`,** and no search of the history commit by commit: a secret added and removed inside the range
  would not have been seen. The secret scan of the whole history at gate D covers it (AC-22 (h), pending).
- **The AC-21 and AC-23 lines of the handoffs** were not read by the audit, as instructed; the coordinator can
  check them now.
- **That the default mode leaves every existing answer unchanged byte for byte** is inferred by the audit from the
  code.
- **In a browser:** layout and accessibility of the changed pages, the pseudonymised run and every measured figure
  wait for gate D and the second sitting. A cursor of 70,000 characters was not sent through the server and a proxy
  (TB-23, TB-42).
- **Independence.** The session of the independent review held an excerpt of the handoff of T6 stage B, which the
  T7 spec excludes; the reviewer said so and did not count TB-52 as its own finding. The same excerpt was copied
  into the session of this triage.
- **The base.** Local `main` is stale (`8709b0d`, Phase 03), so the spec's `git diff main...04a6179` would also show
  Phases 04 to 06. Both reviews used `origin/main` (`81bfa9b`); the comparisons of gate D should name that commit.
