# refused-size-of-own-expression

A choice of B and of four repetitions directly inside one another around A, with `MAX_BLOCKS` 8.
The model's own expression is one larger than the size limit, so it is refused before anything is
read. Quotes are from ADR-0044, "Amendment of 2026-12-25", unless another section is named.

**Rules before rule 11.** 7 blocks (the choice, 4 `repeat`, the activities A and B), not more
than 8. No `repeat` holds a block that has the empty run.

**The limit.** "The **limit** is twice the block limit": 2 × 8 = 16.

**The expression.** "`repeat` of *r* is *r*·*r*\*" ("The construction that the import's limit
counts"). Write e1, e2, e3, e4 for one to four repetitions around A:

- e1 = A·A\*
- e2 = e1·e1\*
- e3 = e2·e2\*
- e4 = e3·e3\*

The model is the alternatives {e4 | B}.

**Its size.** "an activity has size 1", "a sequence, a set of alternatives and a multiset of
parallel parts have the sum of the sizes of their parts; a repetition *r*\* has the size of *r*".
So e1 has 1 + 1 = 2, e2 has 2 + 2 = 4, e3 has 4 + 4 = 8 and e4 has 8 + 8 = 16. The model has
16 + 1 = **17**.

**The answer.** "The size of the model's own expression is compared with the limit before
anything is read." 17 is more than 16 ("or an expression larger than twice the block limit",
the table of rules): `too_many_states`, limit 16, `exceeded` is `state_size`.

**Why the check before reading is the only one that refuses it.** Every expression that a reading
gives is within the limit:

- Reading A from {e4 | B}: B gives ∅, which is dropped. e4 = A·A\*·e1\*·e2\*·e3\* gives
  d4 = A\*·e1\*·e2\*·e3\*, of size 15.
- Reading B from {e4 | B} gives ε, of size 0.
- Reading A from d4 gives d4 again (derived in `accepted-size-of-own-expression-at-limit`).

That is 3 built states and 3 transitions. An import that compared sizes only after readings would
accept this document.
