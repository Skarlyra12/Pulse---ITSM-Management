# activity-in-two-branches

A is in two parallel branches: `[A·B ‖ A·C]`. The runs are AABC, AACB, ABAC and ACAB.

**Model.** 7 blocks, 3 names. "from parallel parts, the alternatives, over each part, of that part
after *a* in parallel with the others": reading A from state 0 gives `{[B ‖ A·C] | [A·B ‖ C]}`
(state 1). From state 1, A: both alternatives give `[B ‖ C]`, and "equal alternatives count once";
B: only the first gives something, `[ε ‖ A·C]` = `A·C`; C: only the second, `A·B`. Then each
remaining activity in turn: 8 built states, 10 transitions. Their completions are {AABC, AACB, ABAC,
ACAB}, {ABC, ACB, BAC, CAB}, {BC, CB}, {AC}, {AB}, {C}, {B} and the empty one: 8 states. Shortest
run 4.

**Log.** Records: W1 is 1 to 4, W2 5 to 8, W3 9, W4 10 to 13.

- **W1**, {A, A} then {B, C}: AABC and AACB are both runs: `conforming`, although the second instant
  has two orders. Pairs: start, {A}, {A, A}, {B}, {C}, {B, C} = 6.
- **W2**, {A, B} then {A, C}: A B A C is a run, A B C A is not (and no state at the start allows B):
  `undetermined`, `order`. Pairs: start, {A}, {A, B}, then A, then C: 5.
- **W3**, B alone: no run begins with B: `cannot_be_completed`. Cost 3 (B synchronous and three
  missing; calling B extra costs 5). The four runs give four ways: move 1 is `missing A` in all; at
  move 2 `synchronous B` (of ABAC) is before any `missing`, so: A missing, B, A missing, C missing.
- **W4**, A C A B: the run ACAB, `conforming`.

**Numbers.** A 1, B 2, C 3. Form order by first instant: (A) begins (A, A) and (A, B), so the forms
are W4's, W1's, W2's, then (B), W3's.

**Totals.** Pairs used 6 + 5 = 11. Size: 2 points × 8 states = 16. Alignment fitness: W1, W3, W4;
cost 3; worst 8 + 5 + 8 = 21.
