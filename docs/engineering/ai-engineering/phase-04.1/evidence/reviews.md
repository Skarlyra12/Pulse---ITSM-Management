# Phase 04.1: security audit (T8) and independent review (T9)

Recorded by the coordinator from the two reviewers' reports, for the acceptance report (T10).
Both ran as read-only subagents, from the specs, the decision records, the code and the diff,
on `a33501a` (base `f31b7d3`). Neither ran a test; `git status --short` was empty after both.
The coordinator checked R-1, M1, M2 and m3 in the code before acting on them.

## Findings and triage

| ID | Severity | Finding | Triage |
| --- | --- | --- | --- |
| R-1 (T9) | Blocker | The waiting cell named the row's own activity as the earlier execution: the API never fills `previous_completion.activity` or `.resource`, and the web fell back to the row's activity. The Vitest mock used a shape the API never sends | Fixed in `74b741c`, `f7e4526` (web only). TB-08 shows the time of the earlier completion, not its activity: accepted as partial delivery (owner, 2026-12-21); the rest is TB-21 |
| R-2 (T9), found earlier by T2 | Major | ADR-0038, "Deterministic behaviour", says the status never depends on source order. Under `disambiguate` it can, when one instant holds completes of one activity by different resources (ADR-0029 keeps source order within a kind). The tests state this correctly; the ADR does not | **Closed: option C** (owner, 2026-12-21): `4b3983d`, `852b0bb`, `3a2f992`, `082c141` |
| M1 (T8) | Major | The event list and the ingestion rejections list convert the cursor's sequence with `int()` and do not bound it against an `Integer` column, so a crafted cursor can end in a generic 500. Read from the code; not reproduced | Deferred, proposed TB-18: predates the phase; TB-07 was approved for analytics and discovery only. Stated as a residual in the threat model |
| M2 (T8) | Major (documentation) | The forged-cursor threat-model row claimed the check for every list | Fixed in `211ac12` |
| m3 (T8) | Minor | `decode_cursor` does not catch the `RecursionError` of a deeply nested JSON cursor, so it can end in a generic 500 on every list | Deferred with M1, proposed TB-18 |
| m4 (T8) | Minor | The location of a validation error repeats an unknown body member's name | Stated in the threat model (`211ac12`); deferred, proposed TB-19 |
| R-3 (T9) | Minor | The forged-cursor row named no test for the negative longest-first cursor | Fixed in `211ac12` |
| R-4 (T9) | Minor | `timeout_ms` defaulted to `None`, so a new caller could omit it silently | Fixed in `f7e4526`: required keyword; the offline benchmark passes `None` on purpose |
| R-5 (T9) | Nit | ADR-0038 says the seven fixtures give "byte-identical results"; the version and the configuration differ, only observations and aggregates are identical | Fixed in `4b3983d` |
| R-6 (T9) | Nit | ADR-0038 could say that `last_event` stays ADR-0028's canonical last event (example E2) | Fixed in `4b3983d` and `cb38615` |
| R-7 (T9) | Nit | T4 committed its tests after its fix; a mock used `algorithm: "analytics"`; T5's two items share one test commit | Mock fixed in `74b741c`; the commit order is recorded, not rewritten |
| n5 (T8) | Note | A 404 detail contains a stored activity name (not request input), on a branch marked impossible | No action |
| R-8 (T9) | Minor | The T7 gate table repeated statements the reviews disproved and lacked the fix round's gates | Fixed by the coordinator with this file |
| R-9 (T9) | Nit | The docstring of `_bounded` says offline callers may leave the timeout out; they must now pass `None` | Deferred: fix with the next change to that file |
| R-10 (T9) | Nit | The waiting note can put a date and its time on two lines | Accepted: an unbreakable timestamp would bring the overflow back |
| E2E (coordinator) | Major | axe `scrollable-region-focusable` at 1440 px: TB-08's text widened the executions table | Fixed in `f7e4526`; `make e2e` 33 of 33 on `a817e96`. The same table wrapper on narrow screens or at high zoom is older and wider than this phase: proposed TB-20 |

## GX-1 mandatory verifications assigned to T9

| # | Requirement | Verdict |
| --- | --- | --- |
| 1 | E1 to E7 under both resource policies | Holds; worked by hand against the engine and `expected.json` |
| 2 | Deterministic under shuffled order within an instant | **Partly on `a33501a`**: held under `ignore`, not for the class in R-2 under `disambiguate`. **Met for case status since option C** (second review, below) |
| 3 | Ambiguous and unmatched starts remain candidates | Holds |
| 4 | The reference is independent of the engine | Holds: standard library only, own pairing. Both read ADR-0029's "source order is kept" the same way, so the comparison between them cannot reveal R-2 |
| 5 | Versioned identity; stored 1.0.0 results kept | Holds. T7's test re-keyed a 1.1.0 run; T7b replaced it with results the real 1.0.0 code computed |
| 6 | Eligibility changes explained; unrelated analytics unchanged | Holds: no status changes on any committed dataset or earlier fixture |
| 7 | `timeout_ms`, and every API path under the timeout | Holds: the three handlers pass `provenance_timeout_ms` |
| 8 | Threat-model rows true of the code | Holds for T9's rows, with R-3; corrected with M2 |

