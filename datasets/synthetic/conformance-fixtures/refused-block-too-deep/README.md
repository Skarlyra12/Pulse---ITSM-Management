# refused-block-too-deep

ADR-0044, "Made exact during implementation": "*Depth (rule 8)* is counted from the outside: the
outermost block has depth 1, a block directly inside it depth 2, and so on." and "The position is the
first block in document order whose depth passes the limit."

The optional block has depth 1, the sequence 2, each activity 3. The limit is 2. The first block that
begins with a depth of 3 is activity A: `/model/optional/sequence/0`. The body nests 5 levels of
`{` and `[`, not more than 2 × 2 + 1, so it is parsed and the answer has a position.
