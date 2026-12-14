# itsm-tiny: hand-verifiable fixture

Four incidents, written by hand so that every expected value below can be checked by
reading `events.csv`. The JSON and XES files hold the same 24 events, in the same order,
written by the generator's writers. Tests assert these values literally; they are not
computed by the code under test.

| Property | Expected | Why |
| --- | --- | --- |
| Events | 24 | 5 + 7 + 7 + 5 |
| Cases | 4 | INC-1 … INC-4 |
| Activities | 7 | Register incident, Categorise, Assign to group, Reassign, Resolve, Reopen, Close |
| Cases with repeated activities | 2 | INC-2 (Reassign ×2), INC-3 (Resolve ×2) |
| Ambiguous-ordering groups | 1 | INC-1: *Register incident* and *Categorise* both at 09:00:00 |
| Cases out of source order | 1 | INC-4: *Assign to group* (10:50) is written before *Categorise* (10:35) |
| Duplicate candidates | 0 | no two events are identical in every field |
| Events without a resource | 7 | INC-1: 3, INC-2: 1, INC-3: 2, INC-4: 1 |
| Events without `priority` | 7 | every event of INC-2 |
| Earliest / latest timestamp | 2026-03-02T09:00:00Z / 2026-03-03T17:30:00Z | INC-1 Register / INC-3 Close |

Mapping: CSV and JSON use the column names; XES uses the standard keys
(`case:concept:name`, `concept:name`, `time:timestamp`, `org:resource`,
`lifecycle:transition`) plus `priority` and `category`.

License: CC0-1.0.
