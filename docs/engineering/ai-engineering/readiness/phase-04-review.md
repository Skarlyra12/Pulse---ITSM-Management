# Final architectural review: Phase 04, PR #10 at `8620d0c`

Review of pull request #10 (`phase-04/performance-analytics`, head `8620d0c`) against `main`
(`8709b0d`), on 2026-12-18, for the owner's merge decision. The review is read-only: nothing
on the Phase 04 branch or on GitHub was changed, and the pull request was not merged.

## Owner decision (2026-12-18)

**Accepted as CONDITIONAL GO.** The owner approved these dispositions:

| # | Finding | Disposition | Recorded in, after the merge |
| --- | --- | --- | --- |
| 1 | Traceability claims (finding 1) | Correct the claims in `README.md` and the threat model. Register the missing drill-downs as deferred work: the result page's quality and lifecycle counts, event IDs on rework rows, and executions of activities without lifecycle events | `README.md`, `docs/security/threat-model.md`, technical backlog |
| 2 | An end activity's tied start and complete make the case `undetermined` (finding 2) | Known limitation. **Its correction is mandatory before Phase 05** | ADR-0028 (known limitation), technical backlog (gate: before Phase 05) |
| 3 | The unknown-activity error echoes submitted names (finding 3) | ADR-0009 compliance defect. **Its correction is mandatory before Phase 05** | Technical backlog (gate: before Phase 05), threat-model rows on echoed input |
| 4 | ADR-0028 to ADR-0032 (finding 4) | Accepted, each status line stating the review's qualifications | ADR-0028 to ADR-0032, the ADR index |
| 5 | The 13 smaller findings (5 to 17) | Registered with severity, impact and recommended disposition | A new technical backlog (`technical-backlog.md` in `docs/engineering/`) |
| 6 | The kept `ep001-commit-validation` worktree | Preserved; inspected and documented. Its cleanup is deferred: it is never force-removed while its change is unverified. It is not an integration blocker | [Readiness report, section 6](README.md#6-cleanup) |

**Recorded (2026-12-18)** on the local branch `review/phase-04-acceptance`, after `main`
merged PR #10 as `924b120`:

- dispositions 1 to 3 and 5 in the [technical backlog](../../technical-backlog.md)
  (TB-01 to TB-16);
- the corrected claims in `README.md` and `docs/security/threat-model.md`;
- the accepted and qualified [ADR-0028](../../../adr/0028-temporal-semantics-and-case-completeness.md)
  to [ADR-0032](../../../adr/0032-metric-provenance-and-overlays.md) and the ADR index;
- Phase 04.1 and the Phase 05 gate in the [roadmap](../../../roadmap.md).

**Sequence.**

- After the framework integration, **Phase 04.1 Hardening** is prepared as the first
  engineering cycle run entirely under framework v0.1: planning, agent orchestration,
  implementation, independent review, QA, evidence and architectural acceptance.
- Dispositions 2 and 3 are in its scope.
- **Phase 05 does not begin until Phase 04.1 is accepted.** This goes into the roadmap with
  the records.

**Why after the merge.** The files these records change exist only on Phase 04's branch,
which is never modified. The coordinator writes them on a local branch,
`review/phase-04-acceptance`, stacked on the rebuilt integration branch. It is offered as
its own documentation-only pull request after the integration pull request, so the
framework pull request keeps its scope.

## Outcome

**Recommendation: CONDITIONAL GO at `8620d0c`.** Four independent reviews found no blocker
and no defect that produces a wrong number. Every finding is minor, low or informational,
apart from one documentation claim the code does not support. The conditions are owner
decisions on four findings (below). The post-merge gates, including the complete end-to-end
suite, then run on the final integration commit. No code change is required before the
merge if the owner accepts the recommended dispositions.

| Review | Scope | Verdict |
| --- | --- | --- |
| Independent Reviewer (backend) | Engine, pipeline, service, API, migration, shared-module changes, tests, fixtures | CONDITIONAL GO, no blocker or major |
| Independent Reviewer (web) | Analytics pages, explorer time measure, contract use, accessibility, Vitest and end-to-end tests | CONDITIONAL GO, no blocker or major |
| Security Auditor | Threat model, endpoints, injection, resource exhaustion, migration, supply chain, data, secrets | CONDITIONAL GO, no critical, high or medium |
| Architect | ADR-0028 to ADR-0032, module boundaries, regression risk, exit criteria, technical debt, integration | CONDITIONAL GO, one major (documentation claims) |

Every reviewer read Phase 04 from git objects only, started from the diff and the decision
records rather than from the implementer's conversation, and ran no tests. Codex is deferred
(ADR-0033), so the Claude reviewers did the independent review. The coordinator re-checked the
five most consequential findings against the code (marked **re-verified**).

## Evidence

| Evidence | Source | Result |
| --- | --- | --- |
| `make check` on `8620d0c` | The author, recorded in the pull request | 390 API tests at 95% coverage, 145 web tests |
| End-to-end suite on `8620d0c` | The author | 33 tests, axe 0 violations |
| `npm run build`, actionlint, gitleaks, fresh clone | The author | Pass |
| `make check` on `8620d0c` merged with the framework package | EP-05 QA worker, independent of the author ([EP-05](../benchmarks/ep05/README.md)) | Exit 0: import-linter 11 contracts kept, mypy, web 152 tests, API 390 tests at 95% coverage |
| gitleaks 8.30.1 over every ref | Coordinator, 2026-12-18 ([readiness report](README.md#2-secret-scanning)) | 0 findings |
| Dependencies | Security Auditor | No change to `uv.lock`, `package-lock.json`, any `package.json`, Dockerfiles or `.github/`; the `pyproject.toml` change is import-linter contracts only |
| GitHub CI | GitHub | Never ran: the account's Actions are locked by billing (EX-1) |

**Not yet run independently:** the build and the end-to-end suite. Both run on the final
integration commit after the merge ([spec](spec-final-integration.txt)), with the stack
started under the owner's approval.

## Architecture

- **Decisions.** ADR-0028 to ADR-0032 each have context, decision, alternatives and
  consequences. They agree with each other and with the accepted ADRs, including ADR-0002
  (module dependencies recorded), ADR-0012 rule 5 (no generative models), ADR-0014, ADR-0018,
  ADR-0020, ADR-0021 and ADR-0027. The code follows them:
  - cache identity;
  - fenced publication and refusal of unsupported model versions;
  - the per-edge count invariant;
  - triggers that refuse updates of stored results;
  - exact integer statistics.

  All five are *Proposed*; Phases 02 and 03 had their ADRs accepted at review.
- **Boundaries.** Three new import-linter contracts keep analytics behind the public service
  interfaces of `event_logs` and `discovery`, and the engine free of the database, HTTP,
  queue and other modules. They hold (EP-05: 11 contracts kept). In spirit they leak:
  analytics receives discovery's ORM rows and engine types through return values, and
  `discovery.get_stored_model`, the transfer object meant for this, has no caller.
- **Regression risk to Phases 01 to 03: low.**
  - The `discovery` and `event_logs` service changes are additions only.
  - The migration is linear after `fa6d03a21330` and only adds tables, indexes and
    triggers; dataset deletion now also cascades into the analytics tables.
  - The synthetic generator refactor keeps the random-number order; the committed
    `events.csv` files are unchanged and a test ties the ground truth to the generator.
  - The explorer defaults to the frequency measure. In that mode it sends no new request,
    produces the same labels and widths as on `main`, and keeps existing URLs unchanged.
  - The worker now imports analytics, so an import error there would stop the worker from
    starting; `test_worker` covers the registry.

## Functional correctness and tests

Sound, with evidence:

- **Hand traces.** The backend reviewer recomputed four fixtures from `events.csv` and
  matched `expected.json` exactly. One example: a median of 1,500,000 and 2,000,003 µs
  rounds half-to-even to 1,750,002.
- **Engine.** Arithmetic is exact integers with Int128 sums. Durations cannot go negative,
  and every metric's eligible plus excluded counts equal those considered. Empty
  distributions are absent, never zero. Throughput is unavailable without a declared
  completion policy.
- **Cache identity.** No collision or false miss was found.
- **Jobs.** They use the shared lease protocol, unchanged in this pull request. Publication
  happens in one transaction, and all 10 stable failure codes are covered by integration
  tests.
- **Tests.** The evidence base is strong:
  - seven hand-calculated fixtures;
  - a property test against a standard-library reference (300 examples, non-ASCII case
    identifiers, ties);
  - comparison with the scenarios' own ground truth;
  - an API reconciliation of the provenance pages;
  - end-to-end tests with axe on every new page, at 1440 and 390 px.

### Exit criteria (roadmap, Phase 04)

| Criterion | Delivered | Evidence |
| --- | --- | --- |
| Metrics match hand calculations | Yes | 7 fixtures; unit and integration tests through the real pipeline |
| Metrics match an independent reference | Yes | Property test against `reference.py` (standard library only) |
| Metrics match the scenarios' ground truth | Yes, at engine level | 3 `temporal-truth.json` files; processing-time truth covers o2c "Pick goods" only |
| Each figure drills down and reconciles | **Partly** | See finding 1 |
| No duration without supporting events | Yes | No-start-events tests (unit, integration, end-to-end); non-negative invariant |
| Explorer time measure | Yes | End-to-end test, rendering benchmark, screenshots at 1440 and 390 px |
| Resource budget | **Partly** | Measured on benign logs only; see finding 5 |

## Findings

Merged across the four reviews, most significant first. Severity is the highest any
reviewer gave.

### For the owner's decision before the merge

| # | Finding | Severity | Recommended disposition |
| --- | --- | --- | --- |
| 1 | **Traceability claims exceed the code (re-verified).** `README.md` says "Each figure opens onto the cases, executions or event pairs it was computed from", and the threat model marks "Every aggregate is reconciled with its paginated observations" as Implemented. Several shown counts have no drill-down: events at shared instants, duplicate-looking events, zero-elapsed pairs, single-event cases and the lifecycle counts on the result page, and the executions count of activities without lifecycle events. Rework rows carry no event IDs (ADR-0032 says every row does). The reconciliation test covers cases, transitions, one activity's executions and rework, on one dataset. The core figures (durations, transitions, bottleneck pairs, case spans) do trace to their events | Major (claims), minor (code) | Correct the two claims in the first follow-up pull request. Record the missing drill-downs as an owned deferral, or classify those counts as quality indicators in ADR-0032 when it is accepted |
| 2 | **An end activity with a start and a complete at the case's last instant makes the case `undetermined` (re-verified).** `temporal.py` counts only finished events as ends (`finished()` excludes `start`), so the tie check at the last timestamp sees disagreement. A log with second-precision timestamps and an instant, lifecycle-recorded end step would leave every case out of throughput, reported as `undetermined / tied_last_events`, never as a wrong number. ADR-0029 already orders a start before its own complete at the same instant, so ADR-0028's tie check and ADR-0029 disagree. No fixture covers it, and the reference implementation copies the rule | Minor | Record it in ADR-0028 as a known limitation at acceptance, and fix it in a follow-up with a fixture |
| 3 | **The unknown-activity error echoes the submitted names (re-verified).** `analytics/service.py` returns "Not activities of this model: …" with the names, and `extensions.unknown_activities`. ADR-0009 says custom validators in later phases "must not put submitted values into their messages", and the threat model says errors never echo input. Impact is small: it goes back to the same local requester | Low | Fix in a follow-up (return the count only), or amend ADR-0009 deliberately |
| 4 | **ADR-0028 to ADR-0032 are Proposed**, with two gaps the architect found: no decision on result retention (each policy variant stores a full copy of the case and execution rows), and the explorer's waiting ranking is model-wide although ADR-0032's context says the explorer never describes elements outside the view. ADR-0012 rule 3 (library versions recorded with each result) is unmet, as in Phase 02 | Minor | Accept them with notes on retention, the model-wide ranking and rule 3, or keep them Proposed until the follow-up |

### Follow-ups (not merge conditions)

| # | Finding | Severity |
| --- | --- | --- |
| 5 | Worst-case worker memory not measured: the 1M-event limit assumes about 0.9 KiB per event, measured on benign logs; the adversarial log measures about 1.8 KiB per event at 188,000 events, and lifecycle-dense or long-identifier XES logs were not run at the limit. An out-of-memory kill would also stop concurrent ingestion and discovery jobs (bounded retries, no loop) | Minor |
| 6 | Filtered drill-down queries (`executions?status=`, `cases?rework=true`, `cases?order=longest&status=`) can scan a whole result per page with no statement timeout; only discovery's pair queries have one | Low |
| 7 | Jobs and results per model are unbounded in local mode, and `GET /models/{id}/analytics` is not paged. Demo mode refuses the write | Low |
| 8 | A forged cursor with a position of 2³¹ or more probably returns a generic 500 (no leak; discovery has the same pattern) | Low |
| 9 | The web app shows waiting time without the earlier execution it was measured from (`previous_completion` is in the contract, unused) (re-verified) | Minor |
| 10 | The bottleneck list shows the top 10 without saying so; the footer gives the full ranked count (re-verified) | Minor |
| 11 | The model analytics page reports partial load failures wrongly (it can state "No activity ends a case in this model" when the list failed to load) | Minor |
| 12 | The result configuration is untyped in the contract (`{[key: string]: unknown}`); the UI's completion sentence depends on its key names | Minor |
| 13 | Test gaps: the invariant test does not prove the negative-duration and model-count checks; no test for the publication conflict path or the cited `previous_event_id`; no unit test for `AnalyticsProgress` or the time-mode graph labels | Minor |
| 14 | Job machinery duplicated three ways (ingestion, discovery, analytics); analytics depends on discovery internals through return types; `get_stored_model` unused | Minor |
| 15 | README wording "ranked by where cases waited" conflicts with the glossary ("never reported as waiting"); the UI text is correct | Minor |
| 16 | Threat model upkeep: scope line still "through Phase 01", diagram stops at B6, no deletion row in B10, immutability triggers cover UPDATE only | Info |
| 17 | Nits: a 999,500 to 999,999 µs duration prints "1000 ms"; `share(1, 3000)` prints "0%"; hand-typed enumerations instead of contract types; no index on the analytics foreign keys used by cascades; `ON DELETE SET NULL` on `analytics_job.result_id` can leave a live cache key without a result after a manual delete; quantile overflow bound undocumented; roadmap says six fixtures, there are seven; Phase 03 layout tests gained 10 s timeouts | Nit |

Release blockers to carry forward: RB-8 (request rate limits) now also covers the analytics
read endpoints, and RB-6 (demo write protection) must be re-checked with the new `POST`.

## Conditions for GO

1. **The owner decides findings 1 to 4.** The recommended dispositions need no code change
   before the merge: correct the two claims and record the deferrals in the first follow-up
   pull request, and settle the ADR statuses at acceptance. If the owner prefers fixes
   first, they go on the Phase 04 branch, and only that delta needs a new review.
2. **Local evidence stands in for CI** (EX-1), as for Phases 01 to 03.
3. **After the merge, the full gates pass on the final integration commit**:
   `check_agent_config.py`, `make check`, `npm run build` and the complete end-to-end suite
   (`make up`, `make e2e`, approved by the owner on 2026-12-18), then gitleaks.
   - A failure there is fixed forward before the framework pull request is opened.
   - If the owner wants end-to-end evidence before merging, the stack would have to start
     before the merge, which the current approval does not cover.
4. **The integration branch** indexes ADR-0033 to ADR-0037 and resolves
   `docs/CODEBASE_MAP.md` by the validated EP-05 procedure. Both steps are already in the
   [spec](spec-final-integration.txt).

Production readiness is not implied: the release blockers remain open.
