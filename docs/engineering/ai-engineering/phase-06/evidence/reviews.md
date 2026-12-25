# Phase 06: the security audit and the review of the whole branch

Both reports are of 2026-12-25, on commit `f22b6ae9eb384f882287b24da8c31b593cd18fda` of
`phase-06/conformance-checking`, range `43b7359..f22b6ae`. Both reviewers were read-only and ran no suite.
The reports are filed as delivered, except that a path of the reviewer's machine is left out of the second.
What became of each finding is in the triage table of the closing task (T17).

At that commit the following had not run, and both reports say so: the benchmark, `make e2e`, and the two
migrations on the shared development database.

## Measurements by the coordinator after the reports

Run once or twice each on the development machine, on the reader as built
(`apps/api/src/pulse/modules/conformance/engine/model.py`, loaded by its path, default limits), with a working
script that is not committed. They are working measurements, not benchmark results.

| Finding | Document | Result |
| --- | --- | --- |
| S-3 | 400 optional A, 11 optional B, a repeat of a choice of 18, in parallel | Accepted: 843 blocks, 9,624 built states, 191,654 transitions, 1.65 s twice, 110 MiB. The audit's estimate of about 10 s is not confirmed; the document is the slowest accepted one measured so far but one |
| S-3, widened | 480 optional A, 9 optional B, a repeat of a choice of 18, in parallel | Accepted: 999 blocks, 9,620 built states, 191,418 transitions, 1.88 s, 113 MiB. Within the 2 s target on this machine, narrowly |
| R-4 | optional repeat of a choice of 20, then one of them, then twelve such choices | Accepted: 277 blocks, 8,193 built states, 163,860 transitions (the reviewer's hand counts exactly), 0.59 s, 83 MiB |
| R-3 | a sequence of 62 optional A and then B | Accepted: 126 blocks, 64 built states |
| R-3 | one repeat around that sequence | Refused: `too_many_states`, `exceeded` = `state_size`, limit 2,000. The reviewer's counterexample holds |

## T15: security audit

- Reviewer: security-auditor (read-only), Sonnet, medium effort
- Spec: [t15-security-audit.md](../tasks/t15-security-audit.md)
- **Verdict: approve with findings**

**Blockers for accepting the phase: none.** S-1 and S-2 are major. Under the template, delivery needs them fixed
or explicitly accepted by the owner.

All findings come from reading code. No suite or program was run. Each inference is marked.

### Ratings of the two "Accepted for local use" rows

| Row | Severity given (the backlog said Minor) | Local, single-user | Public demo |
| --- | --- | --- | --- |
| TB-38, deviation rows | Major | Not a blocker | Not a blocker while the demo is read-only, because visitors cannot request a check (ADR-0013 guard). It is a blocker wherever someone other than the operator can request one |
| TB-39, tracebacks | Major, pre-existing | Not a blocker | **Blocker**, mainly because of the database password (S-2). The demo's process data is synthetic |

### For the human (escalation)

S-2 indicates that the database password can reach the logs on an ordinary database outage. This contradicts
threat model B4, "Secrets in logs or configuration errors: Implemented". It is older than this phase and inferred
from library source, not reproduced. No secret was found in the diff.

### Findings

**S-1 Deviation rows multiply by cases, which no budget counts (major)**

- Location: `apps/api/src/pulse/modules/conformance/engine/result.py:339-346` charges the alignment budgets once
  per form; `result.py:434-439` then joins every case with its form's deviations; `engine/invariants.py:522-541`
  builds the same product again, plus a full join; `pipeline.py:301-305` holds the CSV buffer and a copy of it.
- Scenario (arithmetic on the code): the model is a sequence of 999 activities, about 20 to 30 KB. Rules 1 to 11
  accept it, with about 1,000 states. The log has 1,000,000 cases of one event each. The single-activity form has
  size about 1,000 x 2 = 2,000, far inside both alignment budgets, and its cost is about 999. The result is about
  **10^9 deviation rows**. On the architect's uncommitted figure (10^7 rows, 1.2 GiB), about 25,000 such cases
  already approach the worker's 3 GiB limit. Below that point the rows are stored permanently. Each changed model
  adds another full result, so the database volume can fill.
- What limits the damage: publication is one transaction, so nothing wrong or partial is stored. Attempts are
  bounded at 3. An OOM kill can also take down the other job sharing the worker container (inference).
- Rule: B12 says "only the event limit and the alignment budgets hold it". The alignment budgets do not bound the
  number of cases. The bound is cases x (steps + shortest run). TB-38's "can pass 10^7" understates it by two
  orders of magnitude.
- Suggestion: the row count (sum of cost x cases) is known inside `align_forms`, before any row is built. Spend a
  per-result deviation-row budget there, in budget order, giving "not listed, scope result". This changes ADR-0046
  and result identity, so it is an owner decision. At minimum, correct the B12 row and TB-38.

**S-2 Logged tracebacks carry credentials and values, and TB-39's fix is not enough (major, pre-existing)**

- Location: `apps/api/src/pulse/observability.py:41` uses `dict_tracebacks`; the installed structlog defaults to
  `SHOW_LOCALS = True` (`tracebacks.py:49,430`). `apps/api/src/pulse/database.py:36-43` does not set
  `hide_parameters`. `health.py:128` and `leasing.py:437,441` log with tracebacks.
- Scenario (inferred): PostgreSQL is down. A readiness probe or a job fails to connect. The traceback frames
  include SQLAlchemy's `connect` closure (`create.py:645`, local `cparams`) and psycopg's connection parameters.
  Both hold the password. Truncation at 80 characters per string and 10 items per container does not remove it.
- Why removing locals does not close it: the exception text itself is logged. SQLAlchemy errors include bound
  parameters. PostgreSQL `DETAIL` and `CONTEXT` lines can quote row data, for example during the `COPY` at
  publication.
- Also: `service.py:319-320` keeps the document out of the exception message, but `body` stays a local of
  `import_model`, so its first 80 bytes can be logged. The test at `test_conformance_models.py:414-432` uses
  `traceback.format_exception`, which shows no locals.
- Suggestion: set `show_locals=False`, set `hide_parameters=True` on both engines, strip driver detail from logged
  database errors, and test the JSON log. Add TB-39 to the release blockers.

**S-3 An accepted document can probably take much longer than the measured 0.4 to 0.7 s (minor, inferred, not
measured)**

- Location: `engine/model.py:534-576`. Each reading of a parallel expression iterates over all of its parts, twice
  or more.
- Scenario: the model is a parallel block of 400 copies of `optional A`, 11 copies of `optional B`, and one
  `repeat(choice of 18 activities)`. That is about 840 blocks, size about 450, about 9,600 built states and about
  190,000 transitions, so it is within every limit. At about 400 parts per reading, the estimate is on the order
  of 10 s of pure Python. The target is 2 s (`budgets.md`, section 5).
- Effect: the thread holds the GIL. Imports are not capped, there is no cache (the same document is read again
  every time), and the API container has no memory limit in `compose.yaml`. The worker pays the cost again for
  every check.
- Suggestion: add this document to the benchmark before confirming the amendment at G2. The amendment does fix
  the exponential family it describes.

**S-4 A long activity name that only the model has would break every check against it (minor, inferred from
PostgreSQL's btree limit)**

- Location: the unique index `(result_id, activity)`, `models.py:225-227`. Rule 6 allows 4,096 characters.
- Scenario: a model names an activity with about 900 or more random CJK characters, more than about 2.7 KB that
  does not compress. The import accepts it. Every check fails at `COPY` with `internal_error`. The database error,
  with the row's content, goes to the log (S-2).
- Why logs cannot trigger it: the event index refuses such names at ingestion. Model-only names bypass that. A
  repetitive name such as `aaaa...` compresses and passes, so a test using one would not catch this.
- Suggestion: cap activity names by bytes at import, or index a hash. Add a check test with an incompressible
  name.

**S-5 There is no Host validation, so DNS rebinding passes the Origin guard (minor, pre-existing, all modules)**

- Location: `apps/api/src/pulse/write_guard.py:44-45` and `apps/web/src/app/api/v1/[...path]/route.ts:39` compare
  `Origin` with the request's own `Host`. No `TrustedHost` or allowed-hosts setting was found.
- Scenario: a hostile page rebinds its own name to 127.0.0.1. It can then read results, including case IDs, and
  perform the three writes.
- Suggestion: an allow-list of hosts. Add the threat to B7.

**S-6 A case-list cursor the API issues can exceed the length it accepts (nit)**

- Location: `api.py:65` sets `max_length=8192`. `pagination.py:51` escapes non-ASCII characters.
- Scenario: a page ends on a case ID of more than about 1,000 non-ASCII characters. The next page is then refused
  with 422.

**Notes (not rated as defects)**

- Lock order: publication locks the job row, then the dataset. A dataset deletion locks the dataset, then cascades
  to the job row. That can deadlock (inferred). One side gets an error and nothing wrong is stored. The other
  pipelines use the same lock function.
- Lease: `forms`, `assemble`, `violations` and publication preparation do not renew it. This matters only at the
  sizes of S-1.
- CPU: the check and alignment budgets still allow one job to hold a worker slot for many minutes (not measured).
- Rendering: names with bidirectional or control characters are accepted, as ADR-0044's exact-name rule requires.
  React escapes them, but they can still visually mislead.

### B12 controls against the code

| # | Threat row | Verdict |
| --- | --- | --- |
| 1 | Huge or deeply nested document | True |
| 2 | States multiply | True |
| 3 | Very large built states (size limit) | True. The time cost stays open (S-3) |
| 4 | Import holds the API | True as stated (partly implemented) |
| 5 | Repetition that never ends | True |
| 6 | Two readers disagree | True |
| 7 | Large dataset or wide model exhausts a worker | Partly true. The mechanisms exist but do not prevent S-1 |
| 8 | Deviation rows | Partly true. "No budget" is right. The claim that the alignment budgets hold the number is not (S-1) |
| 9 | Many requests fill queue and disk | True, including the stated gaps |
| 10 | Lists scan or answer too much | True as stated (partly implemented) |
| 11 | Engine defect | True as to the invariants in code |
| 12 | Stored data altered | True |
| 13 | Stale or duplicated worker | True |
| 14 | Model deleted while named | True |
| 15 | Deviation read as more than the log supports | True for the wording in `lib/conformance.ts`. Page placement and the named web tests not checked |
| 16 | Forged cursor or uncombinable parameters | True (see S-6) |
| 17 | Echo in errors, job texts, Pulse's own log lines | True as scoped |
| 18 | Tracebacks: no control | True, but it understates the exposure (S-2) |
| 19 | Model says what a business does | True for local mode |
| 20 | Results outlive a deleted dataset | True |
| 21 | Demo writes refused | True |
| 22 | Another site makes a browser write | Partly true. A foreign `Origin` is refused, but rebinding is not (S-5) |

### Checked and found sound

- Refusals: the size check comes first. Nesting is counted before parsing, with a possessive (linear) regex.
  Duplicates, shape, `NaN`, byte order mark, number forms, NUL and surrogates, empty blocks and empty repetitions
  are handled. A JSON Pointer position holds only the format's own member names and array indexes.
- SQL and cursors: parameters are bound. `COPY` uses quoted identifiers. Cursor types and ranges are checked.
- Demo mode and body limit: the middleware covers all three writes before the body is read. The import's own body
  limit is wired in `main.py`.
- Races: the model lock modes prevent deletion racing a check request or a publication. Fencing and
  single-transaction publication hold.
- Frontend: server-side path segments are URL-encoded. No raw HTML sink was seen in the conformance files read;
  a search for one was refused by the read-only guard.
- Settings: the `compose.yaml` and `.env.example` values match the defaults in `config.py`.
- Dependencies and CI: no change to lock files, package manifests, notices, `.github`, `infrastructure` or
  `Makefile`. `pyproject.toml` only adds import contracts.
- Secrets: `gitleaks` is not installed for the auditor. The phase commits were searched with `git log -G` for
  key, token, private-key, assigned-literal and credential-URL patterns, and no secret was found. The
  `.gitleaksignore` value at `3160c8b` is the invented self-test string; the second commit, `f493dcc`, was not
  inspected, and the owner approval that the file's comment records could not be verified by the auditor.
- Benchmark script: migrate and truncate are guarded to throwaway databases of the run. Only the database
  handling and the redaction were read.

### Not checked

- Not run: the benchmark (`scripts/benchmark_conformance.py` has never run against a database and there is no
  report); `make e2e`; the two new migrations on the shared development database (rehearsed in isolation only).
- No suite run: results come from T14's gate table (`make check` passed on `396ecaf`). Whether each test that B12
  names exists and asserts what the row says was not verified.
- No measurement: the read-only guard refused `python3`, so nothing was run, and this was not worked around. S-3
  and S-4 are unconfirmed by the auditor.
- Refused searches: the guard also refused some search commands for their quoting. Several were reissued in
  allowed forms. The search for unsafe HTML rendering in the web files and the search for queue use in the
  benchmark script stayed unchecked.
- Not read in full: the two migration files (searched for triggers only); most of the web pages and components;
  `engine/__init__.py`, `canonical.py` and the synthetic generator changes; `plan.md` beyond section 12, and
  ADR-0043's code parity tests.

No file, branch or stash was changed.

## T16: review of the whole integrated branch

- Reviewer: independent-reviewer (read-only), Opus, high effort. The tree was clean.
- Spec: [t16-independent-review.md](../tasks/t16-independent-review.md)
- Verdict: **approve with findings**

**No blocker in the code:** no wrong verdict, cost, alignment or total. There are two majors, R-1 and R-2. Each
needs a fix or the owner's explicit acceptance at G2.

The verdict covers the code and records, not acceptance of the phase. The benchmark, `make e2e` and the migration
of the shared database have not run, and G2 needs them.

"Verified" means read in code, records or git, or worked by hand. "Inferred" is marked as such. No suite was run.

### Findings

**R-1 Two pages count deviating cases without the mark, and undetermined cases without the reason (major, not a
blocker)**

- Location: `apps/web/src/lib/conformance.ts:261-266` (`summaryWords`), used by `ConformanceSection.tsx` (dataset
  page) and `ModelResults.tsx` (model page). `apps/api/src/pulse/modules/conformance/schemas.py:328-362`:
  `ConformanceResultSummary` has no member for the mark or the reasons.
- Scenario: 60 of 100 cases are only unfinished. The dataset page says "0 conforming, 60 deviating, 40
  undetermined of 100 cases". It does not say that all 60 may be incomplete, or whether the 40 are an unrecorded
  order or a limit.
- Rule: two approved records contradict each other. ADR-0045:86, "Both marks are counted wherever deviating cases
  are counted"; ADR-0045:71-72, the two reasons "are counted apart everywhere"; and the spec's "never dropped".
  `interface.md:60` and `data-and-api.md:232`, also approved at G1, prescribe the short sentence.
  `data-and-api.md:7-9` says the ADR wins.
- Suggestion: add the stored counts to the summary and one clause to the sentence. No migration is needed because
  the columns exist. Otherwise the owner accepts the short sentence and ADR-0045 names the exception.

**R-2 The deviation rows are unbounded in practice, and TB-38 understates by how much (major, not a blocker)**

- Location: `engine/result.py:432-456`; ADR-0046:148-150; TB-38 in `docs/engineering/technical-backlog.md`; the
  B12 row in `docs/security/threat-model.md`.
- Scenario, by arithmetic from the code: the alignment budget is charged once per form, not per case. Take a model
  that is a sequence of 999 activities (1,000 blocks, 1,000 states) and a log of 1,000,000 one-step cases with the
  same step. That is one form of size 2 x 1,000 = 2,000, against a budget of 1,000,000. Its cost is 998, so it
  makes about **10^9 rows**. TB-38 says only that a log "can pass 10^7 rows".
- Effect: TB-38's own figure is 1.2 GiB at 10^7 rows. Extrapolated (inferred), the 3 GiB worker container would
  fail at a few times 10^7 rows. The kill repeats for up to three attempts and can take the other job of a worker
  with concurrency 2. Nothing wrong is stored.
- Rule: plan section 9 calls "peak memory above 1.0 GiB for any log" material, for the owner to decide. The
  coordinator's backlog entry should not close it alone.
- Suggestion: state the real bound at G2 and ask for explicit acceptance, or refuse before building. The row count
  is known beforehand as the sum of cases x cost. The benchmark's logs do not contain this shape.

**R-3 The stated reason for "twice the block limit" is false as written (minor)**

- Location: ADR-0044:213-214; `budgets.md:110`; the comment at `engine/model.py:33`. All say that one repetition
  around any document within the block limit is still accepted.
- Counterexample, by hand: r is a sequence of 62 `optional A` and then B, 126 blocks. After reading A, the
  alternatives have sizes 62 down to 1, in all 1,953. It is accepted. `repeat` of r has 127 blocks. r·r\* is
  written right-nested, so every tail also carries B·r\*, of size 64. After reading A the size is
  62 x 64 + 1,891 = **5,859**, over 2,000. It is refused with `state_size`.
- Correct claim: the model's *own expression* stays within the limit under one repetition. Nothing is promised
  about later readings.
- Why it matters: the owner is asked to confirm this derivation at G2. The code matches the rule; only the reason
  is wrong.

**R-4 An accepted family close to both older limits is in neither the ADR's measurements nor the benchmark
(minor; the time is inferred)**

- Location: ADR-0044:233-235 ("the slowest … took 0.4 to 0.7 s"); `scripts/benchmark_conformance.py`,
  `_import_cases`.
- Document: `optional(repeat(choice of x1..x20))`, then `x1`, then twelve times `choice of x1..x20`; about 277
  blocks.
- By hand: 8,193 built states, 163,860 transitions, largest expression 1,821. It is accepted. Each reading unites
  about 7 alternatives.
- Inference: the import probably takes one to a few seconds, near or over the 2 s target. Not run.
- Suggestion: add this document to `_import_cases` **before** the owner runs the benchmark.

**R-5 Texts that the amendment left behind (minor)**

- ADR-0044:189-191 still calls the 10 branches with 6,144 built states the slowest *accepted* document.
- The control row at ADR-0044:281 names only built states and transitions, and quotes the same document without
  saying it is now refused.
- `docs/architecture/synthetic-dataset-strategy.md:115-116` says "83 hand fixtures … 15 logs and 68 model
  documents". There are 92: 15 and 77 (fixtures README; `test_all_fixtures_are_compared`).

**R-6 ADR-0046's "Made exact" block says "No rule of this record changes", but two of its three entries record
departures from the letter (minor)**

- Renewal: the decision (lines 40-42) renews the lease at least every 100,000 pairs or nodes. As built, that is
  only a progress report. Renewal happens after 5 s or a quarter of the lease (`pipeline.py:199-211`).
- Lock: the decision names `FOR KEY SHARE` for the dataset. The code renders `FOR NO KEY UPDATE`
  (`event_logs/service.py:345-356`, TB-33).
- Both keep the purpose. The owner should see them as deviations.

**R-7 The page of one case can state an order that the log does not record (minor; known as TB-36)**

- Location: `lib/conformance.ts:247`.
- Scenario: hand case 2 below gives "missing: C, between record *b* and record *d*" for two records of one
  instant.
- Rule: the owner's G1 clarification that an explanation must not imply an unrecorded order. The sentence under
  the list softens it, and the form page correctly says "among B + D". The owner should be told that this row
  touches that clarification.

**R-8 Alignment lines sort names by UTF-16, form lines by UTF-8 bytes (nit)**

- Location: `byName`, `lib/conformance.ts:183`.
- Scenario: an emoji and a full-width letter at one instant appear in opposite orders on the two lines.

### What the "Made exact" blocks and the amendment are

| Text | Judgement |
| --- | --- |
| ADR-0044, "Made exact" (depth, positions, document order, limits given, escapes, byte order mark, stray brackets) | Settles readings. One point adds an obligation: a fixed walk order. It affects only which limit is named, never acceptance |
| ADR-0044, amendment of 2026-12-25 | **Changes a decision:** which documents are accepted, plus a new value of `exceeded`. Needs confirmation at G2 |
| ADR-0045, "Made exact" (form with one step per instant) | Settles a reading. It follows ADR-0039:62-64; verdict, cost and points are unaffected |
| ADR-0046, "Made exact" | Renewal and lock are departures from the letter (R-6). "Pages go by place" is a clarification |
| `interface.md`, three blocks | Mostly readings and new wording. Two alter approved text: "every number a link" now has exceptions (sums are plain text), and "first 12 steps" now ends before an instant that does not fit |

**Is the amendment consistent?** Yes with the code, contracts, interface and fixtures, except for R-3 and R-5.

- The engine refuses while forming an expression, before the reading is complete. Checked by hand that this equals
  comparing the finished size: every operation's result is at least as large as each part it uses.
- The nine fixtures (`1f887ef`, 03:37) precede the reader change (`89735c5`, 03:42).
- Its timing evidence is uncommitted, as the ADR says.

### Cases worked by hand against ADR and code

**1. Several orders, some fit.** Model: sequence of [optional A, parallel(B, sequence(A, C))]. Form: {A, B}, {A},
{C}.

- Order A B A C is a run. Order B A A C fails at the second A.
- Pairs: start; {A}; {B}; two states at {A, B}; one after the second A; one after C. That is **7**.
- An order failed and the end state may end, so the form is **undetermined, `order`**. `_every_order` gives the
  same.

**2. Deviating, two equally short alignments.** Model: A, then B and C in parallel, then D. Form: {A}, {B, D}.

- No order begins a run, so it is **deviating, cannot be completed**, with 3 pairs.
- Cost 1 in two ways: A, B, missing C, D; or A, missing C, B, D.
- The canonical one is **A, B, missing C, D**, because synchronous comes before missing at move 2.
- The engine tries `extra D` first, finds a dead end, backtracks and gives the same.

**3. Budget boundary, with the same two forms.**

| Budget | Outcome |
| --- | --- |
| Check: form 1 with F = 7, R = 7 | decided, 0 left |
| Check: form 1 with F = 6, R = 12 | `limit`, scope `form`, 6 left |
| Then form 2 (3 pairs) | decided, 3 left |
| Then another 7-pair form | 6 > 3, so scope `result`, and the check stops |
| Alignment: form 2 has 5 points x 6 states = 30; G = 30 | aligned |
| The same at G = 29 | not listed, scope `form` (the early-stopping point count still gives 5) |

**4. A real case, INC-000015** (`itsm-noisy`, records 76 to 79; Close is written before Assign).

- 4 pairs; deviating, cannot be completed; cost 1.
- Resolve is missing at place 4, between record 79 (Assign) and record 78 (Close). The verdict and mark equal the
  hand verdict.

### Five numbers followed to events (verified in code)

1. **Result page, deviating cases:** `VerdictSummary` from `verdicts.deviating.cases`, from the stored column,
   from `_totals` over the form rows, from `check_forms`, from `forms(read_trace_events)`. It opens
   `cases?verdict=deviating`, then the case, then its events.
2. **Activities page, cases with a missing step:** `missing_cases` from `_activity_rows` from the alignment moves.
   It opens `cases?activity&kind`, then deviations, then records.
3. **Form page, "At least k changes":** `cost` from `Aligner._least_cost`. The invariant `_valid` recounts it from
   the moves. It opens `cases?form=`.
4. **Case page, "extra: X, record n":** `Deviation.record` from `conformance_deviation.event` from
   `step_events.event` from `source_sequence`. `_differing` works it out again before storing.
5. **Dataset page, "of 100 cases with a completed activity":** `cases` less `cases_without_steps`, from the cases
   with no form, from the step rule of ADR-0039. It opens the result.

### Checked and found sound

- Engine: the eleven rules, states and merging, forms, both budget tables, the search, the invariants.
- Written order: only the event positions of deviation rows (and so the checksum) depend on it.
- Exit criterion: the three tests compare sets with sets, in the engine and through the API. All plan classes
  occur where they can.
- Hand verdicts: each file has exactly one commit (09:42 on 12-24). The verdict engine came at 10:59. **No verdict
  was changed.** Eleven ITSM and onboarding verdicts were compared with their events, and all are right.
- Independence, from git trees: T7's delivered commit and its fix `7fed29d` hold neither verdicts nor reference.
  T4's and T5's commits hold no engine. The merge order was kept, except that T3 was merged before T2, which is
  harmless. The reference shares no code or structure with the engine.
- Decisions: no accepted ADR changed. Both migrations are additive. The contracts have additions only: 3,748 and
  2,011 lines, none removed, with git's patience diff.
- Claims: no percentage is shown, and an empty population gives a sentence, not a figure. The rate and the range
  are two statements. The "one explanation" sentence stands under both lists of deviations.
- Gate evidence: `make check` is recorded as passed on `396ecaf`. From there to `f22b6ae` only three documents
  differ, so it covers this code. The 25 deliberate breaks predate the amendment, and none targets the size count;
  its fixtures at the limit and one over would catch a boundary error.
- Scope: nothing outside the plan except the amendment.

### Not run, or not verifiable by the reviewer

- Not run: the benchmark (AC-16; the script follows the plan's method and the Phase 05 repeat rule; there is no
  result); `make e2e`, and with it AC-15 and the page halves of AC-5 and AC-11; both migrations on the shared
  database.
- Handoffs of T4 to T7 are not in the repository. Their "not opened" statements cannot be confirmed from it, nor
  for the later engine changes `bc48340` and `89735c5`, whose trees did hold the verdicts and the reference.
- Taken from records only: the migration rehearsals, the backup, the secret scan, and the owner's approvals and
  instruction of 2026-12-25.
- Not measured: any time or memory figure, including those in R-2 and R-4.
- Not read in full: the recorded JSON answers, the end-to-end specs, `noise.py`, and most web and integration test
  bodies.

### For the coordinator

- Blockers for acceptance: none in the code. The three items not run still stand between this branch and G2.
- Before G2: decide R-1 and put R-2 to the owner with the real bound. Correct R-3, because the owner confirms that
  text.
- Before the benchmark run: add the document of R-4.
- Backlog or the T17 fix round: R-5 to R-8.
- Escalation under the spec: R-1 is a contradiction between two approved records.

## T16: check of the fixes

The same reviewer, read-only, on 2026-12-25, range `f22b6ae..d0e6b5e190d62ca2e387a69cb6eb42225fa73a01`. No suite
was run. Summarised from its report; the judgements and evidence are the reviewer's.

**Result: R-1, R-3, R-5, R-6 and R-8 are closed. No blocker and no new major or minor finding; three nits in the
records.** R-2 stays open by design, for the owner's decision.

| Finding | State | Evidence |
| --- | --- | --- |
| R-1 (major) | Closed | Both pages use the one function `summaryWords` (`ConformanceSection.tsx:51`, `ModelResults.tsx:29`), which now writes both marks and both reasons and leaves out a parenthesis only when its count is 0. The numbers come from stored columns (`_result_summary`). The API test compares both lists and the result with the lengths of the case lists, on a log with every kind of case (3 and 18 deviating, 10 and 16 undetermined), so swapped or dropped members would show; the reconciliation repeats it on its nine logs and one small budget; the web tests pin the whole sentence, zero counts included. The contract only adds members, to schemas that are new in this phase |
| R-3 | Closed | ADR-0044:212-218, `budgets.md:110` (one line for one line), the comment at `engine/model.py:33-35`. The new reason is true, and the counterexample and its 5,859 are stated correctly |
| R-5 | Closed | ADR-0044:191 and the control row say "refused since the amendment"; the dataset strategy says 92 fixtures, 15 logs and 77 documents |
| R-6 | Closed | The header of "Made exact" in ADR-0046 says that the first two entries depart from the letter and go to the owner |
| R-8 | Closed | `byName`, `apps/web/src/lib/conformance.ts:186`: right for every pair of storable names; its test fails on the old comparison |

- **Left on the result page, not counted as R-1:** two sentences count deviating cases without their mark, "n
  deviating cases are not counted" (`Fitness.tsx:64`) and the forms "with n cases" that have no listed deviations
  (`LimitsReached.tsx:70`). The verdict paragraph on the same page gives both marks, and each number opens a list
  whose rows carry them.
- **For the owner:** the fix of R-1 changes a sentence that was approved at G1; `interface.md` says so with the
  reason. R-2 and S-1 are stated fairly in TB-38, the B12 row and ADR-0046; the plan's section 9 ("material") is
  why the decision is the owner's. R-7 is described correctly in TB-36; that it touches the owner's G1
  clarification has to be said in the G2 report.
- **The three nits, corrected by the coordinator after this check:** N-1, ADR-0044 credited to the audit the
  document that the coordinator had widened, and gave a range of times that the table of measurements does not
  hold. N-2, ADR-0046 pointed to a section "Storage" that is "Tables", and the sentence there stood uncorrected.
  N-3, `budgets.md:190` still said that nothing had searched for a slower accepted document.
- **The other two merges:** no false statement found in the threat model, TB-39 to TB-43 or the release-blocker
  register. The counts of both new benchmark documents were confirmed by hand.
- **Not verified by the reviewer:** the output of `make check` on `b17a792` (the tree of `d0e6b5e` is identical,
  empty diff); the coordinator's timings; the claims of TB-39 to TB-41 and TB-43 about library source and
  PostgreSQL. Still not run: the benchmark, `make e2e` with its changed assertion, the migration of the shared
  database.

## The reviewer's check of the owner's fix round at G2 (F4 and F5)

An independent reviewer (Opus, high effort, read-only, a new session) checked the two fixes of majors on
2026-12-25, on the committed content of `70208b0..bbf9e5b`, against the owner's decision of that day. It ran no
test: `make check` on `58733a6` (exit status 0, 2,415 API and 556 web tests) is the engineer's report.

**Verdict: approve with findings.** R-2 and S-1 (TB-38): closed with remarks. S-2 (TB-39): closed for the local
variables of a frame and for bound parameters; database error texts stay open in TB-39, as decided.

What it found to hold, with the code read: the check is deterministic (budget order, a sum in a Python integer); it
comes before the deviations of the form that passes the limit and before `assemble`; the refusal has a stable code,
a fixed text and a log line with the job ID and two numbers; nothing is cut and no verdict is made up; the job is
not tried again (`leasing.run` marks it failed, and only transient errors and expired leases are taken up again);
nothing is stored; exactly the limit passes. Nothing of a result's identity is touched. No added test passes for a
wrong reason. The value, the ceiling and the code agree across the code and the three documents, and the amendment
handles the alternative that the ADR had rejected openly. The pipeline is the only production caller of
`align_forms` and `assemble`. For F5: no locals in the JSON or the console format, `hide_parameters` on both
engines, one made-up marker in the tests, which would fail without the fix.

| Finding | Severity | End |
| --- | --- | --- |
| G-1. "Upper estimate" leaves out the invariants, which build one tuple per listed move and join frames as long as the deviation table; with a margin of 14 MiB the sum is not shown to be a bound | Minor | Corrected by the coordinator: measured (the worse shape adds about 339 MiB with the invariants, so the sum is about 1,066 MiB, above the target), and measured again as [one whole process](g2-deviation-attempt.txt), where a million events with about 500,000 rows peak at 548 MiB. ADR-0046 and the budgets now say that the sum is not a bound and what the value stands on. The benchmark's attempts run the invariants |
| G-2. A shape that is probably worse is not measured and not in the benchmark: as many forms as cases, 500,000 of each, one row each | Minor | Measured by the coordinator in that file: 656 MiB and 16 s for the whole process. Its cost is in the forms, which the event limit bounds. Not added to the benchmark; named in the G2 report |
| G-3. No test varies the setting and compares the cache key or the configuration | Nit | Not fixed: the identity functions take the four budgets only, by their signature, and the test at the limit compares checksums. Named in the G2 report |
| G-4. The route's list for F4 does not hold its two evidence files | Nit | Corrected in the route |

Not verified by the reviewer: the gate's output; any memory or time figure; whether `rich` is in the lock file. The
value stands only once the benchmark has measured whole attempts in the container.
