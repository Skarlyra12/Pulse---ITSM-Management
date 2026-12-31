# Phase 07: interface specification

- Status: **Approved at the design gate** (owner, 2026-12-29, [record](g1-decision.md)), with three of the owner's
  guardrails written into the words of section 3: on workload, on returns, and on pseudonyms and anonymity. The
  interface task (T5) does not stop for it again.
- **No new direction.** The direction of the variant and conformance pages stands
  ([Phase 05](../phase-05/interface.md), section 1; [Phase 06](../phase-06/interface.md)): a light ledger, ruled
  rows, figures that line up, words and never colour alone, quiet chrome. No design tool was run for this document.
- What the words mean: [ADR-0047](../../../adr/0047-organisational-measures-over-steps-and-recorded-places.md),
  [ADR-0048](../../../adr/0048-resource-names-pseudonymised-by-the-api.md) and
  [ADR-0049](../../../adr/0049-sla-rules-are-declared-documents-and-breaches-are-derived.md). What an answer
  holds: [data model and API](data-and-api.md), section 4, whose table names the member and the list behind every
  number. A number without a row there is not shown.

## 1. What is reused, and what is added

| Existing piece | Used for |
| --- | --- |
| The shared scrolling table (`ScrollTable`), the paged footer (`PagedFooter`), `usePaged` | Every list |
| The job state (`JobState.tsx`, one more export) and the progress page of a conformance job | The job of either kind |
| The sentence for a list that did not load (`ListFailure`) | Every list |
| The request buttons of the dataset page (`RequestVariants`, `RequestConformance`), as patterns | The two requests |
| The import form of a reference model (`ImportModel`), as a pattern | The import of a rule |
| `count`, `counted`, `share`, `duration`, `instant` of `lib/format.ts` | Every figure |
| The shared classes of `ui.module.css`, and one new module for these pages | All styles |

**Two additions.**

- **The matrix.** A table with one row and one column per resource, "From" down and "To" across, each cell the
  handovers from the row's resource to the column's. It has real row and column headers, an empty diagonal, and a
  caption. It is shown only when the result has at most 12 resources; with more, the page shows the list alone and
  says: "The matrix is shown for at most 12 resources. This result has *n*; the list below is complete." It is never
  cut to fit.
- **The notice of pseudonyms.** On every page that shows a resource, directly above the first table that has a
  resource in it (made exact on 2026-12-29, as T2 built it: a table without resources that stands earlier on the
  page, like the computed graphs of a dataset, does not carry the notice), when
  `GET /api/v1/presentation` answers `pseudonymised`: "Resource names are replaced by pseudonyms in this deployment.
  A pseudonym is the same on every page of one dataset. Pseudonyms are not anonymity: other fields of a log can
  still hold names, and a resource can still be recognised by what it did." The last sentence is the owner's
  guardrail in the words of the page; the full list of what is not covered is in the threat model. The notice also
  stands on the three existing pages with a resource column (T2). When the answer cannot be read, the page says so
  and does not guess. **"Anonymous", "anonymised" and "anonymisation" are used for this feature nowhere,** on no
  page and in no comment or message, except to say what it is not, as the notice does.

**The networks are tables.** The list of pairs and the matrix are the whole of both networks, and they are the
accessible form. There is no drawing, so there is nothing that needs a non-graph alternative (decision D5).

**Not done:** no drawing of a network, no colour per verdict, no icons beside labels, no cards, no chart of a
workload, no ranking of resources by a verdict or by anything that reads as merit, no highlight of the first or the
last row of a table, no avatar, initial or any other stand-in for a person.

## 2. Pages and navigation

```mermaid
flowchart LR
    D["Dataset<br/>/datasets/id"] -->|Analyse resources| J["Job<br/>/organization-jobs/id"] --> R
    D --> R["Analysis<br/>/organization/id"]
    R --> O["One resource<br/>/organization/id/resources/number"]
    R & O --> H["Handovers<br/>/organization/id/handovers?from=&to="]
    R & O --> C["Cases<br/>/organization/id/cases"]
    C & H --> K["One case<br/>/organization/id/case?case=…"]
    K --> E["Events of the case<br/>/datasets/id?case=…"]
    D --> SL["SLA rules<br/>/sla-rules"] --> SR["One rule<br/>/sla-rules/id"]
    D -->|Evaluate this rule| J --> S
    D --> S["Evaluation<br/>/sla/id"] --> SC["Its cases<br/>/sla/id/cases"] --> E
```

