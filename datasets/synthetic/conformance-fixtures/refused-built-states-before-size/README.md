# refused-built-states-before-size

The model of `refused-size-at-a-later-reading` with `MAX_STATES` 5. Its readings and their sizes
are derived there. Quotes are from ADR-0044, "Amendment of 2026-12-25".

- Reading 1 gives an expression of size 28, and readings 2 to 4 give sizes of 6, all within
  2 × 16 = 32. After them there are 5 built states, not more than 5.
- Reading 5 gives an expression of size 6, the 6th built state: more than 5. The transitions, 5,
  are within 20 × 5 = 100.

"The import refuses at the first count that passes its limit": `too_many_states`, limit 5,
`exceeded` is `built_states`. Reading 6 would give a size of 36, larger than 32, and is never
made. The answer depends on the walk order: Audit, Bill, Check and Deliver are read before Enter
because their names come first in UTF-8 byte order.
