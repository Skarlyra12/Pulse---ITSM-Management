"""Measurements for the Phase 07 design package.

Standard library only; runs on Python 3.9 or later. It reads the committed synthetic logs
(events.csv) and writes one file, the one named as its second argument, with what it
prints. It is an instrument for the package, not a design for the engine, and its times
are those of plain Python, not of the engine.

Usage:
    python3 -I p07_measurements.py <path to datasets/synthetic> <output file>
    python3 -I p07_measurements.py <path to datasets/synthetic> <output file> --replicate 1000000

The output of the first command is kept beside this file as p07-measurements.txt, and of
the second as p07-replicated.txt. The number after --replicate is the events to reach:
each of the three small logs is repeated, under new case names, as often as that takes.

What it does, with the definitions of the proposed ADR-0047 and ADR-0049:
1. Describes each log as the organisational analysis would see it: steps (ADR-0039),
   steps without a resource, resources.
2. Classifies every pair of neighbouring places of every case (handover, same resource,
   resource not recorded, order not recorded), and checks the rule against every
   admissible order, one by one, wherever a case has steps that share an instant.
3. Repeats 2 with the clock rounded to the hour and to the day, and under two readings
   that the package does not propose (every event instead of steps; steps without a
   resource skipped instead of counted).
4. Counts the cases in which two resources both have a step, and the cases that return to
   a resource, again checked against every admissible order.
5. Evaluates example SLA rules and gives each case of the hand-written log its verdict.
6. Counts the rows that the proposed tables would hold.
7. With --replicate N: repeats each small log under new case names until it has N events,
   and times the pass. The repeated log has the cases and rows of a log of that size and
   the same few resources; it says nothing about a log with many resources.
"""

import csv
import itertools
import resource as os_resource
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

LOGS = (
    "itsm-tiny",
    "itsm-small",
    "o2c-small",
    "onboarding-small",
    "itsm-noisy",
    "o2c-noisy",
    "onboarding-noisy",
)
CORE = ("case_id", "activity", "timestamp", "resource", "lifecycle")
CLOCKS = (("second", 1), ("hour", 3_600), ("day", 86_400))
ORDER_CAP = 20_000  # admissible orders tried for one case at most


def read(path):
    """Events of one log: (case, activity, microseconds, resource or None, lifecycle, attributes, record)."""
    events = []
    with open(path, newline="", encoding="utf-8") as handle:
        for record, row in enumerate(csv.DictReader(handle), start=1):
            stamp = datetime.fromisoformat(row["timestamp"])
            micro = int(stamp.timestamp()) * 1_000_000 + stamp.microsecond
            attributes = {k: v for k, v in row.items() if k not in CORE and v != ""}
            events.append(
                (
                    row["case_id"],
                    row["activity"],
                    micro,
                    row["resource"] or None,
                    row["lifecycle"] or "",
                    attributes,
                    record,
                )
            )
    return events


def is_step(event):
    return event[4] in ("", "complete")


def by_case(events):
    cases = defaultdict(list)
    for event in events:
        cases[event[0]].append(event)
    for rows in cases.values():
        rows.sort(key=lambda e: (e[2], e[6]))
    return dict(sorted(cases.items()))


def instants(rows, seconds):
    """The rows of one case as instants, in time order; each instant keeps its rows."""
    width = seconds * 1_000_000
    grouped = []
    for row in rows:
        key = row[2] // width
        if grouped and grouped[-1][0] == key:
            grouped[-1][1].append(row)
        else:
            grouped.append((key, [row]))
    return [rows_of for _, rows_of in grouped]


# --- neighbouring places (ADR-0047) -----------------------------------------------------------


def classify(values_by_instant):
    """Classes of the n - 1 pairs of neighbouring places, by the rule that needs no order.

    A place is recorded when its instant holds one resource value only ("not recorded"
    counts as a value). A pair is classified when both of its places are recorded.
    """
    handovers = []
    same = missing = order = 0
    uniform = [len(set(values)) == 1 for values in values_by_instant]
    for index, values in enumerate(values_by_instant):
        inside = len(values) - 1
        if uniform[index]:
            if values[0] is None:
                missing += inside
            else:
                same += inside
        else:
            order += inside
        if index + 1 < len(values_by_instant):
            following = values_by_instant[index + 1]
            if not (uniform[index] and uniform[index + 1]):
                order += 1
            elif values[0] is None or following[0] is None:
                missing += 1
            elif values[0] == following[0]:
                same += 1
            else:
                handovers.append((values[0], following[0]))
    return handovers, same, missing, order


