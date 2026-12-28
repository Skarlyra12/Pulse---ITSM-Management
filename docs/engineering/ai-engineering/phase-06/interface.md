# Phase 06: interface specification

- Status: **Approved at G1** (owner, 2026-12-24, [record](g1-decision.md)), with three sentences added from the
  owner's clarifications and marked "owner, G1" below. The two interface tasks (T12a and T12b) do not stop for it
  again.
- **No new direction.** The direction of the variant pages stands as approved in Phase 05
  ([interface](../phase-05/interface.md), section 1): a ledger, ruled rows, figures that line up, words and never
  colour alone. Palette, type, spacing scale and components stay. No design tool was run for this document.
- What the words mean: [ADR-0045](../../../adr/0045-conformance-verdicts-over-admissible-orders.md). What an answer
  holds: [data model and API](data-and-api.md), section 4, whose table "Every number of the interface, and where it
  comes from" names the member and the list behind every number on these pages. A number without a row there is
  not shown.
- **Which task builds which page:** T12a the dataset section, the two model pages, the job page and the result page
  down to "Limits that were reached"; T12b the forms table of the result page, one form, activities, cases and one
  case.

## 1. What is reused, and the one addition

| Existing piece | Used for |
| --- | --- |
| The trace line: its markup, styles and rules. The variants component itself is not edited | The steps of a form, and an alignment |
| The shared scrolling table (`ScrollTable`), the paged footer, `usePaged` | Every list |
| The job state (`JobState`) and the progress page of a variant job | The check's job |
| The sentence for a list that did not load (`ListFailure`) | Every list |
| The request button on the dataset page (`RequestVariants`), as a pattern | Requesting a check |
| The shared classes of `ui.module.css`, and one new module for these pages | All styles |

**The addition: the instant.** A form is a trace line in which the steps of one instant stand together in one item,
joined by "+", for example `Register incident + Categorise → Assign to group → Resolve`. On screen a thin rule
under the item marks it; to a screen reader the item ends with "at the same instant". Inside an instant the steps
are in name order, because the log records no order there, and the page says so once, above the first such line:
"Steps joined by + were recorded at the same instant. Their order is not recorded."

**Not done:** no drawing of the model, no colour per verdict, no icons beside labels, no cards, no new font, no
animation, no deviations on the process map.

## 2. Pages and navigation

```mermaid
flowchart LR
    D["Dataset<br/>/datasets/id"] -->|Check against a model| J["Job<br/>/conformance-jobs/id"] --> R
    D --> R["Result<br/>/conformance/id"]
    D --> ML["Reference models<br/>/reference-models"]
    ML --> M["One model<br/>/reference-models/id"]
    M --> R
    R --> F["One form<br/>/conformance/id/forms/number"]
    R --> A["Activities<br/>/conformance/id/activities"]
    R & F & A --> C["Cases<br/>/conformance/id/cases"]
    C --> O["One case<br/>/conformance/id/case?case=…"]
    O --> E["Events of the case<br/>/datasets/id?case=…"]
```

- Every page links back to its parent in the first line. The main navigation does not change.
- **The address holds the state:** verdict, reason, mark, form, activity and kind. A copied link opens the same view.
  An unreadable value loads nothing and says which control to correct, without repeating the value.
- A case ID is always a query parameter, never a path segment.

### Dataset page: a section "Conformance"

After "Variants": the stored results (model name, date, and "70 conforming, 5 deviating (2 may be incomplete, 3
cannot be completed), 25 undetermined (24 order not recorded, 1 not checked) of 100 cases with a completed
activity"), or "No check yet". A count of 0 deviating or 0 undetermined cases has no parenthesis; otherwise both
numbers of the parenthesis are written, a 0 too. The same line stands for each result on the page of a model.
(Corrected on 2026-12-25 after the review of the whole branch: the line first read "70 conforming, 0 deviating, 30
undetermined of …", which counted deviating cases without their mark and undetermined cases without their reason,
against ADR-0045, which wins.) Then a choice of the imported models, the button "Check against
this model", and a link "Reference models". Without a model: "Import a reference model first", linked. A dataset
over the event limit gets the API's refusal with the limit.

### Reference models

1. The list: name, activities, blocks, states, date.
2. **Import:** a text area for the document and a file chooser that fills it, with the button "Import model". Under
   it, one sentence: "A model is a JSON document in Pulse's format. It says which completed activities may follow
   which." The page links to no example: the three scenario models are files of the repository, which the
   application does not serve. They are listed in `datasets/synthetic/README.md` once T3 has added them, and a
   reader chooses one with the file chooser.
