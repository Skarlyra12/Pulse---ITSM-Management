# accepted-states-at-limit

Rule 11 with `MAX_STATES` 4. From `[A ‖ B]`, A takes the A part to ε, and "a parallel construct
drops parts that are ε and is the remaining part when one is left": the state is B. B gives A. From
B, B gives ε; from A, A gives ε. Built states `[A ‖ B]`, B, A, ε: 4, not more than the limit.
4 transitions, not more than 20 × 4. No two of the four states have the same continuations (they
can be followed by AB or BA; B; A; the empty sequence), so the model has 4 states.
