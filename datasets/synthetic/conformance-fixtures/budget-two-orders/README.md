# budget-two-orders

`choice(sequence(A, B, C), sequence(B, A, D))`: the runs are ABC and BAD. After {A, B} there are two
states, one allowing C and one allowing D, so one point of a form gives two pairs.

**Model.** 9 blocks, 4 names; 6 built states, 6 transitions, 6 states (completions {ABC, BAD}, {BC},
{AD}, {C}, {D}, {ε}); shortest run 3.

**Log.** Records: B1 1 to 3, B2 4 to 6, D1 7 to 9, D2 10 to 12, E1 13 and 14, F1 15 to 17, G1 18 to
20, H1 21.

## The forms, their pairs and sizes

Numbers A 1 to D 4. Form order by first instant: (A) < (A, B) < (C). So 1 is A, B, C in turn (G1);
2 is {A, B} (E1); 3 is {A, B}, C (B1, B2); 4 is {A, B}, D (D1, D2); 5 is C (H1); 6 is C, {A, B} (F1).

| Form | Pairs, counted | Points | Size (× 6) | Verdict and alignment |
| --- | --- | --- | --- | --- |
| 1 | one order, none | | | conforming |
| 2 | start, {A}, {B}, two at {A, B} = 5 | 4 | 24 | a beginning of both runs: `may_be_incomplete`. Cost 1: A, B synchronous and C missing, or B, A and D missing; at move 1 `synchronous A` is before `synchronous B` |
| 3 | the 5 above and C from the ABC state = 6 | | | A B C fits, B A C does not: `undetermined` |
| 4 | likewise with D from the BAD state = 6 | | | `undetermined` |
| 5 | one order, none | 2 | 12 | no run begins with C: `cannot_be_completed`; C can only be synchronous in ABC, after A and B missing: cost 2 |
| 6 | start only: C is refused = 1 | 1 + 1 + 3 = 5 | 30 | `cannot_be_completed`; C extra, A, B synchronous, C missing: cost 2 (and, later in the order, B, A, D missing) |

**Budget order:** forms 3 and 4 (2 cases), then 1, 2, 5, 6. The forms with several orders: 3 (6
pairs), 4 (6), 2 (5), 6 (1).

## The check budget (rule as in [budget-parallel](../budget-parallel/README.md))

| F, R | Walk: form (left after it) | Pairs used |
| --- | --- | --- |
| 6, 18 | 3 (12), 4 (6), 2 (1), 6 (0) | 18 |
| 5, 18 | 3: 6 > 5, `form` (13); 4: `form` (8); 2: 5 (3); 6 (2) | 5 + 5 + 5 + 1 = 16 |
| 6, 16 | 3 (10), 4 (4); 2: 5 > 4 and 4 < 6, `result`; 6 with it, although it needs 1 pair | 12 |
| 5, 5 | 3: 6 > 5 and 5 ≤ 5, `form` (0); 4: 0 < 5 and 0 < 6, `result`; 2 and 6 with it | 5 |

Forms 1 and 5 have one order and are always decided.

## The alignment budget

The deviating forms in budget order: 2 (24), 5 (12), 6 (30), in all 66.

| G, H | Walk: form (left after it) | Used |
| --- | --- | --- |
| 30, 66 | 2 (42), 5 (30), 6 (0) | 66 |
| 29, 66 | 2, 5; 6: 30 > 29, `form` | 36 |
| 30, 65 | 2 (41), 5 (29); 6: 30 > 29 left, `result` | 36 |
| 30, 30 | 2 (6); 5: 12 > 6, `result`; 6: `result` | 24 |
| 23, 23 | 2: 24 > 23, `form`; 5 (11); 6: 30 > 23, `form` | 12 |

## The totals of each run

Alignment fitness takes G1 (cost 0, worst 6) and the aligned deviating cases: E1 (cost 1, worst 5),
F1 (2, 6), H1 (2, 4). With all: cost 5, worst 21. "deviations" of a run are the rows of the first run
for the cases in `deviation_cases`.
