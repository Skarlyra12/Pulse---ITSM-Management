# Threat model

Scope: Pulse as built through Phase 01, plus the threats that the next phases (file import,
analytics, the public demo) introduce, so their controls are designed in rather than
added later. The method is STRIDE per trust boundary. The model is reviewed at every
phase boundary.

## Deployment modes

Pulse has **no accounts, by design** ([ADR-0013](../adr/0013-public-demo-without-accounts.md)).
It runs in one of two modes:

- **Local** (the only mode until phase 10): a single-user tool. Every published port binds
  to `127.0.0.1`. The user's own event logs stay on their machine.
- **Demo** (phase 10): an anonymous, internet-facing, **read-only** deployment that holds
  only the committed synthetic scenarios. Every write is rejected server-side.

Hosting real data for several users is out of scope. Exposing a local-mode instance to a
network invalidates the ratings below.

## Assets

| Asset | Why it matters |
| --- | --- |
| Event logs (from Phase 01) | Business-confidential process data. **Resource and case attributes are often personal data**, such as employee names, customer IDs, or free text in ticket fields. GDPR or similar rules likely apply |
| Integrity of results | Decisions are made on discovered processes and metrics. A silently wrong result is a harm in itself ([ADR-0012](../adr/0012-deterministic-traceable-analytics.md)) |
| Credentials | Database and Redis passwords. Pulse stores no user credentials, because it has no accounts |
| Availability | Analyses take long; a single upload, or one demo visitor, must not be able to exhaust the system |
| Demo integrity | The public demo represents the project; defacing or altering its data would mislead visitors |
| Supply chain | Dependencies, base images and CI actions run with access to source and artefacts |

## Trust boundaries

```mermaid
flowchart LR
    browser["Browser"] -- "B1" --> web["Web (Next.js)"]
    client["API client"] -- "B2" --> api["API"]
    web -- "B3" --> api
    api -- "B4" --> db[("PostgreSQL")]
    api -- "B4" --> redis[("Redis")]
    worker["Worker"] -- "B4" --> redis
    worker -- "B4" --> db
    upload["Uploaded file<br/>(untrusted)"] -- "B5" --> worker
    ci["CI / dependencies / images"] -- "B6" --> repo["Code and artefacts"]
```

## Threats and controls

Status legend: **Implemented** (in this pull request), **Planned** (phase named),
**Accepted** (deliberately not addressed, with a reason).

### B1 and B2: users to Pulse

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| S | Someone on the network uses a local instance | Ports bound to 127.0.0.1 | Implemented |
| T, E | A demo visitor uploads, deletes or alters data | Demo mode rejects every write in the API's single write guard, not only in the UI; the demo is reset from its seed on redeploy ([ADR-0013](../adr/0013-public-demo-without-accounts.md)) | Guard implemented (Phase 01, middleware, tested on every write operation); demo deployment phase 10 |
| T | Clickjacking of the web app | `X-Frame-Options: DENY` | Implemented |
| T | Script injection into the web app | React escaping; no `dangerouslySetInnerHTML`; **a CSP with nonces is not yet set** | Partly implemented; CSP planned, phase 09 |
| I | MIME sniffing, referrer leakage | `nosniff`, `strict-origin-when-cross-origin`; no `X-Powered-By` | Implemented |
| I | `/docs` loads Swagger UI's script and CSS from `cdn.jsdelivr.net` and its favicon from `fastapi.tiangolo.com`, so the docs page runs third-party script and tells those hosts it was opened | `PULSE_DOCS_ENABLED=false` in exposed deployments, or self-hosted assets. **Not enforced by production settings validation** | Accepted for local use; self-hosting planned, phase 09 |
| D | Request floods, or visitors triggering expensive analyses | Reverse proxy rate limits; in demo mode, precomputed results and per-request bounds on analysis size and time | Planned, phase 10 |

### B3: web to API

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| I | The internal API URL leaks to browsers | API called server-side only; the URL is read at runtime and never sent to the client; the error state names no host | Implemented |
| T | A malformed or hostile API response breaks rendering | Runtime shape check of the readiness report before use | Implemented |
| S | A forged `X-Request-ID` injects into logs | Caller IDs accepted only if they match `[A-Za-z0-9._-]{1,128}`, otherwise replaced | Implemented |

