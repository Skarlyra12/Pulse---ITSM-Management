# refused-empty-block-in-two-places

Rule 9: "A `sequence`, `choice` or `parallel` has no block". It is broken twice: an empty sequence
at index 1 and an empty parallel at index 2. "Within a rule the first failure in document order is
reported". The one that begins first answers, with the position of the block: `/model/sequence/1`.
