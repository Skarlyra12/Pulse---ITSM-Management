# Analytics interaction recordings (Phase 04)

Recorded by Playwright from the end-to-end tests in `tests/e2e/specs/analytics.spec.ts`,
on the production build at 1440 × 900. Regenerate with
`PULSE_E2E_VIDEO=on npx -w @pulse/e2e playwright test specs/analytics.spec.ts`; the videos
land in `tests/e2e/test-results/`.

| Recording | Test |
| --- | --- |
| [request-and-result.webm](request-and-result.webm) | Declare the end activity with the keyboard, compute, read throughput, the ranking (by median, then total time) and the activities |
| [provenance-drill-down.webm](provenance-drill-down.webm) | A processing time to its executions and their status filter; a ranked transition to its event pairs; cases longest first |
| [explorer-time-measure.webm](explorer-time-measure.webm) | The explorer under the time measure: times on transitions, the waiting ranking, the inspector's times, the list |
| [no-start-events.webm](no-start-events.webm) | A log without start events: no processing time, and the reason in words |

The screenshots of the review are in [../../screenshots/phase-04](../../screenshots/phase-04),
taken at each accessibility audit (axe, WCAG 2.0 to 2.2 A and AA, no violations).