### API error and health surface

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| I | Stack traces or internals in error responses | Central handlers return generic 500 problem documents; tracebacks only in server logs | Implemented |
| I | Validation errors echo submitted values, which may be sensitive | Validation problems list location, message and code, never input, except that for an unknown body member the location holds the submitted member name (analytics and discovery schemas, `extra="forbid"`; [TB-19](../engineering/technical-backlog.md), open). The analytics unknown-activity error (422) states only how many declared activities are not in the model, in its detail and in `unknown_activity_count`; no submitted name is in the body or in the captured output and logs, with names in several scripts, with quotes and 4,096 characters long (`test_requests_are_validated_before_any_job_exists`; [TB-03](../engineering/technical-backlog.md), ADR-0009) | Implemented |
| I | Readiness details reveal hostnames and user names from driver errors | Coarse details only (`unavailable`, `timed out`); the full exception is logged server-side | Implemented |

### B4: application to data stores

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| S | Development credentials used in production | Settings validation refuses to start in production with a missing or known development database password, or with non-JSON logs | Implemented |
| I | Secrets in logs or configuration errors | Settings are never logged; configuration errors name variables but never values, and drop the original exception; Celery masks broker passwords | Implemented |
| I | Secrets in Git | `.env` ignored; compose defaults are documented local-only values; gitleaks scans full history in CI | Implemented |
| T | SQL injection | SQLAlchemy bound parameters only; no string-built SQL with user input | Implemented (convention); enforced by review and Ruff's bandit rules |
| T | Malicious job payloads (Celery deserialisation) | JSON-only serialisation; pickle not accepted | Implemented |
| S, I | Redis without authentication | Not published beyond localhost; requires AUTH and TLS when deployed | Accepted for local use; planned, phase 10 |
| I | Database traffic unencrypted | Same network namespace locally; `sslmode=require` when deployed | Planned, phase 10 |
| E | Container breakout impact | API and web images run as non-root; slim images without compilers | Implemented |

### B5: uploaded event logs (Phase 01)

The largest attack surface. Phase 01 implemented the controls below; each is covered by
a test named in parentheses.

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| T, I | XML external entities in XES | `defusedxml` with DTDs, entities and external references forbidden (`test_xml_entity_attacks_are_refused_before_parsing_content`) | Implemented |
| D | Entity expansion ("billion laughs"), zip bombs, huge files | Entity expansion refused before parsing; compressed input refused by content; body limit enforced before reading (`Content-Length` required) and counted while reading (`test_bodies_longer_than_declared_are_cut_off`); upload limit while staging (`test_uploads_larger_than_the_setting_are_refused_while_staging`); record-count, field-length, nesting and JSON record-size limits; streaming readers (`test_sources.py`) | Implemented. Residual: Starlette spools a multipart body to a temporary file before the API stages it, so an accepted upload is written twice; no concurrency quota yet |
| T | CSV formula injection when results are exported back to spreadsheets | Prefix-escape cells starting with `= + - @` on export | Planned, export phase |
| I | Personal data in logs spreads into results and application logs | Event values are never logged by Pulse code, and error details never echo submitted values, including the analytics unknown-activity error (`test_requests_are_validated_before_any_job_exists` checks the response and the captured output and logs) (residual: the traceback of an unexpected database error, logged for operators, may quote a value); datasets can be deleted (local mode); pseudonymised resource views | Implemented (Phase 01) except pseudonymised views (phase 07) |
| I, T | Demo visitors submit personal or unlawful data | Uploads disabled in demo mode; the demo holds synthetic data only | Planned, phase 10 |
| T | Tampered input changes results unnoticed | SHA-256 recorded at upload and re-verified by the worker before processing (`test_a_staged_file_that_changed_is_refused`); events immutable and no event can be added after publication, by trigger (`test_published_data_cannot_be_modified`, `test_no_event_can_be_added_to_a_published_dataset`); publication cross-checks database counts against the report (`test_publication_refuses_counts_that_disagree_with_the_report`) | Implemented |
| T | Files disguised by extension | Format detected from content; a declared format must match the content (`test_binary_uploads_are_refused_by_content`) | Implemented |
| T | Path tricks through file names | The stored name derives from the job ID; the user's file name is display data only; staged files are created exclusively, mode 0600, and deleted when the job ends | Implemented |
| D | Partial or duplicate imports after crashes | Leases, idempotent claims, transactional publication ([ADR-0015](../adr/0015-ingestion-job-lifecycle.md)) | Implemented |
| T | A stale worker (paused, or redelivered under the same name) writes over the current attempt | Fencing by (owner, attempt): every write transaction starts with a conditional lease renewal that also locks the job row (`test_a_stale_attempt_cannot_write_even_under_the_same_owner_name`, `test_a_stale_attempt_resuming_cannot_discard_the_current_staging_data`, `test_a_stale_worker_resuming_after_expiry_neither_publishes_nor_cleans_up`) | Implemented |
| D | Jobs stranded by a lost queue message, and staged files left on the volume | Periodic reconciliation re-enqueues stale `pending` jobs and expired leases, and removes orphaned uploads (`test_reliability.py`) | Implemented |
| D | Concurrent imports exhaust worker memory | Worker concurrency, per-child memory recycling and a container memory limit sized from measurements; a killed attempt is retried, then ends as `attempts_exhausted` ([resource budget](../operations/resource-budget.md)) | Implemented (Compose defaults; re-measure per host) |

