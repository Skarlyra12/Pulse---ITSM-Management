# names-and-canonical

The model's name and one activity name hold a quote, a backslash and control characters. The
submitted document has another member order, whitespace, `\u001F` in capitals, `\/`, and a choice
that names Zeta twice. Two activity names look alike: `Caf\u00e9` (one character é) and
`Cafe\u0301` (e and a combining accent).

## The canonical document

ADR-0044: "the JSON object `{"format": …, "model": …, "version": 1}`, with keys sorted, no
whitespace, and UTF-8. The name is left out. Blocks stay as they were written: nothing is reordered,
merged or simplified." So the choice keeps Zeta, A/B, Zeta.

"A string in it stands between quotes with exactly these escapes: `\"` for the quote, `\\` for the
backslash, `\b`, `\f`, `\n`, `\r` and `\t` for those five characters, and `\u00xx` with lowercase
digits for every other character below U+0020. Every other character is written as itself."

- `Say "yes"\`, tab, U+0001, U+001F is written `Say \"yes\"\\\t\u0001\u001f`.
- Backspace, form feed, line feed, carriage return are written `\b\f\n\r`.
- `\/` in the submitted text is the character `/`, written as itself.
- Both accented names are written with their own characters, unescaped.

`document` in `expected.json` is that text as a JSON string, so it is escaped once more there.

## Counts, states

Blocks: the sequence, four activities, the choice and its three: 9. Distinct names 6. "alternatives
... equal alternatives count once": the choice is `{Z | B}`. 6 built states, 6 transitions, 6
states, shortest run 5 (S, X, P, Q, then B or Z).

## The log

"Names are compared exactly, as ADR-0039 compares them: no trimming, no case folding and no Unicode
normalisation." The log has `Café` (one character é), Zeta and A/B, which are model activities, and
`café`, `zeta` and `Zeta ` (a space at the end), which are not. No step is `Cafe\u0301`.

**This log is given to the engine directly.** The platform's import trims outer whitespace from
every activity name, so the step whose name ends with a space cannot arrive through the API with
that name. ADR-0044 compares names exactly, so the fixture is right for the engine. A test of the
API must not load it.

Records: M1 1 and 2, M2 3 to 5, M3 6 and 7. No run begins with any first step, so all three cases
are `cannot_be_completed`.

- **M1** (Café, Zeta): S and X missing before, the accented twin missing between: cost 3.
- **M3** (Café, A/B): likewise, cost 3.
- **M2**: all three steps extra and all five model steps missing: cost 8 = 3 steps + shortest run 5,
  "never more than". `extra` before `missing` at every place; of the two ends of a run "A/B" is before
  "Zeta" in byte order.

**Numbers** (UTF-8 byte order): backspace... 1, A/B 2, `Cafe\u0301` 3 (its fourth byte, `e`, is
smaller than the first byte of é), `Caf\u00e9` 4, Say... 5, Zeta 6, `Zeta ` 7, café 8, zeta 9. Forms
by first step (Café before café), then (A/B) before (Zeta): M3, M1, M2.

**Totals.** 7 events. Sizes 3 × 6, 3 × 6, 4 × 6 = 60. Alignment fitness: cost 3 + 3 + 8 = 14, worst
7 + 7 + 8 = 22.
