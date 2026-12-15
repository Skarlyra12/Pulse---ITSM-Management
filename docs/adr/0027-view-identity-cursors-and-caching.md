# ADR-0027: View identity, no view cursors, and no view caching

- Status: Accepted with F-15 and F-16 (architectural review 03, 2026-12-14)
- Date: 2026-12-14

## Context

Views are derived ([ADR-0023](0023-graph-view-and-filter-contract.md)). A reader, a test or a
later phase needs to know when two views are the same view. Paging and caching, which
served the model tables and provenance in Phase 02, have to be decided for views too.

## Decision

**Identity.** A view's `view_id` is a UUIDv5 in its own namespace
(`0b8b2d7e-6a35-4c84-9f1d-3e5a2c7d9b10`). It is computed over the canonical JSON of
`["view", contract_version, model_id, normalised filter]`. The same model and filter
always name the same view; any other model or filter names another. The model's identity
already covers its dataset version, algorithm, algorithm version and configuration
([ADR-0019](0019-process-model-identity.md)).

The **budget is not part of the identity.** The view is what was asked for. Whether it
can be served under the budget in force is a separate answer, stated in the response or
in the refusal.

**What a view identity names, and what it does not (F-15).** `view_id` names a question
about one model: which of its activities and transitions this filter shows, under this
view contract. It does not name the budget in force, the layout, the drawing direction,
or any measure computed over the elements. Analytical overlays (Phase 04 onwards), such
as durations or rework on the shown elements, have identities of their own: their
analytics result, its metric versions and its configuration. They refer to a view by its
`view_id` only to say which elements they cover. A `view_id` is never taken as the
identity of a temporal or any other analytic result.

**Contract version.** `contract_version` is 1. A change to the filter semantics, to what
counts as hidden, or to the shape of the counts is a new version. The new version names
different views, so an old identity never refers to a differently computed view.

**No cursors for views.** A view is bounded by the budget and returned in one response.
Paging a graph would make its layout depend on the pages read. Everything that is
unbounded stays paged by the scoped keyset cursors of Phase 02 (F-10):

- the model tables of activities and transitions, which the refusal links to;
- the provenance of an activity or transition.

A cursor is bound to its query and never mixes with view state.

**No caching, for now.**

- *Server:* each request recomputes the view from the stored, immutable model: 3 to 13 ms
  for the measured models up to 500 / 2,250, about 0.25 s for the 2,000 / 80,000 stress
  model.
- *Response:* no caching headers.
- *Browser:* the explorer fetches with `no-store`. It keeps the current view and its
  layout only for the current filter and screen direction, in memory.

Nothing is stored that could outlive its model: a dataset can be deleted with its models,
and budgets change by configuration.

**Measured cost, and what it means for a public deployment (F-16).** One view request,
from the API process, median of six warm runs on the reference machine (Apple M5,
PostgreSQL 18 in Docker):

| Stored model | Load (query and rows) | Build the view | Total |
| ---: | ---: | ---: | ---: |
| 8 / 12 | 0.6 ms | 0.0 ms | 0.6 ms |
| 100 / 540 | 1.4 ms | 0.2 ms | 1.6 ms |
| 300 / 1,350 | 2.5 ms | 0.5 ms | 3.0 ms |
| 500 / 2,250 (refused) | 4.0 ms | 1.2 ms | 5.1 ms |
| 2,000 / 79,998 (refused) | 197 ms | 28 ms | 226 ms (slowest 399 ms) |

For the largest model, PostgreSQL executes the transition query in about 33 ms. The rest
of the load, about 160 ms, is decoding 80,000 rows and rebuilding the graph in Python. That
work, and building the view, run on the API's event loop. The API runs one process, so each
such request holds every other request back for about 0.19 s.

- *Decision: keep the implementation.* The public demo serves only the three seeded
  scenarios, and the API refuses every write there, imports and discoveries included
  (ADR-0013). Their committed logs have 8 activities each; their views take about 1 ms. Stored models up to the 300 / 1,350 drawing
  budget take 3 ms. The cost appears only for logs imported in local mode, with one reader.
- *Rate limiting is mandatory before the public demo* (release blocker RB-8). The limit is
  per client, applies to every endpoint, and must keep the costliest request it allows
  below the API's capacity.
- *When to revisit, on evidence:* a deployment that serves large imported models to
  several readers at once. Then the first step is to take the load and the build off the
  event loop (a worker thread or more API processes), then the `ETag` below. No other
  database or cache is added without such a measurement.
- *Phase 04* measures what analytical overlays add to this cost, and keeps them out of
  the view payload.

## Alternatives considered

- **Including the budget in the identity.** It conflates the question with whether it can
  be answered, and makes the same filter on the same model look like two views.
- **HTTP caching with an `ETag`** (for example over `view_id` and the budget, with a check
  that the model still exists). It would save the recomputation, above all the 0.25 s of
  every view of the largest models. It is not needed at the measured costs. It is the first
  step if that cost matters in practice.
- **Storing views.** That is a second store derived from the first, with its own
  invalidation, for results that take milliseconds to compute.

## Consequences

- `view_id` can label exports, logs and test expectations, and is stable across processes,
  machines and restarts for the same contract version.
- Every view request reads the stored model's activities and transitions, as plain
  columns. For small models that is cheap; for the largest, it is the slowest response of
  the endpoint.