- Every page links back to its parent in the first line. The main navigation does not change.
- **The address holds the state:** the narrowing of a list. A copied link opens the same view. An unreadable value
  loads nothing and says which control to correct, without repeating the value.
- A case ID is always a query parameter. **A resource is a number in an address, never a name.**

### Dataset page: two sections

After "Conformance":

- **"Resources and handovers".** The stored analyses, each with its date and the line "5 resources, 110 handovers in
  100 cases with a completed activity", or "No analysis yet". **When the result has pairs whose order is not
  recorded, the line keeps the uncertainty:** "5 resources, at least 66 handovers in 100 cases with a completed
  activity; the order of 133 neighbouring pairs is not recorded". The button "Analyse resources". A dataset over
  the event limit gets the API's refusal with the limit.
- **"Service levels".** The stored evaluations, each with the rule's name, its date and the line "3 met, 3 breached
  (0 without a recorded end), 0 open, 0 undetermined for an order, of 6 cases the rule applies to", or "No
  evaluation yet". When the log does not record for some cases whether the rule applies, the line goes on: "; for
  *k* more it is not recorded whether the rule applies". Then a choice of the imported rules, the button "Evaluate
  this rule" and a link "SLA rules". Without a rule: "Import an SLA rule first", linked.

### Analysis

1. "Resources of *dataset*", linked, with the date, and the notice of pseudonyms when it applies.
2. **What was counted,** the paragraph of section 3.
3. **Neighbouring steps,** the paragraph of section 3 with the four classes and the two bounds.
4. **Returns,** the paragraph of section 3.
5. **Resources,** a table: Resource, Steps, Share of steps, Cases, Gives, Receives, Cases that return to it, Cases
   that may return to it. Its rows stand in the order of their number of steps, and the page says so and that the
   order means nothing else (section 3). The resource opens its page. "Steps" and "Cases" open the resource's
   cases, one list whose length is "Cases" and which says what it does not show of the steps (section 3); "Gives"
   and "Receives" open the handovers from it and to it; the last two open those cases. Under the
   table, always, the sentence on what the counts are not (section 3).
6. **Handovers and common cases,** the matrix when it applies, then the list of pairs: Resource, Resource, From the
   first to the second, From the second to the first, Cases with both. Its rows stand in the order of their number
   of handovers, and the page says so. A number of handovers opens the handovers of that pair and direction; "Cases
   with both" opens those cases. A link "Only pairs with a handover" narrows it.

**No handover figure without its uncertainty.** When the result has pairs whose order is not recorded, the sentence
on least numbers (section 3) stands under the resources table, under the list of pairs and the matrix, on the page
of one resource, above the list of cases, on the page of one case that has such pairs, and above every list of
handovers. The analysis page gives the two bounds, and the line on the dataset page says "at least".

### One resource

Its label; "*s* steps (*share* of the *t* steps that name a resource) in *c* cases", the steps and the cases each
a link to its cases; "gives *g* handovers and receives *h*", each a link to those handovers; "shares a case with
*p* resources", a link to its pairs, which follow as the list above with this resource first; "*n* cases return to
it" and "*m* may return to it: the order is not recorded", each a link to those cases. Under them, always, the
sentence on what the counts are not and the second paragraph on returns (section 3). The page has no heading, no
label and no position that compares this resource with another.

### Handovers

One page for its four narrowings, with the title as a sentence: "Handovers from *A* to *B*", "Handovers from *A*",
"Handovers to *A*", "Handovers of case *c*". Columns: Case, From (label and record), To (label and record). The case
opens its page. Above the table, always, the sentence on handovers of section 3 (made exact on 2026-12-30, as T5
built it: this line said "under", section 3 says "above every list of handovers", and section 3 is the contract).

### Cases, and one case

The list: Case, Steps, Resources, Handovers, Return. Its narrowing is shown as a sentence (section 3). When the
narrowing is a class of pairs, steps without a resource or events that are not completed activities, the list has
one more column with the case's own count, and the sentence says that the figure it was opened from is the sum of
that column.

One case: "*n* completed activities, *a* of them name a resource; *r* resources"; "*e* of its events are not
completed activities and take no part", when it has any; its neighbouring pairs by class in one sentence; its
return class in words, with the resources it returns to and may return to; its handovers, each as "record 8,
Service Desk L1, to record 9, Database Team", where the two labels are those that the API sends; and a link
"Events of this case", whose "Record" and "Resource" columns show the same records and labels. A case ID that the
result does not have gives "This result has no such case", without repeating the ID.

