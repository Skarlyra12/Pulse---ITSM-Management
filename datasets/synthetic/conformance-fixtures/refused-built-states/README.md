# refused-built-states

The model of `accepted-states-at-limit`, which has 4 built states and 4 transitions, with
`MAX_STATES` 3. The fourth built state is more than 3: `too_many_states`, limit 3, `exceeded` is
`built_states`. The transitions, 4, are far below 20 × 3. "When only one of the two totals passes
its limit, every order names it" (ADR-0044, "Made exact during implementation").
