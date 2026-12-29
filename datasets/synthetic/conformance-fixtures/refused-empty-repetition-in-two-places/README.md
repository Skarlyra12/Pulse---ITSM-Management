# refused-empty-repetition-in-two-places

Rule 10: "A `repeat` holds a block that has the empty run." It is broken twice. The first repeat
holds a choice, one of whose options is optional: the choice has the empty run, because the runs of
a choice are "A run of exactly one of them". The second repeat holds an optional block. "Within a
rule the first failure in document order is reported". The first repeat begins first:
`/model/sequence/1`.
