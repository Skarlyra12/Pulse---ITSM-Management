# accepted-size-after-a-reading-at-limit

"A or nothing, then A or C, then four repetitions directly inside one another around D", with
`MAX_BLOCKS` 17. The model's own expression is well within the size limit; the first reading gives
an expression of exactly the limit. Quotes are from ADR-0044.

**The limit.** "The **limit** is twice the block limit": 2 × 17 = 34. The document has 11 blocks
(the sequence, `optional`, its A, the choice, A, C, 4 `repeat`, D). D is inside 4 `repeat`
blocks, none of which holds a block that has the empty run.

**The expression.** With e1 = D·D\*, e2 = e1·e1\*, e3 = e2·e2\*, e4 = e3·e3\* = D·D\*·e1\*·e2\*·e3\*
("`repeat` of *r* is *r*·*r*\*"), the model is {ε | A}·{A | C}·e4.

**Sizes** (amendment of 2026-12-25): e1 2, e2 4, e3 8, e4 16. The model's own expression has 1
(ε is 0, A is 1) + 2 + 16 = **19**, not more than 34.

**The walk.** "built states in the order in which they are first reached, starting with the
model's expression, and at each built state the activities it can begin with in UTF-8 byte order
of their names" ("Made exact during implementation"). "after each reading the size of the
expression that the reading gave is compared first" (amendment).

Built state 0, {ε | A}·{A | C}·e4, can begin with A and C.

- **A.** The first part may be empty, so there are two terms: ({ε | A} after A)·{A | C}·e4, where
  {ε | A} after A is ε, so {A | C}·e4; and ({A | C}·e4) after A, which is e4. Together
  {{A | C}·e4 | e4}. Size (2 + 16) + 16 = **34**: not larger than 34. New, built state 1.
- **C.** {ε | A} after C is ∅, and ∅ in a sequence gives ∅; the other term is e4. So e4, size 16.
  New, built state 2.

Built state 1 can begin with A, C and D.

- **A** and **C**: {A | C}·e4 gives e4, and e4 gives ∅. So e4 (built state 2), size 16.
- **D**: {A | C}·e4 gives ∅, and e4 gives d4 = D\*·e1\*·e2\*·e3\*, size 15. New, built state 3.

Built state 2, e4: **D** gives d4, size 15.

Built state 3, d4: **D** gives d4, size 15 (the four equal alternatives, as derived with A in
`accepted-size-of-own-expression-at-limit`).

The largest expression has size 34, which is the limit, so the size refuses nothing.

**Built states and transitions.** 4 built states and 7 transitions, far below 10,000 and 200,000.

**States.** The runs are: A or nothing, then A or C, then one or more D.

- Built state 3 is completed by any number of D, the empty sequence included.
- Built state 2 by one or more D.
- Built state 1 by one or more D, alone or after one A or one C.
- Built state 0 by one or more D after "A", "C", "A A" or "A C".

No two are the same, so there are 4 states. The shortest runs have 2 steps: "C D" and "A D".
