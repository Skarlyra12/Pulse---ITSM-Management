# parallel-three

**Model.** 4 blocks, 3 names. "parallel parts are a multiset ... parts ε are dropped; none left is ε,
and one left is that expression itself": reading removes one activity, so the built states are the 8
sets still to come and there are 3 + 3·2 + 3 = 12 transitions. No two have the same completions:
8 states. Shortest run 3.

**Log.** Records: P1 is 1 to 3, P2 4 to 6, P3 7 and 8. P2 and P3 write B before A.

- **P1**, all three at one instant. ADR-0045: "With A, B and C in parallel and all three at one
  instant, 8 pairs are reachable and the case is conforming."
- **P2** (worked example 5): A and B at one instant, then A. Pairs: start, {A}, {B}, {A, B} (one
  state, C, from both sides) = 4; the second A is allowed from none, so the last point is not reached:
  `deviating`, `cannot_be_completed`. Cost 2: A, B synchronous, A extra, C missing. Among equal
  alignments A comes before B (byte order), and `extra` before `missing`. A move reads instant by
  instant: synchronous A is record 5, synchronous B record 4, the extra A record 6. Before the missing
  C the nearest move that reads a step is the extra A: record 6.
- **P3**: A and B at one instant, no C. Pairs 4; both orders are beginnings, none a run:
  `may_be_incomplete`. Cost 1: A, B synchronous, C missing. The move before C is synchronous B, which
  is **record 7** although record 8 is later in the file: the alignment's order decides, not the
  file's.

**Form order.** (A, B) as a list begins (A, B, C), so the forms of P3 and P2 come before P1's; P3's
form begins P2's form, so it is first.

**Totals.** Pairs used 4 + 4 + 8 = 16. Sizes (ADR-0046): "The unit is the **size** of a form: its
points (ADR-0045) times the states of the model." So 4 points × 8 = 32 and (1 + 3 + 1) × 8 = 40,
in all 72. Alignment fitness: costs 0 + 2 + 1 = 3, worst 6 + 6 + 5 = 17.
