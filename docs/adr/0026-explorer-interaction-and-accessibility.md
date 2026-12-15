# ADR-0026: Explorer interaction: URL state, keyboard paths, an inspector, and a non-graph alternative

- Status: Accepted with F-14 and F-17 (architectural review 03, 2026-12-14)
- Date: 2026-12-14

## Context

The explorer must be usable by pointer, by keyboard and by screen reader, at desktop and
phone sizes, under WCAG 2.2 AA. A graph drawing is not, by itself, an accessible document.
Every view must be shareable and reproducible, and every number must lead to the events
behind it.

## Decision

**State lives in the URL.** `min_activity`, `min_transition`, `selected` (`a.<uuid>` for an
activity, `t.<uuid>` for a transition) and `mode=list`. Defaults are left out, so the
complete view has a clean address.

**A link that cannot be read says so (F-14).** One rule for a threshold everywhere: plain
decimal digits from 1 to 2,147,483,647, with no sign, space, separator, decimal point or
leading zero. The URL parser, the filter form and the API apply it alike; the API refuses
anything else with a 422 naming the parameter. The form also accepts surrounding spaces
in what is typed, and writes the plain form to the URL.

- *A threshold that is not a count* is kept as found. Nothing is requested in its place,
  so a mistyped link never loads the complete view, the largest and costliest one, without
  being asked. The form shows the value in its input, marked invalid, and explains: "This
  link's activity threshold “05” is not a whole number from 1 to 2,147,483,647, so no view
  was loaded. Correct it and apply, or show the complete model". Other controls keep the
  value in the URL until it is corrected.
- *A selection or mode that cannot be read* is ignored, and a quiet note says what was
  ignored and what the page shows instead. The view loads, since neither changes what is
  requested. The next change of state drops the ignored parameter.
- Unknown parameters are ignored without comment.

Changes go through `history.replaceState`, which Next.js keeps in step with
`useSearchParams`. The URL changes at once, without a server round trip, so quick
successive choices cannot overtake each other. Changes replace the history entry rather
than add to it, so Back leaves the explorer instead of undoing clicks.

**Selection survives filters.** A selected activity or transition that a new filter hides
stays selected, including when the reader applies a refusal's suggested filter. The
inspector says "Hidden by the filter" and offers to clear the selection. Lowering the
thresholds shows it again.

**Pointer.** Click an activity or a transition to select it, or the background to clear.
Zoom, pan, fit and an overview map are provided by React Flow's controls. Nodes cannot be
dragged or connected: the drawing is evidence, not an editor. A selection made outside
the canvas (search, list, inspector) brings the activity into view, once per selection.
That is the only movement, and it is instant when `prefers-reduced-motion` is set at that
moment. A link that selects a drawn activity opens centred on it, instead of fitted to the
whole graph. Each change of state starts from the URL as it is at that moment, so two
quick changes cannot undo each other.

**Keyboard.**

- *Search:* type, then Enter selects the first match. Escape clears the field.
- *Skip link:* the first stop after the toolbar is "Skip the graph to the selection",
  which moves focus to the inspector.
- *Activities:* tab stops in reading order (rank by rank, then across), selected with
  Enter or Space. Escape clears the selection. Every activity is rendered, also off
  screen, so every one is a stop; focusing one pans the drawing to it.
- *Transitions:* not tab stops. At the 1,500-transition budget they would be 1,500 stops.
  They are reached from the inspector, whose "Comes from" and "Leads to" lists are buttons,
  and from the list mode.

**Inspector.**

- For an activity: its persisted counts (events, cases, starts, ends), the transitions the
  filter hides around it, its neighbours, and a link to "The N events behind this count".
- For a transition: its counts, the statement that it is an observed succession and not a
  cause, a link to "The N event pairs behind this count", and buttons to select either end.
- With nothing selected: the observed start and end activities.

Links go to the drill-down pages of [ADR-0020](0020-provenance-and-drill-down.md).