### B7: browsers, the web proxy and the API (Phase 01)

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| S, T | Another web page makes a visitor's browser post uploads to a local Pulse (cross-site request forgery; multipart forms skip CORS preflight) | State-changing requests carrying an `Origin` from another site are refused by the API's write guard and by the web proxy (which never forwards `Origin`) (`test_browsers_cannot_write_cross_site`, e2e `another site cannot make the browser upload through the proxy`) | Implemented |
| E | The proxy is steered to API paths outside `/api/v1` | Segments `.`, `..` and segments hiding `/` or `\\` rejected; segments re-escaped ([ADR-0016](../adr/0016-browser-api-proxy.md)); Playwright test | Implemented |
| I | An API redirect reveals the internal API address | Absolute `Location` headers reduced to their path by the proxy | Implemented |
| I | Cookies or credentials forwarded to the API | Header allow-list in both directions | Implemented |

### B8: process discovery (Phase 02)

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| D | A log with huge activity or transition cardinality exhausts a worker or the database | Explicit limits on events (checked at request time and by the worker), activities and transitions; exceeding one fails the job with a stable code, and no partial model is stored (`test_too_many_activities_fails_the_job_without_a_model`, `test_a_dataset_over_the_event_limit_is_refused_at_request_time`) | Implemented |
| D | Unbounded provenance queries or responses | Keyset pagination (≤ 500 rows), indexed queries, and a statement timeout answered with `503 provenance-timeout` (`test_a_slow_provenance_query_is_stopped_with_a_problem`); model responses hold totals only, elements are paged | Implemented |
| D | Repeated requests recompute the same model | One live job per cache key (partial unique index); a completed model is returned without reading events (`test_concurrent_identical_requests_share_one_job`) | Implemented |
| T | A stale or duplicated worker publishes a model or overwrites a newer attempt | Fenced writes on the shared lease protocol; publication in one transaction (`test_a_stale_attempt_never_publishes`, `test_a_duplicate_delivery_is_skipped`) | Implemented |
| T | A model is altered after publication, or silently differs from what the code computes | Triggers refuse updates; deterministic identities and a checksum over the canonical form, reproducible from the stored rows (`test_stored_models_are_immutable`, `test_stored_models_reproduce_the_hand_calculated_graphs_and_their_checksums`) | Implemented |
| T | A wrong model is published because of an engine defect | Invariants checked before publication; differential tests against an independent reference; hand-calculated fixtures (`test_a_model_that_breaks_an_invariant_is_never_stored`) | Implemented |
| I | A model outlives its deleted dataset, or a deletion races a publication | Models and jobs cascade with their dataset; publication holds the dataset `FOR KEY SHARE`, so a deletion waits, then removes the model (three race tests) | Implemented |
| E | Demo visitors start analytical jobs | The central write guard refuses `POST /datasets/{id}/discoveries` in demo mode like every write (enumerated by the demo-mode route test) | Implemented |

