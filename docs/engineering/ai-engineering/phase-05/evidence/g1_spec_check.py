"""Phase 05, G1: do ADR-0039 to ADR-0042 say one clear thing, and is it true?

A slow, literal reading of the four proposed records, in the standard library. It compares itself
with the hand-calculated fixtures and tests the records' general claims on random logs. It is a
check of the specification, not product code: the engineer who writes the engine must not read
it. Needs Python 3.12 or later; writes nothing. From the repository root:

    python3 docs/engineering/ai-engineering/phase-05/evidence/g1_spec_check.py [--measure]

``--measure`` also repeats G0's cluster figures with ADR-0042's rule and times a clustering at both
of its budgets (about a minute).
"""

import csv
import json
import random
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import pairwise, permutations, product
from pathlib import Path

FIXTURES = Path("datasets/synthetic/variant-fixtures")
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def microseconds(moment: datetime) -> int:
    return (moment - EPOCH) // timedelta(microseconds=1)


@dataclass(frozen=True)
class Event:
    case: str
    activity: str
    at: int
    lifecycle: str | None
    position: int


def read(path: Path) -> list[Event]:
    with path.open(encoding="utf-8") as file:
        return [
            Event(
                row["case_id"],
                row["activity"],
                microseconds(datetime.fromisoformat(row["timestamp"])),
                row["lifecycle"] or None,
                n,
            )
            for n, row in enumerate(csv.DictReader(file))
        ]


# --- ADR-0039 ------------------------------------------------------------------------------


def is_step(event: Event) -> bool:
    return event.lifecycle in (None, "complete")


class Case:
    def __init__(self, events: list[Event]):
        self.events = sorted(events, key=lambda e: (e.at, e.position))
        self.start = min(e.at for e in events)
        self.steps = [e for e in self.events if is_step(e)]
        self.sequence = tuple(e.activity for e in self.steps)
        instants = defaultdict(list)
        for e in self.steps:
            instants[e.at].append(e.activity)
        self.form = tuple(tuple(sorted(instants[at], key=str.encode)) for at in sorted(instants))
        self.order_dependent = len(orders(self.form)) > 1
        if not self.order_dependent:
            self.form = tuple((name,) for name in self.sequence)


def orders(form: tuple) -> set[tuple]:
    """Every sequence that some order inside the instants allows."""
    choices = [set(permutations(instant)) for instant in form]
    return {tuple(step for part in choice for step in part) for choice in product(*choices)}


def compatible(a: Case, b: Case) -> bool:
    return bool(orders(a.form) & orders(b.form))


def walk(a: tuple, b: tuple) -> bool:
    """The linear walk of ADR-0039, which has to agree with the definition above."""
    if sum(map(len, a)) != sum(map(len, b)):
        return False
    a, b = [Counter(i) for i in a], [Counter(i) for i in b]
    while a and b:
        small, large = (a, b) if a[0].total() <= b[0].total() else (b, a)
        if small[0] - large[0]:
            return False
        large[0] = large[0] - small[0]
        small.pop(0)
        if not large[0]:
            large.pop(0)
    return not a and not b


def by_name(sequence: tuple) -> list[bytes]:
    return [name.encode() for name in sequence]