## Verdicts

| Reviewer | On `a33501a` | After the fix rounds |
| --- | --- | --- |
| T8 security-auditor (Sonnet) | Conditional pass: no critical or high finding | Pass on `211ac12` (code at `a817e96`): M2, m4 and R-3 resolved, no new finding; agrees with deferring M1 and m3 to TB-18, provided TB-18 is in the backlog and the row keeps saying "not reproduced" |
| T9 independent-reviewer (Opus, high) | Request changes | Approve with findings on `a817e96`: R-1 and R-4 resolved; its condition, a passing `make e2e` on that commit, is met (33 of 33). R-2 was not covered by this verdict; see the second review |

## The decision on ADR-0038 (R-2): option C (owner, 2026-12-21)

The owner chose option C at G2: when pairing depends on an order the log did not record, the
case is `undetermined`, whatever the input order. The options and the reasons are in ADR-0038,
"Alternatives considered", and in the acceptance report, section 6.1.

The coordinator first recommended A when T2 raised the question, without weighing ADR-0028's
definition of `undetermined`, which T9 then pointed out.

## The second independent review (T9), of option C and the 1.0.0 compatibility

A fresh reviewer (Opus, high, read-only), because the first one had proposed this option.
Range `15f5237..0f5b374`. **Verdict: approve with findings**; no blocker and no major.

- It proved the rule and its closed form by hand, without relying on the brute-force checks,
  and derived every value of the `tie-order` fixture and the counts of the exhaustive test.
- It found the reference independent: it tries the orders and holds no closed form.
- It found the 1.0.0 evidence real: E1, E2 and, under `ignore`, E5 have statuses only the
  1.0.0 rule gives, and
  the stored configuration has no `last_instant_tie`.
- **What the compatibility test does not prove:** an in-place upgrade of a real 1.0.0
  database, how the web pages show such a result, policies with start activities, larger
  data, and byte or header identity (it compares parsed JSON).
- The reviewer ran no gate, and did not recompute the fixture's hashes or the `cache_key`
  values; the coordinator did.

| ID | Severity | Finding | Triage |
| --- | --- | --- | --- |
| S-1 | Minor | ADR-0038 said "two things still follow the source order"; more outputs do | Fixed in `cb38615`; TB-17 now lists them |
| S-2 | Nit | ADR-0038 kept two statements the amendment made untrue | Fixed in `cb38615` |
| S-3 | Minor | No fixed test has two end activities at one last instant; the engine is right | Fixed in `a09f41b`: a test with Close and Archive under both policies, and a mutant that forgets the activity, caught |
| S-4 | Nit | The 1.0.0 fixture's README does not say what to do when a migration adds a column | Fixed in `a09f41b` |
| Gate (coordinator) | Major (test) | `make check` on `0f5b374` failed: 1 of 436. `test_a_negative_longest_first_cursor_is_refused[-1]` asserted that "-1" is nowhere in the response, whose `instance` holds a random result ID; 12% of such IDs contain "-1". The product is right. Earlier runs that passed did so by chance | Fixed in `a09f41b`: the check reads every field except the two random ones, and its own test shows that it still catches an echo. `make check` then passed twice in a row (438 API, 159 web) |

The same reviewer re-checks these fixes; its answer is at the end of this file.

## Final check by the second reviewer

Range `0f5b374..09b6603`. **Verdict: approve with findings**; no blocker and no major. S-1 to
S-4 are resolved, the diagnosis of the failed gate is right (it derived the 12% by hand), the
new check still catches a real echo, no production code changed, and every other backlog item
is preserved. The approval holds if only documents change after `09b6603`, and it depends on
the final gates, on the owner's decision about the secret scan before publication, and on F-1
to F-3 being corrected or accepted.

| ID | Severity | Finding | Triage |
| --- | --- | --- | --- |
| F-1 | Minor | `docs/CODEBASE_MAP.md` predates the phase: it counts seven analytics fixtures (there are nine) and does not name `settled_starts` | Reported to the owner, not edited: the owner asked for the map's status, and its refresh is a separate decision |
| F-2 | Minor | Changing the fixture would not clear the CI secret scan, because the values are in the history | Fixed in the acceptance report; the coordinator had offered that option to the owner before the merge |
| F-3 | Minor | The acceptance report lacked the last merges, a mutant and the failed gate | Fixed |
| F-4 | Nit | One example in ADR-0038 was too broad when two end activities are declared | Fixed |
| F-5 | Nit | Older parts of the gate table read as current | Fixed |
| F-6 | Nit | Two details in the record of the second review | Fixed |
