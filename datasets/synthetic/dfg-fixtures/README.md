# Directly-follows graph fixtures

Small event logs whose directly-follows graphs were **calculated by hand**, written in
`expected.json` before the engine ran on them. They are the ground truth for the
discovery engine (`tests/unit/test_dfg_engine.py`) and are imported through the real
pipeline in the integration tests.

| Fixture | Covers |
| --- | --- |
| `four-incidents` | The Phase 02 brief's example: linear traces, alternatives, a rework loop |
| `self-loops-and-rework` | Self-loops (2 transitions, 1 case), rework loops |
| `boundaries` | Several start and end activities, single-event cases, a disconnected component |
| `ties-and-source-order` | Identical timestamps, rows out of order in the file |
| `lifecycle` | Start and complete events under both projections |
| `alternative-paths` | Exclusive alternatives, recorded as successions only |

`events.csv` has the columns `case_id,activity,timestamp,lifecycle`; the source sequence
is the row number. `expected.json` holds one expected graph per projection. Each node
names its activity and lifecycle and gives its occurrences, distinct cases, observed
starts and ends; each edge names its endpoints as `[activity, lifecycle]` pairs and gives
its occurrences and distinct cases. Every count can be checked by reading the CSV. In
logs without lifecycle values the two projections coincide, so their expectations are
the same.

High-cardinality behaviour is not hand-calculated: it is checked against the invariants
and the independent reference implementation on generated logs.
