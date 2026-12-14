# Explorer rendering (Phase 03)

A **baseline**, not a target. It records what the process explorer costs from the API to
the first painted frame, and how the page answers afterwards. It is the evidence behind
the rendering budgets ([ADR-0025](../adr/0025-rendering-budgets-and-degradation.md)) and the
choice of layout engine ([ADR-0024](../adr/0024-graph-layout-elk-in-a-worker.md)).

## Method

`tests/e2e/benchmarks/rendering.bench.ts` (run 2026-12-14, three times per configuration).
It needs the production stack (`make up`), never `next dev`:

```sh
npx -w @pulse/e2e playwright test -c playwright.bench.config.ts
```

The run is repeated with raised budgets
(`PULSE_GRAPH_VIEW_MAX_ACTIVITIES=5000 PULSE_GRAPH_VIEW_MAX_TRANSITIONS=100000`) to measure
the views that the defaults refuse.

**Logs.** Each tier is imported through the public API once, and kept for the next run:

| Tier | Source | Activities | Transitions |
| --- | --- | ---: | ---: |
| ITSM sample | `datasets/synthetic/itsm-small` (committed) | 8 | 12 |
| Staged 100 | 10 stages of 10 alternative tasks, 5 successors each, 8 % rework one stage back; 3,000 cases | 100 | 540 |
| Staged 300 | 10 × 30, 4 successors, 8 % rework; 8,000 cases (the default budget) | 300 | 1,350 |
| Staged 500 | 10 × 50, 4 successors, 8 % rework; 12,000 cases | 500 | 2,250 |
| Stress | Random walk over 2,000 activities, 40 neighbours each; 100,000 cases, 1,000,000 events | 2,000 | 79,998 |

The generators are seeded (`tests/e2e/support/models.ts`). The staged logs have the shape
of a process model: few ranks, many alternatives, some rework. The stress walk is not a
process; it stresses graph size.

**What is measured.**

- *Endpoint:* six warm requests from Node to the API. The median and the slowest, the
  payload in bytes, raw and gzipped, and the status (200, or 422 when over budget).
- *In Chromium:* 1440 × 900, headless, `--enable-precise-memory-info`. Taken from the page's
  own performance marks:
  - *fetch* of the view;
  - *layout*, the worker round trip from posting the view to receiving positions;
  - *render*, from the layout's arrival to the first painted frame of the drawing;
  - *ready*, from navigation start to that frame.
- *Main thread:* long tasks (over 50 ms) until ready, and the peak used JS heap of the page.
  The layout worker's heap is not included.
- *Interaction:*
  - *Select:* from a click on an activity to the frame after the inspector shows it.
  - *Zoom and pan:* the interval between frames during 10 wheel steps and a 30-step drag.

**Machine.** Apple M5, 16 GB, macOS (Darwin 27.2), Chromium 160.0.8195.19 (Playwright
1.66), Docker Desktop. Results from other machines are welcome next to these.

## Results, default budgets (300 / 1,500)

Three runs; medians, with the range over the runs where it matters.

| Tier | Endpoint (median) | Payload (raw / gzip) | Fetch | Layout (range) | Render | Ready (range) | Long tasks (longest) | Peak heap | Select | Slowest frame |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ITSM 8 / 12 | 3.3 ms | 4,226 / 1,185 B | 21 ms | 175 ms (110–176) | 26 ms | 326 ms (301–344) | none | 8.2 MB | 9 ms | 50 ms |
| Staged 100 / 540 | 6.0 ms | 110,728 / 21,265 B | 19 ms | 170 ms (170–831) | 37 ms | 310 ms (285–1,126) | one run: 59 ms | 15.2 MB | 19 ms | 17 ms |
| Staged 300 / 1,350 | 10.5 ms | 285,010 / 57,571 B | 30 ms | 413 ms (333–554) | 107 ms | 636 ms (503–832) | one per run (51–84 ms) | 26.0 MB | 37 ms | 67 ms |
| Staged 500 / 2,250 | **422** in 10.3 ms | 650 / 387 B | 42 ms | refused | | | none | 6.2 MB | | |
| Stress 2,000 / 79,998 | **422** in 250 ms | 655 / 388 B | 365 ms | refused | | | none | 6.2 MB | | |

