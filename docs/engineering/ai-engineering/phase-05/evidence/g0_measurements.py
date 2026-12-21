"""Phase 05, G0: the measurements behind the architectural brief.

Not product code and not a prototype of it: standard library only, on the committed synthetic
datasets and on logs from the project's own seeded generator. Needs Python 3.12 or later. Run
from the repository root; it writes nothing and takes well under a minute:

    python3 docs/engineering/ai-engineering/phase-05/evidence/g0_measurements.py
"""

import csv
import random
import sys
import time
import types
from collections import Counter, defaultdict
from datetime import datetime
from itertools import combinations, groupby

# The generator is importable without the installed package: only its folder is needed.
_package = types.ModuleType("pulse")
_package.__path__ = ["apps/api/src/pulse"]
sys.modules["pulse"] = _package
from pulse.synthetic.generator import generate  # noqa: E402

Event = tuple[datetime, int, str, str | None]  # time, source position, activity, lifecycle
Log = dict[str, list[Event]]
Sequence = tuple[object, ...]

STEPS = {
    "every event, by activity": lambda e: (e[2],),
    "every event, by activity and lifecycle": lambda e: ((e[2], e[3]),),
    "completed activities": lambda e: (e[2],) if e[3] in (None, "complete") else (),
}
COMPLETED = STEPS["completed activities"]


def committed(name: str) -> Log:
    log: Log = defaultdict(list)
    with open(f"datasets/synthetic/{name}/events.csv", encoding="utf-8") as file:
        for position, row in enumerate(csv.DictReader(file)):
            log[row["case_id"]].append(
                (
                    datetime.fromisoformat(row["timestamp"]),
                    position,
                    row["activity"],
                    row.get("lifecycle") or None,
                )
            )
    return log


def generated(scenario: str, cases: int) -> Log:
    position, log = 0, {}
    for number, case in enumerate(generate(scenario, cases, 7).cases):
        events = []
        for event in case:
            events.append((event.timestamp, position, event.activity, event.lifecycle))
            position += 1
        log[f"{number:07}"] = events
    return log


def in_source_order(events: list[Event], step=COMPLETED) -> Sequence:
    return tuple(s for e in sorted(events, key=lambda e: e[:2]) for s in step(e))


def by_instant(events: list[Event], step=COMPLETED) -> Sequence:
    """What the log recorded: the steps of each instant, without an order between them."""
    out = []
    for _instant, group in groupby(sorted(events, key=lambda e: e[:2]), key=lambda e: e[0]):
        steps = tuple(sorted((s for e in group for s in step(e)), key=str))
        if steps:
            out.append(steps)
    return tuple(out)


def order_dependent(events: list[Event], step=COMPLETED) -> bool:
    """Another order of the same-instant events would give another sequence."""
    return any(len(set(instant)) > 1 for instant in by_instant(events, step))


def coarser(log: Log, clock) -> Log:
    return {case: [(clock(e[0]), *e[1:]) for e in events] for case, events in log.items()}


def shuffled(log: Log, seed: int) -> Log:
    """The same events, written in another order: only same-instant events can move."""
    rng = random.Random(seed)
    return {c: [(e[0], rng.random(), *e[2:]) for e in events] for c, events in log.items()}


def variants(log: Log, sequence=in_source_order) -> Counter:
    return Counter(sequence(events) for events in log.values())


def ranked(log: Log) -> list[Sequence]:
    counts = variants(log)
    return sorted(counts, key=lambda s: (-counts[s], [str(step).encode() for step in s]))


# --- distance: Levenshtein over steps ------------------------------------------------------