### B9: graph views and the explorer (Phase 03)

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| D | A view request returns a response too large to send or draw | Rendering budgets on visible activities and transitions (300 / 1,500 by default); a larger view is refused whole with `422 graph-view-too-large` and a filter that fits, never streamed or cut (`test_an_oversized_view_is_refused_with_a_filter_that_fits`, unit and integration; e2e "a view too large to draw is refused whole"). Measured: the 2,000 / 80,000 stress model sent whole is 13.9 MB and crashed the tab ([ADR-0025](../adr/0025-rendering-budgets-and-degradation.md)) | Implemented |
| D | Repeated view requests for a very large model load its whole stored graph each time: about 0.23 s for 2,000 / 80,000, refused or filtered, of which about 0.19 s holds the API's single event loop | Read-only, bounded by the discovery limits (≤ 5,000 / 100,000 elements); no caching yet ([ADR-0027](../adr/0027-view-identity-cursors-and-caching.md)). The demo serves only small seeded models and refuses imports. Request rate limits in front of the demo are mandatory, release blocker RB-8 | Accepted residual risk |
| T | A client injects a query, a graph expression or SQL through the view filter | The filter is two integers validated by the API (1 to 2³¹ − 1, `422` otherwise; `test_invalid_view_filters_are_problems`); views are computed in memory from the stored model by a pure function, never from a client-supplied expression | Implemented |
| T | A crafted explorer URL breaks the page or selects arbitrary input | URL state is parsed strictly (`a.`/`t.` and a lowercase UUID; thresholds as plain decimal digits; `measure` and `analytics` likewise). An unreadable threshold loads nothing until corrected; an unreadable selection, mode, measure or result is ignored and reported (`explorer.test.ts`, F-14) | Implemented |
| I | A refusal or validation error exposes database internals | Every error is an RFC 9457 problem from the central handlers ([ADR-0009](../adr/0009-error-model-rfc9457-problem-details.md)); the refusal carries only counts, budgets and a filter | Implemented |
| D | A view within budget still freezes the browser | Layout in a Web Worker (ELK, [ADR-0024](../adr/0024-graph-layout-elk-in-a-worker.md)); a failed, unreadable or unanswered layout (60 s) is reported, not waited on; measured up to 300 / 1,350: one main-thread task of 50 to 84 ms at first render, then 60 frames a second. Without a working worker, only views within a separate main-thread budget (60 / 200 by default) are arranged on the page; larger ones are offered as the list (F-13; `useLayout.test.ts`, end-to-end tests with workers blocked and failing) | Implemented |
| D | A malformed shared link makes the explorer request the complete view, the costliest one | A threshold that is not a count loads nothing until corrected; the API applies the same plain-digits rule (F-14; `test_invalid_view_filters_are_problems`, explorer tests across reload, Back and Forward) | Implemented |
| T | Layout positions are taken for process data | Positions are never sent to the server or stored; the page says they are a visual arrangement only | Implemented |
| E | Demo visitors change data through the explorer | The explorer only reads (`GET` view, model and provenance endpoints); the demo write guard is unchanged | Implemented |

