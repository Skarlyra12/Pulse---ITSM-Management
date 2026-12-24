# budget-parallel

The model of [parallel-three](../parallel-three/README.md): 8 states, shortest run 3.

**Log.** Records: P1 1 to 3, P2 4 to 6, P3 7 to 9, Q1 10 to 12, Q2 13 to 15, R1 16 and 17, R2 18
and 19, S1 20 to 22, T1 23 and 24, U1 25 and 26, V1 27 and 28.

## The forms, their pairs and sizes

Numbers: A 1, B 2, C 3, X 4, Y 5. Form order by instants as sorted name lists, a list that begins
another first: (A) < (A, B) < (A, B, C) < (A, C) < (X, Y). So 1 is A, A (R1, R2); 2 is A, B, C in
turn (S1); 3 is {A, B} (T1); 4 is {A, B}, A (Q1, Q2); 5 is {A, B, C} (P1 to P3); 6 is {A, C} (U1);
7 is {X, Y} (V1).

| Form | Pairs, counted | Points | Size (× 8) | Verdict and alignment |
| --- | --- | --- | --- | --- |
| 1 | one order, none | 3 | 24 | `cannot_be_completed`; A synchronous, A extra, B and C missing (`extra` before `missing`) |
| 2 | one order, none | | | conforming |
| 3 | start, {A}, {B}, {A, B} = 4 | 4 | 32 | `may_be_incomplete`; C missing |
| 4 | the same 4; the second A is allowed from none | 5 | 40 | `cannot_be_completed`; A, B, A extra, C missing |
| 5 | start and 7 sets = 8 | | | conforming |
| 6 | start, {A}, {C}, {A, C} = 4 | 4 | 32 | `may_be_incomplete`; A, C synchronous (before `missing` B), B missing |
| 7 | start only: neither X nor Y is allowed = 1 | 4 | 32 | `cannot_be_completed`; X, Y extra (byte order), then A, B, C missing: cost 5 = 2 steps + shortest run 3, the most it can be |

**Budget order** ("forms by their number of cases, most first, then in form order"): 5 (3 cases),
1 and 4 (2 cases), 2, 3, 6, 7. The forms with several orders in that order: 5 (8 pairs), 4 (4),
3 (4), 6 (4), 7 (1).

## The check budget

ADR-0046, with *p* pairs, *F* per form, *r* left of *R*: decided if *p* ≤ *F* and *p* ≤ *r*
(*r* − *p*); scope `form` if *p* > *F* and *F* ≤ *r* (*r* − *F*); otherwise scope `result`, "for
this form **and for every later form with more than one admissible order**. The check stops".

| F, R | Walk: form (left after it) | Pairs used |
| --- | --- | --- |
| 8, 21 | 5 (13), 4 (9), 3 (5), 6 (1), 7 (0): all decided | 21 |
| 8, 20 | 5 (12), 4 (8), 3 (4), 6 (0), 7: 1 > 0 and 0 < 8, `result` | 20 |
| 7, 21 | 5: 8 > 7, `form` (14), 4 (10), 3 (6), 6 (2), 7 (1) | 7 + 4 + 4 + 4 + 1 = 20 |
| 7, 10 | 5: `form` (3), 4: 4 > 3 and 3 < 7, `result`, and 3, 6, 7 with it, although 7 needs 1 pair | 7 |
| 7, 7 | 5: 8 > 7 and 7 ≤ 7, `form` (0), 4: `result`, the rest too | 7 |

Forms 1 and 2 have one order and are decided whatever the budget. A form left `undetermined` has no
mark, no pairs, no cost and no alignment, so it takes nothing from the alignment budget.

## The alignment budget

The deviating forms in budget order: 1 (24), 4 (40), 3 (32), 6 (32), 7 (32), in all 160. "A form of
size *s* is aligned when *s* ≤ *G* and *s* ≤ *h*"; otherwise "not listed, with the scope `form` when
*s* > *G* and `result` otherwise, and the next form is tried".

| G, H | Walk: form (left after it) | Used |
| --- | --- | --- |
| 40, 160 | 1 (136), 4 (96), 3 (64), 6 (32), 7 (0) | 160 |
| 39, 160 | 1 (136), 4: 40 > 39, `form`; 3 (104), 6 (72), 7 (40) | 120 |
| 40, 60 | 1 (36), 4: 40 > 36, `result`; 3 (4); 6, 7: `result` | 56 |
| 40, 159 | 1 (135), 4 (95), 3 (63), 6 (31), 7: 32 > 31, `result` | 128 |
| 32, 32 | 1 (8), 4: 40 > 32, `form`; 3, 6, 7: 32 > 8, `result` | 24 |

## The totals of each run

"deviations" of a run are the rows of the first run for the cases in `deviation_cases`. Alignment
fitness takes the conforming cases and the aligned deviating cases. Worst costs per case: P 6, S1 6,
Q 6, R 5, T1, U1, V1 5. Costs: Q 2, R 3, T1 1, U1 1, V1 5. So with all: cost 17, worst 61; each run
takes off the cases it leaves out (left undetermined or not listed).