### SLA rules, and one rule

1. The list: name, conditions, limit, date.
2. **Import:** a text area for the document and a file chooser that fills it, with the button "Import rule". Under
   it: "A rule is a JSON document in Pulse's format. It names the cases it applies to, the activity that starts the
   clock, the activity that stops it, and the limit in seconds."
3. **A refusal** is shown at the form, one sentence per rule of ADR-0049, with the limit or count and the position,
   never with a value from the document.

One rule, in words: "Applies to every case." or "Applies to cases whose first *Register incident* records *priority*
as *P1*." (with several values: "as one of *P3*, *P4*"; with several conditions joined by "and"); "The clock starts
at the first completed *Register incident* and stops at the first completed *Resolve* after it."; "The limit
is 4 h (14,400 seconds), counted around the clock." (made exact on 2026-12-30: the duration is written by `duration`
of `lib/format.ts`, as section 5 says of every limit; this line said "4 hours"); the checksum; "*n* evaluations use it"; and "Delete rule",
or the sentence why it cannot be deleted.

### Evaluation, and its cases

1. "*Dataset* evaluated against *rule*", both linked, with the date.
2. The rule in the three sentences above.
3. **The verdicts,** the paragraph of section 3, every count of cases a link.
4. **Compliance,** the two statements of section 3, or the sentence that there is none.
5. **What a verdict says,** and **how time is counted** (section 3).
6. Links to the cases by verdict and detail, each with its number. The cases undetermined for an order and the
   cases undetermined for the attribute are two links with two numbers, and no line adds them (ADR-0049,
   "Totals").

