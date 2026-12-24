"""What rule 11 of ADR-0044 bounds, measured for the last correction round of the G1 package.

Standard library only. Reads no dataset and writes nothing. It reuses ``g1_measurements.py``
and ``g0_measurements.py`` (same folder) and changes neither.

Usage: python3 -I g1_import_bound.py

Rule 11 limits built states and transitions. A transition is a reading that is not empty.
An engine that tries every activity in every built state makes many more readings than
there are transitions; one that reads only the activities an expression can begin with makes
exactly one reading per transition. This script builds the same documents both ways and
stops, as the import would, once a limit of the rule is passed.
"""

import sys

sys.dont_write_bytecode = True

import importlib.util  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

_SPEC = importlib.util.spec_from_file_location(
    "g1_measurements", Path(__file__).resolve().parent / "g1_measurements.py"
)
g1 = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(g1)
g0 = g1.g0
A, SEQ, CHOICE, PAR = g1.A, g1.SEQ, g1.CHOICE, g1.PAR

MAX_STATES = 10_000
MAX_TRANSITIONS = 20 * MAX_STATES
_FIRST: dict = {}


def first(r):
    """The activities an expression can begin with. For the expressions of ADR-0044, which
    never hold the empty language inside, these are exactly the activities whose reading
    is not empty."""
    found = _FIRST.get(r)
    if found is None:
        kind = r[0]
        if kind in "01":
            found = frozenset()
        elif kind == "a":
            found = frozenset((r[1],))
        elif kind == "seq":
            found = first(r[1]) | first(r[2]) if g0.nullable(r[1]) else first(r[1])
        elif kind == "star":
            found = first(r[1])
        else:
            found = frozenset().union(*(first(x) for x in r[1]))
        _FIRST[r] = found
    return found


def blocks(block):
    kind = block[0]
    if kind == "activity":
        return 1
    if kind in ("sequence", "choice", "parallel"):
        return 1 + sum(blocks(part) for part in block[1])
    return 1 + blocks(block[1])


def build(block, every_activity):
    """(built states, transitions, readings, seconds, which limit stopped it)."""
    began = time.perf_counter()
    model = g1.compile_block(block)
    alphabet = sorted(g0.symbols(model))
    seen = {model}
    todo = [model]
    transitions = readings = 0
    stopped = ""
    while todo and not stopped:
        state = todo.pop()
        for a in alphabet if every_activity else sorted(first(state)):
            readings += 1
            d = g0.deriv(state, a)
            if d != g0.EMPTY:
                transitions += 1
                if d not in seen:
                    seen.add(d)
                    todo.append(d)
            if len(seen) > MAX_STATES:
                stopped = "built states"
                break
            if transitions > MAX_TRANSITIONS:
                stopped = "transitions"
                break
    return len(seen), transitions, readings, time.perf_counter() - began, stopped


def documents():
    wide = PAR(*(A(f"s{i:02d}") for i in range(13)))
    yield "13 single activities in parallel, then a sequence of 980 others", SEQ(
        wide, *(A(f"t{i:03d}") for i in range(980))
    )
    yield "13 single activities in parallel", wide
    yield "10 parallel branches that begin with the same activity", PAR(
        *(SEQ(A("A"), A(f"B{i}")) for i in range(10))
    )
    yield "a choice of 999 activities", CHOICE(*(A(f"c{i:03d}") for i in range(999)))
    yield "8 parallel choices of 120 activities each", PAR(
        *(CHOICE(*(A(f"p{i}_{j:03d}") for j in range(120))) for i in range(8))
    )
    yield "10 parallel choices of 98 activities each", PAR(
        *(CHOICE(*(A(f"p{i}_{j:02d}") for j in range(98))) for i in range(10))
    )
    yield "13 parallel choices of 75 activities each", PAR(
        *(CHOICE(*(A(f"p{i:02d}_{j:02d}") for j in range(75))) for i in range(13))
    )
    yield "14 single activities in parallel", PAR(*(A(f"s{i:02d}") for i in range(14)))


def main():
    print(f"limits: {MAX_STATES} built states, {MAX_TRANSITIONS} transitions")
    for text, document in documents():
        size = blocks(document)
        activities = len(g0.symbols(g1.compile_block(document)))
        print(f"{text}: {size} blocks, {activities} activities")
        for every_activity in (True, False):
            # Each way starts from an empty memory of readings, so that neither profits
            # from the other.
            g0._DERIV.clear()
            g0._NULL.clear()
            g0._KEY.clear()
            _FIRST.clear()
            built, transitions, readings, seconds, stopped = build(document, every_activity)
            way = "trying every activity" if every_activity else "reading only what a state can begin with"
            outcome = f"refused for its {stopped}" if stopped else "accepted"
            print(
                f"  {way}: {outcome}; {built} built states, {transitions} transitions,"
                f" {readings} readings, {seconds:.2f} s"
            )


if __name__ == "__main__":
    main()
