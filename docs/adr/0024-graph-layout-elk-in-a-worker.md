# ADR-0024: Layout with ELK's layered algorithm in a Web Worker, ordered by the process

- Status: Accepted with F-13 (architectural review 03, 2026-12-14)
- Date: 2026-12-14

## Context

The explorer needs a layered, directed drawing. It must handle several start and end
activities, self-loops, rework, disconnected parts, long names and lifecycle nodes. It
must give the same drawing for the same view, never block the page, and stay a visual
arrangement: no second source of truth beside the model.

Two candidates were evaluated: ELK's layered algorithm (`elkjs`) and `@dagrejs/dagre`.
Both are layered (Sugiyama) layouts that React Flow can draw.

**First round: random graphs** (Node 24, three runs each, both deterministic):

| Activities / transitions | ELK | dagre |
| ---: | ---: | ---: |
| 8 / 12 | 9–46 ms | 2–4 ms |
| 100 / 500 | 146–279 ms | 93–101 ms |
| 500 / 2,000 | 681–806 ms | 430–458 ms |

dagre was chosen on this round and built first.

**Second round: the explorer's own benchmark** ([phase-03 rendering](../benchmarks/phase-03-rendering.md)),
on staged logs. These have ten stages of alternative activities and some rework, the shape
of a process model. In Chromium's layout worker, dagre failed at 500 activities and
2,250 transitions:

- `RangeError: Maximum call stack size exceeded`. dagre adds a placeholder node for every
  rank a long edge crosses. This graph grew past 65,535 internal nodes, and dagre then
  spreads 65,535 arguments onto the stack, which a worker's stack cannot hold.
- The worker fallback then ran dagre on the main thread: a 2.7 s long task and a 657 MB
  page heap.

ELK, on the same views in Node:

