# same-instant-rewritten

The ITSM model of ADR-0044 (see [itsm-incidents](../itsm-incidents/README.md) for its states).
`events-rewritten.csv` holds the same events as `events.csv`, with another written order inside an
instant. ADR-0046: "Everything that the forms decide is equal: every total, and the tables of
activities, forms and cases, row for row." and "Only the event positions in the deviation rows can
differ, because a position belongs to the file".

Records, `events.csv`: J1 1 to 4, J2 5 to 10, J3 11 to 17. The rewritten file keeps these ranges.

- **J1** is the case of ADR-0045, "Events": "Register, then Categorise, then Assign and Resolve in
  one hour and no Close". The order Assign, Resolve is a beginning of a run, the other is not; neither
  is a run: `deviating`, `may_be_incomplete`. Pairs: start, after G, after C, {Assign}, {Assign,
  Resolve} = 5. Cost 1: Close missing after Resolve. The record before it is Resolve: **record 4**, or
  **3** in the rewritten file. ADR-0045: "Written "Assign, Resolve", the Resolve is the fourth record
  of the case; written "Resolve, Assign", it is the third."
- **J2** has {Resolve, Update ticket} at one instant. Update ticket is not in the model, so no order
  is a beginning: `cannot_be_completed`. Pairs: start, G, C, A, {Resolve} = 5 (after Update ticket
  nothing is reached, and Close is never read). Cost 1: Update ticket extra. `synchronous` before
  `extra`: Resolve, then Update ticket, whatever the file wrote first. The extra step is **record 9**,
  or **8**.
- **J3** has Resolve twice and Update ticket at one instant. Pairs 5, as J2. Cost 2: one Resolve and
  Update ticket extra (supposing a missing Reopen between the two Resolve, with Update ticket extra,
  also costs 2). After the synchronous Resolve, `extra` is before `missing`, and of the two extra
  moves "Resolve" is before "Update ticket" in byte order: synchronous Resolve, extra Resolve, extra
  Update ticket, synchronous Close. "Within an instant, the steps of one activity are taken in source
  order": the synchronous Resolve is the first one in the file, the extra one the second. The second
  Resolve is **record 16** in both files; Update ticket is **record 15**, or **14**.

**Numbers.** Byte order: Assign to group 1, Categorise 2, Close 3, Escalate 4, Reassign 5, Register
incident 6, Reopen 7, Resolve 8, Update ticket 9. Escalate, Reassign and Reopen have no step: 3
activities of the model are not in the log, 1 of the log is not in the model. Form order: the third
instant (Assign) of J2 and J3 begins (Assign, Resolve) of J1, so J1 is last. At the fourth instant
J3's (Resolve, Resolve, Update ticket) is before J2's (Resolve, Update ticket): "Resolve" before
"Update ticket" at the second name.

**Totals.** 17 events. Pairs 5 + 5 + 5 = 15. Sizes, 9 states: J3 has points 1 + 3 + 5 + 1 = 10 (the
instant {Resolve ×2, Update ticket} adds 3 × 2 − 1 = 5): 90. J2: 1 + 3 + 3 + 1 = 8: 72. J1: 1 + 2 +
3 = 6: 54. In all 216. Alignment fitness: cost 1 + 1 + 2 = 4; worst 9 + 11 + 12 = 32. Case fitness is
0 of 3.
