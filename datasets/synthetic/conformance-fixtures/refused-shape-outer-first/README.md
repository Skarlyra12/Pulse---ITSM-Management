# refused-shape-outer-first

Rule 4 broken twice: the activity is a number, and the top level has a fifth member, written after
it. "*Document order within a rule* is the order in which the values **at the reported positions**
begin. So a repeated, missing or unknown member stands where the object that holds it begins, before
every failure inside that object." (ADR-0044, "Made exact during implementation"). The top-level
object begins first: position, the empty string.
