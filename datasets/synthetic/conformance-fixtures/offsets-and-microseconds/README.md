# offsets-and-microseconds

Model: A then B, with the states of `accepted-blocks-at-limit`. Its one run is AB.

**Instants.** ADR-0039: "An **instant** is a timestamp, to the microsecond, at which a case has at
least one step." ADR-0014 on a timestamp: "Timezone-aware, stored as UTC, microsecond precision
(PostgreSQL `timestamptz`)." So what is compared is the moment in UTC, not the text.

Records: K1 1 and 2, K2 3 and 4, K3 5 and 6.

- **K1**: A at `09:00:00+00:00`, B at `11:00:00+02:00`. 11:00 two hours ahead of UTC is 09:00 UTC:
  **one instant** {A, B}. A reader that compares the text, or the clock times, sees two instants and
  calls the case conforming. A B is a run and B A is not: `undetermined`, reason `order`. Pairs: the
  start, after A, after A and B = 3; B first fails.
- **K2**: B at `09:00:00.000001`, A at `09:00:00.000000`, both UTC. One microsecond apart: **two
  instants**, A before B, although B is written first. One admissible order, AB: `conforming`, no
  pairs.
- **K3**: A at `.000001`, B at `.000000`: two instants, B before A, although A is written first. No
  run begins with B: `deviating`, `cannot_be_completed`. A reader that cuts to the millisecond or the
  second sees one instant and calls it undetermined.

**K3's alignment.** ADR-0045: the canonical alignment is compared move by move, and "A move is
smaller by its kind, `synchronous` before `extra` before `missing`". The least cost is 2: keeping A
makes B extra and B missing, keeping B makes A missing and A extra. The first move cannot be
synchronous, so it is `extra B` and not `missing A`. Then A synchronous, then B missing. Cost 2.

**Events.** "An extra step names its event": record 6. A missing step names "the events of the
nearest moves before and after it that read a step, where they exist": before it is the synchronous
A, record 5; nothing follows.

**Numbers.** A 1, B 2. Form order (ADR-0046): "Two instants compare as those lists, name by name in
byte order, a list that is the beginning of the other first." So (A) comes before (A, B), which
comes before (B): K2's form is 1, K1's 2, K3's 3.

**Totals.** 6 events, all steps. Pairs used 3. K3's form has 3 points, so its size is 3 × 3 = 9.
Case fitness: 1 of 2 decided. Alignment fitness: K2 and K3; cost 2; worst "its steps + the shortest
run of the model": 4 + 4 = 8.
