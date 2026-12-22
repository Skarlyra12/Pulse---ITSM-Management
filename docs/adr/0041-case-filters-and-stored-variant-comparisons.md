# ADR-0041: Case filters are versioned definitions, and a comparison calls nothing new that an unrecorded order could explain

- Status: Proposed (G1 of Phase 05, 2026-12-21)
- Date: 2026-12-21

## Context

The roadmap asks for "comparison between two filters or periods" and for results "reproducible from
the stored filter definitions". No case filter exists: ADR-0023 left it to a later phase, because it
"changes which events count". ADR-0027 and ADR-0031 keep views and rankings derived, not stored.

A comparison says that a variant is *new*. The order inside an instant is a convention (ADR-0014), so a
second export of the same process can make variants appear. Measured on synthetic logs by changing only
that order in the second half, a plain comparison reported 352 new variants where 3 were truly new.

## Decision

### Case start and periods

A case **starts** at the timestamp of its earliest event, whatever its lifecycle (ADR-0028's observed
span). Events that share that timestamp do not matter, so the start never depends on the export
order. It can be earlier than the first step.

A **period** is `[from, to)`: a case is in it when `from <= start < to`. Either end may be open.

- Both ends are instants. The API accepts RFC 3339 timestamps **with an offset** and refuses one without.
  Pulse stores and compares UTC, to the microsecond. More than six fractional digits are refused, because
  rounding them would move a boundary.
- "March in Lisbon" is therefore written with Lisbon's offsets. The pages enter and show UTC and say so.
- `from` has to be before `to`. An empty period is refused.
- Every case has one start, so it belongs to exactly one of several adjoining periods.

### Filters

A filter has at most three parts, and a case has to satisfy all of them:

| Part | A case satisfies it when |
| --- | --- |
| `period` | its start is in the period |
| `starts_with` | its first step is one of the named activities |
| `ends_with` | its last step is one of the named activities |

**First and last step can be unrecorded.** When steps of several activities share the first (or last) instant,
the filter looks at all of them: all named, satisfied; none named, not satisfied; some named,
**borderline**. So a filter never depends on the export order.

Each case has one outcome per filter, decided in this order:

1. its start is outside the period: `out`;
2. it has no step: `without_steps`;
3. either step condition is not satisfied: `out`;
4. either step condition is borderline: `borderline`;
5. otherwise: `selected`.

Selected, borderline, without steps and out add up to all cases, and each can be listed. **Only
selected cases count** in a ranking or a comparison and in its denominator. The number of borderline
cases is shown beside it.

A filter never shortens a case. `ends_with` is not ADR-0028's completeness: it reads steps only, so a
case in which work was started after the last step can satisfy it.

### Canonical form

A filter is normalised before it is used, and the canonical JSON (ADR-0019: sorted keys, no whitespace,
UTF-8) of this object enters the identity:

```json
{"ends_with":["Close"],"period":{"from_us":1772323200000000,"to_us":null},"starts_with":null,"version":1}
```

- Times are whole microseconds since the Unix epoch. An open end is `null`, and a period open at both
  ends is `null` itself.
- Names are matched exactly, without duplicates, sorted by UTF-8 bytes. An absent condition is `null`. An
  empty list is refused, because it would select nothing.
- A name has to be an activity with at least one step in the grouping. Otherwise the request is refused with
  the *number* of unknown names (ADR-0009).
- Any change of meaning is a new `version`. **The code keeps every version that a stored comparison uses**, so
  that the case lists behind its numbers stay the same.

A filter in the ranking is not stored. It is written in the address, and the answer repeats its
normalised form.

### Comparison

A comparison has a grouping, a filter A and a filter B. For each variant with a selected case on either
side it stores the cases and the order-dependent cases of both sides, and one class:

| Class | When |
| --- | --- |
| `common` | Selected cases on both sides |
| `only_in_a`, `only_in_b` | Selected cases on one side, and at least one of them is order-compatible with **no** case of the other side |
| `undetermined` | Selected cases on one side, and **each** of them is order-compatible with some case of the other side |
| `not_checked` | The limit was reached before the variant was decided |

"A case of the other side" means a selected or a *borderline* one: a borderline case could belong there.

**The check is deterministic.**

1. Take the one-sided variants in ranking position.
2. For each, take the distinct forms (ADR-0039) of its cases in ascending order. Forms compare instant by
   instant, each as its sorted list of activity numbers.
3. The candidates of a form are the distinct forms on the other side that have the same steps, counting
   repetitions. They are tried in the ascending order of step 2.
4. A form without a candidate, or with none compatible, decides the variant: it exists on one side only.
   If every form finds one, the variant is undetermined, and the first match of its first form gives the
   variant *it could be*: of the variants that hold a case of the matching form on the other side, the
   one with the lowest number. That is the variant itself when the other side has it only in
   borderline cases.
5. One check costs the number of steps of a form, every time a variant needs it, even when the same two
   forms were checked before. When the next check would exceed the limit, no more checks are made. Variants that still need one are `not_checked`. Those with a form that has no candidate at all are
   still decided, because that costs nothing.

The limit is 5,000,000 compared steps (`PULSE_VARIANTS_COMPARISON_MAX_STEPS`), about 10 s at the measured
2 µs a step. It is part of the identity, and the comparison states whether it was reached: whether a check was left
out because of it. Using it up exactly leaves nothing out. This limit states its scope instead of refusing the
whole result, unlike those of ADR-0022 and ADR-0023: the numbers of every row are complete without the check, and
only the class of some rows is missing.

