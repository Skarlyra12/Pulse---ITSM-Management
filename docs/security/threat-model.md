# Threat model

Scope: Pulse as built through Phase 06, plus the threats that later phases (such as the
public demo) introduce, so their controls are designed in rather than added later. The
method is STRIDE per trust boundary. The model is reviewed at every phase boundary.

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
    model["Reference model document<br/>(untrusted)"] -- "B12" --> api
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
| I | Secrets in logs or configuration errors | Settings are never logged; configuration errors name variables but never values, and drop the original exception; Celery masks broker passwords; a logged traceback records no local variables of a frame, in either log format, so the connection parameters that the frames of SQLAlchemy and psycopg hold on a failed connection are not written (`test_a_failed_database_connection_does_not_log_the_password`, `test_a_logged_traceback_has_its_frames_and_no_local_variables`, `test_a_console_traceback_prints_no_local_variables`, with a made-up password; fixed on 2026-12-25, [TB-39](../engineering/technical-backlog.md)). **Not covered:** the text of a driver's error is logged as it is; a refused connection was seen to name no password, other texts were not searched | Implemented for settings, configuration errors and tracebacks; error texts open (TB-39) |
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
| I | Personal data in logs spreads into results and application logs | Event values are never logged by Pulse code, and error details never echo submitted values, including the analytics unknown-activity error (`test_requests_are_validated_before_any_job_exists` checks the response and the captured output and logs) (residual: the text of an unexpected database error, logged for operators, may quote a value in PostgreSQL's `DETAIL` and `CONTEXT` lines; since 2026-12-25 the log records no local variables of a frame and no statement parameters, [TB-39](../engineering/technical-backlog.md)); datasets can be deleted (local mode); pseudonymised resource views | Implemented (Phase 01) except pseudonymised views (phase 07) |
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
| S, I, T | A hostile page rebinds its own host name to 127.0.0.1 (DNS rebinding), so that its requests carry a matching `Origin` and `Host`: it can read results, case IDs among them, and write | **None.** The write guard and the web proxy compare `Origin` with the request's own `Host`, and no list of allowed hosts exists (read from the code by the security audit of Phase 06, not reproduced). Older than Phase 06 and in every module ([TB-41](../engineering/technical-backlog.md)) | Open (TB-41) |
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
| I | A model outlives its deleted dataset, or a deletion races a publication | Models and jobs cascade with their dataset; publication holds the dataset with a row lock that renders `FOR NO KEY UPDATE` ([TB-33](../engineering/technical-backlog.md)), so a deletion waits, then removes the model (three race tests) | Implemented |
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

### B11: process variants (Phase 05)

The boundary runs from the browser and API clients to the variant paths under `/api/v1`, and
from there to the worker, which computes groupings, comparisons of two case filters and
clusterings ([module](../architecture/domain-modules.md#6-process-variants-built-in-phase-05),
[ADR-0039](../adr/0039-variant-semantics-completed-activities-in-source-order.md) to
[ADR-0042](../adr/0042-variant-clusters-around-representatives.md)). What it adds to protect:

- **Stored results** (nine tables). They hold case IDs and activity names, which can name
  people or say what a business does, and they are a second copy of that data until the
  dataset is deleted.
- **What a result claims.** "New", "disappeared" and "near-identical" are read as facts.
- **Availability.** Three new requests start work in the worker, and some reads compute on
  every request.

Untrusted inputs: the case filters (times and activity names), the query parameters, cursors,
and the names that came from an imported log.

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| D | A large dataset exhausts a worker | Event limit at request time and in the worker (`PULSE_VARIANTS_MAX_EVENTS`, 1,000,000); lease, bounded attempts, stable failure codes (`test_the_event_limit_is_refused_at_the_request_and_in_the_worker`, `test_attempts_are_bounded`). The highest peak measured for one attempt was 727.0 MiB, a grouping of a million events with 64-character names; comparisons and clusterings of that log were not measured ([benchmark](../benchmarks/phase-05-variants.md)); two attempts at once were not measured | Implemented |
| D | A comparison or a clustering runs without end | Compared steps are capped (5,000,000; variants left over are `not_checked`, and the result says the limit was reached: `test_where_the_limit_is_reached`). Clustering takes at most 1,000 variants of at most 200 steps and states what it left out (`test_one_variant_more_than_a_thousand_leaves_the_rare_one_out`, `test_two_hundred_steps_take_part_and_one_more_does_not`). The two cluster settings cannot be set above 10,000 and 1,000 (`test_variant_settings_are_bounded`). A clustering renews its lease while it computes, and a lost lease stores nothing (`test_the_lease_is_renewed_during_a_computation_longer_than_it`, `test_a_lost_lease_ends_the_computation_and_stores_nothing`). A comparison does not renew its lease (600 s): at the default limit it took at most 1.34 s, but its setting has no ceiling, so a much higher one could outlast the lease and be computed again, up to the bounded attempts. A clustering at both default budgets took at most 2.59 s ([benchmark](../benchmarks/phase-05-variants.md)); the ceilings were not measured | Implemented at the default settings |
| D | A list or a lookup scans too much | Keyset pages of bounded size (`test_requests_for_what_does_not_exist_or_is_not_valid_are_problems`); reads run under `PULSE_PROVENANCE_TIMEOUT_MS` and answer `503 provenance-timeout` (`test_a_list_that_outlasts_the_provenance_timeout_is_a_problem`). A filtered ranking or case list reads every case of the grouping: with 98,040 cases, a filtered ranking page took at most 79.3 ms at the median, and single requests up to 161.9 ms ([benchmark](../benchmarks/phase-05-variants.md)). Concurrent load was not measured. **Not covered:** the timeout bounds a statement, not the size of an answer. Pages are bounded in rows, not in bytes, the repeated activities of one variant are one list, and the ranking and comparison pages of the web application load every activity name, so a log with very many or very long names makes large answers ([TB-22](../engineering/technical-backlog.md)) | Partly implemented (statement timeout; TB-22 open); rate limits planned, phase 10 |
| D | Repeated differences of two long variants load the API | A difference is computed on request, in a worker thread, and refused above the step budget before anything is computed (`test_a_difference_is_computed_off_the_loop_up_to_the_budget_and_refused_above_it`). Measured at 200 steps: at most 7.9 ms at the median ([benchmark](../benchmarks/phase-05-variants.md)). The statement timeout does not cover the computation, and a raised budget was not measured. No rate limit (RB-8) | Accepted residual risk |
| D | Many distinct requests fill the worker queue and the disk | Identical requests share one job and one result (`test_concurrent_identical_requests_share_one_job`, `test_periods_are_exact_to_the_microsecond_and_two_spellings_share_one_result`). **Not covered:** the jobs share the worker with imports, discovery and analytics; every distinct pair of filters is a new comparison; nothing caps live jobs or stored results, and nothing removes them before the dataset is deleted (retention, [TB-06](../engineering/technical-backlog.md)). One stored comparison measured 17.65 MB with 98,039 rows, and a grouping of a million events with 64-character names 82.8 MB ([benchmark](../benchmarks/phase-05-variants.md)). No rate limit (RB-8). Demo mode refuses all three requests | Accepted for local use; rate limits planned, phase 10 |
| T | A filter injects SQL, or an ambiguous filter changes what is counted | Names are matched exactly against the grouping's activities and reach SQL as bound parameters; times need an offset and are refused when they cannot be exact (`test_a_refused_filter_names_a_rule_or_a_count_and_never_what_was_submitted`, `test_a_filter_without_a_normalised_form_is_refused`, `test_names_are_matched_exactly`); at most 50 names a list, and a comparison's body is within the 1 MiB request limit (`test_bodies_longer_than_declared_are_cut_off`) | Implemented |
| T | A forged cursor reaches SQL, or moves to another list | A cursor is accepted only for its own list and filter, integers are range-checked, and a lone surrogate or a NUL is refused as `400 invalid-cursor` (`test_cursors_belong_to_their_own_list`, `test_a_forged_cursor_is_a_bad_request_and_never_a_server_error`, `test_the_largest_positions_are_valid_cursors_that_end_a_list`). The surrogate check is in the variant lists only: the older lists share the decoder and were not changed; their open cursor defects are [TB-18](../engineering/technical-backlog.md), whose row does not yet name this case | Implemented |
| T | A stale or duplicated worker publishes a result | Fenced writes on the shared lease protocol; publication in one transaction (`test_a_stale_attempt_writes_nothing_and_a_later_one_completes_the_job_once`, `test_the_publishing_transaction_is_fenced_too`, `test_concurrent_workers_compute_a_job_once`, `test_a_duplicate_delivery_is_skipped`) | Implemented |
| T | A wrong result is stored because of an engine defect | Invariants checked before publication (`test_each_invariant_failure_stores_nothing`); hand-calculated fixtures and an independent reference (`test_the_fixtures_are_served_as_they_were_worked_out_by_hand`, `test_random_logs_with_fixed_seeds_give_the_same_comparison`, `test_random_variants_with_fixed_seeds_give_the_same_clusters`). The invariants do not catch every error: two wrong cluster assignments pass them and are caught only by the reference (`test_the_two_mistakes_that_the_invariants_miss_are_reported`) | Implemented |
| T | A stored result is altered, or an old one changes its meaning after new code | Triggers refuse updates (`test_stored_results_are_immutable`, `test_stored_comparisons_are_immutable_and_their_constraints_refuse_wrong_rows`, `test_stored_clusterings_are_immutable_constrained_and_leave_with_the_dataset`); recomputation with another checksum overwrites nothing (`test_recomputing_a_stored_grouping_with_another_checksum_overwrites_nothing`); a stored comparison opens unchanged beside newer versions (`test_a_stored_comparison_opens_unchanged_beside_newer_versions`) | Implemented |
| T | An unrecorded order, or a cluster, is read as a proven fact | A comparison calls a variant undetermined when another order of the same events could explain it, and marks unsure common variants (`test_the_same_process_exported_in_another_order_has_nothing_new`); the API describes a cluster by the distance to its representative and states that two members can be twice as far apart (`test_the_contract_states_the_guarantee_and_claims_no_more`) | Implemented |
| I | An error or a job's failure text repeats a name or a case ID | Refusals give rules and counts (`test_a_refused_filter_names_a_rule_or_a_count_and_never_what_was_submitted`); a failed job stores a fixed text (`test_an_unexpected_error_fails_the_job_without_a_name_or_a_case`). Residual: the worker logs the traceback of an unexpected or transient error, whose text may quote a value; the local variables of its frames and the statement parameters are no longer logged (2026-12-25, [TB-39](../engineering/technical-backlog.md)); that test checks the job, not the log. An unknown member of a comparison's body is repeated in the error location ([TB-19](../engineering/technical-backlog.md), open) | Partly implemented (TB-19 open) |
| I | Activity names in a filter's address reach logs | The API's access log records the path without the query (read from `observability.py`; no test of its own). The names stay in the browser's history, and a proxy in front of Pulse could log them | Accepted (local mode) |
| I | Results outlive a deleted dataset | Jobs and results cascade with the dataset; publication holds the dataset against deletion (`test_deleting_the_dataset_removes_the_grouping_its_rows_and_its_jobs`, `test_a_dataset_deleted_during_the_computation_stores_nothing`, `test_a_deletion_during_publication_waits_and_then_removes_the_grouping`, `test_a_deletion_takes_comparisons_along_and_one_during_the_job_stores_nothing`) | Implemented |
| E | Demo visitors start computations | The three `POST`s are writes, refused by the single write guard (`test_every_state_changing_route_is_refused_in_demo_mode`, `test_demo_mode_refuses_requests_and_serves_what_was_prepared`) | Implemented |
| T | Another site makes a browser start computations | The write guard refuses a state-changing request with a foreign `Origin` (`test_browsers_cannot_write_cross_site`, on an ingestion path; the guard is in front of every route) | Implemented |

Case IDs are shown in case lists, as the event pages already show them.

### B12: reference models and conformance checking (Phase 06)

The boundary runs from the browser and API clients to the reference-model and conformance paths
under `/api/v1`, and from there to the worker, which checks a dataset against a model
([module](../architecture/domain-modules.md#7-conformance-checking-built-in-phase-06),
[ADR-0044](../adr/0044-reference-models-are-declared-block-models.md) to
[ADR-0046](../adr/0046-conformance-results-per-form-with-budgets.md), proposed until the phase is
accepted). A reference model is a new kind of input. It arrives in the request body, not as a
staged file, so the path and staging threats of B5 do not apply. What it adds to protect:

- **Stored models and results** (seven tables). They hold activity names, which can say what a
  business does, and case IDs, which can name people. A model belongs to no dataset.
- **What a result claims.** "Conforming" and "deviating" are read as facts, and a deviation as
  what happened.
- **Availability.** The API reads a model document itself, and a check starts work in the worker.

Untrusted inputs: the model document, the body of a check request, query parameters, cursors, and
the names that came from an imported log.

Not measured yet: the benchmark of this phase has not run. That covers the time of an import at
its limits, the time, memory and storage of a check, and the query plans. The figures below come
from the tests, from the settings, or from the measurements named beside them.

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| D | A huge or deeply nested model document | A body over `PULSE_REFERENCE_MODEL_MAX_BYTES` (262,144) is refused unread with `413 body-too-large` (`test_a_body_over_the_limit_is_refused_and_one_at_the_limit_is_read`, `test_bytes_at_the_limit_and_one_above`). Limits of 1,000 blocks and depth 32, and a count of nesting before parsing (`test_blocks_at_the_limit_and_one_above`, `test_depth_at_the_limit_and_one_above`, `test_lists_that_are_one_too_deep_are_refused_before_parsing`, `test_a_document_nested_very_deep_is_too_deep`) | Implemented |
| D | A model whose states multiply | Rule 11 of ADR-0044: at most 10,000 built states and 200,000 transitions, with one reading for each transition (`test_fourteen_activities_in_parallel_have_too_many_built_states`, `test_thirteen_choices_in_parallel_have_too_many_transitions`, `test_one_reading_per_transition`, `test_the_limit_that_the_walk_passes_first_is_named`) | Implemented |
| D | A model of little text whose built states are each very large, such as a parallel block of *n* branches that each begin with the same activity | Rule 11 has a third count, the size of one expression (its activity occurrences when written out), at most twice the block limit: 2,000 at the default. An expression above it is refused while it is formed and never kept, and the model's own expression is compared before anything is read (`test_branches_with_one_first_activity_are_refused_for_their_size`, `test_an_expression_above_the_limit_is_built_no_further`, `test_what_the_size_limit_accepts_and_refuses`; hand fixtures `refused-size-*`, `accepted-size-*` and `refused-built-states-before-size` in `datasets/synthetic/conformance-fixtures/`, run by `test_a_refused_fixture_is_refused_with_its_answer` and `test_a_model_fixture_has_its_counts_states_and_canonical_form`). This is [ADR-0044](../adr/0044-reference-models-are-declared-block-models.md)'s amendment of 2026-12-25, which goes to the owner for confirmation at G2. **Still open:** nothing caps imports that run at the same time (RB-8); the limit follows the block limit and is 20,000 at that setting's ceiling, not measured there; the time that one reading takes near the limit is not timed in committed evidence | Implemented; concurrent imports open (RB-8) |
| D | An import holds the API | The document is read off the event loop (`test_a_document_is_read_off_the_event_loop`). **Not covered:** nothing caps imports that run at the same time. How long an import at the limits takes, and what it does to another request meanwhile: not measured yet, the benchmark of this phase has not run | Partly implemented |
| D | A model that never ends a repetition | A repetition of a block that has the empty run is refused (`test_a_repeat_of_what_has_the_empty_run_is_refused`) | Implemented |
| T | A model document that two readers understand differently | Rules 2 to 6: one JSON value in UTF-8, no duplicate member, one strict shape, no number but the version, names compared exactly (`test_a_refused_fixture_is_refused_with_its_answer`, `test_a_repeated_member_is_reported_through_the_formats_members_only`, `test_any_number_but_1_as_written_is_another_version`, `test_names_at_their_limits_and_one_above`) | Implemented |
| D | A large dataset, a wide model or many steps at one instant exhaust a worker | Event limit at the request and in the worker (`PULSE_CONFORMANCE_MAX_EVENTS`, 1,000,000: `test_a_dataset_over_the_event_limit_is_refused_with_the_limit`, `test_a_failed_job_stores_the_fixed_text_of_its_code_and_nothing_else`); four budgets with ceilings, where a limit gives `undetermined` or deviations "not listed", never a made-up verdict (`test_a_limit_gives_neither_a_verdict_nor_an_explanation`, `test_a_check_is_completed_at_its_pairs_and_not_one_below`, `test_a_form_far_beyond_the_size_budget_is_left_out_at_once`, `test_conformance_settings_are_bounded`); the lease is renewed inside one form, and a lost lease stores nothing (`test_a_computation_longer_than_its_lease_keeps_it`, `test_an_attempt_that_loses_its_lease_stores_nothing`); bounded attempts (`test_an_exhausted_job_ends_as_failed_with_this_text`). None of these bounds the deviation rows, whose number multiplies with the cases; they have a limit of their own (next row). Peak memory and time at size: not measured yet, the benchmark of this phase has not run | Implemented; values initial |
| D | The deviation rows of a result fill the worker's memory and the disk | The alignment budgets do not bound them: they are spent once per form, and a form's rows are its cost times its cases, so without a limit a sequence of 999 activities and 1,000,000 cases of one step would give about 10^9 rows (found by the security audit and the review of the whole branch). **A limit of their own, since 2026-12-25** (`PULSE_CONFORMANCE_MAX_DEVIATION_ROWS`, 500,000, ceiling 10,000,000): the alignment step adds each form's extra and missing moves times its cases before it writes one down, and the first form that takes the sum above the limit ends the job as failed with `too_many_deviations` at its first attempt; nothing is stored, no row is cut and no verdict is given (`test_one_row_above_the_limit_is_refused_before_the_rows_of_that_form`, `test_few_events_against_a_long_model_are_refused_at_the_initial_limit`, `test_a_check_with_one_deviation_row_above_the_limit_ends_at_its_first_attempt`, `test_a_check_with_exactly_the_limit_of_deviation_rows_is_published`). The value is derived from measurements of two shapes on the bare machine, with a margin of about 14 MiB under the memory target in the worse one; a whole attempt in the container is not measured yet, the benchmark holds both shapes. **Not covered:** within the limit the rows are stored, and nothing removes them before their dataset is deleted (TB-06); an operator can raise the limit to a value the machine cannot hold ([TB-38](../engineering/technical-backlog.md), closed; [ADR-0046](../adr/0046-conformance-results-per-form-with-budgets.md), amendment of 2026-12-25) | Implemented; the value is initial until the benchmark confirms it |
| D | Many distinct requests fill the queue and the disk | Identical requests share one job and one result (`test_a_request_is_a_job_that_identical_requests_share`, `test_concurrent_identical_requests_share_one_job`, `test_two_workers_given_one_job_publish_one_result`). **Not covered:** nothing caps live jobs, models or stored results, and nothing removes a result before its dataset is deleted ([TB-06](../engineering/technical-backlog.md)). No rate limit (RB-8). Demo mode refuses all three writes | Accepted for local use; rate limits planned, phase 10 |
| D | A list scans too much or answers too much | Keyset pages of bounded size; every read runs under `PULSE_PROVENANCE_TIMEOUT_MS` and answers `503 provenance-timeout` (`test_a_list_that_takes_too_long_is_stopped`, `test_a_read_that_takes_too_long_is_stopped`). The two tests exercise nine of the thirteen reads: the results of a dataset and of a model, and the activities, forms, one form, its steps, its alignment, the cases and the deviations. The model list, one model, the job and the result rest on the code. **Not covered:** an answer is bounded in rows, not in bytes ([TB-22](../engineering/technical-backlog.md)). Several narrowings have no index of their own ([TB-31](../engineering/technical-backlog.md)); query plans and cost at size: not measured yet, the benchmark of this phase has not run | Partly implemented (statement timeout; TB-22 open); rate limits planned, phase 10 |
| T | A wrong result is stored because of an engine defect | Invariants checked before publication (`test_each_invariant_fails_on_a_corrupted_result`, `test_an_invariant_that_does_not_hold_stores_nothing`); hand fixtures, hand verdicts written before the engine and an independent reference (`test_every_log_fixture_against_its_values_and_the_reference`, `test_the_noisy_logs_get_the_hand_verdicts`, `test_random_logs_get_the_answers_of_the_reference`: 250 random models of at most 6 activity blocks, 3,500 cases, under the default budgets; small budgets in `test_a_limit_gives_neither_a_verdict_nor_an_explanation`). The invariants check that an alignment is valid, not that it is the shortest or the canonical one | Implemented |
| T | A stored result or model is altered, or an old result changes its meaning after new code | Triggers refuse updates (`test_a_result_and_its_tables_cannot_be_changed`, `test_a_stored_model_cannot_be_changed`); the checksum covers the content of every table and names the configuration (`test_the_checksum_covers_the_content_and_names_the_configuration`); a recomputation with another checksum overwrites nothing (`test_a_recomputed_result_is_the_stored_one_and_a_different_one_fails_the_job`); a result of an earlier version stays readable beside the new one (`test_a_result_of_an_older_version_stays_beside_the_new_one`) | Implemented |
| T | A stale or duplicated worker publishes a result, or half a result is stored | Fenced writes on the shared lease protocol; one publishing transaction that holds the job, the dataset and the model (`test_an_attempt_overtaken_after_its_last_heartbeat_does_not_publish`, `test_an_attempt_that_another_has_overtaken_writes_nothing`, `test_publication_holds_the_job_the_dataset_and_the_model`, `test_a_publication_that_fails_halfway_stores_nothing`) | Implemented |
| T | A model is deleted while a result or a live job names it | The deletion locks the model row before it counts what names it, and a request locks it `FOR KEY SHARE` when it adds the job (`test_a_model_that_a_result_or_a_live_job_names_is_not_deleted`, `test_a_model_is_locked_while_what_names_it_is_counted`, `test_a_request_waits_for_a_deletion_that_holds_the_model`, `test_a_deletion_waits_for_a_request_that_holds_the_model_and_is_then_refused`) | Implemented |
| T | A deviation, or a verdict, is read as more than the log supports | A case that only some orders explain, or that a limit left unchecked, is `undetermined` with its reason, and a deviating case that may be incomplete is marked (`test_every_log_fixture_against_its_values_and_the_reference`, `test_every_list_of_a_fixture_is_what_was_computed_by_hand`). The pages say the rest. The result page and the page of a case with a verdict say that a deviating case does not show that the work went wrong (owner, G1; `page.test.tsx` "gives the three verdicts with every denominator, zero counts included", `behind.test.tsx` "gives the verdict, its sentence, the form and each deviation with its records"). Under each list of deviations, of a form and of a case, stands the sentence that this is one explanation and another can be equally short, and a second sentence where steps share an instant (`behind.test.tsx` "says the verdict, the cases, the steps and one alignment of a deviating form", "keeps the steps of one instant together and says that their order is not explained", "names a deviation %s, on the form and on the case"). An instant is never shown in part, in a shortened line or across two pages (`behind.test.tsx` "ends a shortened line before an instant that does not fit whole", "shows a first instant that alone is longer than the cut, whole", "holds back an instant of steps that the next page completes, and counts what is shown", "holds back an instant of moves that holds a missing step across two pages", "never splits an instant in the alignment line"). The web tests are in `apps/web/src/components/conformance/`, except `page.test.tsx` in `apps/web/src/app/conformance/[id]/` | Implemented |
| T | A forged cursor, or parameters that cannot be combined, reach SQL | A cursor is accepted only for its own list and parameters, integers are range-checked and a lone surrogate or a NUL is refused; impossible combinations are refused with the rule (`test_a_cursor_that_a_list_did_not_issue_is_refused`, `test_a_cursor_holds_only_for_the_value_of_every_parameter_it_was_issued_with`, `test_parameters_that_cannot_be_combined_are_refused_with_the_rule`) | Implemented |
| I | An error, a failure text or a log line of Pulse's own repeats an activity name, a case ID or a submitted value | A refusal of the import holds the rule, limit, count and a position cut to the format's own members; a failed job stores a fixed text for its code (`test_no_answer_holds_a_submitted_value`, `test_no_refusal_and_no_log_line_holds_a_submitted_value`, `test_an_import_that_cannot_be_stored_does_not_quote_the_document`, `test_a_failed_job_stores_the_fixed_text_of_its_code_and_nothing_else`, `test_an_activity_that_the_result_does_not_have_is_refused_by_number`, `test_a_value_that_a_parameter_does_not_take_is_refused_without_quoting_it`, `test_a_body_that_is_not_the_request_is_refused_without_quoting_it`) | Implemented for answers, job texts and the lines these tests read; tracebacks are the next row |
| I | A traceback in the JSON log holds a submitted document, an activity name, a case ID or the database password | Until 2026-12-25 `pulse/observability.py` configured structlog's `dict_tracebacks`, which records the local variables of each frame, and on a failed database connection the frames of SQLAlchemy and psycopg hold the connection parameters with the password (found by the security audit from the sources). **Since then** a logged traceback records no local variables, in the JSON and in the console format, and both database engines hide the bound parameters of a statement in their errors (`tests/unit/test_log_redaction.py`: a made-up marker as local variable, as password of a refused connection and as bound value is in no log line). **Not covered:** the exception text is still logged, and PostgreSQL's `DETAIL` and `CONTEXT` lines can quote row data, for example in a data error during `COPY`; Alembic's own engine does not hide parameters. That is older than this phase, is platform-wide and reaches B4, B5 and B11 too. The logs stay on the local machine ([TB-39](../engineering/technical-backlog.md), open for the error texts, before a public demo) | Partly implemented: locals and parameters; error texts open (TB-39) |
| I | A model says what a business does | It stays on the local deployment, like the logs. The demo is to hold the three synthetic scenarios only | Accepted (local mode); demo seeding planned, phase 10 |
| I | Results outlive a deleted dataset, or a read sees half of a deleted result | Jobs and results cascade with the dataset, and publication holds the dataset (`test_results_and_jobs_leave_with_their_dataset_and_then_the_model_can`, `test_a_dataset_deleted_under_an_attempt_takes_the_job_with_it`); a result deleted during a read answers its 404 (`test_a_result_deleted_between_the_statements_of_a_read_is_not_found`). Models are not removed with a dataset | Implemented |
| E | Demo visitors import or delete models, or start checks | The three writes are refused by the single write guard; the reads are served (`test_every_state_changing_route_is_refused_in_demo_mode`, `test_demo_mode_refuses_both_writes_and_serves_the_reads`, `test_demo_mode_refuses_the_request_and_serves_what_is_stored`, `test_demo_mode_serves_the_seven_reads`) | Implemented |
| T | Another site makes a browser import, delete or check | The write guard refuses a state-changing request with a foreign `Origin` (`test_a_browser_on_another_site_can_neither_import_nor_delete` for the import and the deletion; `test_demo_mode_refuses_the_request_and_serves_what_is_stored` also sends a check request with a foreign `Origin` outside demo mode; `test_browsers_cannot_write_cross_site`, on an ingestion path, for the guard in front of every route). **Not covered:** DNS rebinding passes the guard, because no allow-list of hosts exists (B7, [TB-41](../engineering/technical-backlog.md)) | Partly implemented (TB-41 open) |

The end-to-end specifications `conformance.spec.ts` and `conformance-forms.spec.ts` are written and
have not been run: the shared database is not migrated to this phase yet. No row above relies on
them.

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
