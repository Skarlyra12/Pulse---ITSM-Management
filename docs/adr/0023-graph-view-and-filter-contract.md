# ADR-0023: Graph views are derived from the stored model, bounded, and refused whole

- Status: Accepted (architectural review 03, 2026-12-14)
- Date: 2026-12-14

## Context

A stored process model can hold up to 5,000 activities and 100,000 transitions
([ADR-0022](0022-discovery-limits-and-complexity.md)). The explorer draws a subgraph of it,
chosen by the person reading it. A subgraph can lie in three ways: by recomputing a count
from what is visible, by hiding elements without saying so, and by cutting a large result
to fit. A missing edge on screen must never be mistaken for a succession that never
happened.

## Decision

**A view is a pure function of the stored model and a filter.**
`GET /api/v1/models/{model_id}/graph?min_activity_occurrences=&min_transition_occurrences=`
loads the immutable model ([ADR-0019](0019-process-model-identity.md)) and applies
`build_view` (`pulse.modules.discovery.engine.views`), which reads no events and writes
nothing.

**Filter semantics.** Both thresholds are absolute counts of occurrences, never
percentages: events for an activity, adjacent pairs for a transition.

- An activity is visible when its occurrences reach `min_activity_occurrences`.
- A transition is visible when its occurrences reach `min_transition_occurrences` *and*
  both its activities are visible.
- `1` and `1` is the complete model. Thresholds are whole numbers from 1 to 2³¹ − 1,
  validated by the API (`422` otherwise). The web form validates the same rule before
  asking, and the URL parser ignores anything else.

**What a view says about itself.** The response carries:

- the model's identity (`model_id`, `model_checksum`, `dataset_id`, `algorithm`,
  `algorithm_version`, `config`);
- the normalised `filter`, the `budget` in force, and `complete`, true only when nothing
  is hidden;
- `counts`: `model_events` and `model_cases` (the model's totals, never recomputed), the
  totals of activities and transitions, how many are visible and how many are hidden. The
  hidden transitions come in two separate counts: *below the threshold*, and *to or from
  a hidden activity*. A transition that is both counts once, as below the threshold, so the
  two add up to the hidden total;
- the visible activities and transitions with the model's own identities and counts, in
  the model's canonical order. Each activity also reports `hidden_incoming` and
  `hidden_outgoing`, its transitions that the view hides.

An edge means one activity was recorded directly after another in the same case: an
observed succession, not causality ([ADR-0018](0018-dfg-semantics-and-limitations.md)). The
schema and the interface say so.

**Over budget, the whole view is refused.** When the visible activities or transitions
exceed the rendering budget ([ADR-0025](0025-rendering-budgets-and-degradation.md)), the
answer is `422` `graph-view-too-large` (RFC 9457, [ADR-0009](0009-error-model-rfc9457-problem-details.md))
with `visible_activities`, `visible_transitions`, `max_activities`, `max_transitions`,
`suggested_filter`, and what that filter shows: `suggested_visible_activities` and
`suggested_visible_transitions`. Nothing is cut to fit. The suggestion is the least strict
filter at or above the current one that fits: the activity threshold first, then the
transition threshold among the activities that remain. Counts tied at a cut-off are hidden
or shown together, so a suggestion may show fewer elements than the budget allows, never
more. When the most frequent activities alone tie beyond the budget, the filter that fits
shows nothing; the refusal says so (`suggested_visible_activities` 0), and the explorer
offers the tables instead of an empty drawing.

**Provenance is not in the view.** Activities and transitions link to the drill-down
endpoints of [ADR-0020](0020-provenance-and-drill-down.md), with their own paging. Nothing
in the browser recomputes a count.

**Start and end activities.** The explorer lists the observed start and end activities
(the `starts` and `ends` counts of the model) and lets the reader select them. Filtering
*cases* by their first or last activity is not a view: it changes which events count, so
every number would have to be recomputed from events. That is a derived discovery, left to
a later phase.

## Alternatives considered

- **Percentage thresholds** (for example "the top 80 % of behaviour"). A percentage of
  what: events, cases, or the visible subgraph? Different readings give different graphs,
  and the same percentage means different absolute counts on different models. Absolute
  counts are reproducible and checkable against the tables.
- **Top-K activities or transitions.** That is truncation chosen by the server. It hides
  behaviour without the reader's choice.
- **Sending the whole model and filtering in the browser.** It makes the payload unbounded:
  the 2,000 / 80,000 stress model is 13.9 MB (2.3 MB gzipped), and drawing it crashed the
  tab (measured in [ADR-0025](0025-rendering-budgets-and-degradation.md)).
- **Returning the first N elements with a "truncated" flag.** It is still a different graph
  from the one asked for, and easy to read as complete.

## Consequences

- Every number on screen is the stored model's, and the totals sit next to the visible
  counts, so a partial view always reads as partial.
- Every view, refused or drawn, reads the stored model's activities and transitions:
  views and suggestions need every count. The server cost therefore follows the size of
  the model, not of the view: 3 to 13 ms for the measured models up to 500 / 2,250, about
  0.25 s (median) for the 2,000 / 80,000 stress model whether its view is refused or
  filtered to fit ([phase-03 rendering](../benchmarks/phase-03-rendering.md)). It is the
  slowest response of the endpoint, and is noted in the threat model.
- A change to these semantics is a new view contract version
  ([ADR-0027](0027-view-identity-cursors-and-caching.md)).
