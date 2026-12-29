# empty-populations

Model: A then B. 3 blocks, 3 built states, 2 transitions, 3 states, shortest run 2.

ADR-0045, "Fitness": "**When no case is in a figure's population, the figure does not exist.**" Case
fitness takes *C* + *D*, alignment fitness the conforming and the aligned deviating cases.

- `events.csv`: N1 is {A, B} at one instant: A B is a run, B is refused first, so `undetermined`,
  `order`. Pairs: start, {A}, {A, B} = 3. N2 records a start only: no step. *C* = *D* = 0, *U* = 1,
  *S* = 1: **no case fitness** (0 decided) and **no alignment fitness** (0 cases). The range over the
  cases with a step is from 0 of 1 to 1 of 1.
- `events-no-steps.csv`: two cases, no step at all: *S* = 0, no form, and neither figure. Both
  activities are named by the model and have no step. A `start` and a `schedule` are no steps
  (ADR-0039).
