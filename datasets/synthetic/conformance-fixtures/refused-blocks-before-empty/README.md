# refused-blocks-before-empty

The first part of the sequence is an empty choice, which rule 9 refuses: "A `sequence`, `choice` or
`parallel` has no block". The model also has 7 blocks: the sequence, the choice and five activities.
Rule 7 refuses when "The model has more than `PULSE_REFERENCE_MODEL_MAX_BLOCKS` (1,000) blocks,
activities included", here 3. "**A rule is checked over the whole document before the next one, and
the first rule that fails is the answer.**" Rule 7 is earlier in the table. The count is that of all
blocks, not the limit plus one.
