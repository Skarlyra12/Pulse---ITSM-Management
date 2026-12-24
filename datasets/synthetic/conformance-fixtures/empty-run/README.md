# empty-run

`sequence(optional(optional(A)), choice(optional(parallel(B, C)), optional(parallel(C, B))))`.

**Model.** 13 blocks, 3 names. "alternatives are a set: nested sets are flattened, ∅ is dropped and
equal alternatives count once", and "parallel parts are a multiset, in no order". So
`optional(optional(A))` is `{ε | A}`, and the two options of the choice are one and the same
`{ε | [B ‖ C]}`. Reading A gives the second factor; B gives `C` (state 2) and C gives `B` (state 3),
from state 0 and from state 1: 5 built states, 7 transitions. Completions: {ε, A, BC, CB, ABC, ACB},
{ε, BC, CB}, {C}, {B}, {ε}: 5 states. The empty sequence completes the start: the model has the
empty run and its shortest run is 0.

**Log.** Records: R1 1, R2 2 to 4, R3 5 and 6, R4 7, R5 8, R6 9 and 10.

- **R1** records a start only. "A **case without a step** has no form. It is not assessed."
- **R2** A, B, C is a run.
- **R3** B, A: after B only C may follow. `cannot_be_completed`. Cost 1: B extra, A synchronous
  (every alignment that keeps B needs C and calls A extra: 2).
- **R4** D is in no run: cost 1, D extra. With the shortest run 0 its worst cost is 1, so its own
  alignment fitness is 0.
- **R5** B alone: a beginning, not a run: `may_be_incomplete`. Cost 1 two ways: B extra (the empty
  run), or B synchronous and C missing. "`synchronous` before `extra` before `missing`": the second.
- **R6** {B, C}: both orders are runs: `conforming`. Pairs: start, {B}, {C}, {B, C} = 4.

**Numbers.** A 1, B 2, C 3, D 4 (only the log has D). Forms by first instant: (A), (B), (B, C), (D);
(B) alone begins (B), (A) and comes before it.

**Totals.** 10 events, 9 steps, one `start`. 6 cases, 1 without a step. Sizes: 2×5, 3×5, 2×5 = 35.
Alignment fitness: five cases, costs 0+1+1+0+1 = 3, worst costs, steps + 0: 3+2+1+1+2 = 9.
