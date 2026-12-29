# refused-itsm-at-nine-built-states

Rule 11 counts what the construction builds, not the merged states. It refuses when "The
construction above reaches more than `PULSE_REFERENCE_MODEL_MAX_STATES` (10,000) built states, or
more than twenty times as many transitions (200,000)". ADR-0044 says of this document: "the ITSM
document below has 10 built states and 9 states." They are derived one by one in
[itsm-incidents](../itsm-incidents/README.md), with 14 transitions.

With `MAX_STATES` 9, the 10 built states are more than 9, although the 9 states are not. The 14
transitions are far below 20 × 9. "When only one of the two totals passes its limit, every order
names it": `exceeded` is `built_states`, limit 9. The model of
[accepted-itsm-at-ten-built-states](../accepted-itsm-at-ten-built-states/README.md) is the same.