def textbook_distance(a: Sequence, b: Sequence) -> int:
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[-1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def positions(a: Sequence) -> dict[object, int]:
    masks: dict[object, int] = {}
    for i, step in enumerate(a):
        masks[step] = masks.get(step, 0) | 1 << i
    return masks


def distance(a: Sequence, b: Sequence, masks: dict[object, int]) -> int:
    """The same distance, bit-parallel (Myers 1999, Hyyrö 2003). ``masks`` is positions(a)."""
    if not a:
        return len(b)
    full, last = (1 << len(a)) - 1, 1 << (len(a) - 1)
    up, down, score = full, 0, len(a)
    for step in b:
        match = masks.get(step, 0)
        vertical = match | down
        horizontal = (((match & up) + up) ^ up) | match
        plus, minus = down | ~(horizontal | up), up & horizontal
        score += 1 if plus & last else -1 if minus & last else 0
        plus, minus = plus << 1 | 1, minus << 1
        up, down = (minus | ~(vertical | plus)) & full, plus & vertical & full
    return score


def around_representatives(order: list[Sequence], edits: int) -> dict[int, int]:
    """In rank order: join the first representative within ``edits``, or become one."""
    representatives: list[int] = []
    member: dict[int, int] = {}
    for i, sequence in enumerate(order):
        masks = positions(sequence)
        near = (r for r in representatives if distance(sequence, order[r], masks) <= edits)
        member[i] = next(near, i)
        if member[i] == i:
            representatives.append(i)
    return member


def by_linkage(order: list[Sequence], edits: int) -> dict[int, int]:
    """Any two variants within ``edits`` share a cluster (single linkage)."""
    parent = list(range(len(order)))

    def root(i: int) -> int:
        while parent[i] != i:
            i = parent[i]
        return i

    for i, j in combinations(range(len(order)), 2):
        if textbook_distance(order[i], order[j]) <= edits:
            a, b = sorted((root(i), root(j)))
            parent[b] = a
    return {i: root(i) for i in range(len(order))}


def widest(order: list[Sequence], member: dict[int, int]) -> int:
    groups = defaultdict(list)
    for i, representative in member.items():
        groups[representative].append(order[i])
    pairs = (p for group in groups.values() for p in combinations(group, 2))
    return max((textbook_distance(a, b) for a, b in pairs), default=0)


# --- the report -----------------------------------------------------------------------------


def main() -> None:
    print("1. itsm-tiny: the variant count depends on the same-instant rule")
    tiny = committed("itsm-tiny")
    print(f"   source order: {len(variants(tiny))} variants; ", end="")
    print(f"no order inside an instant: {len(variants(tiny, by_instant))} variants")
    print("   order-dependent cases:", [c for c, e in tiny.items() if order_dependent(e)])

    print("2. What counts as a step (100 cases each)")
    for name in ("itsm-small", "o2c-small", "onboarding-small"):
        log = committed(name)
        counts = {k: len({in_source_order(e, s) for e in log.values()}) for k, s in STEPS.items()}
        dependent = sum(order_dependent(e) for e in log.values())
        print(f"   {name:17} variants {list(counts.values())}, order-dependent cases {dependent}")

    print("3. Scale")
    for scenario, cases in (("itsm", 15000), ("o2c", 15000), ("onboarding", 10000)):
        describe(scenario, generated(scenario, cases))
    describe("high-cardinality", generated("high-cardinality", 5000))

    print("4. Coarse clocks (2,000 cases): variants with the source order as written, with a")
    print("   shuffled source order, and with no order inside an instant")
    clocks = {
        "second": lambda t: t,
        "hour": lambda t: t.replace(minute=0, second=0),
        "day": lambda t: t.replace(hour=0, minute=0, second=0),
    }
    for scenario in ("itsm", "onboarding"):
        for name, clock in clocks.items():
            log = coarser(generated(scenario, 2000), clock)
            share = sum(order_dependent(e) for e in log.values()) / len(log)
            print(
                f"   {scenario:10} {name:6} order-dependent cases {share:4.0%}: "
                f"{len(variants(log)):4} {len(variants(shuffled(log, 1))):4} "
                f"{len(variants(log, by_instant)):4}"
            )

    print("5. False 'new' variants when only the written order of the second period changed")
    for scenario in ("itsm", "onboarding"):
        for name in ("second", "day"):
            log = coarser(generated(scenario, 2000), clocks[name])
            names = sorted(log)
            before = {c: log[c] for c in names[:1000]}
            after = {c: log[c] for c in names[1000:]}
            other = shuffled(after, 2)
            known, recorded = set(variants(before)), set(variants(before, by_instant))
            new = [s for s in variants(other) if s not in known]
            cases = defaultdict(list)
            for events in other.values():
                cases[in_source_order(events)].append(by_instant(events))
            only_order = sum(all(k in recorded for k in cases[s]) for s in new)
            truly = len(set(variants(after)) - known)
            print(
                f"   {scenario:10} {name:6} truly new {truly:3}; reported after the change "
                f"{len(new):3}, of which {only_order:3} differ in same-instant order only"
            )

    print("6. Clusters: around a representative, or by linkage; and the widest distance inside")
    rng = random.Random(3)
    for _ in range(5000):
        a, b = (tuple(rng.choices("ABCD", k=rng.randrange(12))) for _ in "ab")
        assert distance(a, b, positions(a)) == textbook_distance(a, b)
    for scenario, cases in (("itsm", 15000), ("o2c", 15000), ("onboarding", 10000)):
        order = ranked(generated(scenario, cases))
        for edits in (1, 2):
            near, linked = around_representatives(order, edits), by_linkage(order, edits)
            print(
                f"   {scenario:10} {edits} edit(s), {len(order):3} variants: "
                f"{len(set(near.values())):3} clusters (widest {widest(order, near)}); "
                f"linkage {len(set(linked.values())):3} (widest {widest(order, linked)})"
            )

    print("7. Cost")
    order = ranked(generated("high-cardinality", 1200))[:1000]
    masks = [positions(s) for s in order]
    started, computed = time.perf_counter(), 0
    for i, j in combinations(range(len(order)), 2):
        if abs(len(order[i]) - len(order[j])) <= 3:
            computed += 1
            distance(order[i], order[j], masks[i])
    print(
        f"   1,000 distinct variants, all pairs: {time.perf_counter() - started:.2f} s "
        f"({computed} distances after the length check)"
    )
    for length in (10, 50, 200, 1000):
        a, b = (tuple(rng.choices(range(40), k=length)) for _ in "ab")
        mask, repeat = positions(a), 20000 // length
        started = time.perf_counter()
        for _ in range(repeat):
            distance(a, b, mask)
        print(f"   one distance, {length:4} steps: {(time.perf_counter() - started) / repeat * 1e6:.1f} us")


def describe(name: str, log: Log) -> None:
    counts = variants(log)
    covered = needed = 0
    for _sequence, cases in counts.most_common():
        covered, needed = covered + cases, needed + 1
        if covered >= 0.8 * len(log):
            break
    events = sum(map(len, log.values()))
    print(
        f"   {name:17} {events:7,} events, {len(log):6,} cases: {len(counts):5,} variants, "
        f"{needed:5,} cover 80%, {sum(c == 1 for c in counts.values()):5,} occur once, "
        f"longest {max(map(len, counts))} steps"
    )


if __name__ == "__main__":
    main()