class Grouping:
    def __init__(self, events: list[Event]):
        self.events = events
        rows = defaultdict(list)
        for e in events:
            rows[e.case].append(e)
        self.cases = {name: Case(rows[name]) for name in sorted(rows)}
        self.members = defaultdict(list)
        for name, case in self.cases.items():
            if case.sequence:
                self.members[case.sequence].append(name)
        self.number = {s: n for n, s in enumerate(sorted(self.members, key=by_name), 1)}
        ranking = sorted(self.members, key=lambda s: (-len(self.members[s]), by_name(s)))
        self.position = {s: n for n, s in enumerate(ranking, 1)}
        self.ranking = ranking

    def summary(self) -> dict:
        steps = [e for e in self.events if is_step(e)]
        others = [e for e in self.events if not is_step(e)]
        names = sorted({e.activity for e in self.events}, key=str.encode)
        counts = {s: len(m) for s, m in self.members.items()}
        return {
            "events": len(self.events),
            "steps": len(steps),
            "other_events": dict(sorted(Counter(e.lifecycle for e in others).items())),
            "cases": len(self.cases),
            "cases_with_steps": sum(counts.values()),
            "cases_with_other_events": len({e.case for e in others}),
            "order_dependent": sum(c.order_dependent for c in self.cases.values()),
            "activities": names,
            "never_a_step": [n for n in names if n not in {e.activity for e in steps}],
            "variants": [
                {
                    "steps": list(s),
                    "number": self.number[s],
                    "position": self.position[s],
                    "rank": 1 + sum(c > counts[s] for c in counts.values()),
                    "tied": sum(c == counts[s] for c in counts.values()) > 1,
                    "cases": self.members[s],
                    "order_dependent": sum(self.cases[c].order_dependent for c in self.members[s]),
                }
                for s in self.ranking
            ],
        }


# --- ADR-0041 ------------------------------------------------------------------------------


def normalised(given: dict) -> dict:
    period = given.get("period") or {}
    ends = {
        key: microseconds(datetime.fromisoformat(period[name])) if period.get(name) else None
        for key, name in (("from_us", "from"), ("to_us", "to"))
    }

    def names(key: str) -> list[str] | None:
        return sorted(set(given[key]), key=str.encode) if given.get(key) else None

    return {
        "version": 1,
        "period": None if ends == {"from_us": None, "to_us": None} else ends,
        "starts_with": names("starts_with"),
        "ends_with": names("ends_with"),
    }


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def outcome(case: Case, f: dict) -> str:
    period = f["period"] or {"from_us": None, "to_us": None}
    if period["from_us"] is not None and case.start < period["from_us"]:
        return "out"
    if period["to_us"] is not None and case.start >= period["to_us"]:
        return "out"
    if not case.sequence:
        return "without_steps"
    answers = []
    for allowed, instant in ((f["starts_with"], case.form[0]), (f["ends_with"], case.form[-1])):
        if allowed is not None:
            named = [activity in allowed for activity in instant]
            answers.append("selected" if all(named) else "borderline" if any(named) else "out")
    return next((a for a in ("out", "borderline") if a in answers), "selected")


def reads_as_change(a: dict, b: dict) -> bool:
    if a["starts_with"] != b["starts_with"] or a["ends_with"] != b["ends_with"]:
        return False
    end, begin = (a["period"] or {}).get("to_us"), (b["period"] or {}).get("from_us")
    return end is not None and begin is not None and end <= begin


