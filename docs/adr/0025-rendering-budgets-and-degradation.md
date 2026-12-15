# ADR-0025: Rendering budgets of 300 activities and 1,500 transitions, with explicit degradation

- Status: Accepted (architectural review 03, 2026-12-14)
- Date: 2026-12-14

## Context

A browser cannot draw every model Pulse can store. The question is where to stop, and
what the reader gets beyond that point. The budget is a hypothesis to be checked against
measurements, not a constant of nature. It has to be configurable, and what it refuses has
to be stated, never hidden.

## Decision

**Two budgets, set by the API:** `PULSE_GRAPH_VIEW_MAX_ACTIVITIES` (default 300) and
`PULSE_GRAPH_VIEW_MAX_TRANSITIONS` (default 1,500). They apply to the *visible* elements of
a view. A view over either is refused whole, with a filter that fits
([ADR-0023](0023-graph-view-and-filter-contract.md)). The response states the budget in
force.

**Why these defaults: measured** with `tests/e2e/benchmarks/rendering.bench.ts`, on the
production build. Full method and figures are in [phase-03 rendering](../benchmarks/phase-03-rendering.md).
Setup: Apple M5, 16 GB, Chromium 160 headless, 1440 × 900.

| View (activities / transitions) | Endpoint | Payload, gzipped | Layout (worker) | Ready | Main-thread long tasks | Peak page heap | Select | Zoom and pan, slowest frame |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ITSM sample, 8 / 12 | 3.3 ms | 1.2 KB | 175 ms | 326 ms | none | 8 MB | 9 ms | 50 ms |
| Staged, 100 / 540 | 6.0 ms | 21 KB | 170 ms | 310 ms | none in 2 of 3 runs | 15 MB | 19 ms | 17 ms |
| Staged, 300 / 1,350 | 10.5 ms | 58 KB | 413 ms | 636 ms | one, 51–84 ms | 26 MB | 37 ms | 67 ms |
| Staged, 500 / 2,250 (budgets raised) | 13.2 ms | 110 KB | 659 ms | 883 ms | one, 84–92 ms | 40 MB | 19 ms | 100 ms |
| Stress, 2,000 / 79,998 (budgets raised) | 506 ms | 2.3 MB (13.9 MB raw) | n/a | tab crashed after 32 s | n/a | n/a | n/a | n/a |

Columns:

- Medians of three runs (the stress tier: one).
- *Endpoint* is the median of six warm requests in each run.
- *Ready* runs from navigation to the first painted frame of the drawing.
- *Select* runs from a click on an activity to the frame after the inspector shows it.
- The zoom-and-pan median frame is 16.7 ms on every drawn tier; the slowest frame is one
  frame per run.

Within the defaults, the slowest view measured is ready in 0.5 to 0.8 s. Its first render
is one main-thread task of 51 to 84 ms, because every activity is rendered so that each is
a keyboard stop ([ADR-0026](0026-explorer-interaction-and-accessibility.md)). After that,
selection takes tens of milliseconds and zoom and pan hold 60 frames a second. Beyond the
defaults, 500 / 2,250 still draws, with a longer first render and 55 % more memory. The
stress model, sent whole, takes the tab down. The defaults keep a margin of about four
times this machine's speed for slower ones. **That margin is an assumption, not a
measurement on slower hardware.**

**Degradation, in order:**

1. *Within budget:* the drawing. Edge counts are labelled when a view has at most 120
   transitions; above that, only the selection and its incident transitions are labelled.
   Every activity is rendered, so that each is a keyboard stop. The overview map is hidden
   at 900 px or less.
2. *Over budget:* a refusal that says how many elements the thresholds leave and what the
   budget is. It offers the server's suggested filter in one action, with what that filter
   shows, and a link to the model's ranked tables, which page through every activity and
   transition. When every filter that fits would show nothing, it offers the tables only.
   It never shows a cut graph.
3. *Any view:* the list mode. It shows the same view as two tables, with the same
   selection and inspector, for anyone the drawing does not serve.

## Alternatives considered

- **No budget, relying on viewport culling.** Culling bounds the drawing, not the payload,
  the layout or the memory. The stress model crashed the tab before anything was drawn.
  Within the budget, culling is not used either: it would take off-screen activities out
  of the keyboard order.
- **A budget on the payload size in bytes.** Bytes follow from activities and transitions,
  but the costs that matter (layout time, render time, memory) follow the element counts
  directly.
- **Budgets of 500 / 2,000.** They are drawable here (about 0.9 s), but leave little
  margin: the first render task grows to 84–92 ms, and memory is 55 % higher than at the
  default. Raising the budgets remains a configuration change, recorded with its measured
  cost.
- **A canvas or WebGL renderer for large views.** It would draw more, but large DFGs are not
  readable however fast they draw. It also loses the per-element accessibility of
  React Flow's DOM nodes. Filtering is the better answer to size.

## Consequences

- Most real models fit the default with no filter: the ITSM, order-to-cash and onboarding
  samples have 8 to 12 activities. The high-cardinality stress log never fits without
  thresholds.
- Any view of a very large model, refused or filtered, costs about 0.25 s on the server
  (see ADR-0023).
- The benchmark is the instrument for revisiting the defaults. Results from other machines
  should be added to the benchmark record before the defaults change.
