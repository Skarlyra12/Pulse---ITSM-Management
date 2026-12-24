# steps-and-lifecycle

Model: Open, Work, Close in turn. 4 blocks, 3 names, 4 built states, 3 transitions, 4 states,
shortest run 3.

**What is a step** (ADR-0039): "an event whose lifecycle is `complete`, or that has no lifecycle
value." ADR-0045: "Events that are not steps are counted and never assessed."

Records: L1 1 to 4, L2 5 to 11, L3 12 to 14, L4 15 and 16, L5 17 to 21, L6 22 and 23, L7 24 to 27.

| Case | Steps | Other events | Outcome |
| --- | --- | --- | --- |
| L1 | Open, Work, Close | 1 `start`, at the instant of Open | conforming; the start does not make two orders |
| L2 | Open, Work, Close | `schedule`, `start`, `suspend`, `resume` = 4 | conforming |
| L3 | Open, Close | 1 `start` of Work | Work was started, not completed: missing. `cannot_be_completed`, cost 1 |
| L4 | none | 2 `start` | without a step: no form, no verdict |
| L5 | Open, Work, Close | `ate_abort`, `start` of Audit = 2 | conforming. Audit has no step, so it is no activity of the result |
| L6 | Open | 1 `unknown` | a beginning: `may_be_incomplete`, Work and Close missing, cost 2 |
| L7 | Open, Work, Work, Close | none | "an activity with a bare event *and* a `complete` event has two steps". `cannot_be_completed`, the second Work is extra, cost 1 |

**Records around a missing step.** "the events of the nearest moves before and after it that read a
step, where they exist". L3's Work stands between Open (record 12) and Close (record 14); the `start`
at record 13 is read by no move. L6's two missing steps have Open (record 22) before and nothing
after. L7's extra Work is the second in source order, record 26.

**Numbers.** Close 1, Open 2, Work 3. Forms by instants, a form that begins another first: (Open);
(Open), (Close); (Open), (Work), (Close); (Open), (Work), (Work), (Close).

**Totals.** 27 events = 16 steps + 11 others (`start` 6, `schedule`, `suspend`, `resume`,
`ate_abort`, `unknown` 1 each). 7 cases, 1 without a step, 6 with other events. Sizes: 2 × 4 = 8,
3 × 4 = 12, 5 × 4 = 20, in all 40. Alignment fitness: six cases, costs 1 + 2 + 1 = 4, worst 6 + 6 +
6 (L1, L2, L5) + 4 (L6) + 5 (L3) + 7 (L7) = 34.