def compare(g: Grouping, given_a: dict, given_b: dict, limit: int) -> dict:
    sides = [normalised(given_a), normalised(given_b)]
    results = [{n: outcome(c, f) for n, c in g.cases.items()} for f in sides]
    chosen = [{n for n, o in r.items() if o == "selected"} for r in results]
    pools = [{n for n, o in r.items() if o in ("selected", "borderline")} for r in results]
    items, spent, reached = [], 0, False
    for s in g.ranking:
        in_a, in_b = ([c for c in g.members[s] if c in side] for side in chosen)
        if not in_a and not in_b:
            continue
        change, could_be = "common", None
        if not (in_a and in_b):
            mine, other = (in_a, pools[1]) if in_a else (in_b, pools[0])
            one_sided = "only_in_a" if in_a else "only_in_b"
            order = lambda form: [by_name(i) for i in form]  # noqa: E731
            forms = sorted({g.cases[c].form for c in mine}, key=order)
            around = {g.cases[c].form: g.cases[c] for c in sorted(other, reverse=True)}
            steps = sorted(s)
            candidates = sorted((f for f in around if sorted(sum(f, ())) == steps), key=order)
            change = "undetermined"
            if not candidates:
                change = one_sided
            for form in forms if candidates else []:
                found = None
                for candidate in candidates:
                    if reached or spent + len(s) > limit:
                        reached, change = True, "not_checked"
                        break
                    spent += len(s)
                    if orders(form) & orders(candidate):
                        found = candidate
                        break
                if change == "not_checked":
                    could_be = None
                    break
                if found is None:
                    change, could_be = one_sided, None
                    break
                if could_be is None:
                    same = [g.cases[c].sequence for c in other if g.cases[c].form == found]
                    could_be = min(g.number[x] for x in same)
        items.append((s, change, in_a, in_b, could_be))
    total_a, total_b = map(len, chosen)
    if total_a and total_b:
        items.sort(
            key=lambda i: (-abs(len(i[2]) * total_b - len(i[3]) * total_a), g.position[i[0]])
        )
    tied = lambda names: sum(g.cases[c].order_dependent for c in names)  # noqa: E731
    unsure = lambda a, b: a != b and (tied(a) == len(a) or tied(b) == len(b))  # noqa: E731
    return {
        "selected": [total_a, total_b],
        "borderline": [sum(o == "borderline" for o in r.values()) for r in results],
        "without_steps": [sum(o == "without_steps" for o in r.values()) for r in results],
        "order_dependent": [tied(chosen[0]), tied(chosen[1])],
        "both": len(chosen[0] & chosen[1]),
        "neither": len(set(g.cases) - chosen[0] - chosen[1]),
        "limit_reached": reached,
        "reads_as_change": reads_as_change(*sides),
        "common_unsure": {
            "variants": sum(c == "common" and unsure(a, b) for _, c, a, b, _ in items),
            "a_cases": sum(len(a) for _, c, a, b, _ in items if c == "common" and unsure(a, b)),
            "b_cases": sum(len(b) for _, c, a, b, _ in items if c == "common" and unsure(a, b)),
        },
        "items": [
            {
                "number": g.number[s],
                "change": change,
                "a": len(a),
                "b": len(b),
                "a_order_dependent": tied(a),
                "b_order_dependent": tied(b),
                "could_be": could_be,
                "unsure": change == "common" and unsure(a, b),
            }
            for s, change, a, b, could_be in items
        ],
    }


# --- ADR-0042 ------------------------------------------------------------------------------


