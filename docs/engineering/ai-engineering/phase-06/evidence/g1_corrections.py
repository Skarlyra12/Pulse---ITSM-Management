"""Further measurements for the Phase 06 G1 package, made for the corrections after its review.

Standard library only. Reads the three committed synthetic logs and writes nothing. It reuses
``g1_measurements.py`` and ``g0_measurements.py`` (same folder) and changes neither.

Usage: python3 -I g1_corrections.py <path to datasets/synthetic>

1. What building the states of a model costs: built states (before merging), states (after),
   transitions, and time, for the scenarios and for documents at the limits.
2. How many nodes the search for the canonical alignment takes, which has to visit every node
   up to the least cost, against the search that stops at the first end.
3. How a canonical document writes a name with a quote, a backslash and control characters.
"""

import sys

sys.dont_write_bytecode = True

import importlib.util  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

_SPEC = importlib.util.spec_from_file_location(
    "g1_measurements", Path(__file__).resolve().parent / "g1_measurements.py"
)
g1 = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(g1)
g0 = g1.g0
A, SEQ, CHOICE, PAR = g1.A, g1.SEQ, g1.CHOICE, g1.PAR


def blocks(block):
    kind = block[0]
    if kind == "activity":
        return 1
    if kind in ("sequence", "choice", "parallel"):
        return 1 + sum(blocks(part) for part in block[1])
    return 1 + blocks(block[1])


def build(block, cap):
    """Built states and transitions of the construction, trying every activity in every
    state as the simplest engine would, and the time that takes."""
    began = time.perf_counter()
    model = g1.compile_block(block)
    alphabet = sorted(g0.symbols(model))
    seen = {model}
    todo = [model]
    transitions = 0
    while todo and len(seen) <= cap:
        state = todo.pop()
        for a in alphabet:
            d = g0.deriv(state, a)
            if d != g0.EMPTY:
                transitions += 1
                if d not in seen:
                    seen.add(d)
                    todo.append(d)
    return len(seen), transitions, len(alphabet), time.perf_counter() - began


def section(title):
    print()
    print("##", title)


def main():
    root = Path(sys.argv[1])

    section("1. Building the states of a model")
    for name, document in g1.DOCUMENTS.items():
        built, transitions, activities, seconds = build(document, 100_000)
        machine = g1.Machine(document, 100_000)
        print(
            f"{name}: {blocks(document)} blocks, {activities} activities, {built} built states,"
            f" {machine.states} states, {transitions} transitions, {seconds:.3f} s"
        )
    constructed = [
        ("a choice of 999 activities", CHOICE(*(A(f"c{i:03d}") for i in range(999)))),
        ("13 single activities in parallel", PAR(*(A(f"s{i:02d}") for i in range(13)))),
        ("10 parallel branches that begin with the same activity", PAR(*(SEQ(A("A"), A(f"B{i}")) for i in range(10)))),
        ("8 parallel choices of 120 activities each", PAR(*(CHOICE(*(A(f"p{i}_{j:03d}") for j in range(120))) for i in range(8)))),
        ("10 parallel choices of 98 activities each", PAR(*(CHOICE(*(A(f"p{i}_{j:02d}") for j in range(98))) for i in range(10)))),
        ("12 parallel choices of 80 activities each", PAR(*(CHOICE(*(A(f"p{i:02d}_{j:02d}") for j in range(80))) for i in range(12)))),
        ("13 parallel choices of 75 activities each", PAR(*(CHOICE(*(A(f"p{i:02d}_{j:02d}") for j in range(75))) for i in range(13)))),
    ]
    for text, document in constructed:
        built, transitions, activities, seconds = build(document, 10_000)
        over = " (stopped above 10,000 built states)" if built > 10_000 else ""
        print(
            f"{text}: {blocks(document)} blocks, {activities} activities, {built} built states{over},"
            f" {transitions} transitions, {seconds:.2f} s"
        )

    section("2. Nodes taken by the search for the canonical alignment")
    for name, document in g1.DOCUMENTS.items():
        machine = g1.Machine(document, 100_000)
        cases, _ = g0.load(root / g1.FOLDERS[name] / "events.csv")
        steps = {c: sorted((e for e in evs if g0.is_step(e)), key=lambda e: (e[0], e[1])) for c, evs in cases.items()}
        for clock in ("second", "day"):
            forms = set()
            for ordered in steps.values():
                n = len(ordered)
                changed = [ordered[:i] + ordered[i + 1 :] for i in range(n)]
                for i in range(n - 1):
                    a, b = ordered[i], ordered[i + 1]
                    if a[2] != b[2]:
                        changed.append(ordered[:i] + [(a[0], a[1], b[2], a[3]), (b[0], b[1], a[2], b[3])] + ordered[i + 2 :])
                for i in range(n):
                    e = ordered[i]
                    changed.append(ordered[: i + 1] + [(e[0], e[1] + 0.5, e[2], e[3])] + ordered[i + 1 :])
                for result in changed:
                    form = tuple(tuple(sorted(i)) for i in g0.form_of(result, clock))
                    if g1.verdict(machine, form)[0] == "deviating":
                        forms.add(form)
            first = canonical = size = 0
            began = time.perf_counter()
            for form in forms:
                first = max(first, g1.align(machine, form)[1])
                canonical = max(canonical, g1.align(machine, form, canonical=True)[1])
                size = max(size, g1.points(form) * machine.states)
            print(
                f"{name}, clock {clock}: {len(forms)} deviating forms; most nodes taken, stopping at the"
                f" first end {first}, for the canonical alignment {canonical}; largest size {size};"
                f" {time.perf_counter() - began:.2f} s for both"
            )
    names = [f"s{i:02d}" for i in range(14)]
    machine = g1.Machine(PAR(*(A(x) for x in names)), 1 << 20)
    form = (tuple(names[:-1]),)
    began = time.perf_counter()
    cost, taken, _ = g1.align(machine, form)
    middle = time.perf_counter()
    cost2, taken2, moves = g1.align(machine, form, canonical=True)
    print(
        f"14 activities in parallel, 13 at one instant: stopping at the first end {taken} nodes in"
        f" {middle - began:.2f} s; canonical {taken2} nodes in {time.perf_counter() - middle:.2f} s;"
        f" cost {cost} and {cost2}; size {g1.points(form) * machine.states}"
    )

    section("3. A name in a canonical document")
    name = 'He said "no" \\ then\ttab,\nline, \x1f unit separator, é and 日本'
    text = json.dumps({"activity": name}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    print(text)
    print("bytes:", len(text.encode()), "| read back equal:", json.loads(text)["activity"] == name)


if __name__ == "__main__":
    main()
