# beginning-or-end

`choice(sequence(A, B), sequence(B, A, C))`: the runs are AB and BAC.

**Model.** 8 blocks, 3 names. `{A·B | B·A·C}`; A gives `B`, B gives `A·C`, then `ε`, `C` and `ε`:
5 built states, 5 transitions, 5 states (completions {AB, BAC}, {B}, {AC}, {ε}, {C}). Shortest run 2.

**Log.** Records: G1 1 and 2, G2 3 and 4, G3 5 to 7, G4 8 and 9, G5 10 to 12.

- **G1** {A, B}. A B is a run; B A is only a beginning. **No step is refused in either order**, yet
  not every order is a run: `undetermined`, `order` (ADR-0045: "`conforming` when no order failed
  **and every reachable state may end**"). Pairs: start, {A}, {B}, and two at {A, B}, one with the
  state after AB and one with the state after BA: 5.
- **G2** B, A: a beginning of BAC: `may_be_incomplete`. Cost 1: C missing after A (record 4).
- **G3** {A, B} then C: A B C is no run, B A C is: `undetermined`. Pairs 5 as G1, then C from one of
  the two: 6.
- **G4** A, B: `conforming`.
- **G5** {A, B} then B: neither ABB nor BAB is a beginning: `cannot_be_completed`, pairs 5 (the last
  point is not reached). Cost 1 by the order ABB (B extra at the end) and by the order BAB against AB
  (B extra first). At move 1 `synchronous A` is before `extra B`: A, B, then B extra, record 12
  ("instant by instant").

**Numbers.** A 1, B 2, C 3. Form order by first instant: (A), then the forms that start with (A, B),
then (B). So G4's form; G1's, which begins G5's (then B) and G3's (then C); G2's.

**Totals.** Pairs used 5 + 5 + 6 = 16 (the forms of G1, G5, G3). Sizes: 3 points × 5 = 15 and
(1 + 3 + 1) × 5 = 25, in all 40. Alignment fitness: G4, G2, G5; cost 2; worst 4 + 4 + 5 = 13.
