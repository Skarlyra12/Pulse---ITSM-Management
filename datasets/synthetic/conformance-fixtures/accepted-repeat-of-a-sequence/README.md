# accepted-repeat-of-a-sequence

A repeat of the sequence A, B. Its runs, "One or more runs of *b*, one after another", are AB, ABAB
and so on. Rule 10 does not apply: the sequence has no empty run.

**Blocks** 4: the repeat, the sequence, A, B. **Activities** 2.

**Built states.** ADR-0044: "`repeat` of *r* is *r*·*r*\*", and "(*r*·*s*)·*t* is written
*r*·(*s*·*t*)". With *r* = A·B the model is A·B·(A·B)*, state 0.

| From | Reading | Rule | Gives |
| --- | --- | --- | --- |
| 0 | A | "from *r*·*s*, (*r* after *a*)·*s*": A after A is ε, and "ε on either side is dropped" | B·(A·B)*, state 1 |
| 0 | B | A after B is ∅, and A may not be empty | ∅ |
| 1 | B | the same rules | (A·B)*, state 2 |
| 1 | A | B after A is ∅ | ∅ |
| 2 | A | "from *r*\*, (*r* after *a*)·*r*\*": (A·B) after A is B | B·(A·B)*, state 1 again |
| 2 | B | (A·B) after B is ∅ | ∅ |

3 built states, 3 transitions.

**States.** State 0 is completed by AB, ABAB and so on; state 1 by B, BAB and so on; state 2 by the
empty sequence, AB and so on. All three differ: 3 states, and only state 2 may end. State 0 is not
state 2, because the empty sequence completes one and not the other. **Shortest run** 2, A B.
