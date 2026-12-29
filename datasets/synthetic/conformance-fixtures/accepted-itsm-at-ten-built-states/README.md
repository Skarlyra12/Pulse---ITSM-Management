# accepted-itsm-at-ten-built-states

Rule 11 refuses when "The construction above reaches more than `PULSE_REFERENCE_MODEL_MAX_STATES`
(10,000) built states, or more than twenty times as many transitions (200,000)". With `MAX_STATES`
10 the ITSM document is accepted: 10 built states are not more than 10, and 14 transitions are not
more than 200. The built states, transitions, states and shortest run are derived one by one in
[itsm-incidents](../itsm-incidents/README.md).
