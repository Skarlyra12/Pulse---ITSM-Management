# Phase 05: interface specification

- Status: **Approved** at G1, part of the [plan](plan.md). That approves this direction, so the
  interface tasks (T13 to T15) do not stop for it again.
- Made with Unslop (planning only) as light polish of an existing design: palette, type, spacing scale and components stay.

## 1. Direction

| Line | |
| --- | --- |
| **Product** | Shows the different ways the cases of a log ran, how often each occurred, and what changed between two groups of cases |
| **Character** | Exact, plain-spoken, unhurried |
| **World** | A ledger: ink on paper, ruled rows, figures that line up |
| **Moment** | The comparison table. Two thin bars in each row, A above B, on one shared scale, next to the numbers they repeat |
| **Signature** | The **trace line**: a sequence written as a line of text, its steps separated by thin arrows, wrapping like a sentence. A step whose activity already occurred says which time it is, in small figures: `Reassign (2)`. It looks the same everywhere |

**Not done:** no drawing of sequences, no colour per activity or variant, no icons beside labels, no cards,
no new font, no animation. Hundreds of activities cannot each have a colour that means something.

## 2. Pages and navigation

```mermaid
flowchart LR
    D["Dataset<br/>/datasets/id"] -->|Find variants| J["Job<br/>/variant-jobs/id"] --> R
    M["Model<br/>/models/id"] -->|link| D
    D --> R["Variants<br/>/variants/id"]
    R --> V["One variant<br/>/variants/id/variants/number"]
    R --> C["Compare: form and earlier comparisons<br/>/variants/id/compare"]
    C -->|job| O["Comparison<br/>/variant-comparisons/id"]
    R --> K["Similar variants<br/>/variant-clusterings/id"]
    R & V --> L["Cases<br/>/variants/id/cases"]
    O --> P["Cases of a side<br/>/variant-comparisons/id/cases"]
    O & K --> V
    L & P --> E["Events of a case<br/>/datasets/id?case=…"]
```

- Every page links back to its parent in the first line, as the analytics pages do. The main navigation does not
  change.
- **The address holds the state:** filter, class, side and threshold. A copied link opens the same view. An
  unreadable value loads nothing and says which control to correct, without repeating the value (as in the explorer).
- `/datasets/{id}?case=` fills the existing case filter of the events table. It is the only change to that table.

### Dataset page: a section "Variants"

After "Process models": the stored groupings (variants, cases, date), or "No variants computed yet", and one button,
"Find variants". A dataset over the limit gets the API's refusal with the limit.

### Variants

1. **Title and facts:** variants, cases with a completed activity, cases in all, "N variants cover 80% of these cases".
2. **What counts:** one sentence, "A step is a completed activity, in the order of the source file", then only the
   lines that apply:
   - "120 events in 96 cases are not steps: 118 start, 2 withdraw", linked to those cases;
   - "4 cases have no completed activity and belong to no variant", linked;
   - "Never completed: Escalate";
   - "30 cases have different activities at the same instant. Another order in the source file could put them in
     another variant", linked.
3. **Filter:** From, To, First step, Last step. Steps are chosen in a list of checkboxes with the activities that
   have a step, as in the analytics request, with a text field that narrows the list. Times are entered and shown in UTC, and the form says so. Beside
   "Last step": "A chosen last step does not prove that a case is finished: work may have started after it". After
   the filter: "1,204 of 10,000 cases selected, 3 borderline", each linked, and a button that clears it.
4. **Ranking:** rank, trace line (first 12 steps, then "and 9 more", which opens the variant), cases, share, and an
   order-dependent count only where it is not zero. Equal ranks show "=". Shares are of the *selected cases with a
   step*, and the column header says "of 1,204".

### One variant

Its trace line in full, paged above 200 steps; rank, cases, share; the activities that repeat, with their count; and its
cases: case, start, end, other events. Each case opens its events.

### Compare

Two fieldsets, "A" and "B", with the controls of the filter, and a button "Compare". Below them, the comparisons
already stored for this grouping, each written as a sentence: "Cases started in [1 Jan 2026, 1 Feb 2026) against
[1 Feb 2026, 1 Mar 2026)".

### Comparison

1. The question as a sentence, with both definitions exactly as they were stored.
2. **The answer as sentences**, for example: "12 variants, with 30 cases, are new. 3, with 5 cases, disappeared. 23 occur
   in both. For 6 more, the order of events at one instant is not recorded, so they cannot be called new or
   disappeared." If `common_unsure` is not zero, its variants are not in the number that "occur in both",
   and have a sentence of their own: "17 more were recorded in both, but another order of simultaneous events could put them on one side
   only", linked to those 17. When `reads_as_change` is false, the words are "only in B" and "only in A".
   With no one-sided variant on a side, the sentence is flat ("No variant is new") only if nothing is undetermined,
   not checked or unsure, and that side has no order-dependent or borderline case. Otherwise it is "No variant can be
   called new" (for A, "No variant can be said to have disappeared").
