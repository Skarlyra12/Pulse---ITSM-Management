# Phase 04.1: Hardening, acceptance report (for G2 and the architectural review, G3)

- Branch `phase-04.1/hardening`, phase base `f31b7d3` (`main` after the review 04 records).
  First written on `e0f4ec4` (G2 report on `15f5237`); updated after the owner's conditional
  G2 decision (2026-12-21) on `0f5b374`. The update's own commit follows it.
- Written by the Architect (T10, T10b) from the coordinator's evidence folder
  ([reviews](evidence/reviews.md), [orchestration](evidence/orchestration.md),
  [gate table](evidence/gate-table.md)), the [G1 decision](g1-decision.md) (section "G2:
  conditional go"), the git history and the code. No test suite and no `make` target was run
  for this report.
- **Each gate result names its commit.** The gates on the final commit cannot be recorded in
  it; they are in the pull request description. Both T9 reviews are in
  [evidence/reviews.md](evidence/reviews.md). The owner accepted the G2 evidence and,
  at G3, the phase on 2026-12-21. The [closure report](closure-report.md) has the merge, the
  risks and the compatibility limits.

## 1. Outcome

**The two decisions of this report are made** (owner, conditional go at G2, 2026-12-21). The
owner then accepted the revised G2 evidence the same day. The owner pushes and merges:

1. **ADR-0038 determinism (finding R-2): option C.** When lifecycle pairing depends on an
   unrecorded same-instant event order, the case status stays `undetermined`, whatever the
   input order. Done: ADR-0038 amended (`4b3983d`, T1b); fixture, independent reference and
   tests, then the engine (`852b0bb`, `3a2f992`) and a direct check of the removed starts
   with its mutants (`082c141`, T2b). The version stays 1.1.0 and ADR-0029 is not redesigned.
   **GX-1's determinism requirement is now met under both resource policies** for case
   status. This is the only output made independent of the order; what still follows the
   source order is in section 6.1.
2. **TB-08: the web-only correction is accepted as partial delivery.** The waiting cell gives
   the time of the earlier completion, not its activity or resource. The activity stays in
   TB-21, the API contract is not changed, and this report and the backlog state the
   limitation.

**Additional compatibility check, done (T7b):** a result computed by the real 1.0.0 code, on
synthetic data in an isolated test database, is served by 1.1.0 with the response bodies the
1.0.0 API gave (compared as parsed JSON), without being changed or recomputed (`f1ee165`, `3f485c6`, `0f0515d`).

The second T9 review approves the change with findings, all of them fixed except the stale
codebase map ([evidence/reviews.md](evidence/reviews.md)). The first T9 verdict ("approve with
findings" on `a817e96`) predates option C.

## 2. Scope delivered against the G0 brief

| Item | Class | Delivered | Evidence |
| --- | --- | --- | --- |
| TB-02 tie at the last instant | Must | Yes; R-2 closed by option C | ADR-0038 (accepted at G3; amended 2026-12-21); engine 1.1.0; fixtures `tie-at-end` and `tie-order` |
| TB-03 echoed activity names | Must | Yes | 422 with `unknown_activity_count`; no submitted name in the body |
| TB-05 drill-down timeout | Should | Yes | 503 `provenance-timeout` under a held lock |
| TB-07 forged cursor | Should | Yes, for analytics and discovery | Reproduced first (10 failures), then refused with 400; the event and rejection lists are TB-18 |
| TB-08 waiting source | Should | **Partly; accepted as partial delivery (owner, 2026-12-21)** | The time of the earlier completion, traced to its event; not the activity or resource (TB-21) |
| TB-10 failed loads | Should | Yes | Own message per failed list; submission disabled; engine version shown |

**Dropped or kept out, as the owner decided at G1:** TB-09 and every other backlog item stay
in the [technical backlog](../../technical-backlog.md). No Phase 05 work, new dependency,
migration or contract change (EC-5, below). No Codex and no paid API.

## 3. Exit criteria

| # | Criterion | Evidence | Status |
| --- | --- | --- | --- |
| EC-1 | TB-02 corrected as ADR-0038 states | `tie-at-end` fixture written by hand first; 5 failures on the base (`178f276`), pass after `8c59849`; the pipeline test reads every case's status against `expected.json` under both policies (`0c71e00`); property test against an independent reference (standard library only, own pairing, T9 check 4); seven earlier fixtures unchanged and no status change on any committed dataset (T9 check 6). For option C: `tie-order` fixture (E11 to E17) and reference first (`852b0bb`, 7 failures on the old engine), engine `3a2f992`; an exhaustive test over 1,990 combinations in 34,710 orders under each policy, where every order gives the one status the reference gives; on the 19 committed datasets only 4 statuses change, all in `tie-order` under `disambiguate` ([gate table](evidence/gate-table.md), "T2b") | Met for E1 to E17 under both policies; the second T9 review approves it |
| EC-2 | Result identity follows ADR-0030 | `ALGORITHM_VERSION` 1.1.0; cache key differs by version. The earlier caveat (a 1.0.0 result re-keyed from a 1.1.0 run) is **replaced by real evidence**: the 1.0.0 code at `f31b7d3` computed two results on `tie-at-end` (14 tables, 245 recorded responses); `test_a_result_computed_by_the_1_0_0_code_is_served_as_stored_and_never_recomputed` (`f1ee165`) inserts them and the 1.1.0 code serves all 245 responses equal to the recorded bodies, with no field normalised, and a new request for the same policy gives a 1.1.0 result beside it. The immutability trigger refused an edit (mutant). Fixture in `apps/api/tests/fixtures/analytics-1.0.0/`; [gate table](evidence/gate-table.md), "Compatibility with a result the real 1.0.0 code computed" | Met |
| EC-3 | TB-03 corrected | `7150dc6` fails on the old code (1 failed, 389 passed, with a 4,096-character name); passes after `6ff33ba`; mutant caught | Met |
| EC-4 | Each should item has a failing test and a caught mutant | TB-05: `b1bba96`, 10 failures before the fix; TB-07 four mutants; TB-08 and TB-10 web tests and four web mutants; 12 mutants for the original items, five more for option C (one of them for S-3) and two for the 1.0.0 compatibility, all caught (section 7) | Met; TB-08 partly, accepted as partial delivery (R-1) |
| EC-5 | Nothing outside the plan changed | `git diff --stat f31b7d3..HEAD` over contracts, migrations, `uv.lock`, `package-lock.json` and notices is empty (re-run for this report); one Alembic head `aea8ee9ab06e` (derived by reading, T7) | Met |
| EC-6 | Decision records amended | ADR-0038 indexed (`594ccf0`); amended for option C (`4b3983d`), which also settles R-5 and R-6, with two wording corrections after the second T9 review (T10b); threat-model rows for TB-03, TB-05 and TB-07 (`d6a36ee`), corrected after the audit (`211ac12`); T8 passes on `211ac12` | Met; ADR-0038 accepted at G3 |
| EC-7 | Delivery gates green on the exact delivered commit | `make check` and the secret scans pass on the delivered commit `a3dc753`; the build, the end-to-end suite and the mutants pass on `beafa96` (section 7), after which only `.gitleaksignore` and documents changed | Met |
| EC-8 | Independent review and security audit done, findings triaged | Sections 5 and 8; both T9 reviews and the final check of the fixes, with their triage, in [evidence/reviews.md](evidence/reviews.md) | Met: T8 pass; T9 approve with findings, all fixed except the stale codebase map (F-1), which the owner schedules before Phase 05 |
| EC-9 | Accepted | Merged as pull request #13 (`4b3b55c`) and accepted by the owner at G3, 2026-12-21 | Met |

## 4. Commit graph and integration order

Merge order on the phase branch (each merge commit's second parent is the task's branch):

| Order | Merge | Task commits | What |
| --- | --- | --- | --- |
| 0 | `b935834` | | The owner's G1 decision and the plan's adaptations |
| 1 | `198c70e` T1 | `594ccf0` | ADR-0038 (Proposed) and its index line |
| 2 | `3cb720b` T4 | `3c3d0fe`, `9ad1adc` | TB-08, TB-10, engine version |
| 3 | `491928c` T3 | `7150dc6`, `6ff33ba`, `bc609b2`, `3421fb8` | TB-03 |
| 4 | `6cb4f2a` T5 | `339d848`, `b1bba96`, `910631d`, `e731c22`, `20cf8ea` | TB-07, TB-05 |
| 5 | `9a25a79` T2 | `178f276`, `8c59849` (after `28660cf`, `d68ab88`: GX-1 records) | TB-02, 1.1.0 |
| 6 | `8b291d8` T6 | `d6a36ee` | Threat-model rows |
| 7 | `a33501a` T7 | `0c71e00`, `e2f9eb6`, `079e1ff` | QA tests, gate table, mutation script |
| 8 | `a817e96` T4b | `74b741c`, `f7e4526` | Fix round: R-1, R-4, axe overflow |
| 9 | `c44b75b` T6b | `211ac12` | Fix round: M2, R-3, m4 |
| 10 | `e0f4ec4` | (direct) | The reviews, their triage and the corrected gate table |
| 11 | `d89fc0e` | (direct) | The owner's conditional G2 decision (option C, TB-08 partial, real 1.0.0 compatibility) |
| 12 | `220991f` T1b | `4b3983d` | ADR-0038 amended for option C |
| 13 | `2ec632e` T2b | `852b0bb`, `3a2f992`, `082c141`, `1a60f14` | Fixture `tie-order`, reference and tests; engine; direct check and mutants; gate-table section |
| 14 | `0f5b374` T7b | `f1ee165`, `3f485c6`, `0f0515d`, `7b9eec3` | Compatibility test with results the real 1.0.0 code computed, fixture, gate-table section |
| 15 | `35c072c` T10b | `cb38615` | This report, the backlog and the ADR-0038 wording (S-1, S-2) |
| 16 | `09b6603` T7c | `a09f41b`, `26dd1d2` (after `b22162c`: the review records) | Unreliable echo test fixed, two end activities covered (S-3), fixture note (S-4) |

The plan's integration order was T1, T3, T2, T4, T5, T7, T6. The actual order was T1, T4, T3,
T5, T2, T6, T7: T4 finished before T3's fix round, and T2 waited for GX-1. T3, T5 and T7 edit
the same test file (T3 and T5 also the same service file), but each started after the
earlier one was merged, so no merge needed conflict resolution. Nothing was pushed.

## 5. Findings and triage

Source: [evidence/reviews.md](evidence/reviews.md). Both reviewers ran on `a33501a`, read
only, from the specs, records, code and diff; the coordinator checked R-1, M1, M2 and m3 in
the code before acting on them.

| ID | Severity | Finding | Triage | Commit or owner |
| --- | --- | --- | --- | --- |
| R-1 (T9) | Blocker | The waiting cell named the row's own activity as the earlier execution; the API never fills `previous_completion.activity` or `.resource`, and the Vitest mock used a shape the API never sends | **Fixed** (web only); the missing activity is **accepted as partial delivery** (owner, 2026-12-21) | `74b741c`, `f7e4526`. The API fields stay TB-21; the contract is not changed |
| R-2 (T9, first seen by T2) | Major | ADR-0038 says the status never depends on source order; under `disambiguate` it can, when one instant holds completes of one activity by different resources (ADR-0029 keeps source order within a kind) | **Closed: option C** (owner, 2026-12-21) | `4b3983d` (ADR), `852b0bb`, `3a2f992`, `082c141`; what still follows the source order: section 6.1, TB-17 |
| M1 (T8) | Major | Event list and rejections list convert the cursor sequence with `int()` without an `Integer` bound: generic 500 possible. Not reproduced | **Deferred**: predates the phase; TB-07 was approved for analytics and discovery only; stated as a residual in the threat model | TB-18, owner at G3 |
| M2 (T8) | Major (documentation) | The forged-cursor row claimed the check for every list | **Fixed** | `211ac12` |
| m3 (T8) | Minor | `decode_cursor` does not catch the `RecursionError` of a deeply nested cursor | **Deferred** with M1 | TB-18 |
| m4 (T8) | Minor | A validation error's location repeats an unknown body member's name | Stated in the threat model (`211ac12`); **deferred** | TB-19 |
| R-3 (T9) | Minor | The forged-cursor row named no test for the negative longest-first cursor | **Fixed** | `211ac12` |
| R-4 (T9) | Minor | `timeout_ms` defaulted to `None`, so a caller could omit it silently | **Fixed**: required keyword; the offline benchmark passes `None` on purpose | `f7e4526` |
| R-5 (T9) | Nit | ADR-0038 says the seven fixtures give "byte-identical results"; version and configuration differ, observations and aggregates are identical | **Closed**: the amended text says identical observations and aggregates, and that the results are not byte-identical | `4b3983d` |
| R-6 (T9) | Nit | ADR-0038 could say `last_event` stays ADR-0028's canonical last event (example E2) | **Closed**: ADR-0038 says so, under what still follows the source order | `4b3983d`; wording completed in T10b |
| R-7 (T9) | Nit | T4 committed its tests after its fix; a mock used `algorithm: "analytics"`; T5's two items share one test commit | Mock **fixed** (`74b741c`); commit order **recorded, not rewritten** (history is not rewritten, rule 3) | |
| n5 (T8) | Note | A 404 detail contains a stored activity name (not request input), on a branch marked impossible | **Rejected: no action**. The name is stored data, not input, and the branch is unreachable | Reason reported to the owner |
| R-8 (T9) | Minor | The T7 gate table repeated statements the reviews disproved and lacked the fix round's gates | **Fixed** by the coordinator | `e0f4ec4` |
| R-9 (T9) | Nit | The docstring of `_bounded` says offline callers may omit the timeout | **Deferred**: folded into TB-16, fix with the next change to that file | TB-16 |
| R-10 (T9) | Nit | The waiting note can put a date and its time on two lines | **Rejected**: an unbreakable timestamp would bring the overflow back | Reason reported to the owner |
| E2E (coordinator) | Major | axe `scrollable-region-focusable` at 1440 px: TB-08's text widened the executions table | **Fixed**; `make e2e` 33 of 33 on `a817e96` | `f7e4526`. Older and wider problem: TB-20 |

**Why `make e2e` first failed on `a33501a`.** TB-08 (T4, merged 2026-12-18) added a line of
text to every waiting cell, which widened the executions table past its container at 1440 px.
The table then scrolled, and axe's `scrollable-region-focusable` rule flags a scrollable
region the keyboard cannot reach. The result was 30 passed, 1 failed, 2 not run. The suite
first ran on 2026-12-21, three days after the change, because it needs the full stack and
the owner's approval. The fix put the source on its own wrapping line under the value
(`f7e4526`); `make e2e` then passed 33 of 33 on `a817e96`.

**Rejections reported to the owner:** n5 and R-10, with the reasons above. No finding was
rejected as wrong; both were accepted as observations that need no change.

**One fix round** was run for each owning role (T4b for the engineer, T6b for the architect)
and the same reviewers re-checked. The blocker (R-1) was resolved in that round.

## 6. Decisions taken by the owner at G2 (2026-12-21)

### 6.1 ADR-0038 determinism (R-2): option C, implemented

- **The conflict, as it was.** ADR-0038 and the owner's GX-1 approval said the status never
  depends on the order in which same-instant events were written. ADR-0029 keeps the source
  order of completes within an instant, so under `disambiguate` a start by R1 with completes
  by R2 and R1 at the same last instant was `complete` or `undetermined` depending on which
  complete was written first. ADR-0028 defines `undetermined` as the case where "the outcome
  depends on an order the log did not record".
- **The decision.** Option A (document the exception) and option B (change ADR-0029's
  pairing) were not chosen. Option C: a start leaves the last-event candidates only when
  **every** order of the events of that instant pairs it with a complete there; otherwise it
  stays a candidate and the case is `undetermined`. Valid, unambiguous pairing behaves as
  before; version 1.1.0 is kept (never released); ADR-0029 is not redesigned.
- **What was done.** ADR-0038 amended (`4b3983d`). A `tie-order` fixture (E11 to E17), the
  independent reference and the tests were written first and failed on the old engine (7
  failures, `852b0bb`); the engine was changed (`3a2f992`); a direct check of the removed
  starts and four mutants followed (`082c141`, one mutant first survived). An exhaustive test
  covers 1,990 combinations in 34,710 orders under each policy. The coordinator also compared
  the closed form with brute force over 15,750 combinations, no mismatch.
- **The plain statement.** The GX-1 determinism requirement is now met under both policies
  **for case status**. The status depends on the events at the last instant (activities,
  lifecycles, and under `disambiguate` resources), the executions open before that instant and
  any suspend or resume of the activity in the case.
- **What still follows the source order**, as ADR-0038 says and unchanged from 1.0.0
  (ADR-0018, ADR-0028, ADR-0029): which complete an execution pairs with, at any instant, and
  so the paired and ambiguous counts and the processing times (TB-17); waiting times, also of
  an execution whose pairing is certain, when another activity completes at the instant it
  starts; the displayed first and last event; transitions, their elapsed times and the
  rankings built on them. A case can be `undetermined` beside a paired execution in the
  executions table. Results of 1.0.0 stay as computed.
- **The next review.** T9 reviewed the result again and approves it with findings, all
  corrected except the stale codebase map ([evidence/reviews.md](evidence/reviews.md)).

### 6.2 TB-08: the web-only correction is accepted as partial delivery

- **The decision.** The cell shows the time of the earlier completion, traced to its event
  (`previous_event_id`, tested against the real response in `0c71e00`). It does not show that
  completion's activity or resource. The API contract is not changed in this phase and
  TB-21 keeps the missing part. The plan's premise ("the data is already in the contract")
  was wrong; this is recorded in section 9.
- **The limitation, stated for readers of the UI and the contract.** The contract describes
  `previous_completion.activity` as given "When it is not the row's own", so an empty value
  reads as the row's own activity while it means "not provided". The text is corrected when the
  fields are filled (TB-21).

## 7. QA gates and mutation results (T7)

The T7 gate table and its fix round are in [evidence/gate-table.md](evidence/gate-table.md).
Summary by commit (not the final gate table):

| Commit | Command | Result |
| --- | --- | --- |
| `e2f9eb6` | `python3 -I scripts/check_agent_config.py` | `Agent configuration: consistent.` |
| `e2f9eb6` | `make check` (alone) | passed: Ruff clean; import contracts 11 kept; mypy clean; web 158 passed; API 414 passed; contracts and notices clean |
| `e2f9eb6` | `make test`, `npm run build` | passed |
| `e2f9eb6` | `git diff --stat f31b7d3..HEAD` over frozen paths | empty |
| `a33501a` | `make e2e` (coordinator) | **failed**: 30 passed, 1 failed, 2 not run (axe, section 5) |
| `a817e96` | `make check` (coordinator) | passed: 414 API, 159 web, import contracts 11 kept |
| `a817e96` | `make e2e` (coordinator) | passed: 33 of 33, no axe violation |
| old code | `make test` on the test-only commits | `7150dc6`/`3421fb8`: 1 failed, 389 passed; `b1bba96`: 10 failed, 394 passed; `178f276`: 5 failed, 403 passed; `852b0bb` (option C): 7 failed, 429 passed |
| `3a2f992` | `make check` (T2b) | passed (exit 0): 436 API, 159 web, import contracts 11 kept |
| `082c141` plus the gate-table section | `make check` (T2b) | passed (exit 0): the same counts |
| `0f0515d` | `make check` (T7b) | passed (exit 0): 414 API (on its own base), 159 web, contracts and notices unchanged |
| `0f5b374` (T2b and T7b merged) | `make check` (coordinator) | **failed**: 1 failed, 435 passed. The test `test_a_negative_longest_first_cursor_is_refused[-1]` looked for "-1" in a response that holds a random result ID, and about one ID in eight contains it. The product was right; the test is fixed in `a09f41b` |
| `a09f41b`, twice | `make check` (T7c) | passed (exit 0) both times: 438 API, 159 web |
| `beafa96` | `make check` (coordinator) | passed (exit 0): 438 API, 159 web, import contracts 11 kept |
| `beafa96` | `npm run build`, `make e2e` (coordinator) | passed; 33 of 33, no axe violation |
| `beafa96` with mutants | seven API mutants in one `make test`, five web mutants by script (coordinator) | all caught, each by its own tests; every file restored |
| `f31b7d3` with the exporter | `make test` (T7b) | 391 passed: the real 1.0.0 suite that generated the results |

Not run by T7: `alembic heads` (derived by reading), and `make e2e` (the coordinator's). T2b
did not run `npm run build` or `make e2e` (no web change). The
coordinator ran both on the merged head (`beafa96`, above).

**Secret scan.** gitleaks reports six `generic-api-key` findings in
`apps/api/tests/fixtures/analytics-1.0.0/rows.json`. All six are `cache_key` values: SHA-256
content hashes that the coordinator recomputed from the recorded data (6 of 6); they are not
credentials. The owner authorized exceptions for exactly these six on 2026-12-21:
`.gitleaksignore` (`4c66973`) lists their fingerprints (commit, file, rule and line) with the
reason and the synthetic origin of each. No rule changed, and there is no wildcard, directory
or general `cache_key` exception.

- **Checked:** the CI command, run from outside the repository, reports nothing. In a scratch
  repository with the same exceptions, the same file in another commit still gives six
  findings, and a new random key is reported.
- **Limits:** a scan of the files without their history (`gitleaks dir`) has no commit to
  match and still lists the six; CI scans the history. In the coordinator's sandbox that file
  scan also cannot unpack five files, `.claude/agents/*.md`. This phase did not change them,
  and the history scan covers them.

**Mutants.** Twelve for the original items, all caught: TB-02 (paired same-instant starts as candidates again),
TB-03 (names sorted into the detail), TB-05 (timeout replaced by `SELECT 1`), TB-07 (four:
analytics `_int_key`, discovery `_rank`, the 64-bit check and the negative longest-first
cursor), TB-08 (the cell dropped), TB-10 (three: failed list shown as empty, submit not
disabled, engine version dropped) and R-1 (the row's activity as a fallback again). The API
mutants ran by hand, one edit and one `make test`; the web mutants ran through
[mutation_check.py](evidence/mutation_check.py). The script runs `uv` directly, so run it
outside the sandbox or with `--web-only`.

**Mutants added after the G2 decision.** Four for R-2 (T2b, in `mutation_check.py`): the
written order decides again; a complete without a resource ignored among several starts (one
of the two variants first **survived**, 436 tests passed on `852b0bb`'s tests, and was caught
after the exhaustive test checked the removed starts directly); a complete without a resource
not counted at the instant; and over-conservative handling of every start beside two
completes or more. All four are caught. Two for the 1.0.0 compatibility (T7b): the result
route serving the model's newest result, and an edit of a stored case status; both caught
(the second by the immutability trigger). The survivor shows that one condition of ADR-0038's
equivalent form never decides a status (with fewer completes left than starts, one start stays
open anyway); it is implemented and tested as written.

One more came with the second T9 review (S-3, T7c): the settled starts grouped without the
activity. It is caught.

## 8. Verdicts

| Reviewer | On `a33501a` | After the fix rounds |
| --- | --- | --- |
| T8 security auditor (Sonnet) | Conditional pass: no critical or high finding | **Pass** on `211ac12` (code at `a817e96`): M2, m4, R-3 resolved; agrees with deferring M1 and m3 to TB-18, provided TB-18 is in the backlog (it is) and the threat-model row keeps saying "not reproduced" |
| T9 independent reviewer (Opus, high) | Request changes | **Approve with findings** on `a817e96`: R-1 and R-4 resolved; its condition, a passing `make e2e` on that commit, is met. R-2 was **not covered** by this verdict; option C came after it |

**The second T9 review**, of option C and the compatibility proof, approves with findings
([evidence/reviews.md](evidence/reviews.md)). They are corrected: the ADR-0038 wording (S-1, S-2) by T10b, the test
with two end activities and the fixture note (S-3, S-4) by T7c.

**GX-1 mandatory verifications, as T9 judged them on `a33501a`, with the fixes re-checked on
`a817e96`:** 1 E1 to E7 under both policies, holds;
2 determinism under shuffled order, **partly** (holds under `ignore`, not for the R-2 class
under `disambiguate`); 3 ambiguous and unmatched starts remain candidates, holds; 4
independent reference, holds; 5 versioned identity and stored 1.0.0 results, holds; 6
eligibility changes explained and unrelated analytics unchanged, holds; 7 `timeout_ms` and
every API path under the timeout, holds (the three handlers pass `provenance_timeout_ms`); 8
threat-model rows true of the code, holds after the fixes. The regression-first requirement
was shown by the coordinator on the test-only commits (section 7). Item 2 was "partly" at that
time; option C is the correction, and its re-check is the second T9 review.

## 9. Routes and how the framework worked

**Owner's decisions.** G0 and G1 approved in writing on 2026-12-18 (scope: TB-02 and TB-03,
plus TB-05, TB-07, TB-08, TB-10; no Codex, no paid API, retrieval and embeddings off;
`ALGORITHM_VERSION` 1.1.0; Opus at high effort for T2 and T9, Sonnet at medium elsewhere).
GX-1 approved ADR-0038 as proposed on 2026-12-20, with the mandatory verification table in
[g1-decision.md](g1-decision.md). The owner restarted Docker once (2026-12-20). G2 (2026-12-21):
conditional go, with option C for R-2, the web-only TB-08 as
partial delivery, and the compatibility proof with a result the real 1.0.0 code computed. The
framework, the permissions, Codex, retrieval and paid APIs are unchanged.

**What the agents did.** Orca Run `run_dbab6ba98de7`. The workers and routes are in
[evidence/orchestration.md](evidence/orchestration.md): T1, T1b, T6, T6b, T10 and T10b architect;
T2, T2b, T3, T4, T4b, T5 engineer; T7, T7b and T7c QA engineer; T8 and T9 as guarded read-only subagents; T11 and
the stack gates by the coordinator. T3 needed one fix round on its own test (the first
failing run failed for the wrong reason: a 5,000-character name was refused earlier).

**Adaptations of the plan** (in the G1 decision): no Orca gate for G1 (recorded from the
owner's written decision); T8 and T9 as subagents, not Orca workers; `make up` and
`make e2e` run by the coordinator; T11 run by the coordinator.

**Where the framework fell short** (from the coordinator's record):

- **GX-1 could not be entered in Orca by the owner.** `gate-resolve` works only from the
  Run's own coordinator chat. The owner authorized a one-time exception, recorded in
  `g1-decision.md`. A framework decision is needed for future gates (not addressed here).
- **The plan's premise for TB-08 was wrong.** The field exists but the API never fills it.
  T4, its tests and T7 used a mock the API does not produce; the independent review found it.
  Future specs should require a test against the real response for any displayed field.
- **The end-to-end suite ran late**: three days after the UI change. It should run when a UI
  task merges.
- **A shared test queue.** Two API test sessions at once stall each other (Redis database
  15); one overlap cost about 30 minutes and one worker run.
- **Sandbox and `uv`**: `make lint`, `make typecheck` and any chained `make` command fail in
  a worker's sandbox; only `make check` and `make test` alone work (AER-23).
- **Stale local `main`** (it still points at PR #8): the reviewers were given `f31b7d3`.
- **Not reproduced live:** the sandbox blocks connections to the local API, so M1 and m3 are
  read from the code only.
- **Leftovers:** five `pulse_test_*` databases in the shared PostgreSQL; the workers'
  worktrees and branches, kept for the owner.
- Two worker permission prompts (a python heredoc) reached the owner or the coordinator.

No Codex, paid API, retrieval or embeddings were used. Nothing was pushed, merged or opened
as a pull request.

## 10. Open risks and backlog items carried forward

| Risk or item | Where |
| --- | --- |
| Outputs other than the case status still follow the source order (pairing, processing and waiting times, displayed first and last event, transitions and rankings); a case can be `undetermined` beside a paired execution | Section 6.1; ADR-0038; TB-17 (Minor) |
| TB-08 accepted as partial delivery: the cell has no activity or resource; the contract text "When it is not the row's own" reads an empty value as the row's own activity | Section 6.2; TB-21 |
| Six exceptions in `.gitleaksignore`, by exact fingerprint. They name commit `f1ee165`, so a squash or a rebase would bring the six findings back | Section 7; merge with a merge commit, which the `main` ruleset requires |
| `docs/CODEBASE_MAP.md` is stale: 25 code files changed since it was made, and it does not name `settled_starts` | T9 finding F-1; the owner has scheduled the refresh before Phase 05 |
| Event and rejection list cursors can end in a 500; nested cursor `RecursionError` (not reproduced) | TB-18 |
| Validation error location repeats an unknown member name | TB-19 |
| Tables that scroll sideways are not keyboard-reachable; about 20 px spare at 1440 px | TB-20 |
| Compatibility with 1.0.0 results | Proven with results the real 1.0.0 code computed on synthetic data (T7b); no existing user database was modified, so a database written by an actual deployment is not covered |
| All reviews were Claude (Codex deferred) | Mitigated by spec-and-diff-only reviewers and mutants; the owner's G3 review |
| Case status depends on the resource policy (E5) | ADR-0038 states it; the result shows its policy |
| Not corrected, still in the backlog | TB-01, TB-04, TB-06, TB-09, TB-11 to TB-16 (TB-16 now includes R-9) |
| Release blockers RB-6 (demo write protection) and RB-8 (rate limits) | Unchanged; RB-8 now also covers the analytics read endpoints |

New rows TB-17 to TB-21 are in the [technical backlog](../../technical-backlog.md), status
Open. Backlog statuses for TB-02, TB-03, TB-05, TB-07, TB-10 say "Corrected in Phase 04.1,
pending acceptance" with their commits, TB-08 says "Partly corrected, accepted as partial
delivery (owner, 2026-12-21)"; TB-17 is narrowed to Minor and TB-21 carries the contract
wording. At G3 the corrected entries moved to "Closed in Phase 04.1" in the backlog.

## 11. Decisions asked of the owner at G3

**Outcome (2026-12-21):** the owner accepted the phase and ADR-0038. Items 1, 3, 4 and 7 are
done. TB-17 to TB-21 stay open with the severities the reviews proposed (items 2 and 5), and item
6 is left for a later framework decision. The list is kept as it was asked.

Decided at G2 and not asked again: R-2 (option C, section 6.1), TB-08 (partial delivery,
section 6.2) and the secret-scan exceptions (section 7).

1. **ADR-0038's status.** Proposed today, with the amendment of 2026-12-21; the owner sets
   Accepted (or amends it) at G3.
2. **TB-21.** Whether the API fills `previous_completion.activity` and `.resource` in a later
   phase, or the fields leave the contract.
3. **The pointer from ADR-0028.** ADR-0028 still carries its known limitation for TB-02.
   After ADR-0038 is accepted, ADR-0028 gets a line that names ADR-0038 as amending its tie
   check, and the limitation text is updated.
4. **The roadmap entry.** "Phase 04.1: Hardening" is changed from Next to accepted, with
   the exit criteria's result, after G3; this report did not edit the roadmap.
5. **TB-17 to TB-21 and TB-16's addition:** confirm or change their severity and gate.
6. **The framework gap on gate resolution** (section 9) and the test-against-the-real-
   response rule: a later framework decision, not part of this phase.
7. **The delivery:** the push, the pull request and the merge, by the owner, with a merge
   commit (section 7, secret scan).
