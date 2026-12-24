# accepted-activity-at-limit

Rule 6 `invalid_name` refuses when "`name` has no character or more than 200; an activity has no
character or more than `PULSE_MAX_FIELD_LENGTH` (4,096, the limit of an imported event)". The
setting is 10 here and the longest name has 10, which is not more. Sequence of two: 3 blocks, 3
states, shortest run 2.
