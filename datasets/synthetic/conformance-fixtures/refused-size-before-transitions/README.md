# refused-size-before-transitions

A choice of the 40 activities `00` to `39` and of "A or nothing, then A, then six repetitions
directly inside one another around D", with `MAX_BLOCKS` 60 and `MAX_STATES` 2. One reading passes
all three limits of rule 11. Quotes are from ADR-0044.

**The limits.** Size: "The **limit** is twice the block limit", 2 × 60 = 120. Built states: 2.
Transitions: 20 × 2 = 40. The document has 52 blocks (the choice, 40 activities, the sequence,
`optional`, its A, A, 6 `repeat`, D).

**The expression.** With e1 = D·D\* and each next one e·e\* of the one before ("`repeat` of *r*
is *r*·*r*\*"), the last part is {ε | A}·A·e6. e6 has size 64 (2, 4, 8, 16, 32, 64: each
repetition doubles it). The model's own expression has 40 + (1 + 1 + 64) = **106**, not more
than 120.

**The walk.** Built state 0 can begin with `00` to `39` and A. In UTF-8 byte order the digits come
before A.

- Reading `00` gives ε, of size 0: the other alternatives give ∅. It is the 2nd built state, not
  more than 2.
- Readings `01` to `39` each give ε again. After them there are 2 built states and 40
  transitions, not more than 40.
- Reading A: every activity alternative gives ∅. {ε | A}·(A·e6) after A has two terms, A·e6 (size
  65) and e6 (size 64), so {A·e6 | e6}, of size **129**.

At this 41st reading the size, 129, is larger than 120; the built states, 3, are more than 2; and
the transitions, 41, are more than 40.

**The answer.** "after each reading the size of the expression that the reading gave is compared
first, then the built states reached so far, then the transitions read so far" (amendment of
2026-12-25): `too_many_states`, limit 120, `exceeded` is `state_size`.