**Totals.** Each side states its selected, borderline, without-step, out and order-dependent cases. *Both* are the
cases selected on both sides. *Neither* are the cases selected on neither side, so it includes a borderline case
that the other side does not select.

**Numbers.** Let A and B be the selected cases of each side, and a and b those of a variant. The API sends all
four. Rows are ordered by the difference in share, `|a × B − b × A|`, largest first, then by ranking position.
The product is exact; no rounded percentage is compared. If one side has no selected case, it has no shares, and rows
follow the ranking.

**Effect of order on the counts.** A selected, order-dependent case may sit in another variant than it would under
another order. A borderline case is in no row, but under its true order it may be selected and belong to one. So **in
any row, a side's number of cases cannot be wrong by more than that side's order-dependent and borderline cases
together**. Both totals are shown with every comparison. The order-dependent cases of the row itself are not such a
bound, because the missing ones can sit in another variant. The borderline cases are also the most by which a side's
number of selected cases, the whole of its shares, can be too low. The totals per *class* have no such bound: one case
can change the class of a whole variant.

**"None" is a claim too.** While a side has order-dependent or borderline cases, one of them may have run in a way
that the other side does not have. The same is possible for a variant that is undetermined, not checked or unsure. So
without a one-sided variant, the page says that no variant *is* new only when B has no such case and no variant is
undetermined, not checked or unsure. Otherwise it says that none *can be called* new. The same holds for A and
"disappeared".

*Corrected on 2026-12-22, before acceptance (final review of the phase, R-1, R-2 and R-4): the first text gave the
order-dependent cases alone as the bound. Classes, counts and stored results did not change.*

**What still follows the written order.** Which *cases* nothing on the other side explains does not depend on it. The
grouping into variants does, and with it:

- **A common variant can be common through order alone.** It is marked `unsure` when placing some of its
  order-dependent cases elsewhere would leave it on one side only. That is so unless each side has a case in it that
  is not order-dependent, or both sides have exactly the same cases in it. It stays `common`, but certain and unsure
  common variants are never given as one number only: the unsure variants and their cases on each side are stated
  (`common_unsure`).
- **How many variants are new.** Two cases with the same form, written differently, are two variants. So the
  count of variants is given together with their cases.
- **Whether a variant is common or undetermined, and which variant it `could_be`.** Both are answers about the
  variants as they were written.

**Words.** The page says "new" and "disappeared" only when both filters have a period, A's ends no later than B's
begins, and their `starts_with` and `ends_with` are equal (or absent in both). Otherwise a variant could be called new that ran in A's
period and was only filtered out. In every other comparison it says "only in A" and "only in B".

### Stored, not derived

The definition, the outcome and the checksum are stored under the comparison's identity (ADR-0040). Opening it
again reads them. This does not change ADR-0027 or ADR-0031: a filtered ranking is still derived. A comparison
is a result, because its classes take work and its wording is a claim.

## What was measured

The second half of each log was exported with another same-instant order.

| Log and clock | Truly new | Plain comparison | `only_in_b` | Truly new, but undetermined |
| --- | --- | --- | --- | --- |
| ITSM, seconds | 0 | 9 | 0 | 0 |
| ITSM, hours | 2 | 106 | 0 | 2 |
| ITSM, dates only | 3 | 352 | 0 | 3 |
| Onboarding, seconds (no ties) | 14 | 14 | 14 | 0 |
| Onboarding, hours | 14 | 16 | 12 | 2 |
| Onboarding, dates only | 28 | 461 | 0 | 28 |

No false new variant was left in any of them. A log with dates only confirms none of the true ones.

How many *common* variants are unsure? Two halves of 1,000 cases, the second as exported:

| Clock | ITSM | Onboarding |
| --- | --- | --- |
| Seconds | 0 of 14 | 0 of 66 |
| Hours | 17 of 17 | 6 of 66 |
| Dates only | 23 of 23 | 65 of 65 |

These are synthetic logs, one split and one seed. Method and limits: the
[evidence](../engineering/ai-engineering/phase-05/evidence/README.md), sections 1 and 3.

## Alternatives considered

- **Calling an unsure common variant `undetermined`.** The stricter reading. Counts and shares would stay; only the
  class would change. It makes no difference in the measured logs with seconds. In both with dates only, every variant that
  occurs on both sides would read `undetermined`, like nearly all the others, so the class would no longer tell
  the two apart. The mark gives the same warning and keeps that difference. Decided by the owner (G1-8).
- **Plain set difference.** Rejected by the measurement above.
- **The same form on the other side** instead of an order-compatible one. It left 143 variants called new
  where 28 were, and hid 13 true ones.
- **Other period rules** (last event, or the whole case inside). Not offered: a case would belong to several
  periods or to none, and the last event moves when the log grows.
- **Local time zones as names.** They need a time zone database in the identity. An offset says the same
  without one.
- **Deciding a borderline case by source order.** It would bring the export order back.
- **A test of statistical significance.** Out of scope: it would answer a question the page does not ask.

## Consequences

- With dates only, nearly every difference is undetermined. That is correct. Whenever variants are undetermined,
  the page explains why.
- Cases that had not finished when the log was exported look like new, shorter variants in the latest
  period. The page says so and offers `ends_with`.
- Comparing two datasets, filtering by attributes and saving a filter by itself need another decision.