def table(a: tuple, b: tuple) -> list[list[int]]:
    """D[i][j]: the distance between a[i:] and b[j:]."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a), -1, -1):
        for j in range(len(b), -1, -1):
            if i == len(a) or j == len(b):
                d[i][j] = len(a) - i + len(b) - j
            else:
                d[i][j] = min(
                    d[i + 1][j] + 1, d[i][j + 1] + 1, d[i + 1][j + 1] + (a[i] != b[j])
                )
    return d


def distance(a: tuple, b: tuple) -> int:
    return table(a, b)[0][0]


def difference(a: tuple, b: tuple) -> list[str]:
    d, i, j, out = table(a, b), 0, 0, []
    while i < len(a) or j < len(b):
        both = i < len(a) and j < len(b)
        if both and a[i] == b[j] and d[i][j] == d[i + 1][j + 1]:
            out.append(f"keep {a[i]}")
            i, j = i + 1, j + 1
        elif both and d[i][j] == 1 + d[i + 1][j + 1]:
            out.append(f"replace {a[i]} {b[j]}")
            i, j = i + 1, j + 1
        elif i < len(a) and d[i][j] == 1 + d[i + 1][j]:
            out.append(f"remove {a[i]}")
            i += 1
        else:
            out.append(f"add {b[j]}")
            j += 1
    return out


def cluster(g: Grouping, max_variants: int, max_steps: int) -> dict:
    count = {s: len(m) for s, m in g.members.items()}
    short = [s for s in g.ranking if len(s) <= max_steps]
    m = 1
    while sum(count[s] >= m for s in short) > max_variants:
        m += 1
    taking_part = [s for s in short if count[s] >= m]
    place = g.position.__getitem__
    out = {
        "max_variants": max_variants,
        "max_steps": max_steps,
        "min_cases": m,
        "too_long": [place(s) for s in g.ranking if len(s) > max_steps],
        "too_rare": [place(s) for s in short if count[s] < m],
    }
    if len(taking_part) < 2:
        out["unavailable"] = "too_few_variants" if len(short) < 2 else "too_many_distinct"
        out["alone"] = [place(s) for s in taking_part]
        return out
    out["members"] = {}
    for threshold in (1, 2, 3):
        representatives, members = [], {}
        for s in taking_part:
            near = [(distance(s, r), place(r)) for r in representatives]
            near = [pair for pair in near if pair[0] <= threshold]
            if near:
                best = min(near)
                members[str(place(s))] = [best[1], best[0]]
            else:
                representatives.append(s)
                members[str(place(s))] = [place(s), 0]
        out["members"][str(threshold)] = members
    return out


# --- the checks -----------------------------------------------------------------------------


def differences(expected: dict, actual: dict, where: str) -> list[str]:
    return [
        f"{where}.{key}: by hand {value!r}, from the ADR text {actual.get(key)!r}"
        for key, value in expected.items()
        if actual.get(key) != value
    ]


def check_fixture(folder: Path) -> list[str]:
    expected = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
    g = Grouping(read(folder / "events.csv"))
    found, name = [], folder.name
    if "grouping" in expected:
        by_hand, actual = expected["grouping"], g.summary()
        actual["without_steps"] = [n for n, c in g.cases.items() if not c.sequence]
        found += differences(by_hand, actual, name)
    if "compatible" in expected:
        with_steps = [n for n, c in g.cases.items() if c.sequence]
        pairs = [
            [a, b]
            for n, a in enumerate(with_steps)
            for b in with_steps[n + 1 :]
            if compatible(g.cases[a], g.cases[b])
        ]
        found += differences({"pairs": expected["compatible"]}, {"pairs": pairs}, name)
    for n, f in enumerate(expected.get("filters", [])):
        form = normalised(f["given"])
        results = {c: outcome(case, form) for c, case in g.cases.items()}
        actual = {
            o: [c for c, r in results.items() if r == o]
            for o in ("selected", "borderline", "without_steps", "out")
        }
        actual["canonical"] = canonical(form)
        found += differences({k: v for k, v in f.items() if k != "given"}, actual, f"{name}#{n}")
    for n, c in enumerate(expected.get("comparisons", [])):
        actual = compare(g, c["a"], c["b"], c["max_steps"])
        by_hand = {k: v for k, v in c.items() if k not in ("a", "b", "max_steps")}
        found += differences(by_hand, actual, f"{name} comparison {n}")
    for n, c in enumerate(expected.get("clusterings", [])):
        actual = cluster(g, c["max_variants"], c["max_steps"])
        found += differences(c, actual, f"{name} clustering {n}")
    for a, b, changes in expected.get("differences", []):
        found += differences({"list": changes}, {"list": difference(tuple(a), tuple(b))}, name)
    if "positions" in expected:
        actual = {str(p): "".join(s) for s, p in g.position.items()}
        found += differences({"positions": expected["positions"]}, {"positions": actual}, name)
    return found


def random_log(rng: random.Random, cases: int) -> list[Event]:
    events, position = [], 0
    for number in range(cases):
        at = rng.choice((0, 100))
        for _ in range(rng.randrange(1, 5)):
            at += rng.choice((0, 0, 1))
            lifecycle = rng.choice((None, None, "complete", "start"))
            events.append(Event(f"{number:02}", rng.choice("ABC"), at, lifecycle, position))
            position += 1
    return events


def rewritten(events: list[Event], rng: random.Random) -> list[Event]:
    """The same events in another written order: only same-instant order can change."""
    places = rng.sample(range(len(events)), len(events))
    return [Event(e.case, e.activity, e.at, e.lifecycle, p) for e, p in zip(events, places)]


def check_claims(rounds: int) -> None:
    rng = random.Random(5)
    first = {"period": {"to": "1970-01-01T00:00:00.000050+00:00"}}
    second = {"period": {"from": "1970-01-01T00:00:00.000050+00:00"}}
    unlimited = 10**9
    for _ in range(rounds):
        log = random_log(rng, rng.randrange(2, 9))
        g, other = Grouping(log), Grouping(rewritten(log, rng))
        some = {"ends_with": rng.sample("ABC", rng.randrange(1, 3))}
        # Two periods that share no case, or a second side that overlaps the first or equals it.
        sides = (first, rng.choice((second, second, {}, first)))
        a, b = ({**side, **(some if rng.random() < 0.5 else {})} for side in sides)
        names = list(g.cases)
        for x, y in pairwise(names):
            one, two = g.cases[x], g.cases[y]
            assert compatible(one, two) == walk(one.form, two.form) == walk(two.form, one.form)
        # Neither filters nor the cases that nothing explains depend on the written order.
        for f in (a, b):
            form = normalised(f)
            assert all(outcome(g.cases[n], form) == outcome(other.cases[n], form) for n in names)
        kept = [compare(x, a, b, unlimited) for x in (g, other)]
        assert kept[0]["selected"] == kept[1]["selected"]
        for grouping, result in zip((g, other), kept):
            by_number = {n: s for s, n in grouping.number.items()}
            forms = [normalised(a), normalised(b)]
            side = [[outcome(c, f) for f in forms] for c in grouping.cases.values()]
            cases = list(grouping.cases.values())
            for item in result["items"]:
                if bool(item["a"]) == bool(item["b"]):
                    assert item["change"] == "common"
                    here = [
                        (c.order_dependent, [p == "selected" for p in o])
                        for c, o in zip(cases, side)
                        if c.sequence == by_number[item["number"]]
                    ]
                    # The meaning of "unsure": some placement leaves the variant on one side only.
                    placements = product(*((True, False) if tied else (True,) for tied, _ in here))
                    one_sided = any(
                        len({any(p and o[n] for p, (_, o) in zip(stays, here)) for n in (0, 1)}) == 2
                        for stays in placements
                    )
                    assert item["unsure"] == one_sided
                    continue
                assert not item["unsure"]
                mine = 0 if item["a"] else 1
                holds_unexplained = any(
                    c.sequence == by_number[item["number"]]
                    and o[mine] == "selected"
                    and not any(
                        compatible(c, d)
                        for d, p in zip(cases, side)
                        if p[1 - mine] in ("selected", "borderline")
                    )
                    for c, o in zip(cases, side)
                )
                expected = ("only_in_a", "only_in_b")[mine] if holds_unexplained else "undetermined"
                assert item["change"] == expected
                named = by_number.get(item["could_be"])
                assert (named is None) == holds_unexplained
                assert named is None or any(
                    d.sequence == named
                    and p[1 - mine] in ("selected", "borderline")
                    and any(c.sequence == by_number[item["number"]] and compatible(c, d) for c in cases)
                    for d, p in zip(cases, side)
                )
            # Rows add up to the sides, and follow the difference in share, then the position.
            assert [sum(i[k] for i in result["items"]) for k in ("a", "b")] == result["selected"]
            total_a, total_b = result["selected"]
            gaps = [abs(i["a"] * total_b - i["b"] * total_a) for i in result["items"]]
            assert gaps == sorted(gaps, reverse=True) or not (total_a and total_b)
        # Between two written orders, no count differs by more than its side's order-dependent
        # cases. Against the true order, the borderline cases count too (ADR-0041).
        counts = [
            {s: [sum(outcome(x.cases[c], normalised(f)) == "selected" for c in m) for f in (a, b)]
             for s, m in x.members.items()}
            for x in (g, other)
        ]
        for s in set(counts[0]) | set(counts[1]):
            for n in (0, 1):
                here, there = (c.get(s, [0, 0])[n] for c in counts)
                assert abs(here - there) <= kept[0]["order_dependent"][n]
        # Swapping the sides mirrors the outcome; a filter against itself has no difference.
        mirror = compare(g, b, a, unlimited)
        swap = {"only_in_a": "only_in_b", "only_in_b": "only_in_a"}
        assert {(i["number"], swap.get(i["change"], i["change"]), i["b"], i["a"]) for i in mirror["items"]} == {
            (i["number"], i["change"], i["a"], i["b"]) for i in kept[0]["items"]
        }
        assert all(i["change"] == "common" for i in compare(g, a, a, unlimited)["items"])
        # A limit only ever turns an answer into "not checked".
        limited = {i["number"]: i["change"] for i in compare(g, a, b, rng.randrange(12))["items"]}
        free = {i["number"]: i["change"] for i in kept[0]["items"]}
        assert all(limited[n] in (free[n], "not_checked") for n in free)
        # Clusters keep their guarantee, and only that one; a difference is a shortest list.
        result = cluster(g, 100, 100)
        sequence = {str(p): s for s, p in g.position.items()}
        for threshold, members in result.get("members", {}).items():
            for v, (r, far) in members.items():
                assert distance(sequence[v], sequence[str(r)]) == far <= int(threshold)
                assert members[str(r)] == [r, 0] and r <= int(v)
        for x, y in pairwise(g.ranking):
            changes = difference(x, y)
            assert sum(not c.startswith("keep") for c in changes) == distance(x, y)


def measure() -> None:
    from g0_measurements import distance as fast  # same directory
    from g0_measurements import (
        coarser,
        generated,
        in_source_order,
        order_dependent,
        positions,
        ranked,
        shuffled,
        widest,
    )

    def nearest(order: list[tuple], threshold: int) -> dict[int, int]:
        representatives, member = [], {}
        for i, sequence in enumerate(order):
            masks = positions(sequence)
            near = [(fast(sequence, order[r], masks), r) for r in representatives]
            best = min(near, default=(threshold + 1, i))
            member[i] = best[1] if best[0] <= threshold else i
            if member[i] == i:
                representatives.append(i)
        return member

    print("clusters around the nearest representative")
    for scenario, cases in (("itsm", 15000), ("o2c", 15000), ("onboarding", 10000)):
        order = ranked(generated(scenario, cases))
        for threshold in (1, 2, 3):
            member = nearest(order, threshold)
            print(
                f"   {scenario:10} {threshold} operation(s), {len(order):3} variants: "
                f"{len(set(member.values())):3} clusters (widest pair {widest(order, member)})"
            )
    print("two halves of 1,000 cases: common variants that one side has only in order-dependent cases")
    clocks = {
        "second": lambda t: t,
        "hour": lambda t: t.replace(minute=0, second=0),
        "day": lambda t: t.replace(hour=0, minute=0, second=0),
    }
    for scenario in ("itsm", "onboarding"):
        for name, clock in clocks.items():
            log = coarser(generated(scenario, 2000), clock)
            cases = sorted(log)
            first, second = ({c: log[c] for c in part} for part in (cases[:1000], cases[1000:]))
            for order_of_b, b in (("same export", second), ("other order", shuffled(second, 2))):
                sides = []
                for side in (first, b):
                    found = defaultdict(list)
                    for events in side.values():
                        found[in_source_order(events)].append(order_dependent(events))
                    sides.append(found)
                common = set(sides[0]) & set(sides[1])
                unsure = [s for s in common if any(all(side[s]) for side in sides)]
                held = sum(len(side[s]) for side in sides for s in unsure)
                print(
                    f"   {scenario:10} {name:6} {order_of_b}: {len(common):3} common, "
                    f"{len(unsure):3} of them unsure, holding {held / 20:.0f}% of all cases"
                )
    rng = random.Random(9)
    order = [tuple(rng.choices(range(50), k=200)) for _ in range(1000)]
    started = time.perf_counter()
    member = nearest(order, 3)
    print(
        f"both budgets, 1,000 variants of 200 steps with nothing alike: {len(set(member.values()))} "
        f"clusters, {time.perf_counter() - started:.0f} s"
    )


def main() -> int:
    problems = [p for folder in sorted(FIXTURES.iterdir()) if folder.is_dir() for p in check_fixture(folder)]
    for problem in problems:
        print("DIFFERS", problem)
    total = sum(1 for f in FIXTURES.iterdir() if f.is_dir())
    print(f"{total} hand-calculated fixtures, {len(problems)} differences")
    rounds = 1500
    check_claims(rounds)
    print(f"the records' general claims hold on {rounds:,} random logs")
    if "--measure" in sys.argv[1:]:
        measure()
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