| Cycle breaking | 100 / 540: time, layers | 500 / 2,250: time, layers |
| --- | ---: | ---: |
| Greedy (ELK's default) | 200 ms, 24 | 1,005 ms, 44 |
| Depth-first | 725 ms, 66 | 5,019 ms, 226 |
| Model order, in the process order below | 102 ms, 10 | 712 ms, 10 |

The staged logs have exactly 10 stages, so 10 layers is the faithful drawing. Generic
cycle breaking stretches a process with rework into dozens of layers, which costs time
and readability.

## Decision

**ELK layered, `elkjs` 0.12.2, pinned.** Options: direction `RIGHT`, or `DOWN` on screens
600 px wide or less, where ten ranks across would not fit. Polyline edge routing, a fixed
random seed, 24 px between activities and 56 px between layers.

**In a Web Worker, kept out of the page.** `layout.worker.ts` imports the engine
(`layout-engine.ts`). The page never loads it: in the production build, ELK is a separate
1.49 MB chunk (441 KB gzipped) that only the worker fetches, and none of the explore page's
first nine chunks contains it.

- One worker serves the page, so ELK starts once however often the view changes. Only
  when no worker can start, or the worker fails, does the same engine run on the main
  thread, through a dynamic import, and only for a view within the **main-thread budget**
  (below). A larger view is offered as the list instead.
- A layout that fails, cannot be read or has not answered after 60 s is reported ("The
  graph could not be arranged …"), with a button to the list. A worker that throws answers
  with the error; one that does not answer in time is replaced. The view never waits on a
  worker that will not answer.

**Ordered by the process, so rework is what points backwards.** ELK breaks cycles by
model order (`MODEL_ORDER`). The order it receives is `processOrder`:

1. *Levels:* breadth-first distance from the observed start activities. Then from the
   activities that nothing leads to, then from whatever is left, in canonical order.
2. *Within a level:* a weighted Eades–Lin–Smyth order on the transitions inside the level.
   Sinks go last and sources first; otherwise the activity whose observed outgoing
   transitions most outweigh its incoming ones goes next. Frequent successions point
   forward; rare returns point back.

Ties keep the API's canonical order. On the ITSM sample, the only edge drawn backwards is
Reopen → Resolve (15), the rework. On the staged logs, the edges drawn backwards are
exactly their rework pairs.

**Self-loops and opposite pairs.** Self-loops are not given to ELK: the canvas draws them
as a loop on the activity's corner. When both A → B and B → A exist, the two routes are
bent apart until their midpoints, where the counts sit, are 20 px apart.

**Deterministic and never stored.** Node sizes come from the text length, with no font
measurement. Inputs come in the API's canonical order and the seed is fixed, so the same
view and direction give the same drawing (unit-tested). Positions are computed in the
browser for each view, kept in memory for that view only, and never sent to the server or
persisted. The interface says "Positions in the graph are a visual arrangement only".

**A separate, conservative budget for the main thread (F-13).** Work on the main thread
stops the page from answering, and a timeout cannot interrupt it. The fallback therefore
arranges at most **60 activities and 200 transitions** by default. ELK's cost on the main
thread, measured on the reference machine (Apple M5, Node 24, five runs, staged graphs):

| View | Median | Slowest |
| ---: | ---: | ---: |
| 25 / 48 | 13 ms | 14 ms |
| 50 / 119 | 21 ms | 23 ms |
| 60 / 192 | 37 ms | 68 ms |
| 100 / 424 | 56 ms | 74 ms |
| 200 / 731 | 109 ms | 115 ms |
| 300 / 1,117 | 298 ms | 521 ms |

At the default, the page stops for under 70 ms here, and a few hundred milliseconds on a
phone several times slower. At the graph-view budget it would stop for half a second here
and for seconds on such a phone. The limits are separate from the API's budget
([ADR-0025](0025-rendering-budgets-and-degradation.md)) and set at request time with
`PULSE_MAIN_THREAD_LAYOUT_MAX_ACTIVITIES` and `PULSE_MAIN_THREAD_LAYOUT_MAX_TRANSITIONS`
on the web service; 0 turns the fallback off, and a value that is not a whole number stops
the explore page with a message naming the variable.

The fallback opens no unbounded path:

- *No worker can start* (no `Worker`, or its constructor throws): views within the budget
  are arranged on the page; larger ones show what happened, both sizes, and a button to the
  list. The engine is not even loaded for them.
- *The worker fails* (an `error` event): the same rule, and the worker is dropped for the
  rest of the visit, so no later view goes back to it.
- *The worker does not answer in 60 s:* reported, with the list offered, and never retried
  on the main thread. The next view starts a fresh worker.
- *A late or superseded answer* is ignored: answers carry the request's id, and the state
  keeps the input it answers.

Unit tests cover each of these; end-to-end tests run a browser where workers cannot start
and one where the worker fails on its first message.

## Alternatives considered

- **dagre.** It was faster on random graphs, but it overflows a worker's stack on
  process-shaped views within the default budget, and costs about 5 times ELK's time and
  memory there. Rejected on measurement.
- **ELK's own cycle breaking (greedy, depth-first).** It is generic, and it draws a staged
  process over 2 to 20 times as many layers. Rejected on measurement.
- **Layout on the server.** It would make coordinates part of the API, a second artefact
  to version and cache beside the model, for a purely visual concern. Rejected.
- **A layout written for Pulse.** That is crossing minimisation, coordinate assignment and
  routing to build and maintain, when ELK does them. Rejected.

- **The main-thread fallback with the same budget as the API.** It keeps the drawing for
  every view, at the cost of freezing the page for up to seconds on slower devices: what
  the worker exists to prevent. Rejected at review 03 (F-13).

## Consequences

- **License.** `elkjs` is EPL-2.0 OR GPL-3.0-or-later. Pulse uses it under **EPL-2.0**,
  unmodified, as a separate file in the web build. Shipping it obliges a notice and a
  pointer to its source; see [license compliance](../engineering/license-compliance.md).
- The first explorer visit downloads the worker chunk (441 KB gzipped), and the first
  layout includes ELK's start-up: most of the 8 / 12 layout's 87 to 176 ms.
- Upgrading ELK may move nodes. That is acceptable, because positions are not data. The
  version is pinned exactly, and an upgrade is a reviewed change.
- `processOrder` uses only counts already in the view (`starts`, transition occurrences).
  It changes where activities are drawn, never what is drawn.