The cases: Case, Verdict, Start, End, Elapsed. "Start" is "record 20, 2026-03-02 10:30:00"; "End" the same for the
end, or "none recorded; last record 31" for a breach without an end, or empty. "Elapsed" is a duration beside the
limit, "2 h of 4 h", and empty where no end decided the verdict. A case with an end at the start's instant, or with
a changed value, has its sentence in the verdict cell (made exact on 2026-12-31, after the final review, R-11: the
sentence of a changed value in the verdict cell is followed by "A value that is a list or an object is not compared
and is counted as a change.", as section 3 says of the two sentences of the evaluation page). The case opens its
events.

## 3. The words

These sentences are the contract of the pages. Tests assert them. Numbers in the examples are those of the committed
ITSM log of 100 cases unless a line says otherwise.

**What was counted**

> Of 100 cases, 100 have a completed activity and 0 have none. All 571 events are completed activities; 396 name a
> resource and 175 do not, in 100 cases.

When the log has events that are not completed activities, the second sentence reads (the numbers are those of the
committed order-to-cash log): "Of 736 events, 636 are completed activities. 100 are not (start: 100), in 100 cases;
they and their resources take no part. Of the 636, 506 name a resource and 130 do not, in 100 cases." Each lifecycle
value stands with its count.

**Neighbouring steps**

> Between neighbouring steps of a case there are 471 pairs. 110 are handovers, in 100 cases: the two steps name
> different resources. 171 stay with the same resource, in 79 cases. In 190 a resource is not recorded, in 100
> cases. In 0 the order of the steps is not recorded.

Each of the four numbers of pairs opens the cases that hold such a pair; the number of cases beside it is the
length of that list, and the pairs are the sum over its rows.

When the last number is not 0, the paragraph goes on (the numbers are those of the same log with its clock rounded
to the hour): "Steps recorded at the same instant have no recorded order, so 133 pairs, in 39 cases, cannot be read.
The log holds at least 66 and at most 199 handovers. These are bounds: the number lies between them and need not
reach either."

Under it, and above every list of handovers, always:

> A handover is two neighbouring steps of a case that different resources recorded. It shows what the log
> recorded, not that work was passed from one to the other. Steps of work done in parallel alternate in the same
> way.

**Least numbers.** Wherever the handovers of a pair or of a resource are shown and the result has pairs whose
order is not recorded:

> The order of some steps is not recorded. Each number of handovers here is the least that the log supports; it
> can be higher.

**Returns**

> Of the 100 cases with a step that names a resource, 1 returns to a resource, 0 may return (the order of their
> steps is not recorded) and 99 do not.
>
> A case returns to a resource when it has a step by it, a later step by another resource, and a later step by the
> first again. A return is a recorded sequence of steps. By itself it is neither rework nor inefficiency: nothing
> records that the case left the resource in between, and two resources that work on a case at the same time look
> the same.

The second paragraph stands wherever a return is counted or named: on the analysis page, on the page of one
resource, above the list of cases narrowed by a return, and on the page of one case that returns or may return.

When cases have steps and none names a resource: "*n* more cases have completed activities and none names a
resource."

**Resources**

| Where | Words |
| --- | --- |
| A share | "240 of 396 (60.6%)": two whole numbers, then a percentage with the rounding rule of the variant pages |
| Above the resources table | "The rows are in the order of their number of steps. The order says nothing else about a resource." |
| Under every table of resources, and on the page of one resource | "These are counts of recorded steps and cases. They are not a measure of productivity, utilisation or individual performance, nor of effort, time spent or the quality of work. A resource can be a person, a team or a system." |
| Above the list of pairs | "The rows are in the order of their number of handovers. The order says nothing else about a pair." |
| Under the list of pairs | "Cases with both counts the cases in which each resource has a step. It does not say that they worked at the same time or with each other." |
| A step without a resource | "not recorded", in every table. Never a dash, a zero or a pseudonym |

**Words that the resource pages do not use.** The pages of the analysis are the analysis itself, one resource,
the handovers, the cases and one case. On them:

- "productivity", "utilisation" (also written "utilization"), "performance", "efficiency", "best", "worst" and
  "top" are not used about a resource: in no sentence, heading, column name, label, link or accessible name. The
  one sentence above that says what the counts are not is the only place where the first three occur.
- "rework", "inefficient", "bounce" and "ping-pong" are not used for a return. The one sentence above that says
  what a return is not is the only place where "rework" and "inefficiency" occur. The roadmap's word for the
  analysis stays in the roadmap.
- No column is named "Rank", and no row carries a position number. A table of resources or of pairs is ordered by
  one stated count, and the sentence above it says which.

A component test renders each of these pages from the recorded answers and finds none of these words outside the
two sentences (AC-20). It renders them twice: as recorded, and with only the answer of `GET /api/v1/presentation`
switched to `pseudonymised`, where it also finds the notice. The recorded answers hold names in both renderings,
so the test asserts no code; that a page shows codes is proved end to end on a pseudonymised deployment.

**The narrowing of the cases list, as a sentence:** "All cases", "Cases that return to a resource", "Cases that may
return to a resource: order not recorded", "Cases that do not return to a resource", "Cases whose steps name no
resource", "Cases without a completed activity", "Cases with a step by *A*", "Cases with steps by *A* and by *B*",
"Cases that return to *A*", "Cases that may return to *A*: order not recorded", "Cases with a handover", "Cases
with neighbouring steps of the same resource", "Cases with neighbouring steps of which one names no resource",
"Cases with neighbouring steps whose order is not recorded", "Cases with a step that names no resource", "Cases
with events that are not completed activities". For the last six the page adds, with the figure it was opened
from: "The 171 pairs are the sum of the last column over these 79 cases." **Above the list "Cases with a step by
*A*", always,** whichever figure opened it: "*A* has *s* steps in these *c* cases. This list does not show how many
of a case's steps are *A*'s; the events of a case show them." It is the one list that a count of steps opens
without rows that add up to it ([data model](data-and-api.md), section 4). Any other combination of values is an
address that cannot be read. A resource is named in the sentence only when its row has loaded; when the result has
no such resource the page says "This result has no such resource".

**The return cell of a list:** "Returns", "May return: order not recorded", "Does not return", "No resource
recorded", "Not assessed" (a case without a completed activity).

**SLA verdicts**

| API value | Label | Sentence where the verdict is explained |
| --- | --- | --- |
| `met` | Met | "The first *Resolve* after the first *Register incident* is recorded within the limit." |
| `met`, with an end at the start's instant | Met | "A *Resolve* is recorded at the same instant as the first *Register incident*, and the next one within the limit, so the limit is met in whichever order they happened." |
| `breached`, `end_recorded` | Breached | "The first *Resolve* after the first *Register incident* is recorded later than the limit." |
| `breached`, `end_not_recorded` | Breached, no end recorded | "No *Resolve* is recorded after the first *Register incident*, and the case has a later record beyond the limit." |
| `open` | Open | "No *Resolve* is recorded after the first *Register incident*, and no record of the case lies beyond the limit. The log does not say what happened afterwards." |
| `undetermined`, `order` | Undetermined, order not recorded | "A *Resolve* is recorded at the same instant as the first *Register incident*. If it came after, the limit is met; if it came before, it is not, or not yet. The log does not record which." |
| `undetermined`, `attribute` | Undetermined, start not unique | "Several *Register incident* are recorded at the first instant, and they differ on what the rule asks of a case. The log does not record whether the rule applies." |
| `not_applicable`, `other_value` | Does not apply | "The first *Register incident* records another value." |
| `not_applicable`, `attribute_not_recorded` | Does not apply, value not recorded | "The first *Register incident* does not record what the rule asks for." |
| `no_start` | No start | "The case has no completed *Register incident*." |

**Counts and denominators.** One paragraph on the evaluation page, every number of cases a link, zero counts kept.
The numbers are those of the rule "P1 resolved within 4 hours":

> Of 100 cases, 100 have a completed Register incident and 0 have none. The rule applies to 6 of them and does not
> apply to 94: 93 record another value, and 1 does not record it. Of the 6: 3 are met. 3 are breached: 3 with an
> end after the limit, 0 without a recorded end. 0 are open. 0 are undetermined because an order is not recorded.

**The four groups add up to the cases,** and the page keeps them apart: no start (0), does not apply (94), applies
(6), and, only when there are any, a sentence of its own after the second:

> For *k* cases the log does not record whether the rule applies: several starts at the first instant differ.

Those *k* cases are in none of the other numbers. Then 0 + 94 + 6 + *k* is the number of cases, and the 6 are the
met, the breached, the open and those undetermined for an order.

When an attribute of the rule changes inside a case, one sentence for each side that has any: "In *n* of the 6
cases the value changes after the start. The rule reads the value at the start." and "In *m* of the 94 cases that
the rule does not apply to, the value changes after the start; they stay outside the rule for the same reason."
A later event that records the attribute as a list or an object counts among these cases
([ADR-0049](../../../adr/0049-sla-rules-are-declared-documents-and-breaches-are-derived.md), "Made exact"), and
Pulse does not compare such a value with the start's. So that the sentence stays true for them, each of the two
sentences is followed, on every result, by: "A value that is a list or an object is not compared and is counted as
a change."

**Compliance**

> 3 of 6 decided cases are met. Counting the 0 open cases and the 0 undetermined for an order either way, between 3
> and 3 of the 6 cases the rule applies to are met.

- The rate and the range are two statements and never one number, as for fitness in Phase 06. When no case is open
  or undetermined for an order, the second sentence reads: "No case is open or undetermined for an order, so this
  is also the share of all cases the rule applies to."
- **The cases whose applicability is not recorded are in neither end of the range and not in its denominator.**
  When there are any, a third sentence follows, after either form of the second: "*k* more cases may belong to the
  rule; they are not counted here." So the short form of the second sentence never stands alone when *k* is not 0:
  "all cases the rule applies to" are the cases of which the log records that it applies, and the *k* cases stay
  named beside them.
- When no case is decided: "No case could be decided, so there is no compliance figure." Never 0, 1 or a dash.
- A percentage may stand beside the two whole numbers, never alone.

**What a verdict says, and how time is counted.** Two sentences under the verdict paragraph, always:

> A verdict compares the recorded events with the rule. A breach shows that the record holds no end within the
> limit; it does not show why, and a step can happen without being recorded.
>
> Time is counted around the clock, in UTC. Working hours, holidays and pauses are not taken into account.

**Refusals of a rule,** one sentence each, with *n* the limit and *position* as the API sends it:

| Rule | Sentence |
| --- | --- |
| `too_large` (the platform's `body-too-large`) | "The document is too large to import." followed by the API's own sentence |
| `not_json` | "This is not a JSON document." |
| `duplicate_member` | "An object at *position* has the same member twice." |
| `wrong_shape` | "The value at *position* is not what the format has there." |
| `unsupported_format` | "This is not a Pulse SLA rule of format version 1." |
| `invalid_name` | "A name at *position* is empty, too long (limit *n* characters), begins or ends with a space, or holds a character that cannot be stored." |
| `too_many_conditions`, `too_many_values` | "The rule has *count* conditions; the limit is *n*." "The condition at *position* has *count* values; the limit is *n*." |
| `duplicate_condition` | "The rule at *position* names the same attribute, or the same value, twice." |
| `invalid_limit` | "The limit must be a whole number of seconds from 1 to *n*." |
| `same_activity` | "The clock cannot start and stop at the same activity." |

**Never.** A breach is never shown beside a resource, and no page counts breaches per resource. "Violation",
"fault", "failure", "slow" and "late" are not used for a case; "breached" is used only for the verdict. "Passed to",
"transferred" and "worked with" are not used for a handover or a common case. A count of a resource is never called
its productivity, utilisation or performance, and a return is never called rework, a bounce or ping-pong (the lists
above). A handover figure is never shown without its bounds, its "at least" or the sentence on least numbers when
the order of some pairs is not recorded; an SLA figure never without the cases that are open, undetermined, or of
unrecorded applicability beside it. A verdict is never shown by colour or an icon alone. A pseudonym is never
shortened, never called anonymous, and a page never shows a name and its pseudonym together.

## 4. States

Every page has these, each written as a sentence and tested: loading; empty (no analysis, no rule, no evaluation,
no row in a narrowing); a result without any step that names a resource ("No completed activity of this dataset
names a resource, so there is nothing to count between resources"); refused (a rule, or a dataset over the limit,
with the limit); job waiting, running and failed, with the sentence of its code (too many resources and too many
pairs give the limit); a job whose rule was deleted ("The rule of this evaluation no longer exists"); a list that
did not load, with a message for *that* list and never shown as an empty one; an unreadable address; a deleted
dataset; a result of an earlier version, with the notice that the variant pages use; and **demo mode**: the API
refuses the write, and the page shows "This demo shows prepared results only" next to the button that was used.

## 5. Rules for the implementation

The rules of the Phase 05 specification, section 4, hold unchanged: real tables in the shared wrapper, existing
tokens only, tabular right-aligned figures, sentence case, no emoji, announcements, focus, long names that break and
are never cut. In addition:

| Topic | Rule |
| --- | --- |
| A resource | Its label is text as the API sends it. The page never transforms, sorts by or shortens it, and never builds an address from it |
| The matrix | One `<table>` with `scope` on every header cell and a caption; an empty cell is empty, with the accessible text "no handover" |
| Numbers | A figure is its two whole numbers. Zero counts are shown in the verdict paragraph, so that the verdicts are always seen together |
| Links | Every figure of a result is a link to cases or events, in one of the two ways that the [data model](data-and-api.md), section 4, names: a list of that length, or the cases whose own counts add up to it. **One exception, as that section names it: the steps of one resource.** The link opens the cases of that resource, whose rows do not add up to its steps, and the list says so in the sentence of section 3. Only sums, differences and bounds of such figures are text: the cases with a completed activity, all events of the dataset, the cases with a step that names a resource, all pairs together, the two bounds of the handovers, the decided cases and the ends of the range, and on the evaluation page the cases with a completed start (made exact on 2026-12-30: the cases less those with no start, see the data model) |
| Durations and limits | `duration` of `lib/format.ts`; a limit is written as a duration with its seconds in parentheses (made exact on 2026-12-31, after the final review, R-1: in the Elapsed cell of a case, when `duration` writes the elapsed time and the limit as the same text, both are written exactly, by `exactDuration` of `lib/format.ts`: every unit of d, h, min, s, ms and µs that is not zero, largest first, as in "1 h 1 µs of 1 h" and "3 d 29 min of 3 d". `duration` rounds to its smaller unit, so a breached case could read "4 h of 4 h". The two sides now read the same only when the elapsed time equals the limit, which is within it (ADR-0049). In that cell the limit stands without its seconds, as the example of section 2 writes it.) |
| Records | Written as the events table writes them, without a separator |

**An end-to-end spec never asserts a resource by a literal name.** The whole suite also runs against a
pseudonymised deployment, where the name of a team is a code. A spec takes every resource label that it expects
from an answer of the API in the same run, or reads `GET /api/v1/presentation` first and expects the labels of that
mode. Counts, records, case IDs and activity names are asserted as literals. The examples of this document name
teams only to be read.

**Before a sentence of an existing page changes** (T2 adds the notice to three pages), the engineer searches
`tests/e2e/specs/` and the component tests for every sentence of that page and names the specs that read it in the
handoff. The fix of TB-36 changed one sentence and failed an end-to-end test that nobody had named.

**Checked by the interface task:** WCAG 2.2 A and AA rules with axe on every page and state, at 1440, 390 and 320
CSS pixels; the whole path by keyboard alone; no sideways scroll at 320; component tests with real API responses.
This is automated evidence, not a claim of conformance (RB-9).
