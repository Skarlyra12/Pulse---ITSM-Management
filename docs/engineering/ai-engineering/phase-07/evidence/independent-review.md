# Review: Phase 07, Organizational and SLA intelligence (T7, session B)

The report of the independent reviewer of T7, as handed over on 2026-12-31, before it saw the security audit.
Unchanged.

- Reviewer: independent-reviewer (Claude, read-only)
- Range: `81bfa9b8317e0bf36c59926593b1945e742abf09`..`04a61796fafd8f1eda6ea48068d63624417ee8f4`. Documents read at head `db33a5c`, which differs only in the T7 spec.
- Spec: `docs/engineering/ai-engineering/phase-07/tasks/t7-final-review.md`
- Verdict: **request changes**. No blocker, 3 major, 5 minor, 4 nits. The engines, the store and the API are sound. All three majors are small fixes that fit the one planned fix round.

**Two things to know first**

- **The base.** The spec says `git diff main...04a6179`, but local `main` is `8709b0d` (the Phase 03 merge), so that diff also holds Phases 04 to 06. I reviewed `origin/main...04a6179`; `origin/main` is `81bfa9b`, the base that the plan names.
- **Independence.** I opened no handoff report. However, the context copied into this session at its start held an excerpt of the T6 stage B handoff, including its open issues. The wording of the summed-pairs limit was among them, so I do not count that point (TB-52) as my own finding.

I ran no test. Statements about behaviour come from reading the code; arithmetic and unrun behaviour are marked as inferred.

## Findings

### R-1 A breached case can show an elapsed time equal to its limit (major)
- **Location:** `apps/web/src/lib/organization.ts:685` (`elapsedWords`), through `duration` in `apps/web/src/lib/format.ts:48-67`. Shown at `apps/web/src/components/organization/SlaCasesTable.tsx:71`.
- **Scenario:** `duration` rounds to whole minutes from 1 hour up, and to whole hours from 1 day up.
  - Limit 4 h, elapsed 4 h 20 s: the row reads "Breached" and "4 h of 4 h".
  - Limit 3 days, elapsed 3 d 29 min: "Breached" and "3 d of 3 d".
  - A met case of 3 h 59 min 40 s also reads "4 h of 4 h".
  - The committed fixture `sla-fixtures/limit-boundary` shows it: B1 (met), B2 (breached by 1 µs) and B4 (met) would all read "1 h of 1 h". For B2 the start and end cells do not help either, because `instant` cuts to seconds.
- **Why it matters:** "within" includes the limit (ADR-0049), so a reader takes "4 h of 4 h" as met. The figure contradicts the verdict beside it. Limits of several days are where it is most likely.
- **Also affected:** a limit of 5,430 s is written "1 h 31 min (5,430 seconds)". On the rule pages the seconds rescue it; in the Elapsed column they are missing.
- **Tests:** none covers it. The page tests assert only "5 h 16 min of 4 h", "2 h of 4 h" and "2 h of 1 h 30 min".
- **Rule:** ADR-0049, "What is evaluated"; AC-7 ("Every page shows the numbers of its lists").
- **What would settle it:** show enough precision whenever the rounded elapsed time and limit are equal, or do not agree with the verdict. Add a component test on the `limit-boundary` values. `interface.md` prescribes `duration` for this cell (section 5), so that line needs a "made exact" note.

### R-2 The rule reader builds text that grows with the square of the document (major)
- **Location:** `apps/api/src/pulse/modules/organization/engine/rule.py:254` (and 263), in `_first_repetition`.
- **Scenario:** for every item of every list, the full position text is built before anything is known to be wrong, and rule 3 runs before the shape check of rule 4. A body of `[` repeated d times, then n short items, then the closing brackets, builds n texts of about 2d characters at once. With B bytes the worst case is about B²/8 (inferred by arithmetic, not run):
  - at the default of 16,384 bytes: about 34 MB for one request;
  - at the permitted ceiling of 262,144 bytes: about 8.6 GB. The `api` service has no memory limit in `compose.yaml`; only the worker has.
- **Rule:** ADR-0049: "Nothing is built from it that grows faster than its bytes." The threat model (B13, the row on a huge or deeply nested rule document) states the same sentence as an implemented control, and ADR-0050 relies on "nothing to build".
- **Tests:** `test_the_depth_of_a_document_has_no_limit_of_its_own` uses deep documents without breadth, so it cannot see this. The word search of the benchmark script found no nested document.
- **What would settle it:** carry a parent link and an index, and join the position once, for the one that is returned. Add a deep and wide case. No record changes. If it is not fixed, the sentence in the threat model has to change.