3. **A refusal** is shown at the form, as a sentence per rule, with the limit or count and the position, never with
   a name from the document. The position is the one the API sends: it names an object of the format and never a
   member that the document made up.

| Rule | Sentence |
| --- | --- |
| `too_large` (the platform's `body-too-large`, which has no `rule` and no `limit` member) | "The document is too large to import." followed by the API's own sentence, which holds the limit in bytes |
| `not_json` | "This is not a JSON document." |
| `duplicate_member` | "An object at *position* has the same member twice." |
| `wrong_shape` | "The object at *position* is not a block of the format." |
| `unsupported_format` | "This is not a Pulse process model of format version 1." |
| `invalid_name` | "A name at *position* is empty, too long (limit *n* characters) or holds a character that cannot be stored." |
| `too_many_blocks`, `too_deep` | "The model has *count* blocks; the limit is *n*." "Blocks nest deeper than the limit of *n*." |
| `empty_block` | "The block at *position* has no part." |
| `empty_repetition` | "The repetition at *position* repeats something that may be empty. Write it as an optional repetition." |
| `too_many_states`, `exceeded` = `built_states` | "The model is too large to build: it needs more than *n* states. Parallel blocks multiply them." |
| `too_many_states`, `exceeded` = `transitions` | "The model is too large to build: it needs more than *n* links between its states. Parallel blocks and long choices multiply them." |
| `too_many_states`, `exceeded` = `state_size` (ADR-0044, amendment of 2026-12-25) | "The model is too large to build: one of its states would hold more than *n* activities. Parallel branches that begin with the same activity multiply them, and so does a repetition inside a repetition." |

In these sentences *n* is the `limit` member, which is the limit that `exceeded` names. "Links between its states" is
the page's word for transitions: "step" means a completed activity of a case here and is not used for anything else.

### One model

Its name; "*a* activities, *b* blocks, *s* states; the shortest run has *r* steps"; the checksum; the **outline**: nested
lists, one line per block, the kind as a word ("in sequence", "one of", "in parallel", "one or more times",
"optional") and activities as text. Then the results that use it, and "Delete model". While a result or a job
names it, the button is replaced by: "This model has *n* results. A result leaves only with its dataset, so the
model cannot be deleted before them."

### Result

1. **The question as a sentence:** "*Dataset* checked against *model*", both linked, with the date.
2. **The verdicts, as sentences with every denominator** (section 3 gives the exact words).
3. **Fitness:** the two figures as whole numbers and the range, or the sentence that there is none.
4. **What is not assessed**, only the lines that apply: cases without a completed activity (`cases_without_steps`);
   events that are not steps, by lifecycle value (`other_events`), and "in *n* cases" (`cases_with_other_events`);
   the number of activities of the log that the model does not name (`activities_not_in_model`); the number of
   activities of the model that the log never has (`activities_not_in_log`). Each count of cases is a link to those
   cases, and each count of activities a link to the activities page narrowed to them.
5. **Limits that were reached**, only when one was: one sentence per budget and scope (section 3), with the forms
   and the cases it left out (`budgets`), each a link.
6. **The forms table**, in the order of the API (cases, most first): the form line (first 12 steps, then "and 9
   more", which opens the form), verdict in words with its reason or mark, cases, and for a deviating form its
   number of deviations. Links above it narrow the list by verdict, reason and mark, each with its number of forms,
   which the result stores (`verdicts`, the member `forms` of each count) and no request counts.

### One form

Its line in full, paged above 200 steps; verdict, reason or mark in words; cases, linked. For a form with several
admissible orders: "This form has several possible orders. The check counted *n* pairs." For a deviating form:

- "At least *k* changes separate these cases from the model."
- **The alignment as a trace line of moves.** A synchronous move is the activity alone. The others carry their
  word: `extra: Resolve`, `missing: Close`. The steps of one instant keep their rule.
- The deviations as a list in words: "extra: the second Resolve", "missing: Prepare workplace, between Deliver
  equipment and First working day", "missing: Close, after Resolve, at the end".
- Under both, always: **"This is one explanation with the fewest changes. Another can be equally short. The number
  of changes is exact; which step is named, and where a missing step is placed, follows a fixed rule."**
- Under both, when the form has steps that share an instant (owner, G1): **"Steps recorded at the same instant are
  shown together. The explanation does not say in which order they happened: the log does not record it."**

For a deviating form without an alignment: "Deviating. Its deviations are not listed: this form is larger than the
limit for one explanation (*n*)." or "…: the limit for all explanations of this result (*n*) was used up."

### Activities

A table: activity, steps, extra (deviations and cases), missing (deviations and cases), and "not in the model" or
"never in the log" where it applies. Every number of cases is a link to those cases. Above it: "Counted over the
deviating cases whose deviations are listed."

### Cases, and one case

The list: case, verdict with reason or mark, deviations, form line. Its filters are the links that led to it, shown
as a sentence: "Deviating cases that may be incomplete", "Cases with an extra Resolve".

One case: its verdict sentence, its form, and its deviations, each with the record it names: "extra: Resolve,
record 1204" and "missing: Close, after record 1207". When the case has events that are not steps: "*n* of its
events are not completed activities and are not part of the check." A link "Events of this case" opens the events
table for the case, whose "Record" column shows the same numbers. The page reads the case from the list of cases
narrowed to its ID (`case_id`), and its deviations from the list of deviations narrowed the same way; a case ID
that the result does not have gives the empty state "This result has no such case", without repeating the ID.

## 3. The words

These sentences are the contract of the pages. Tests assert them.

**Verdicts**

| API value | Label | Sentence where the verdict is explained |
| --- | --- | --- |
| `conforming` | Conforming | "Every order that the log allows for this case is a run of the model." |
| `deviating` | Deviating | "No order that the log allows for this case is a run of the model." |
| `undetermined` | Undetermined | "The log does not decide." Always followed by its reason |
| no verdict (a case without a step) | Not assessed | "This case has no completed activity." |

**Reasons of undetermined**

| API value | Label | Sentence |
| --- | --- | --- |
| `order` | order not recorded | "Some orders of its same-instant steps are runs of the model and others are not. The log does not record which order it was." |
| `limit`, scope `form` | not checked | "The check of this form's orders needs more than the limit of *n* pairs." |
| `limit`, scope `result` | not checked | "The limit for all checks of this result (*n* pairs) was used up before this form." |

**Marks of a deviating case**

| API value | Label | Sentence |
| --- | --- | --- |
| `may_be_incomplete` true | may be incomplete | "In at least one order that the log allows, the steps so far are the beginning of a run of the model, but no order reaches an end of it. The case may be unfinished, or its last steps may be missing." |
| `may_be_incomplete` false | cannot be completed | "In no order that the log allows are the recorded steps the beginning of a run of the model, whatever comes later." |

Both sentences speak of orders, as ADR-0045 does. Neither says that the steps of the case "fit" the model: for a
form with several admissible orders that would state as fact what one order supports.

**What a verdict says** (owner, G1). One sentence under the verdict paragraph of the result page and under the
verdict of one case:

> A verdict compares the recorded events with the model. A deviating case shows that the record and the model
> differ; it does not show that the work itself went wrong, because a step can happen without being recorded.

**Counts and denominators.** One paragraph on the result page, every number a link, zero counts kept. The numbers
in the two examples below are invented to show the form:

> Of 104 cases, 100 have a completed activity and 4 have none. Of those 100: 70 conform. 5 deviate: 2 may be
> incomplete, 3 cannot be completed. 25 are undetermined: 24 because an order is not recorded, 1 because a limit was
> reached.

**Fitness**

> Case fitness: 70 of 75 decided cases conform. Counting the 25 undetermined cases either way, between 70 and 95 of
> the 100 cases with a completed activity conform.
>
> Alignment fitness: 9 changes of at most 1,010 over the same 75 cases.

- A percentage may stand beside the two whole numbers, never alone, and with the rounding rule of the variant pages
  ("<0.1%", ">99.9%").
- **The rate and the range are two statements and never one number** (owner, G1). The first sentence is the rate
  over the decided cases. The second is the possible range over every case with a completed activity, and is
  labelled "possible range" where it has a label. When no case is undetermined, the second sentence reads: "No
  case is undetermined, so this is also the share of all cases with a completed activity."
- When a population is empty: "No case could be decided, so there is no fitness figure." Never 0, 1 or a dash.
- When deviating cases are left out of alignment fitness: "3 deviating cases are not counted: their deviations are
  not listed."

**Made exact during implementation** (coordinator, 2026-12-24, on questions of the first interface task; no number
and no meaning changes).

- *A number is a link only when a list has its length.* The cases with a completed activity, the decided cases and
  the two ends of the possible range are sums of stored counts and have no list of their own: they are text. Every
  other number of cases, forms or activities is a link.
- *Limits on the result page,* one sentence per budget and scope, *f* and *c* each a link to those forms and cases:
  - "*f* forms, with *c* cases, were not checked: the check of each needs more than the limit of *n* pairs."
  - "*f* forms, with *c* cases, were not checked: the limit for all checks of this result (*n* pairs) was used up
    before them."
  - "*f* deviating forms, with *c* cases, have no listed deviations: each is larger than the limit for one
    explanation (*n*)."
  - "*f* deviating forms, with *c* cases, have no listed deviations: the limit for all explanations of this result
    (*n*) was used up before them."
- *Deviating cases left out of alignment fitness, by both limits at once:* the sentence keeps their sum as text and
  adds the two numbers, each a link: "3 deviating cases are not counted: their deviations are not listed (2 for the
  limit of one explanation, 1 for the limit of all explanations)."
- *Decided cases, and nobody in alignment fitness:* "Alignment fitness has no figure: no case conforms, and the
  deviations of no deviating case are listed."
- *No decided case, and undetermined ones:* the sentence that there is no fitness figure, and then the possible
  range as its own sentence, as always.
- *A model that only a waiting or running check names:* "A check against this model is waiting or running, so the
  model cannot be deleted yet." With results as well, the sentence on results comes first.
- *Two more numbers that are sums of stored counts* (review of the first interface task): the events that are not
  steps, in all, are the events less the steps; the cases that are undetermined because a limit was reached are
  those of both scopes together, and that number is a link, because the list of cases with the reason `limit` has
  its length.
- *One form or one case:* a sentence agrees in number ("1 form, with 1 case, was not checked"). The words are
  otherwise those above.
- *A link's name is its number.* The sentence around it gives the meaning, for a reader and for a screen reader
  alike: a number link carries no label of its own that repeats or replaces words of the sentence.
- *A value of `exceeded` that the page does not know:* "The model is too large to build: a limit of *n* was
  passed." It never breaks the page.

**Made exact for the forms, the alignments and the cases** (coordinator, 2026-12-24, on questions of the second
interface task; no number and no meaning changes).

- *An instant is never split.* In an alignment line an instant stays one item, its steps in name order as on the
  form line, each with its word when it is extra. A missing move that the alignment places between two moves of
  the same instant is written inside that item, after its steps: "A + B + missing: X". Two items would say that
  one step of the instant came before the other, which the log does not record (owner, G1). A missing move between
  two instants, before the first or after the last is an item of its own.
- *Where a missing step is placed, on one form.* Three places: "missing: X, before Y, at the start", "missing: X,
  between Y and Z", "missing: X, after Y, at the end". A neighbour is named as its instant, as the line shows it
  ("between A + B and C"). When the step before and the step after are of the same instant: "missing: X, among
  A + B".
- *Where a missing step is placed, on one case:* "missing: X, before record *b*", "missing: X, between record *a*
  and record *b*", "missing: X, after record *a*", with the two records as the API gives them. The page of one case
  does not know whether two records share an instant; it knows only whether the case has steps that share one.
  **Where it has (owner, G2, 2026-12-28, TB-36): "missing: X, next to record *a* and record *b*", with no word of
  order,** because "between" would read as an order of two records that the log may not record; the sentence under
  the list says what the explanation does not say. Where no two steps of the case share an instant, the two records
  are in a recorded order and "between" stays.
- *An extra step on one form:* "extra: X" when the form holds the activity once; otherwise its ordinal among the
  steps of that activity in the order of the form line: "extra: the second X". Words up to "ninth", then "the 10th
  X". On one case the record names the step and there is no ordinal.
- *A record number* is written as the events table writes it, without a separator: it names a record and is not a
  quantity.
- *The verdict cell of a list:* "Conforming", "Deviating, may be incomplete", "Deviating, cannot be completed",
  "Undetermined, order not recorded", "Undetermined, not checked: limit for one form", "Undetermined, not checked:
  limit for all checks", "Not assessed". *The deviations cell* of a form or case whose deviations are not listed:
  "not listed: limit for one explanation" or "not listed: limit for all explanations"; of a conforming one it is
  empty, not a zero.
- *The links above the forms table* are labels with their numbers, the whole of "Conforming: 6" being the link:
  no sentence stands around them, so the label belongs to the link. All are always shown, zero counts included; the
  one in force is marked as current. They are: All forms; Conforming; Deviating; Deviating, may be incomplete;
  Deviating, cannot be completed; Undetermined; Undetermined, order not recorded; Undetermined, not checked. The
  last is the sum of both scopes, and the list of forms with the reason `limit` has its length.
- *The narrowing of the cases list as a sentence:* "All cases", "Conforming cases", "Deviating cases", "Deviating
  cases that may be incomplete", "Deviating cases that cannot be completed", "Undetermined cases", "Undetermined
  cases: order not recorded", "Undetermined cases: not checked" (with a scope: ", limit for one form" or ", limit
  for all checks"), "Deviating cases whose deviations are not listed" (with a scope: ": limit for one explanation"
  or ": limit for all explanations"), "Cases with events that are not completed activities", "Cases without a
  completed activity", "Cases of form 26", "Cases with an extra Resolve", "Cases with a missing Close". Two
  narrowings are joined in the order verdict, form, activity: "Deviating cases of form 26". On one form: "26 cases
  have this form", the number a link.

