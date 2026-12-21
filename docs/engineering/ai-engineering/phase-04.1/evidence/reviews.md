# Phase 04.1: security audit (T8) and independent review (T9)

Recorded by the coordinator from the two reviewers' reports, for the acceptance report (T10).
Both ran as read-only subagents, from the specs, the decision records, the code and the diff,
on `a33501a` (base `f31b7d3`). Neither ran a test; `git status --short` was empty after both.
The coordinator checked R-1, M1, M2 and m3 in the code before acting on them.

## Findings and triage

| ID | Severity | Finding | Triage |
| --- | --- | --- | --- |
| R-1 (T9) | Blocker | The waiting cell named the row's own activity as the earlier execution: the API never fills `previous_completion.activity` or `.resource`, and the web fell back to the row's activity. The Vitest mock used a shape the API never sends | Fixed in `74b741c`, `f7e4526` (web only). Whether the API should fill the fields is an owner decision; until then TB-08 shows the time of the earlier completion, not its activity (proposed TB-21) |
| R-2 (T9), found earlier by T2 | Major | ADR-0038, "Deterministic behaviour", says the status never depends on source order. Under `disambiguate` it can, when one instant holds completes of one activity by different resources (ADR-0029 keeps source order within a kind). The tests state this correctly; the ADR does not | **Open: owner decision** (options A, B, C) |
| M1 (T8) | Major | The event list and the ingestion rejections list convert the cursor's sequence with `int()` and do not bound it against an `Integer` column, so a crafted cursor can end in a generic 500. Read from the code; not reproduced | Deferred, proposed TB-18: predates the phase; TB-07 was approved for analytics and discovery only. Stated as a residual in the threat model |
| M2 (T8) | Major (documentation) | The forged-cursor threat-model row claimed the check for every list | Fixed in `211ac12` |
| m3 (T8) | Minor | `decode_cursor` does not catch the `RecursionError` of a deeply nested JSON cursor, so it can end in a generic 500 on every list | Deferred with M1, proposed TB-18 |
| m4 (T8) | Minor | The location of a validation error repeats an unknown body member's name | Stated in the threat model (`211ac12`); deferred, proposed TB-19 |
| R-3 (T9) | Minor | The forged-cursor row named no test for the negative longest-first cursor | Fixed in `211ac12` |
| R-4 (T9) | Minor | `timeout_ms` defaulted to `None`, so a new caller could omit it silently | Fixed in `f7e4526`: required keyword; the offline benchmark passes `None` on purpose |
| R-5 (T9) | Nit | ADR-0038 says the seven fixtures give "byte-identical results"; the version and the configuration differ, only observations and aggregates are identical | Waits for the owner's decision on ADR-0038's text (R-2) |
| R-6 (T9) | Nit | ADR-0038 could say that `last_event` stays ADR-0028's canonical last event (example E2) | Waits with R-5 |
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
| 2 | Deterministic under shuffled order within an instant | **Partly**: holds under `ignore`; not for the class in R-2 under `disambiguate` |
| 3 | Ambiguous and unmatched starts remain candidates | Holds |
| 4 | The reference is independent of the engine | Holds: standard library only, own pairing. Both read ADR-0029's "source order is kept" the same way, so the comparison between them cannot reveal R-2 |
| 5 | Versioned identity; stored 1.0.0 results kept | Holds. The stored 1.0.0 result in T7's test is re-keyed from a 1.1.0 run |
| 6 | Eligibility changes explained; unrelated analytics unchanged | Holds: no status changes on any committed dataset or earlier fixture |
| 7 | `timeout_ms`, and every API path under the timeout | Holds: the three handlers pass `provenance_timeout_ms` |
| 8 | Threat-model rows true of the code | Holds for T9's rows, with R-3; corrected with M2 |

## Verdicts

| Reviewer | On `a33501a` | After the fix rounds |
| --- | --- | --- |
| T8 security-auditor (Sonnet) | Conditional pass: no critical or high finding | Pass on `211ac12` (code at `a817e96`): M2, m4 and R-3 resolved, no new finding; agrees with deferring M1 and m3 to TB-18, provided TB-18 is in the backlog and the row keeps saying "not reproduced" |
| T9 independent-reviewer (Opus, high) | Request changes | Approve with findings on `a817e96`: R-1 and R-4 resolved; its condition, a passing `make e2e` on that commit, is met (33 of 33). R-2 is not covered by this verdict |

## The open decision on ADR-0038 (R-2)

**The conflict.**

- ADR-0038 says the status never depends on the order in which same-instant events were
  written, and the owner's GX-1 approval requires deterministic behaviour under shuffled
  order.
- ADR-0029 keeps the source order of completes within an instant. Under `disambiguate`, a
  start by R1 with completes by R2 and R1 at the same last instant is `complete` or
  `undetermined`, depending on which complete was written first.
- ADR-0028 defines `undetermined` as the case where "the outcome depends on an order the log
  did not record". T9 pointed this out in its re-review.

**The options.**

| Option | Effect | Cost |
| --- | --- | --- |
| A. Document the exception | The code stays; ADR-0038's section states the exception; TB-17 records ADR-0029's order dependency | An ADR edit. The GX-1 determinism requirement is relaxed for this class |
| B. Change ADR-0029's pairing | Pairing itself stops depending on source order; processing times are covered too | A new ADR and gate; wider than this phase |
| C. Keep such a start as a candidate | When the start's pairing depends on that unrecorded order, the case is `undetermined`, whatever the order. This meets GX-1 and ADR-0028 | A small change to the engine, the reference, the fixture and ADR-0038, and a re-review. 1.1.0 is not released, so the version stays |

**The coordinator's recommendation is C.** It recommended A when T2 raised the question,
without weighing ADR-0028's definition; that was incomplete. Under A and C alike, the order
in the executions table and in processing times stays as in 1.0.0 (TB-17).
