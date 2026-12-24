# itsm-incidents

The ITSM model is the document of ADR-0044. Letters: G Register incident, C Categorise, A Assign
to group, R Reassign, E Escalate, V Resolve, O Reopen, K Close.

## The model

**Canonical document.** "the JSON object `{"format": …, "model": …, "version": 1}`, with keys
sorted, no whitespace, and UTF-8. The name is left out. Blocks stay as they were written".

**Counts.** Blocks, counted down the document: the sequence (1); G, C, A (4); optional, repeat, R
(7); optional, E (9); V (10); optional, sequence, O, V (14); K (15). Distinct names: G, C, A, R,
E, V, O, K = 8.

**Built states.** "A block becomes an expression: ... `repeat` of *r* is *r*·*r*\*; `optional` *r*
is the alternatives ε and *r*." So the model is `G·C·A·{ε | R·R*}·{ε | E}·V·{ε | O·V}·K`
(state 0). Write X = `{ε | R·R*}`, Y = `{ε | E}`, Z = `{ε | O·V}`. "**Reading** an activity *a*
from ... *r*·*s*, (*r* after *a*)·*s*, and also *s* after *a* as an alternative when *r* may be
empty".

| From | Reading | Gives |
| --- | --- | --- |
| 0 | G | ε·rest = state 1 (G, C and A may not be empty, so there is one reading each) |
| 1 | C | state 2 |
| 2 | A | state 3 = X·Y·V·Z·K |
| 3 | R | X after R is R*, and X may be empty, but Y·V·Z·K cannot be read with R: state 4 = R*·Y·V·Z·K |
| 3 | E | X after E is nothing; Y after E is ε: state 5 = V·Z·K |
| 3 | V | X and Y may be empty and neither reads V: state 6 = Z·K |
| 4 | R, E, V | R* after R is ε·R*, so R gives state 4 again; E gives 5 and V gives 6, as from 3 |
| 5 | V | 6 |
| 6 | O | Z after O is V: state 7 = V·K |
| 6 | K | Z may be empty and K after K is ε: state 9 |
| 7 | V | state 8 = K |
| 8 | K | state 9 = ε |

Every other reading is nothing. That is 10 built states and 1+1+1+3+3+1+2+1+1 = 14 transitions.
ADR-0044 says the same of this document: "has 10 built states and 9 states".

**States.** "Two beginnings are in the same **state** when exactly the same sequences complete them
to a run." Built states 3 and 4 have the same completions, because `{ε | R·R*}` and `R*` allow the
same: they are one state. The other eight differ in the first activity or the length of what
completes them (state 5 allows V, K and V, O, V, K; state 7 allows V, K only). 9 states. Only ε may
end. Shortest run: the five parts that cannot be empty, G C A V K.

## The log

Rows: I1 is records 1 to 6, I2 7 to 10, I3 11 to 14, I4 15 to 24, I5 25 to 29.

- **I1** (worked example 1) reads V twice. One admissible order. After the first V only O or K may
  follow, so the second V fails: no state at the last point, `cannot_be_completed`. Cost 1: calling
  the second V extra, the first V extra, or supposing a missing O, each cost 1. "compared move by
  move ... `synchronous` before `extra` before `missing`". At move 4 the two that keep the first V
  synchronous beat the one that calls it extra; at move 5 `extra V` beats `missing O`. So the second
  V is extra: record 5 ("the steps of one activity are taken in source order").
- **I2 and I3** (worked example 2) have the form {G, C}, {A}, {V}; I3 is I2 written the other way.
  Walk: G leads on, C first fails; then C, A, V. Pairs: start, {G}, {G, C}, after A, after V = 5.
  The reachable state at the end does not end, so no order is a run: `deviating`; the last point has
  a reachable pair: `may_be_incomplete`. Cost 1: K missing after V. Moves G C A V synchronous, K
  missing. The missing step has no event; "the events of the nearest moves before and after it" are
  V (record 10 for I2, 14 for I3) and none.
- **I4** takes every optional part: one admissible order, a run, `conforming`.
- **I5** is I2 closed. G C A V K is a run, C G A V K is not: `undetermined`, reason `order`. Pairs:
  5 as above and one after K = 6.

**Forms and numbers.** Activity numbers are byte order: Assign to group 1, Categorise 2, Close 3,
Escalate 4, Reassign 5, Register incident 6, Reopen 7, Resolve 8. Form order compares instants as
sorted name lists: (Categorise, Register incident) comes before (Register incident), and a form that
begins another comes first. So I2/I3 is 1, I5 is 2; I4 (fourth instant Reassign) is 3, I1 (Resolve)
is 4.

**Totals.** Cases 5 = 1 conforming + 3 deviating (2 marked) + 1 undetermined. Events 29 = 6+4+4+10+5,
all steps. Pairs used: the two forms with two admissible orders, 5 + 6 = 11. Sizes (ADR-0046):
"The unit is the **size** of a form: its points (ADR-0045) times the states of the model." Form 1
has points 1 + 3 (inside {G, C}) + 1 + 1 = 6, times 9 = 54; form 4 has 7 points, 63; used 117. Alignment fitness is over I4 and the three deviating cases: 4
cases, costs 0+1+1+1 = 3, worst costs "its steps + the shortest run": 15 (I4) + 11 (I1) + 9 + 9 = 44.
Case fitness: 1 of 4 decided. Per activity: Close missing in I2 and I3; Resolve extra in I1. Steps
per activity add to 29: 5, 5, 3, 1, 2, 5, 1, 7.
