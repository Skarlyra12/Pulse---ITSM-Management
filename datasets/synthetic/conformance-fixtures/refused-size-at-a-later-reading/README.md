# refused-size-at-a-later-reading

Four parallel branches, each the activity Enter and then an activity of its own, with
`MAX_BLOCKS` 16. The model's own expression and the first five readings are within the size
limit; the sixth reading passes it. Quotes are from ADR-0044.

**The limit.** "The **limit** is twice the block limit": 2 × 16 = 32. The document has 13 blocks.

**Letters.** E is Enter; A, B, C, D are Audit, Bill, Check, Deliver. Pa is the branch E·A, and Pb,
Pc, Pd likewise. Each has size 2.

**The model's own expression** is [Pa ‖ Pb ‖ Pc ‖ Pd], of size 8.

**The walk.** "built states in the order in which they are first reached, starting with the
model's expression, and at each built state the activities it can begin with in UTF-8 byte order
of their names" ("Made exact during implementation"). Audit, Bill, Check and Deliver come before
Enter.

**Built state 0** can begin with E only.

- **Reading 1, E.** "from parallel parts, the alternatives, over each part, of that part after
  *a* in parallel with the others". Each branch gives its own activity in parallel with the three
  other branches: {[A ‖ Pb ‖ Pc ‖ Pd] | [B ‖ Pa ‖ Pc ‖ Pd] | [C ‖ Pa ‖ Pb ‖ Pd] |
  [D ‖ Pa ‖ Pb ‖ Pc]}. Each of the four has 1 + 6 = 7, so **28**. Built state 1.

**Built state 1** can begin with A, B, C, D and E.

- **Reading 2, A.** Only the first alternative holds A as something it can begin with; a branch
  begins with E. The part A gives ε, which is dropped: [Pb ‖ Pc ‖ Pd], size **6**.
- **Readings 3 to 5, B, C, D.** In the same way [Pa ‖ Pc ‖ Pd], [Pa ‖ Pb ‖ Pd] and
  [Pa ‖ Pb ‖ Pc], each of size **6**.
- **Reading 6, E.** From [A ‖ Pb ‖ Pc ‖ Pd] the three branches give [A ‖ B ‖ Pc ‖ Pd],
  [A ‖ C ‖ Pb ‖ Pd] and [A ‖ D ‖ Pb ‖ Pc], and the other alternatives likewise. "equal
  alternatives count once" and parallel parts are "in no order", so there is one alternative for
  each two of the four branches: 6 alternatives, each of size 2 + 4 = 6, so **36**.

**Sizes reading by reading:** 28, 6, 6, 6, 6, then 36, which is larger than 32.

**The other two counts** have not passed their limits before it, or at it. After reading 5 there
are 6 built states and 5 transitions; reading 6 gives the 7th built state and the 6th transition.
The limits are 10,000 and 200,000.

**The answer.** "The import refuses at the first count that passes its limit, with rule
`too_many_states`, `exceeded` = `state_size` and that limit": limit 32.