Apart from this, I found the reader correct against RFC 8259 and rules 1 to 11: token grammar, truncated input, trailing content, byte order mark, surrogates, numbers as written, document order, and no submitted value in a refusal.

### R-3 The page of one case lists handovers without the sentence on what a handover is (major)
- **Location:** `apps/web/src/app/organization/[id]/case/page.tsx:122-127`. `HANDOVER_SENTENCE` is rendered on two pages only: the analysis (`page.tsx:91`) and the handovers (`handovers/page.tsx:75`).
- **Scenario:** a reader opens a case and sees "record 3, Service Desk L1, to record 4, Network Ops". Nothing on the page says that this does not show work passed from one to the other. It is the page where the wording is closest to a transfer.
- **Rule:** `interface.md`, section 3: "Under it, and above every list of handovers, always". T5: "The sentences on handovers … are shown always". AC-15, which the gate table reports as passed.
- **Tests:** only the analysis page is asserted (`analysis.test.tsx:146`). Removing the sentence from the handovers page would also go unnoticed.
- **What would settle it:** render the sentence above the list, and assert it on the case page and on the handovers page.

### R-4 The notice of pseudonyms disappears when the list that carries it fails (minor)
- **Location:** `apps/web/src/components/organization/PagedRows.tsx:49-51`: the failure branch returns without `above`, which holds the notice.
- **Scenario:** on a pseudonymised deployment one request answers 503.
  - Analysis page: the resources list fails while the matrix and the pairs load. They show codes and no notice, because neither carries its own.
  - One resource, and the handovers page: the heading holds a code and the notice is gone.
- **Rule:** ADR-0048, "Every page that shows a resource reads it and … says"; the matching row in B13.
- **What would settle it:** place the notice outside the part that can fail, with a test of a failed list in the pseudonymised mode.

### R-5 The handovers page states handovers of a case that the result does not have (minor)
- **Location:** `apps/web/src/app/organization/[id]/handovers/page.tsx:64-66`.
- **Scenario:** `/organization/<id>/handovers?case=nothing` shows the heading "Handovers of case nothing" and "No handovers". That reads as a real case without a handover, and it repeats the submitted value. The page of one case answers the same input with "This result has no such case".
- **Rule:** `interface.md`, sections 2 and 3.
- **What would settle it:** look the case up first, as is already done for a resource.

### R-6 Most links inside the sentences are tested by nothing (minor)
- **Location:** `apps/web/src/lib/organization.ts`: `countedParts`, `returnsParts`, `resourceFacts`, `verdictParts`, `changedParts`, `complianceParts`.
- **Scenario:** swap `applies: "yes"` and `applies: "no"` in `verdictParts`. Unit tests compare text only; addresses are asserted for `neighbouringParts` alone. The end-to-end specs open addresses written by hand, or the links of the tables and of "Cases by verdict". One link of `resourceFacts` ("4 handovers") is followed. No gate would fail.
- **Also never opened in a browser:** the lists for `applies=not_recorded` and for changed values.
- **Current state:** I read every address in these functions against the data model, section 4. **All are right today.** The gap is in the evidence for AC-7 "on the pages".
- **What would settle it:** assert the addresses of each function, as is done for `neighbouringParts`.

### R-7 The component test of a verdict's cases accepts the wrong rows (minor)
- **Location:** `apps/web/src/components/organization/sla.test.tsx:120-129`.
- **Scenario:** the test opens `verdict=met`, asserts "Cases with the verdict: Met", then asserts the row INC-000028 with "5 h 16 min of 4 h". That case is **breached** in the recorded answer. The mock answers every request with the same list, and no component test checks that the table sends its narrowing. The end-to-end spec does catch a lost narrowing by row counts.
- **What would settle it:** assert the requested path, and use rows that fit the narrowing.

### R-8 A failed read of the case page writes the case ID to the web server's log (minor)
- **Location:** `apps/web/src/app/organization/[id]/case/page.tsx:79-81`, with `apps/web/src/lib/api.ts:137` and `:142`.
- **Scenario:** the API answers 503 or cannot be reached. `apiGet` logs its whole path, now with `?case_id=…`.
- **Rule:** tasks README, rule 7 (no case ID in a log line). The B13 row on case IDs in addresses speaks of the API's access log, the browser history and a proxy, not of this log.
- **Context:** the pattern is older; the conformance case page of Phase 06 does the same. This phase adds a second place.
- **What would settle it:** log the path without its query, or name it in B13 and the backlog.