def arrangements(values):
    return sorted(set(itertools.permutations(values)), key=repr)


def admissible_orders(values_by_instant):
    """Every admissible order as a flat list of resource values, or None above the cap."""
    per_instant = []
    total = 1
    for values in values_by_instant:
        options = arrangements(values) if len(set(values)) > 1 else [tuple(values)]
        total *= len(options)
        if total > ORDER_CAP:
            return None
        per_instant.append(options)
    return [list(itertools.chain.from_iterable(choice)) for choice in itertools.product(*per_instant)]


def check_places(values_by_instant):
    """Compare the rule with every admissible order. Returns (checked, agrees, least, most)."""
    orders = admissible_orders(values_by_instant)
    if orders is None:
        return False, True, None, None
    places = len(orders[0])
    fixed = [len({order[p] for order in orders}) == 1 for p in range(places)]
    expected = []
    for values in values_by_instant:
        expected.extend([len(set(values)) == 1] * len(values))
    handovers, _same, _missing, order_count = classify(values_by_instant)
    totals = []
    agrees = fixed == expected
    for order in orders:
        found = Counter()
        for p in range(places - 1):
            a, b = order[p], order[p + 1]
            if a is not None and b is not None and a != b:
                found[(a, b)] += 1
        totals.append(sum(found.values()))
        if Counter(handovers) - found:
            agrees = False
    least, most = min(totals), max(totals)
    if not (len(handovers) <= least and most <= len(handovers) + order_count):
        agrees = False
    return True, agrees, least, most


# --- returns (ADR-0047) -----------------------------------------------------------------------


def returns(values_by_instant):
    """Per resource: 'recorded', 'possible' or nothing, by the rule that needs no order."""
    where = defaultdict(list)
    for index, values in enumerate(values_by_instant):
        for value in values:
            if value is not None:
                where[value].append(index)
    found = {}
    for name, indexes in where.items():
        if len(indexes) < 2:
            continue
        first, last = indexes[0], indexes[-1]
        others = [i for other, places in where.items() if other != name for i in places]
        if any(first < i < last for i in others):
            found[name] = "recorded"
        elif any(first <= i <= last for i in others):
            found[name] = "possible"
    return found


def has_pattern(order, name):
    """Does the order hold name, then another known resource, then name again?"""
    stage = 0
    for value in order:
        if stage == 0 and value == name:
            stage = 1
        elif stage == 1 and value is not None and value != name:
            stage = 2
        elif stage == 2 and value == name:
            return True
    return False


def check_returns(values_by_instant):
    orders = admissible_orders(values_by_instant)
    if orders is None:
        return False, True
    rule = returns(values_by_instant)
    names = {value for values in values_by_instant for value in values if value is not None}
    for name in names:
        hits = [has_pattern(order, name) for order in orders]
        truth = "recorded" if all(hits) else "possible" if any(hits) else None
        if rule.get(name) != truth:
            return True, False
    return True, True


def case_return_class(found):
    if "recorded" in found.values():
        return "returns"
    if "possible" in found.values():
        return "order_not_recorded"
    return "none"


# --- one log ----------------------------------------------------------------------------------


