# refused-size-of-ten-branches

Ten parallel branches, each the activity Acknowledge and then an activity of its own (`Review 01`
to `Review 10`), under the default limits. This is the family that the amendment of 2026-12-25 to
ADR-0044 names: "10 parallel branches that begin with the same activity (6,144 built states, the
slowest accepted document of the measurements above) are now refused at the third reading of that
activity, where the expression has 120 alternatives of size 17, which is 2,040."

**The limit.** "2,000 with `PULSE_REFERENCE_MODEL_MAX_BLOCKS` at 1,000". The document has 31
blocks.

**The model's own expression** is the ten branches in parallel, each of size 2: **20**.

**The walk.** Acknowledge comes before every `Review` name in UTF-8 byte order, so each built
state that can begin with Acknowledge reads it first.

- **Built state 0** can begin with Acknowledge only. **Reading 1, the first of Acknowledge:** one
  alternative for each branch, its `Review` activity in parallel with the nine other branches.
  Each has 1 + 18 = 19, and there are 10: **190**. Built state 1. Reached: 2 built states, 1
  transition.
- **Built state 1** can begin with Acknowledge and the ten `Review` names. **Reading 2, the second
  of Acknowledge:** two `Review` activities in parallel with the eight other branches. The same
  two branches in either order are equal, so there are 45 alternatives, one for each two of ten.
  Each has 2 + 16 = 18: **810**. Built state 2. Reached: 3 built states, 2 transitions.
- **Readings 3 to 12, still from built state 1:** each `Review` name in turn. Only the alternative
  that holds it on its own can read it, and the result is the nine other branches in parallel, of
  size 18. Each is new. Reached: 13 built states, 12 transitions.
- **Built state 2** is the next in the order in which built states were first reached. **Reading
  13, the third of Acknowledge:** three `Review` activities in parallel with the seven other
  branches, one alternative for each three of ten, which is 120. Each has 3 + 14 = 17:
  **2,040**.

**The other two counts.** When reading 13 is made, the walk has 13 built states, and this
expression would be the 14th; it has read 13 transitions, this one included. The limits are 10,000
and 200,000. No reading before it gave more than 810.

**The answer.** 2,040 is larger than 2,000: `too_many_states`, limit 2,000, `exceeded` is
`state_size`.