**One sentence per selection.** A polite live region announces each selection ("Selected
Reassign: 35 events in 25 cases", or that the filter hides it). The inspector itself is
not a live region, so its lists are not read again on every change.

**Failures say what to do.** A view that cannot be loaded shows the API's problem and a
"Try again" button. A layout that fails, or does not answer within 60 s, offers the list.
So does a view too large to arrange on the page when no worker can do it
([ADR-0024](0024-graph-layout-elk-in-a-worker.md), F-13).

**A complete non-graph alternative.** The list mode shows the same view as two tables
(activities and transitions, most frequent first), with the same selection, inspector and
links.

**Responsive.** At 900 px or less, the inspector moves below the drawing. At 600 px or
less, the layout runs top to bottom ([ADR-0024](0024-graph-layout-elk-in-a-worker.md)).

**Accessible names and contrast.**

- Every activity's accessible name carries its counts ("Close: 100 events in 100 cases,
  ends 100 cases"). Drawn transitions carry theirs too ("Resolve to Close: observed 100
  times in 100 cases"), but they are not keyboard stops, and whether screen readers
  announce them has not been checked. The same facts are always available as text in the
  inspector, the list and the selection announcement.
- Activities outside the selection's neighbourhood are de-emphasised with a lighter frame
  and muted text that keeps 4.5:1 contrast. Opacity is not used, because it would take
  interactive text below that. Transitions outside it are drawn at 30 % opacity, under the
  3:1 asked of graphics that carry meaning: they are context while a selection is
  inspected, and their counts stay available in the inspector and the list.
- Focus rings use the app's 2 px ink outline. No decorative motion.

**Verification.**

- Component tests (Vitest, jsdom) for the filter, status, refusal, inspector, list,
  search, the URL rules and unreadable links.
- Playwright tests of pointer and keyboard paths, of unreadable links across reload, Back
  and Forward, and of browsers without a working layout worker.
- axe-core WCAG 2.0, 2.1 and 2.2 A and AA rules on the complete, selected, filtered-list,
  refused, unreadable-link and no-worker states, at 1440 × 900 and 390 × 844, and on the
  complete, selected and list states at 320 × 256. No violations.
- *Reflow at 400 % zoom (F-17):* at 320 × 256 CSS pixels, 1280 × 1024 at 400 %, the page
  never scrolls sideways in the complete, selected, list and unreadable-link states, and
  every filter, mode and search control can be scrolled into view. The drawing pans
  inside its own frame, as two-dimensional content may. This emulates the zoomed viewport;
  it does not drive the browser's zoom or text-only zoom.
- *Keyboard (F-17):* from the first threshold, Tab reaches the thresholds, Apply, the
  mode buttons, the search, the skip link and each activity once, in that order, then
  leaves the drawing. Every stop shows a focus indicator. Filtering, switching to the list
  and selecting a row work with the keyboard alone.

**Automated checks do not establish conformance.** They are evidence, not a claim: no
WCAG conformance is claimed from them. Outstanding before any accessibility claim, and
before the public release (release blocker RB-9): manual screen-reader passes with
VoiceOver and NVDA over the explorer's states, a check with the browser's own zoom and
text-only zoom, and testing with people who use assistive technology.

## Alternatives considered

- **Every element a tab stop.** It is simple, but impractical at the budget, and it led
  through transitions in alphabetical order first (measured before this decision).
- **Arrow-key navigation between activities** (a roving focus). It is better for spatial
  exploration, but "nearest activity in a direction" is ambiguous on layered graphs with
  long edges. Deferred until it can be designed and tested with users.
- **`router.replace` for URL updates.** The explore page is rendered on the server, so
  every change fetched a new server payload, and two quick changes could land out of
  order. Replaced by `history.replaceState`.
- **Hiding the selection when a filter excludes it.** It silently loses the reader's
  context. Rejected.

## Consequences

- A shared URL reproduces the view and the selection exactly. Positions are recomputed
  from the view, and they are the same for the same view and screen width.
- The keyboard path to a transition is two steps (activity, then the inspector), not one.
- The accessibility record above lists what is verified and what is not, and the report
  repeats it.
- A mistyped link costs no request, and the reader sees exactly which value to correct.
  The API is stricter than before review 03: values such as `05`, `+5` or `5.0`, which it
  used to read as counts, are now refused like any other malformed threshold.