def organisation(cases, seconds, steps_only=True, skip_missing=False, verify=False):
    """The organisational figures of one log under one clock and one reading."""
    out = {
        "cases": len(cases),
        "considered": 0,
        "handovers": 0,
        "same": 0,
        "missing": 0,
        "order": 0,
        "cases_with_order": 0,
        "cases_with_handover": 0,
        "cases_with_same": 0,
        "cases_with_missing": 0,
        "pairs": Counter(),
        "together": Counter(),
        "case_pairs": 0,
        "case_resources": 0,
        "most_resources_in_a_case": 0,
        "return_classes": Counter(),
        "returned_to": Counter(),
        "steps_of": Counter(),
        "cases_of": Counter(),
        "checked": 0,
        "skipped": 0,
        "disagreements": 0,
        "cases_with_more_possible": 0,
        "handover_rows": [],
    }
    for case_id, rows in cases.items():
        taken = [r for r in rows if is_step(r)] if steps_only else list(rows)
        if skip_missing:
            taken = [r for r in taken if r[3] is not None]
        if not taken:
            continue
        out["considered"] += len(taken)
        grouped = instants(taken, seconds)
        values = [[r[3] for r in inst] for inst in grouped]
        handovers, same, missing, order = classify(values)
        out["handovers"] += len(handovers)
        out["same"] += same
        out["missing"] += missing
        out["order"] += order
        out["cases_with_order"] += 1 if order else 0
        out["cases_with_handover"] += 1 if handovers else 0
        out["cases_with_same"] += 1 if same else 0
        out["cases_with_missing"] += 1 if missing else 0
        out["pairs"].update(handovers)
        known = sorted({r[3] for r in taken if r[3] is not None})
        out["most_resources_in_a_case"] = max(out["most_resources_in_a_case"], len(known))
        out["case_resources"] += len(known)
        for a, b in itertools.combinations(known, 2):
            out["together"][(a, b)] += 1
            out["case_pairs"] += 1
        for name in known:
            out["cases_of"][name] += 1
        for r in taken:
            if r[3] is not None:
                out["steps_of"][r[3]] += 1
        found = returns(values)
        out["return_classes"][case_return_class(found) if known else "no_resource"] += 1
        for name, kind in found.items():
            if kind == "recorded":
                out["returned_to"][name] += 1
        if verify and any(len(set(v)) > 1 for v in values):
            checked, agrees, least, most = check_places(values)
            checked_r, agrees_r = check_returns(values)
            if checked and checked_r:
                out["checked"] += 1
                if not (agrees and agrees_r):
                    out["disagreements"] += 1
                if most is not None and most > len(handovers):
                    out["cases_with_more_possible"] += 1
            else:
                out["skipped"] += 1
        if seconds == 1 and steps_only and not skip_missing:
            index = 0
            flat = [r for inst in grouped for r in inst]
            uniform = [len(set(v)) == 1 for v in values]
            for i, inst in enumerate(grouped[:-1]):
                index += len(inst)
                a, b = values[i][0], values[i + 1][0]
                if uniform[i] and uniform[i + 1] and a is not None and b is not None and a != b:
                    out["handover_rows"].append((case_id, a, b, flat[index - 1][6], flat[index][6]))
    return out


def describe(name, events):
    cases = by_case(events)
    steps = [e for e in events if is_step(e)]
    other = Counter(e[4] for e in events if not is_step(e))
    print(f"\n=== {name} ===")
    print(f"events {len(events)}; cases {len(cases)}; steps {len(steps)}; "
          f"events that are not steps {dict(sorted(other.items())) or 0}, in "
          f"{len({e[0] for e in events if not is_step(e)})} cases")
    print(f"steps without a resource {sum(1 for e in steps if e[3] is None)}; "
          f"cases with such a step {len({e[0] for e in steps if e[3] is None})}; "
          f"cases without a step {sum(1 for rows in cases.values() if not any(is_step(r) for r in rows))}")
    print(f"resources {len({e[3] for e in steps if e[3] is not None})}; "
          f"events with a start whose resource differs from the complete after it: "
          f"{start_complete_difference(cases)}")
    return cases


def start_complete_difference(cases):
    """Starts directly followed, in their case and activity, by a complete of another resource."""
    count = 0
    for rows in cases.values():
        open_start = {}
        for row in rows:
            if row[4] == "start":
                open_start[row[1]] = row[3]
            elif row[4] == "complete" and row[1] in open_start:
                if open_start.pop(row[1]) != row[3]:
                    count += 1
    return count


def print_places(label, figures):
    places = figures["handovers"] + figures["same"] + figures["missing"] + figures["order"]
    print(f"  {label}: places {figures['considered']}, neighbouring pairs {places}: "
          f"handovers {figures['handovers']}, same resource {figures['same']}, "
          f"resource not recorded {figures['missing']}, order not recorded {figures['order']} "
          f"(in {figures['cases_with_order']} cases); distinct ordered pairs {len(figures['pairs'])}; "
          f"cases with at least one handover {figures['cases_with_handover']}, with a pair of the same "
          f"resource {figures['cases_with_same']}, with a pair whose resource is not recorded "
          f"{figures['cases_with_missing']}")