### Nits
- **R-9** `apps/web/src/lib/organization.ts:434-436`: for one event the sentence reads "1 of its events is not a completed activity and take no part".
- **R-10** `apps/api/src/pulse/modules/organization/service.py:405-408`: a deletion that meets a held lock answers 409 with "named by 0 results and 0 jobs" when nothing committed names the rule. The refusal is right; the text gives no reason.
- **R-11** `apps/web/src/lib/organization.ts:604` (`CHANGED_CELL`): the cell says "The value changes after the start" also for a list or an object, which Pulse does not compare. The evaluation page adds that qualification; the cell does not.
- **R-12** `apps/web/src/components/organization/changed-answers.test.tsx:111` and `:176`: two changed answers contradict themselves (0 resources with 396 attributed steps; 0 decided cases with 3 met). They prove the branch, not what the page says in that state.

**Known, not a new finding:** TB-52, the text of the summed-pairs limit. It should perhaps weigh a little more than its row says, because the sentence can be false and not only unclear. In `test_the_job_bounds_the_pairs_summed_over_the_cases` the log has exactly one pair, and the job says it "has more pairs of resources than the limit of 100".

## Checked and found sound

**ADR-0047, rule by rule**

| Rule | Code | Pinned by |
| --- | --- | --- |
| Steps; a missing resource counted | `engine/events.py:32`, `engine/network.py:375-422` | fixtures `lifecycle`, `missing-resource` |
| Recorded places, four classes, two bounds | `network.py:384-416`, `167-175` | `test_the_classes_of_neighbouring_pairs`, fixture `one-instant`, the reference over every order |
| Records of a handover | `network.py:419-420` | `test_a_handover_names_the_nearest_records_of_its_two_instants` |
| Returns and possible returns | `network.py:281-321` | `test_the_returns_of_a_case` (13 cases), the reference |
| Numbering with its one tie | `network.py:262-278` | fixture `numbering` |
| Working together, workload | `network.py:324-369`, `502-529` | fixtures `common-cases`, `tiny` |

**ADR-0049, rule by rule**

| Rule | Code | Pinned by |
| --- | --- | --- |
| Rules 1 to 11, their order and answers | `engine/rule.py` | 30 refused and 10 accepted fixtures, `test_the_first_rule_that_fails_answers` |
| Applicability and its details | `engine/sla.py:204-225`, `289-294` | fixtures `applicability`, `conditions`, `typed-*` |
| The walk, and an end at the start's instant | `sla.py:258-298` | fixtures `limit-boundary`, `no-end`, `end-at-start-instant` |
| Changes, a later list or object included | `sla.py:228-239` | fixtures `changes`, `changes-unmarked`, `typed-other` (V8, V9) |
| The four groups and the range | `sla.py:98-120`, `schemas.py:635-742` | fixture totals, the check `outcomes`, the reconciliation |

**Totals and lists.** Every total is recomputed in `invariants.py`, and each invariant has a corruption test. Totals are counted again in SQL and reconciled through the API with the independent reference.

**Store, job and migration.** Columns, checks, indexes and the restricting foreign key match the data model, and the migration matches the models. Publication, locks and the deletion of a rule are as recorded. The generated contract holds additions only (0 deleted lines with the histogram diff).

**T4's five readings.** All are consistent with the approved text. I would accept them as they are:
- `count` with `first_resources`;
- a boolean narrowing that accepts `false`;
- 422 for a detail that does not belong to the verdict;
- no row for an unknown number in the resources list, and 422 elsewhere;
- a failure text with its limit (its wording is TB-52).

**The owner's guardrails of session B**

| Guardrail | Result |
| --- | --- |
| Workload is not merit | **Kept.** The sentence stands under the resources table, the matrix and the pairs, and on one resource. The order is stated; there is no rank and no highlight |
| A return is not rework | **Kept** on every page that counts or names one |
| No handover figure without its uncertainty | **Kept:** bounds, "at least" on the dataset line, and least numbers on all five pages. R-3 is another sentence |
| No SLA figure without its uncertainty | **Kept** in the totals and the compliance statements. R-1 weakens the figure of a single case |
| Unknown applicability is outside every denominator | **Kept** in the engine, the database check, the API and the pages, with a sentence of its own |

**Sentences of the pages.** I found none that states a cause, a transfer or a judgement; R-3 is a missing sentence, not a wrong one.

**Tests on changed recorded answers.** They keep the agreed terms: one helper, one file, typed against the contract, with the state named. R-12 is the one reservation.

## Not checked
- No test, gate or `make` target was run. The gate results are taken from the spec and the gate table.
- Whether the memory in R-2 is reached in practice: arithmetic only.
- Layout and accessibility in a browser; the pseudonymised end-to-end run; all measured figures (second sitting).
- `scripts/benchmark_organization.py` was only searched, not reviewed. The internals of `organization_reference.py` were not read, only how it is used.
- The key, log capture and leaks of names belong to session A. I touched them only where a page or a statement led there.

## `git status --short`
Empty output: the tree is clean.