### B10: process analytics (Phase 04)

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| D | A large dataset exhausts a worker's memory or time | Event limit checked at request time and by the worker (`PULSE_ANALYTICS_MAX_EVENTS`, 1,000,000, sized from the measured peak so that two concurrent jobs fit the worker's memory limit); one job per worker process; lease, bounded attempts, stable failure codes; peak memory measured per log size ([benchmark](../benchmarks/phase-04-analytics.md)); `test_event_limits_are_enforced_at_request_and_in_the_job` | Implemented |
| D | Drill-down over a large result scans too much | Keyset pagination, at most 500 rows a page, cursors scoped to their list (`test_cursors_belong_to_their_own_list`). The cases, executions and rework lists, including their filtered forms, run under `SET LOCAL statement_timeout` with the setting discovery uses (`PULSE_PROVENANCE_TIMEOUT_MS`, 5 s by default); a stopped query answers `503 provenance-timeout` (`test_a_drill_down_that_outlasts_the_provenance_timeout_is_a_problem`, which holds a table lock so that an unbounded query would wait). The timeout bounds the time of a page, not the rows a filter must scan: no new index or partial index was added, so a filtered page over a very large result can be refused with the 503. The transitions and activities lists page stored aggregates, bounded by the model's size, and have no timeout of their own; pairs come from discovery's bounded provenance queries with their statement timeout. No rate limit: release blocker RB-8 stays open ([TB-05](../engineering/technical-backlog.md)) | Implemented (statement timeout); rate limits planned, phase 10 |
| T | A forged cursor key reaches SQL out of range and causes a server error, or echoes input | A cursor is accepted only for its own list, and its integer parts are range-checked before any query: outside the signed 64-bit range, or, for an analytics position or a discovery rank (`Integer` columns), above 2³¹ − 1 or negative, or a negative span in a longest-first cases cursor, the API answers `400 invalid-cursor` with a fixed message that never contains the cursor. This holds for the analytics and discovery lists (`test_an_integer_outside_64_bits_is_refused`, `test_an_integer_inside_64_bits_is_accepted`, `test_a_forged_integer_cursor_is_refused_not_a_server_error`, `test_a_forged_rank_cursor_is_refused_not_a_server_error`; the negative span by `test_a_negative_longest_first_cursor_is_refused`, the upper bound by `test_the_largest_32_bit_position_is_a_valid_cursor_on_every_integer_keyed_list`). The cursor is not signed: a client can build any in-range key for its own list, which only moves its own page and exposes nothing ([TB-07](../engineering/technical-backlog.md)). Residual, read from the code and not reproduced against a running API, so it can happen: the event list (`EventCursor.decode`) and the rejections list (`decode_rejection_cursor`) convert the sequence with `int()` and do not bound it, although `source_sequence` is an `Integer` column, and `decode_cursor` (`pagination.py`) does not catch the `RecursionError` that a deeply nested JSON cursor raises. Either can end in a generic 500 that exposes nothing. Both predate Phase 04.1 ([TB-18](../engineering/technical-backlog.md), open) | Partly implemented (TB-18 open) |
| T | A stale or duplicated worker publishes a result, or overwrites a newer attempt | Fenced writes on the shared lease protocol; publication in one transaction under the dataset lock (`test_a_stage_that_outlasts_its_lease_is_fenced_at_publication`, `test_concurrent_workers_compute_a_job_once`, `test_a_duplicate_delivery_is_skipped`) | Implemented |
| T | A result describes other events than its model, or a model from another discovery version | Every transition's pair count must equal the model's; supported model versions are declared and checked at request and in the job (`test_events_that_do_not_reproduce_the_model_are_never_stored`, `test_models_from_another_discovery_version_are_refused`) | Implemented |
| T | A stored result is altered after publication | Triggers refuse every UPDATE of every result table (`test_stored_results_are_immutable`); the checksum covers every observation row | Implemented |
| R | A figure cannot be traced to its events | Durations, transitions, bottleneck pairs and case spans are reconciled with their paginated observations, which carry event IDs (`test_every_aggregate_reconciles_with_its_observations` covers cases, transitions, one activity's executions and rework, on one dataset; [ADR-0032](../adr/0032-metric-provenance-and-overlays.md)). Not yet: the result page's quality and lifecycle counts, event IDs on rework rows, and the executions of activities without lifecycle events ([TB-01](../engineering/technical-backlog.md), deferred at review 04) | Partly implemented (TB-01 deferred) |
| I | Provenance shows resource names, which can name people | Executions list the resources the log recorded, as the event pages already do; the demo serves only synthetic, fictional names (ADR-0013). Imported logs stay on the local deployment | Accepted (local mode) |
| E | Demo visitors start computations | `POST /models/{id}/analytics` is a write: refused in demo mode by the single write guard, which enumerates every documented write operation (`test_http_guards.py`) | Implemented |
| D | An overlay request for a large model is as costly as its view | It computes the same bounded view, refused the same way when too large, plus two indexed reads; covered by the rate limits of RB-8 | Accepted residual risk |

### B6: supply chain and CI

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| T | Compromised or moved Action tags | Every third-party Action pinned to a full commit SHA | Implemented |
| E | Workflow token misuse | `permissions: contents: read`; `persist-credentials: false` on checkout | Implemented |
| T | Dependency drift or confusion | Lockfiles (`uv.lock`, `package-lock.json`) installed with `--frozen` / `npm ci`; Dependabot for updates | Implemented |
| T | Vulnerable dependencies | Dependabot alerts and update PRs; `npm install` reported 0 known vulnerabilities at creation | Implemented (monitoring) |
| I | License contamination | `THIRD_PARTY_NOTICES.md` generated from the lockfiles, verified by `make check` (`notices-check`); unreviewed licenses fail the generator | Implemented |
| I | License obligations missed when images are distributed | Obligations recorded per license family, license files kept in both images, sharp's LGPL binaries removed from the web image ([license compliance](../engineering/license-compliance.md)); remaining items are release blocker RB-7 | Partly implemented |
| I | License notices lost from minified browser bundles (React Flow, ELK under EPL-2.0) | The web app serves the generated notices at `/third-party-notices`, linked from every page, with the source location of each copyleft package delivered to browsers | Implemented |
| T | Base image drift | Base images pinned by tag; Dependabot watches them. Digest pinning: planned | Partly implemented |

## Residual risks: decisions from the Phase 00 review (2026-12-14)

1. **No authentication: accepted**, only for loopback-bound local mode and the synthetic,
   read-only public demo ([ADR-0013](../adr/0013-public-demo-without-accounts.md)).
2. **Swagger UI assets from a third-party CDN: must be fixed before the public release**
   (blocker RB-1).
3. **No content security policy: must be fixed before the public release** (RB-2).
4. **Unencrypted traffic inside the Compose network: accepted for local development
   only.**

Accepted exceptions and every public-release blocker are tracked in
[exceptions and release blockers](../engineering/exceptions-and-release-blockers.md).
