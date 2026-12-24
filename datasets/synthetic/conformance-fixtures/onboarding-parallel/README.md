# onboarding-parallel

ADR-0045 does not write this model as a document; it says: "Sign contract, then Create employee
record, then in parallel "Create accounts, then one or more Grant access rights", "Prepare
workplace" and "Order equipment, then Deliver equipment", then First working day." Letters: S, M,
A, G, P, O, D, F in that order of naming.

## The model

**Counts.** Blocks: the root sequence, S, M, the parallel (4); a sequence, A, a repeat, G (8); P (9);
a sequence, O, D (12); F (13). 8 distinct names.

**Built states.** "`repeat` of *r* is *r*·*r*\*", so the first branch is `A·G·G*`. "**Reading** ...
from parallel parts, the alternatives, over each part, of that part after *a* in parallel with the
others." No activity is in two branches, so each reading has one alternative. A branch moves on its
own: the first through `A·G·G*`, `G·G*` (after A), `G*` (after G, and again after every further G);
the second `P`, then ε; the third `O·D`, `D`, ε. "parts ε are dropped", and one part left is that
part. `G*` is never ε, so the parallel never vanishes: 3 × 2 × 3 = 18 combinations, each followed
by F. With the start, the state after S and the final ε: **21 built states**.

**Transitions.** One after S, one after M; in each of the 18 the first branch reads one activity (18),
the second reads P where it waits (9), the third reads O or D where it is not done (12), and only
`G*·F`, where every part may be empty, reads F (1). 2 + 18 + 9 + 12 + 1 = **42**. The list numbers the
18 as 2 + 6·x + 3·y + z: x = 0, 1, 2 for the first branch, y = 0 (P waits) or 1, z = 0, 1, 2.

**States.** The 18 differ in what still has to come in some branch, and `[G·G* ‖ …]` differs from
`[G* ‖ …]` because only the second may go on without another G. So no two merge: **21 states**, as
ADR-0044 says of the third scenario model. Shortest run: each activity once, **8**.

## The log

Records: E1 is 1 to 7, E2 8 to 16, E3 17 to 24, E4 25 to 32.

- **E1** (worked example 3) has no P. One order. F fails after D, so no order is even a beginning:
  `cannot_be_completed`. Cost 1: P missing. It fits before A, G, O, D or F, five places. At the
  first place where two of these differ, one has `synchronous` and the other `missing`, and
  "`synchronous` before `extra` before `missing`": the latest place wins, between D and F. It is move
  7. The events around it are D (record 6) and F (record 7).
- **E2** interleaves the branches and grants twice, around the delivery: one order, a run.
- **E3** has A, P and O at one instant. Every order of the three is allowed: `conforming`. Pairs:
  start, after S, after M, the 3 + 3 = 6 partial sets inside the instant, the full set, after G,
  after D, after F: 1+1+1+6+1+1+1+1 = **13**.
- **E4** has A and G at one instant. A then G is a run, G first is not: `undetermined`, `order`.
  Pairs: start, S, M, {A}, {A, G}, then P, O, D, F: **9**.

**Numbers.** Byte order: Create accounts 1, Create employee record 2, Deliver equipment 3, First
working day 4, Grant access rights 5, Order equipment 6, Prepare workplace 7, Sign contract 8. All
forms share S, M. The third instant decides the order: (Create accounts) of E1 begins the other two
lists with A, so E1 is 1; (Create accounts, Grant access rights) of E4 is before (Create accounts,
Order equipment, Prepare workplace) of E3; (Order equipment) of E2 is last.

**Totals.** 32 events, all steps. Pairs used 9 + 13 = 22. Size of the one deviating form: 8 points
times 21 states = 168. Alignment fitness: E1, E2, E3; cost 1; worst 7+8 = 15, 9+8 = 17, 8+8 = 16, in
all 48.
