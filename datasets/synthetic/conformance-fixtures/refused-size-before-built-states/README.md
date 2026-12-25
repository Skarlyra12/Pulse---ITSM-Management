# refused-size-before-built-states

The model of `refused-size-at-a-later-reading` with `MAX_STATES` 6. Its readings and their sizes
are derived there. Quotes are from ADR-0044, "Amendment of 2026-12-25".

- Readings 1 to 5 give expressions of sizes 28, 6, 6, 6, 6, all within 2 × 16 = 32. After them
  there are 6 built states, not more than 6, and 5 transitions.
- Reading 6 gives an expression of size 36, larger than 32. It is also the 7th built state, more
  than 6. The transitions, 6, are within 20 × 6 = 120.

"after each reading the size of the expression that the reading gave is compared first, then the
built states reached so far, then the transitions read so far": `too_many_states`, limit 32,
`exceeded` is `state_size`.