## Results, raised budgets (5,000 / 100,000)

Three runs, the stress tier once.

| Tier | Endpoint (median) | Payload (raw / gzip) | Fetch | Layout (range) | Render | Ready (range) | Long tasks (longest) | Peak heap | Select | Slowest frame |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ITSM 8 / 12 | 3.5 ms | 4,229 / 1,188 B | 21 ms | 103 ms (87–151) | 24 ms | 327 ms (173–386) | none | 8.3 MB | 18 ms | 33 ms |
| Staged 100 / 540 | 5.6 ms | 110,731 / 21,269 B | 33 ms | 177 ms (166–218) | 36 ms | 314 ms (289–394) | none | 15.2 MB | 15 ms | 33 ms |
| Staged 300 / 1,350 | 9.0 ms | 285,013 / 57,577 B | 20 ms | 329 ms (315–355) | 83 ms | 498 ms (481–524) | one per run (50–54 ms) | 26.0 MB | 37 ms | 50 ms |
| Staged 500 / 2,250 | 13.2 ms | 474,497 / 109,601 B | 23 ms | 659 ms (613–672) | 129 ms | 883 ms (835–894) | one per run (84–92 ms) | 40.1 MB | 19 ms | 100 ms |
| Stress 2,000 / 79,998 | 506 ms | 13,906,179 / 2,333,844 B | | | | **tab crashed after 32 s** | | | | |

The median frame interval during zoom and pan is 16.7 ms on every drawn tier, and the 95th
percentile is at most 16.8 ms; the slowest frame is a single one per run. Raw records, one
JSON object per tier and run: [default budgets](phase-03-rendering.default.jsonl) and
[raised budgets](phase-03-rendering.raised.jsonl).

## Reading the results

- **Within the default budget**, the largest view measured (300 / 1,350) is ready in about
  0.5 to 0.8 s. Its first render is one main-thread task of 50 to 84 ms: every activity is
  rendered, so that each is a keyboard stop ([ADR-0026](../adr/0026-explorer-interaction-and-accessibility.md)).
  Selecting an activity then takes 10 to 40 ms, and zoom and pan hold 60 frames a second.
- **Layout is the largest cost**, and it runs in the worker: the page stays responsive
  while it runs. The first layout of a visit includes ELK's start-up, about 100 ms.
- **Beyond the budget**, 500 / 2,250 is still drawable (about 0.9 s), with a longer first
  render task (84 to 92 ms) and 55 % more memory than 300 / 1,350. The stress model, sent
  whole (13.9 MB), crashes the tab: the reason views are bounded and refused rather than
  sent.
- **A view's server cost follows the size of the stored model**, not of the view: every
  view, refused or drawn, reads the model's activities and transitions. For the stress
  model that is about 0.25 s (median) whether the view is refused or filtered to fit. It
  was about 0.55 to 1.3 s before the model was read as plain columns instead of ORM
  entities (this phase).
- **Runs vary.** The machine also runs Docker. One of three runs of the staged 100 tier
  took 0.83 s to lay out against 0.17 s for the other two. Medians are reported, and the
  ranges show the spread.

## What this replaced

The first layout engine was dagre, chosen on random graphs. On the staged tiers it failed
in the browser's worker at 500 / 2,250, with `Maximum call stack size exceeded`. Its main
thread fallback took 2.7 s and a 657 MB page heap. ELK, ordered by the process, lays out
the same view in about 0.66 s in the worker. The full comparison is in
[ADR-0024](../adr/0024-graph-layout-elk-in-a-worker.md).
