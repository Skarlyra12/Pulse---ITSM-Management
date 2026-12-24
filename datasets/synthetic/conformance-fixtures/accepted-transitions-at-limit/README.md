# accepted-transitions-at-limit

Rule 11 refuses when "The construction above reaches more than `PULSE_REFERENCE_MODEL_MAX_STATES`
(10,000) built states, or more than twenty times as many transitions (200,000)". Here `MAX_STATES`
is 2. A choice of 40 activities named `00` to `39`: from the start, each activity is a transition to
ε. Built states: the choice and ε, 2, not more than the limit. Transitions: 40, not more than
20 × 2. Blocks: the choice and 40 activities, 41. The two states differ (only ε may end), so the
model has 2 states. The 40 transitions all go from built state 0 to built state 1, one per name of
`transition_activities`.
