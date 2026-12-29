# refused-size-after-a-reading-one-over

"A or nothing, then A, then three repetitions directly inside one another around D", with
`MAX_BLOCKS` 8. The first reading gives an expression one larger than the size limit. A size is a
count of activity occurrences, so no excess is smaller. Quotes are from ADR-0044.

**The limit.** "The **limit** is twice the block limit": 2 × 8 = 16. The document has exactly 8
blocks (the sequence, `optional`, its A, A, 3 `repeat`, D), not more than 8.

**The expression.** With e1 = D·D\*, e2 = e1·e1\*, e3 = e2·e2\* ("`repeat` of *r* is *r*·*r*\*"),
the model is {ε | A}·A·e3. Sizes (amendment of 2026-12-25): e3 has 8, and the model's own
expression 1 + 1 + 8 = **10**, not more than 16.

**The first reading.** Built state 0 can begin with A only: the first part, {ε | A}, begins with
A, and the rest, A·e3, begins with A. Reading A, from {ε | A}·(A·e3): the first part may be
empty, so there are two terms. ({ε | A} after A)·A·e3 is A·e3, of size 9. (A·e3) after A is e3,
of size 8. The two are not equal, so the result is {A·e3 | e3}, of size 9 + 8 = **17**.

**The answer.** "after each reading the size of the expression that the reading gave is compared
first". 17 is larger than 16: `too_many_states`, limit 16, `exceeded` is `state_size`. The built
states, 2, and the transitions, 1, are far below 10,000 and 200,000.