**Made exact after the review of the second interface task** (coordinator, 2026-12-24; no number and no meaning
changes).

- *An instant is whole wherever a line is shortened or paged.* A shortened form line ends before an instant that
  does not fit whole, never inside it, and "and *n* more" counts the steps that are not shown. The forms table
  and the cases table show up to 12 steps, the page of one case up to 30, which is as many as the API sends with
  a case. A paged list of
  steps or of moves holds back an instant whose last step or move may be on the next page, with everything after
  it, until that page is loaded.
- *Agreement in number:* "At least 1 change separates this case from the model." "At least *k* changes separate
  these cases from the model." Ordinals from 10 take their English ending ("the 21st", "the 22nd", "the 23rd").
- *The forms table narrowed by a limit,* one line under the links: "Undetermined forms: not checked, limit for one
  form" or "…, limit for all checks"; "Deviating forms whose deviations are not listed: limit for one explanation"
  or "…: limit for all explanations". The words are those of the cases list.
- *The cases list:* "Cases whose events are all completed activities" for the narrowing that leaves out the cases
  with other events. A narrowing is described only when it is one of the sentences of this specification or two
  of them joined as above; any other combination of values is treated as an address that cannot be read, and the
  message names the controls to correct. An activity is named in the sentence only when the list has loaded; when
  the result has no such activity the page says "This result has no such activity" and does not repeat the name.
