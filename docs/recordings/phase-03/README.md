# Explorer interaction recordings (Phase 03)

Recorded by Playwright from the end-to-end tests in `tests/e2e/specs/explorer.spec.ts`,
on the production build at 1440 × 900 (the phone test at 390 × 844). Regenerate with
`PULSE_E2E_VIDEO=on npm run e2e`; the videos land in `tests/e2e/test-results/`.

| Recording | Test |
| --- | --- |
| [explore-by-pointer.webm](explore-by-pointer.webm) | Select an activity, inspect it, follow its events |
| [explore-by-keyboard.webm](explore-by-keyboard.webm) | Search, skip link, tab into the graph, select, inspect a transition, clear |
| [filters-and-url-state.webm](filters-and-url-state.webm) | Absolute thresholds, exact hidden counts, reload, reset, a hidden selection |
| [list-mode-and-event-pairs.webm](list-mode-and-event-pairs.webm) | The list as the non-graph alternative, a transition's event pairs |
| [phone-layout.webm](phone-layout.webm) | Top-to-bottom ranks on a phone, search |
| [too-large-refusal-and-suggestion.webm](too-large-refusal-and-suggestion.webm) | A 400-activity model refused whole, the suggested filter applied |

The screenshots of the review are in [../../screenshots/phase-03](../../screenshots/phase-03),
taken at each accessibility audit.
