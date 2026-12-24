# refused-name-empty

Rule 6: "`name` has no character or more than 200". The answer holds "the **limit**, for rules 1, 6,
7, 8 and 11", and "the limit of rule 6 is that of the kind of name at the position (200 for `name`,
the field length for an activity), and is given also for an empty name, a NUL or a surrogate"
(ADR-0044, "Made exact during implementation"). Limit 200, position `/name`.