- *The activities page.* Its title is "Activities"; narrowed: "Activities with a deviation", "Activities without a
  deviation", "Activities of the log that the model does not name", "Activities that the model names",
  "Activities of the model that the log never has", "Activities that the log has". Columns: Activity, Steps,
  Extra, Cases with an extra step, Missing, Cases with a missing step, Note. The link to it from the forms section
  is "Deviations by activity".
- *Links back and out of a narrowing:* "Back to the result", "Back to the cases", "Show all cases", "Show all
  activities".

**Never.** An undetermined case is never counted or coloured as conforming. "Fits", "valid", "correct", "error" and
"violation" are not used for a case; "deviation" is used only for an extra or missing step of a deviating case. A
verdict is never shown by colour or an icon alone, and conforming is not green nor deviating red.

## 4. States

Every page has these, each written as a sentence and tested: loading; empty (no model, no result, no form of a
verdict); refused (a model, or a dataset over the limit, with the limit); job waiting, running and failed; a job
whose model was deleted ("The model of this check no longer exists"); a list that did not load, with a message for
*that* list and never shown as an empty one; an unreadable address; a deleted dataset; a result of an earlier
version, with the notice that the variant pages use; and **demo mode**: the API refuses the write, and the page
shows "This demo shows prepared results only" next to the button that was used.

## 5. Rules for the implementation

The rules of the Phase 05 specification, section 4, hold unchanged: semantics of a trace line, real tables in the
shared wrapper, existing tokens only, tabular right-aligned figures, sentence case, announcements, focus, long names
that break and are never cut. In addition:

| Topic | Rule |
| --- | --- |
| The instant | One `<li>` per instant. Its steps are joined by "+" as text, and its accessible name ends with "at the same instant" |
| A move | The word of the kind is text in the item, before the activity. A synchronous move has no word. Nothing is struck through |
| The outline | Nested lists with the kind of each block as text. It is not a diagram and has no lines or boxes |
| Numbers | A figure is its two whole numbers. Zero counts are shown in the verdict paragraph, so that the three verdicts are always seen together |
| Links | Every number of cases opens its list, and the list's length is that number |

**Checked in each of the two interface tasks, for its pages:** WCAG 2.2 A and AA rules with axe on every page and state, at 1440, 390 and 320
CSS pixels; the whole path by keyboard alone; no sideways scroll at 320; component tests with real API responses.
This is automated evidence, not a claim of conformance (RB-9). The engineer confirms in the handoff the checklist
that closes the Phase 05 specification.
