# choice-after-a

The model of worked example 4 of ADR-0045: "A, then either B, C, D, E or F".

**Model.** Blocks: the sequence, A, the choice, the inner sequence, B, C, D, E, F = 9. The expression
is `A·{B·C·D·E | F}`; reading A, then B or F, then C, D, E gives 6 built states and 6 transitions.
"Two beginnings are in the same state when exactly the same sequences complete them": AF and ABCDE
are both completed by the empty sequence only, and they are the one built state ε. The other
beginnings have different completions: 6 states. Shortest run A F, 2.

**Log.** Records: F1 is 1 and 2, F2 3 and 4, F3 5 to 9, F4 10 to 12. One step per instant, so every
form has one admissible order and no pairs.

- **F1** is A, B: a beginning, not a run: `deviating`, `may_be_incomplete`. Cost 2: A synchronous,
  B extra, F missing. Completing C, D, E costs 3. F missing before B extra also costs 2: at move 2
  `extra` is before `missing`, so B extra comes first. The extra step is record 2; the missing step's
  nearest move before it that reads a step is that extra move, record 2.
- **F2** (A, F) and **F3** (A, B, C, D, E) are runs: `conforming`.
- **F4** is A, B, C: a beginning. Cost 2: D and E missing after C (calling B and C extra and F
  missing costs 3). Both missing steps have C, record 12, before them: a missing move reads no step.

**Numbers.** A to F are 1 to 6. Form order: (A), (B) begins (A), (B), (C) and that begins F3's form;
(A), (F) comes last. So F1, F4, F3, F2.

**Totals.** 12 events. Sizes: 3 points × 6 states = 18 and 4 × 6 = 24, in all 42. Alignment fitness:
all four cases, costs 2 + 0 + 0 + 2 = 4, worst 4 + 4 + 7 + 5 = 20.