def report_organisation(name, cases):
    print("neighbouring places, proposed reading (steps; a step without a resource is counted):")
    base = None
    for label, seconds in CLOCKS:
        figures = organisation(cases, seconds, verify=True)
        if seconds == 1:
            base = figures
        print_places(f"clock to the {label}", figures)
        print(f"    cases with steps of two resource values at one instant: checked against every "
              f"admissible order {figures['checked']}, too many orders to try {figures['skipped']}, "
              f"disagreements {figures['disagreements']}; of the checked, cases in which some order "
              f"holds more handovers than are counted: {figures['cases_with_more_possible']}")
        classes = figures["return_classes"]
        print(f"    cases by return: returns {classes['returns']}, order not recorded "
              f"{classes['order_not_recorded']}, none {classes['none']}, "
              f"no step with a resource {classes['no_resource']}")
    print("readings that the package does not propose, clock to the second:")
    print_places("every event instead of steps", organisation(cases, 1, steps_only=False))
    print_places("steps without a resource skipped", organisation(cases, 1, skip_missing=True))
    print(f"handover pairs, clock to the second: {sorted(base['pairs'].items(), key=lambda kv: (-kv[1], kv[0]))}")
    print(f"resources by steps and cases: "
          f"{[(n, base['steps_of'][n], base['cases_of'][n]) for n in sorted(base['steps_of'])]}")
    print(f"cases that return to a resource, by resource: {dict(sorted(base['returned_to'].items()))}")
    print(f"working together: pairs of resources with a common case {len(base['together'])}; "
          f"pairs summed over the cases {base['case_pairs']}; most resources in one case "
          f"{base['most_resources_in_a_case']}")
    if name == "itsm-tiny":
        print(f"  the pairs: {sorted(base['together'].items())}")
        print("  the handovers, as case, from, to, record, record:")
        for row in base["handover_rows"]:
            print(f"    {row}")
    return base


# --- SLA rules (ADR-0049) ---------------------------------------------------------------------


def applies(row, attribute, values):
    if attribute is None:
        return "yes"
    if attribute not in row[5]:
        return "attribute_not_recorded"
    return "yes" if row[5][attribute] in values else "other_value"


