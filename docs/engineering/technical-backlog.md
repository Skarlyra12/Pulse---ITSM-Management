# Technical backlog

Findings from architectural reviews that were accepted for later correction rather than
fixed before the merge. Each entry names its source, its severity, its impact, the
recommended disposition and the gate that closes it. Entries leave the backlog only when
the correction is merged with evidence, or when the owner records a different decision.

Gates:

- **Before Phase 05 (mandatory).** Corrected and accepted before Phase 05 begins. Phase
  04.1 (Hardening) carries these.
- **Deferred.** The owner deferred the work; it is scheduled when a phase plan takes it up.
- **Backlog.** Open; a phase brief (G0) may take it up.

## From architectural review 04 (Phase 04, 2026-12-18)

Source: the [final review of PR #10](ai-engineering/readiness/phase-04-review.md) at
`8620d0c`, merged into `main` as `924b120`. Finding numbers refer to that review. The
owner accepted the review as CONDITIONAL GO with these dispositions.

### Mandatory before Phase 05

| ID | Finding | Severity | Impact | Recommended disposition | Gate | Status |
| --- | --- | --- | --- | --- | --- | --- |
| TB-02 | **An end activity's tied start and complete make the case `undetermined`** (finding 2). `case_observations` in `apps/api/src/pulse/modules/analytics/engine/temporal.py` counts only finished events (`finished()` excludes `start`) as ends at the last instant, so a case whose end activity records a start and a complete at the same last timestamp sees a tie that disagrees. ADR-0029 already orders a start before its own complete at the same instant; ADR-0028's check ignores that order. The reference implementation copies the rule, so the property test cannot catch it, and no fixture covers it | Minor | With second-precision timestamps and an instant, lifecycle-recorded end step, every such case leaves throughput as `undetermined / tied_last_events`. Visible and explained, never a wrong number, but throughput can lose most of its eligible cases | Align ADR-0028's tie check with ADR-0029's order (or ignore a start paired with a complete at the same instant), in the engine and the reference implementation; add a hand-calculated fixture; decide with the owner whether the algorithm version changes (ADR-0030 identity) | Before Phase 05 (mandatory); known limitation recorded in [ADR-0028](../adr/0028-temporal-semantics-and-case-completeness.md) | Open |
| TB-03 | **ADR-0009 compliance defect: the unknown-activity error echoes submitted names** (finding 3). `apps/api/src/pulse/modules/analytics/service.py` raises "Not activities of this model: …" with each name, and returns them in `extensions.unknown_activities` | Low | ADR-0009 says later validators must not put submitted values into their messages, and the threat model says errors never echo input. Up to about 1 MiB of client text returns to the same local requester, and anything that logs error bodies stores it | Return the count of unknown names, not the names; keep the 422 and its code; add a test that the response contains none of the submitted text | Before Phase 05 (mandatory) | Open |

### Deferred

| ID | Finding | Severity | Impact | Recommended disposition | Gate | Status |
| --- | --- | --- | --- | --- | --- | --- |
| TB-01 | **Missing drill-downs** (finding 1). The result page's quality and lifecycle counts (events at shared instants, duplicate-looking events, zero-elapsed pairs, single-event cases, the lifecycle counts) have no observation list; rework rows (`analytics_rework`) carry no event IDs, although ADR-0032 says every row does; the executions count of an activity without lifecycle events has no list in the UI. The reconciliation test covers cases, transitions, one activity's executions and rework, on one dataset | Major (the claims, corrected at review 04), minor (code) | Figures shown without a path to their source events (ADR-0012 rule 2); the README and threat-model claims were corrected to match | Add case filters or observation lists for the quality counts, store event IDs on rework rows, list executions for activities without lifecycle events, and extend the reconciliation test to every displayed aggregate; or reclassify the quality counts as indicators in ADR-0032 | Deferred (owner, review 04) | Open |

### Backlog (the 13 smaller findings)

| ID | Finding | Severity | Impact | Recommended disposition | Gate | Status |
| --- | --- | --- | --- | --- | --- | --- |
| TB-04 | Worst-case worker memory not measured (finding 5): the 1,000,000-event limit (`PULSE_ANALYTICS_MAX_EVENTS`) assumes about 0.9 KiB per event, measured on benign logs; the adversarial log measures about 1.8 KiB per event at 188,000 events | Minor | A lifecycle-dense or long-identifier XES log at the limit could exceed the worker's 3 GiB: the worker is killed, the job ends `attempts_exhausted`, and concurrent ingestion or discovery jobs die too (bounded retries, no loop) | Benchmark a lifecycle-dense and a long-identifier log at 1,000,000 events; add a byte bound if the measurement requires it; record the result in `docs/operations/resource-budget.md` | Backlog | Open |
| TB-05 | Filtered drill-down queries without a statement timeout (finding 6): `executions?status=`, `cases?rework=true` and `cases?order=longest&status=` can scan a whole result per page | Low | Slow pages and database load on large results; only discovery's pair queries have the 5 s timeout | `SET LOCAL statement_timeout` as discovery does, or partial indexes; correct the threat model's "indexed keyset pagination" wording | Backlog | Open |
| TB-06 | Unbounded jobs and results per model, no retention decision (finding 7): every distinct configuration creates a job and a full copy of its case and execution rows; `GET /models/{id}/analytics` is not paged | Low | Disk growth and large list responses in local mode; demo mode refuses the write | Cap live jobs, page or cap the list, and decide retention in an amendment to ADR-0030 | Backlog | Open |
| TB-07 | A forged cursor with a position of 2³¹ or more probably returns a generic 500 (finding 8); discovery's ranking has the same pattern | Low | A 500 instead of a 400 for a crafted request; nothing leaks | Refuse positions above 2³¹ − 1 as an invalid cursor, in analytics and discovery | Backlog | Open |
| TB-08 | Waiting time shown without the earlier execution it was measured from (finding 9): `previous_completion` is in the contract but the activity page's execution table does not show it | Minor | A user cannot tell which earlier execution a waiting time starts from (ADR-0012, ADR-0032) | Show the previous completion's activity and timestamp in the waiting cell, linked to its event | Backlog | Open |
| TB-09 | The bottleneck list shows the top 10 without saying so (finding 10); its footer gives the full ranked count | Minor | The list reads as complete; ranks 11 and lower are unreachable | Label it "Top 10 of N", or page it (the API allows up to 500) | Backlog | Open |
| TB-10 | The model analytics page misreports partial load failures (finding 11): it can state "No activity ends a case in this model" when the list failed to load, and still allow the request | Minor | A false statement in the UI, and a request without a completion policy | Give each failed load its own message; block submission while a required list failed | Backlog | Open |
| TB-11 | The result configuration is untyped in the contract (finding 12): `config` is `{[key: string]: unknown}`, and the UI's completion sentence depends on its key names | Minor | A backend rename would make the UI state "No completion policy" falsely, unseen by type checking | A typed configuration model in the API response, or treat missing keys as unreadable | Backlog | Open |
| TB-12 | Test gaps (finding 13): the invariant test does not prove the negative-duration and model-count checks; no test for the publication conflict path or the cited `previous_event_id`; the property test leaves waiting times and ambiguity reasons out of the reference comparison; no unit test for `AnalyticsProgress` or the time-mode graph labels | Minor | Defects in these paths would pass the gates | Add a corruption case per invariant with message assertions, the conflict-path test, and the missing assertions and unit tests | Backlog | Open |
| TB-13 | Duplicated job machinery and a boundary leak (finding 14): the leased pipeline exists three times (ingestion, discovery, analytics); analytics receives discovery's ORM rows and engine types through return values; `get_stored_model` in discovery's service has no caller | Minor | A lease fix must be made three times; module boundaries hold to the letter only | Extract a shared leased pipeline into `pulse.leasing`; route analytics through a transfer object, or delete the unused one | Backlog | Open |
| TB-14 | README wording "ranked by where cases waited" (finding 15) conflicts with the glossary ("never reported as waiting"); the UI text is correct | Minor | A misleading description of the bottleneck ranking | Reword to "ranked by the elapsed time between events" | Backlog | Open |
| TB-15 | Threat model upkeep (finding 16): the scope line still says "through Phase 01", the diagram stops at B6, B10 has no deletion row, and the immutability triggers refuse UPDATE only (not DELETE or INSERT) with no checksum re-check on read | Info | The model under-describes the analytics boundary | Update the scope line, diagram and B10; decide whether triggers also refuse DELETE and INSERT | Backlog | Open |
| TB-16 | Nits (finding 17): durations from 999,500 to 999,999 µs print "1000 ms"; `share(1, 3000)` prints "0%"; hand-typed enumerations instead of contract types; no index on the analytics foreign keys used by cascades; `ON DELETE SET NULL` on `analytics_job.result_id` can leave a live cache key without a result after a manual delete; the quantile overflow bound is undocumented; the roadmap says six fixtures where there are seven; the Phase 03 layout tests gained 10 s timeouts | Nit | Small inaccuracies and maintenance costs | Fix opportunistically in the files a phase already touches | Backlog | Open |

**Release blockers affected** ([register](exceptions-and-release-blockers.md)): RB-8 (request
rate limits) now also covers the analytics read endpoints, and RB-6 (demo write protection)
must be re-checked at release with the new `POST /models/{id}/analytics`.
