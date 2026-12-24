# Phase 06: interface specification

- Status: **Proposed**, part of the G1 package and of the [plan](plan.md). Approving G1 approves it, so the interface
  task (T12) does not stop for it again.
- **No new direction.** The direction of the variant pages stands as approved in Phase 05
  ([interface](../phase-05/interface.md), section 1): a ledger, ruled rows, figures that line up, words and never
  colour alone. Palette, type, spacing scale and components stay. No design tool was run for this document.
- What the words mean: [ADR-0045](../../../adr/0045-conformance-verdicts-over-admissible-orders.md). What an answer
  holds: [data model and API](data-and-api.md), section 4.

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

After "Variants": the stored results (model name, date, and "70 conforming, 0 deviating, 30 undetermined of 100
cases with a completed activity"), or "No check yet". Then a choice of the imported models, the button "Check against
this model", and a link "Reference models". Without a model: "Import a reference model first", linked. A dataset
over the event limit gets the API's refusal with the limit.

### Reference models

1. The list: name, activities, blocks, states, date.
2. **Import:** a text area for the document and a file chooser that fills it, with the button "Import model". Under
   it, one sentence: "A model is a JSON document in Pulse's format. It says which completed activities may follow
   which." and a link to the three scenario models as examples.
3. **A refusal** is shown at the form, as a sentence per rule, with the limit or count and the position, never with
   a name from the document:

| Rule | Sentence |
| --- | --- |
| `too_large` (the body limit) | "The document is larger than the limit of 262,144 bytes." |
| `not_json` | "This is not a JSON document." |
| `duplicate_member` | "An object at *position* has the same member twice." |
| `wrong_shape` | "The object at *position* is not a block of the format." |
| `unsupported_format` | "This is not a Pulse process model of format version 1." |
| `invalid_name` | "A name at *position* is empty, too long (limit *n* characters) or holds a character that cannot be stored." |
| `too_many_blocks`, `too_deep` | "The model has *count* blocks; the limit is *n*." "Blocks nest deeper than the limit of *n*." |
| `empty_block` | "The block at *position* has no part." |
| `empty_repetition` | "The repetition at *position* repeats something that may be empty. Write it as an optional repetition." |
| `too_many_states` | "The model is too large to build: it has more than *n* states, or more than twenty times as many steps between them. Parallel blocks multiply both." |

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
4. **What is not assessed**, only the lines that apply: cases without a completed activity; events that are not
   steps, by lifecycle value; activities of the log that the model does not name; activities of the model that the
   log never has. Each count of cases is a link.
5. **Limits that were reached**, only when one was: one sentence per budget and scope (section 3).
6. **The forms table**, in the order of the API (cases, most first): the form line (first 12 steps, then "and 9
   more", which opens the form), verdict in words with its reason or mark, cases, and for a deviating form its
   number of deviations. Links above it narrow the list by verdict, reason and mark, each with its number of forms.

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
record 1,204" and "missing: Close, after record 1,207". A link "Events of this case" opens the events table for the
case, whose "Record" column shows the same numbers.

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
| `may_be_incomplete` true | may be incomplete | "Every step so far fits the model, but the case does not reach an end of it. It may be unfinished, or its last steps may be missing." |
| `may_be_incomplete` false | cannot be completed | "A recorded step is not allowed by the model, whatever comes later." |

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
- When a population is empty: "No case could be decided, so there is no fitness figure." Never 0, 1 or a dash.
- When deviating cases are left out of alignment fitness: "3 deviating cases are not counted: their deviations are
  not listed."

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

**Checked in the interface task:** WCAG 2.2 A and AA rules with axe on every page and state, at 1440, 390 and 320
CSS pixels; the whole path by keyboard alone; no sideways scroll at 320; component tests with real API responses.
This is automated evidence, not a claim of conformance (RB-9). The engineer confirms in the handoff the checklist
that closes the Phase 05 specification.