3. Totals of both sides in one small table: selected, borderline, without a step, order-dependent, both, neither.
   Every number is a link to its cases.
4. **The table:** trace line, class in words, cases and share of A, cases and share of B, the difference in
   percentage points and in cases, and the pair of bars. An `unsure` row says so after its class: "in both, if the
   order is right". An undetermined row adds "could be" and that variant's trace line. Above it, links narrow
   the list by class, each with its number.
5. Notes that apply, and only those: the largest possible error from order in any row, for each side the sum of its
   order-dependent and borderline cases, each part linked to its list, with the remark that borderline cases could also
   raise the number of selected cases; why variants are undetermined, whenever some
   are; not-checked variants and the limit; cases that may be unfinished in the later period, with a pointer to "last
   step".
6. If one side is empty: its counts, no shares, no bars.

### Similar variants

Reached from the ranking: a link when the variants are already grouped, otherwise the button "Group similar variants".

1. The rule in one sentence: "From the most frequent variant down, each one joins the nearest group whose first variant
   differs from it by at most 1 added, removed or replaced step, or starts a group of its own."
2. A choice of 1, 2 or 3 steps, as links, with "Each choice groups the variants anew: a larger number does not only merge
   groups."
3. **The guarantee, always visible:** "Every variant is within 1 step of the first one of its group. Two others in a group
   can be up to 2 steps apart."
4. The scope: "All 179 variants take part", or "1,000 of 98,040 variants take part: those with at least 4 cases and at
   most 200 steps", with links to those left out as rare and as long.
5. The groups: the first variant's trace line, the number of variants and cases, and its members, each with its difference
   **in words**: "adds Escalate after step 3", "replaces step 5, Close, with Cancel".
6. When clustering is unavailable: the reason, the numbers and the variants left out, no empty table.

## 3. States

Every page has these, each written as a sentence and tested: loading, empty, refused (with the limit), job waiting,
running and failed, a list that did not load (a message for *that* list, never shown as an empty one), an unreadable
address, a deleted dataset, and **demo mode**: the API refuses the request, and the page shows "This demo shows prepared
results only" next to the button that was used. A job page moves on to its result by a link, as today, for all three kinds
of job.

## 4. Rules for the implementation

| Topic | Rule |
| --- | --- |
| Semantics | A trace line is an `<ol>` with an accessible name ("Steps of variant 3"). The arrows are drawn by CSS and not read out. A repetition is text: `(2)` on screen, "2nd time" to a screen reader. "And 9 more" is a link |
| Tables | Real tables with row and column headers. One shared wrapper makes a table that scrolls sideways reachable by keyboard, with a name (TB-20). At 320 CSS pixels, a row's trace line takes the full width and its numbers follow, so nothing has to scroll sideways |
| Bars | 6 px high, square ends, `--ink` for A and `--rule-input` with an ink outline for B, on a scale from 0 to the largest share *in the whole comparison* (`largest_share`), not on the page. Hidden from screen readers, because the numbers are beside them. A share above zero is at least 1 px wide |
| Colour | Existing tokens only. No meaning by colour alone: a class is always a word. New and disappeared are neither green nor red, because Pulse does not know which is good |
| Numbers | Tabular figures, right-aligned, one format. On these pages, a share above zero that rounds to 0% reads "<0.1%", and one under the whole that rounds to 100% reads ">99.9%". The shared formatter and the pages that use it do not change. A difference has a sign and "pp". The four counts behind it are in the row |
| Recorded order | The order of the source file is never shown as proven. A trace line reads "recorded as", not "ran as", wherever its variant has order-dependent cases, and their number is next to it |
| Words | Sentence case, no exclamation marks, no trailing full stop on labels. "Similar variants" in the interface; the word "cluster" only in the API. Never "same", "equivalent" or "all within" for the members of a group |
| Spacing and type | The existing 4 px scale and the shared classes of `ui.module.css`. New styles go into one `variants.module.css` |
| Announcements | A loaded page of a list, a changed job state and the number of selected cases are announced politely, as the paged lists already do. An error belongs to its control (`aria-describedby`) and is announced at once. After a filter is applied, focus stays where it was |
| Focus and motion | The existing visible focus. No motion except the existing hover transitions |
| Long names | Break anywhere inside a step, never cut without the full text being reachable |

**Checked in every interface task:** WCAG 2.2 A and AA rules with axe on every state, at 1440, 390 and 320 CSS pixels;
the whole path by keyboard alone; no sideways scroll at 320; component tests with real API responses. This is
automated evidence, not a claim of conformance (RB-9).

**From Unslop's checklist,** the Engineer confirms in the handoff: the spacing scale; one aligned column each for labels and
numbers; three text roles and one accent; tabular figures; weights 400 to 600; no decoration added; and the
template check: with another product's name on it, would this screen still fit?