def evaluate(rows, rule, seconds=1):
    """The verdict of one case: (verdict, detail, start record, end record, elapsed in seconds)."""
    attribute, values, start, end, limit = rule
    width = seconds * 1_000_000
    steps = [r for r in rows if is_step(r)]
    starts = [r for r in steps if r[1] == start]
    if not starts:
        return ("no_start", "", None, None, None)
    instant = min(r[2] // width for r in starts)
    first = [r for r in starts if r[2] // width == instant]
    answers = {applies(r, attribute, values) for r in first}
    if answers != {"yes"}:
        if "yes" in answers:
            return ("undetermined", "attribute", first[0][6], None, None)
        detail = "attribute_not_recorded" if answers == {"attribute_not_recorded"} else "other_value"
        return ("not_applicable", detail, first[0][6], None, None)
    began = min(r[2] for r in first)
    ends = [r for r in steps if r[1] == end and r[2] // width >= instant]
    at_start = [r for r in ends if r[2] // width == instant]
    later = sorted((r for r in ends if r[2] // width > instant), key=lambda r: (r[2], r[6]))
    last = max(r[2] for r in rows)

    def after_start(candidate):
        if candidate is not None:
            elapsed = candidate[2] - began
            verdict = "met" if elapsed <= limit * 1_000_000 else "breached"
            return (verdict, "end_recorded", first[0][6], candidate[6], elapsed / 1_000_000)
        if last - began > limit * 1_000_000:
            return ("breached", "end_not_recorded", first[0][6], None, None)
        return ("open", "", first[0][6], None, None)

    outcome = after_start(later[0] if later else None)
    if not at_start:
        return outcome
    if outcome[0] == "met":
        return ("met", "end_recorded", first[0][6], None, None)
    return ("undetermined", "order", first[0][6], None, None)


RULES = {
    "itsm": (
        ("P1 resolved within 4 hours", ("priority", ("P1",), "Register incident", "Resolve", 14_400)),
        ("P2 resolved within 8 hours", ("priority", ("P2",), "Register incident", "Resolve", 28_800)),
        ("P3 or P4 resolved within 1 day", ("priority", ("P3", "P4"), "Register incident", "Resolve", 86_400)),
        ("every incident resolved within 3 hours", (None, (), "Register incident", "Resolve", 10_800)),
        ("every incident closed within 1 day", (None, (), "Register incident", "Close", 86_400)),
        ("P2 resolved within 1 hour 30 minutes", ("priority", ("P2",), "Register incident", "Resolve", 5_400)),
    ),
    "o2c": (
        ("EMEA orders shipped within 1 day", ("region", ("EMEA",), "Create order", "Ship goods", 86_400)),
        ("every order paid within 30 days", (None, (), "Create order", "Receive payment", 2_592_000)),
    ),
    "onboarding": (
        ("Engineering hires start within 7 days", ("department", ("Engineering",), "Sign contract", "First working day", 604_800)),
    ),
}


def report_sla(name, events, cases):
    scenario = name.split("-")[0]
    names = sorted({k for e in events for k in e[5]})
    for attribute in names:
        lacking = sum(1 for e in events if attribute not in e[5])
        varying = sum(
            1 for rows in cases.values() if len({r[5].get(attribute) for r in rows if attribute in r[5]}) > 1
        )
        no_value = sum(1 for rows in cases.values() if all(attribute not in r[5] for r in rows))
        print(f"attribute {attribute}: events without it {lacking}; cases without it on every event "
              f"{no_value}; cases with more than one value {varying}")
    for title, rule in RULES.get(scenario, ()):
        for label, seconds in CLOCKS:
            verdicts = Counter()
            for rows in cases.values():
                verdict, detail, *_ = evaluate(rows, rule, seconds)
                verdicts[f"{verdict}:{detail}" if detail else verdict] += 1
            print(f"rule '{title}', clock to the {label}: {dict(sorted(verdicts.items()))}")
        if name == "itsm-tiny":
            for case_id, rows in cases.items():
                print(f"    {case_id}: {evaluate(rows, rule)}")


def report_rows(name, events, cases, base):
    steps = sum(1 for e in events if is_step(e))
    rows = {
        "resource": len(base["steps_of"]),
        "pair": len(base["together"]),
        "case": len(cases),
        "case and resource": base["case_resources"],
        "handover": base["handovers"],
        "SLA case, per evaluated rule": len(cases),
    }
    print(f"rows that the proposed tables would hold: {rows}")
    per_thousand = {k: round(v * 1000 / len(events), 1) for k, v in rows.items()}
    print(f"the same per 1,000 events ({len(events)} events, {steps} steps): {per_thousand}")


# --- the pass repeated, to time the instrument ------------------------------------------------


def replicate(events, times):
    out = []
    record = 0
    for copy in range(times):
        for case, activity, micro, who, lifecycle, attributes, _ in events:
            record += 1
            out.append((f"{case}-{copy:04d}", activity, micro, who, lifecycle, attributes, record))
    return out


def timed(root, wanted):
    for name in ("itsm-small", "o2c-small", "onboarding-small"):
        original = read(root / name / "events.csv")
        times = -(-wanted // len(original))  # as many copies as reach the wanted events
        events = replicate(original, times)
        del original
        started = time.perf_counter()
        cases = by_case(events)
        grouped = time.perf_counter()
        figures = organisation(cases, 1)
        organised = time.perf_counter()
        scenario = name.split("-")[0]
        verdicts = Counter()
        for rows in cases.values():
            verdicts[evaluate(rows, RULES[scenario][0][1])[0]] += 1
        judged = time.perf_counter()
        peak = os_resource.getrusage(os_resource.RUSAGE_SELF).ru_maxrss
        unit = 1 if sys.platform == "darwin" else 1024
        print(f"\n=== {name} repeated {times} times ===")
        print(f"events {len(events)}; cases {len(cases)}; handovers {figures['handovers']}; "
              f"case and resource rows {figures['case_resources']}; pairs summed over the cases "
              f"{figures['case_pairs']}")
        print(f"plain Python, one run: grouping by case {grouped - started:.2f} s; places, pairs, "
              f"returns {organised - grouped:.2f} s; one SLA rule {judged - organised:.2f} s "
              f"({dict(sorted(verdicts.items()))})")
        print(f"peak resident memory of the process so far: {peak * unit / 2**20:.0f} MiB")


class Both:
    """Writes what is printed to the terminal and to the output file."""

    def __init__(self, *streams):
        self.streams = streams

    def write(self, text):
        for stream in self.streams:
            stream.write(text)

    def flush(self):
        for stream in self.streams:
            stream.flush()


def main(argv):
    if len(argv) not in (3, 5) or (len(argv) == 5 and argv[3] != "--replicate"):
        raise SystemExit(__doc__)
    root = Path(argv[1])
    with open(argv[2], "w", encoding="utf-8") as output:
        sys.stdout = Both(sys.__stdout__, output)
        print("Phase 07 measurements. Python", sys.version.split()[0], "on", sys.platform)
        if len(argv) == 5:
            timed(root, int(argv[4]))
        else:
            for name in LOGS:
                events = read(root / name / "events.csv")
                cases = describe(name, events)
                base = report_organisation(name, cases)
                report_sla(name, events, cases)
                report_rows(name, events, cases, base)
        sys.stdout = sys.__stdout__


if __name__ == "__main__":
    main(sys.argv)
