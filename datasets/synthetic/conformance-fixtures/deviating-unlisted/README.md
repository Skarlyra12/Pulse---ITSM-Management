# deviating-unlisted

Model: A then B, 3 states. One case, A alone: a beginning, not a run, `may_be_incomplete`. Its form
has 2 points, so its size is 2 × 3 = 6.

- Budgets 6: aligned. A synchronous, B missing after record 1; cost 1, worst 1 + 2 = 3.
- Budgets 5: 6 > 5, "not listed, with the scope `form`". The form stays `deviating` with its mark
  ("an alignment explains a verdict and never decides one"). Case fitness is 0 of 1. Alignment
  fitness has no case in its population, so it **does not exist**; the case is counted beside it.
