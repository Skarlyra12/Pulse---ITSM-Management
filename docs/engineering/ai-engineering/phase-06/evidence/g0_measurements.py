"""Measurements for the Phase 06 G0 brief.

Standard library only. Reads the three committed synthetic logs (events.csv) and writes
nothing. It is an instrument for the brief, not a design for the engine.

Usage: python3 -I g0_measurements.py <path to datasets/synthetic>
The output of one run is kept beside this file as g0-measurements.txt.

What it does:
1. Describes each log as a conformance check would see it: steps (ADR-0039), sequences,
   same-instant steps.
2. Declares each scenario's model twice, by hand, from apps/api/src/pulse/synthetic:
   as a block-structured model (sequence, choice, parallel, loop), read from scenarios.py,
   and as allowed starts, ends and directly-follows pairs, transcribed from
   generating_models.py with the start event of "Pick goods" contracted (steps only).
3. Applies every single change (skip, swap, repeat, insert) to every case and asks which
   changed cases each model still accepts.
4. Coarsens the clock (second, hour, day) and compares a replay in source order with the
   rule "deviating only if no order of same-instant steps fits".
5. Computes optimal alignments of the changed sequences to size the search.
"""

import csv
import heapq
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

# --- languages with sequence, choice, loop and interleaving, by derivatives -----------------

EMPTY = ("0",)
EPS = ("1",)
_KEY: dict = {}
_NULL: dict = {}
_DERIV: dict = {}


def key(r):
    found = _KEY.get(r)
    if found is None:
        kind = r[0]
        if kind in "01":
            found = kind
        elif kind == "a":
            found = "a:" + r[1]
        elif kind == "seq":
            found = "(" + key(r[1]) + "." + key(r[2]) + ")"
        elif kind == "alt":
            found = "{" + "|".join(sorted(key(x) for x in r[1])) + "}"
        elif kind == "star":
            found = key(r[1]) + "*"
        else:
            found = "[" + "&".join(key(x) for x in r[1]) + "]"
        _KEY[r] = found
    return found


def sym(name):
    return ("a", name)


def alt(*parts):
    items = set()
    for part in parts:
        if part == EMPTY:
            continue
        if part[0] == "alt":
            items |= part[1]
        else:
            items.add(part)
    if not items:
        return EMPTY
    if len(items) == 1:
        return next(iter(items))
    return ("alt", frozenset(items))


def seq2(r, s):
    if EMPTY in (r, s):
        return EMPTY
    if r == EPS:
        return s
    if s == EPS:
        return r
    if r[0] == "seq":
        return seq2(r[1], seq2(r[2], s))
    return ("seq", r, s)


def seq(*parts):
    result = EPS
    for part in reversed(parts):
        result = seq2(part, result)
    return result


def par(*parts):
    components = []
    for part in parts:
        if part == EMPTY:
            return EMPTY
        if part == EPS:
            continue
        if part[0] == "par":
            components.extend(part[1])
        else:
            components.append(part)
    if not components:
        return EPS
    if len(components) == 1:
        return components[0]
    return ("par", tuple(sorted(components, key=key)))


def star(r):
    return EPS if r in (EMPTY, EPS) else ("star", r)


def opt(r):
    return alt(EPS, r)


def nullable(r):
    found = _NULL.get(r)
    if found is None:
        kind = r[0]
        if kind == "1" or kind == "star":
            found = True
        elif kind == "0" or kind == "a":
            found = False
        elif kind == "seq":
            found = nullable(r[1]) and nullable(r[2])
        elif kind == "alt":
            found = any(nullable(x) for x in r[1])
        else:
            found = all(nullable(x) for x in r[1])
        _NULL[r] = found
    return found


def deriv(r, a):
    found = _DERIV.get((r, a))
    if found is None:
        kind = r[0]
        if kind in "01":
            found = EMPTY
        elif kind == "a":
            found = EPS if r[1] == a else EMPTY
        elif kind == "seq":
            found = seq2(deriv(r[1], a), r[2])
            if nullable(r[1]):
                found = alt(found, deriv(r[2], a))
        elif kind == "alt":
            found = alt(*(deriv(x, a) for x in r[1]))
        elif kind == "star":
            found = seq2(deriv(r[1], a), r)
        else:
            parts = r[1]
            options = []
            for i, part in enumerate(parts):
                d = deriv(part, a)
                if d != EMPTY:
                    options.append(par(*parts[:i], d, *parts[i + 1 :]))
            found = alt(*options)
        _DERIV[(r, a)] = found
    return found


def accepts(model, sequence):
    state = model
    for activity in sequence:
        state = deriv(state, activity)
        if state == EMPTY:
            return False
    return nullable(state)


def model_states(model, alphabet):
    seen = {model}
    todo = [model]
    while todo:
        state = todo.pop()
        for a in alphabet:
            d = deriv(state, a)
            if d != EMPTY and d not in seen:
                seen.add(d)
                todo.append(d)
    return seen


def dfg_of_language(model, alphabet):
    """Starts, ends and directly-follows pairs of every sequence the model allows."""
    starts, ends, pairs = set(), set(), set()
    seen = set()
    todo = []
    for a in alphabet:
        d = deriv(model, a)
        if d != EMPTY:
            starts.add(a)
            seen.add((a, d))
            todo.append((a, d))
    while todo:
        last, state = todo.pop()
        if nullable(state):
            ends.add(last)
        for a in alphabet:
            d = deriv(state, a)
            if d != EMPTY:
                pairs.add((last, a))
                if (a, d) not in seen:
                    seen.add((a, d))
                    todo.append((a, d))
    return starts, ends, pairs


def dfg_accepts(dfg, sequence):
    starts, ends, pairs = dfg
    if not sequence or sequence[0] not in starts or sequence[-1] not in ends:
        return False
    return all((a, b) in pairs for a, b in zip(sequence, sequence[1:]))


def dfg_discovered(sequences):
    starts, ends, pairs = set(), set(), set()
    for sequence in sequences:
        if sequence:
            starts.add(sequence[0])
            ends.add(sequence[-1])
            pairs.update(zip(sequence, sequence[1:]))
    return starts, ends, pairs


def after_any_order(states, activities):
    """The model states reachable by reading the activities of one instant in any order."""
    if len(set(activities)) == 1:
        for a in activities:
            states = {d for d in (deriv(s, a) for s in states) if d != EMPTY}
        return states
    counts = Counter(activities)
    names = sorted(counts)
    layer = {tuple(counts[n] for n in names): set(states)}
    for _ in activities:
        following = defaultdict(set)
        for left, reached in layer.items():
            for i, name in enumerate(names):
                if left[i]:
                    rest = left[:i] + (left[i] - 1,) + left[i + 1 :]
                    for s in reached:
                        d = deriv(s, name)
                        if d != EMPTY:
                            following[rest].add(d)
        layer = following
    return layer.get(tuple(0 for _ in names), set())


def fits_in_some_order(model, form):
    states = {model}
    for instant in form:
        states = after_any_order(states, instant)
        if not states:
            return False
    return any(nullable(s) for s in states)


def fits_in_every_order(model, form):
    """Each order leads to one state (derivatives are deterministic), so every order fits
    when no order meets a dead end and every state reached at the end may stop."""
    states = {model}
    for instant in form:
        counts = Counter(instant)
        names = sorted(counts)
        layer = {tuple(counts[n] for n in names): set(states)}
        for _ in instant:
            following = defaultdict(set)
            for left, reached in layer.items():
                for i, name in enumerate(names):
                    if left[i]:
                        rest = left[:i] + (left[i] - 1,) + left[i + 1 :]
                        for s in reached:
                            d = deriv(s, name)
                            if d == EMPTY:
                                return False
                            following[rest].add(d)
            layer = following
        states = layer[tuple(0 for _ in names)]
    return all(nullable(s) for s in states)


def symbols(r):
    kind = r[0]
    if kind == "a":
        return {r[1]}
    if kind in "01":
        return set()
    if kind == "seq":
        return symbols(r[1]) | symbols(r[2])
    if kind == "star":
        return symbols(r[1])
    return set().union(*(symbols(x) for x in r[1]))


def precision(sequences, allowed_after):
    """Escaping-edges precision over the prefixes of fitting cases: what was observed next
    over what the model allows next, the end of a case counting as one possibility."""
    observed = defaultdict(set)
    for sequence in sequences:
        for i in range(len(sequence) + 1):
            observed[sequence[:i]].add(sequence[i] if i < len(sequence) else None)
    seen = allowed = 0
    for sequence in sequences:
        for i in range(len(sequence) + 1):
            seen += len(observed[sequence[:i]])
            allowed += allowed_after(sequence[:i])
    return seen, allowed


def alignment(model, sequence, alphabet):
    """Cost of an optimal alignment (a step only in the log, or only in the model, costs 1)
    and the number of search states taken from the queue."""
    n = len(sequence)
    best = {(0, model): 0}
    queue = [(0, 0, 0, model)]
    counter = 0
    taken = 0
    while queue:
        cost, _, i, state = heapq.heappop(queue)
        if best.get((i, state), cost) < cost:
            continue
        taken += 1
        if i == n and nullable(state):
            return cost, taken
        moves = []
        if i < n:
            d = deriv(state, sequence[i])
            if d != EMPTY:
                moves.append((cost, i + 1, d))
            moves.append((cost + 1, i + 1, state))
        for a in alphabet:
            d = deriv(state, a)
            if d != EMPTY:
                moves.append((cost + 1, i, d))
        for new_cost, j, target in moves:
            if new_cost < best.get((j, target), 1 << 60):
                best[(j, target)] = new_cost
                counter += 1
                heapq.heappush(queue, (new_cost, counter, j, target))
    raise AssertionError("the model allows no sequence")


# --- the three scenarios, declared by hand ---------------------------------------------------

S = sym
ITSM = seq(
    S("Register incident"),
    S("Categorise"),
    S("Assign to group"),
    star(S("Reassign")),
    opt(S("Escalate")),
    S("Resolve"),
    opt(seq(S("Reopen"), S("Resolve"))),
    S("Close"),
)
_O2C_REST = seq(
    S("Approve order"),
    S("Pick goods"),
    S("Ship goods"),
    S("Send invoice"),
    star(S("Send payment reminder")),
    S("Receive payment"),
)
O2C = seq(
    S("Create order"),
    alt(seq(S("Check credit"), alt(S("Reject order"), _O2C_REST)), _O2C_REST),
)
ONBOARDING = seq(
    S("Sign contract"),
    S("Create employee record"),
    par(
        seq(S("Create accounts"), S("Grant access rights"), star(S("Grant access rights"))),
        S("Prepare workplace"),
        seq(S("Order equipment"), S("Deliver equipment")),
    ),
    S("First working day"),
)


def chain(*names):
    return set(zip(names, names[1:]))


_BRANCHES = (
    ("Create accounts", "Grant access rights"),
    ("Prepare workplace",),
    ("Order equipment", "Deliver equipment"),
)
DECLARED_DFG = {
    "itsm": (
        {"Register incident"},
        {"Close"},
        chain("Register incident", "Categorise", "Assign to group")
        | chain("Resolve", "Reopen", "Resolve", "Close")
        | {("Assign to group", "Reassign"), ("Reassign", "Reassign")}
        | {(b, a) for b in ("Assign to group", "Reassign") for a in ("Escalate", "Resolve")}
        | {("Escalate", "Resolve")},
    ),
    "o2c": (
        {"Create order"},
        {"Reject order", "Receive payment"},
        chain("Create order", "Check credit", "Reject order")
        | chain("Create order", "Approve order")
        # "Pick goods" start and complete are one step here.
        | chain(
            "Check credit",
            "Approve order",
            "Pick goods",
            "Ship goods",
            "Send invoice",
            "Receive payment",
        )
        | chain("Send invoice", "Send payment reminder", "Send payment reminder", "Receive payment"),
    ),
    "onboarding": (
        {"Sign contract"},
        {"First working day"},
        chain("Sign contract", "Create employee record")
        | set().union(*(chain(*b) for b in _BRANCHES))
        | {("Grant access rights", "Grant access rights")}
        | {("Create employee record", b[0]) for b in _BRANCHES}
        | {(b[-1], "First working day") for b in _BRANCHES}
        | {(x, y) for one in _BRANCHES for other in _BRANCHES if one is not other for x in one for y in other},
    ),
}
MODELS = {"itsm": ITSM, "o2c": O2C, "onboarding": ONBOARDING}

# --- the logs ---------------------------------------------------------------------------------


def load(path):
    cases = defaultdict(list)
    events = 0
    with path.open(newline="") as handle:
        for position, row in enumerate(csv.DictReader(handle), start=1):
            events += 1
            cases[row["case_id"]].append(
                (datetime.fromisoformat(row["timestamp"]), position, row["activity"], row["lifecycle"])
            )
    return cases, events


def is_step(event):
    return event[3] in ("complete", "")


def at(clock, moment):
    if clock == "hour":
        return moment.replace(minute=0, second=0, microsecond=0)
    if clock == "day":
        return moment.replace(hour=0, minute=0, second=0, microsecond=0)
    return moment


def form_of(steps, clock):
    """The instants of a case in time order, each with its activities in source order."""
    ordered = sorted(steps, key=lambda e: (at(clock, e[0]), e[1]))
    form = []
    previous = None
    for event in ordered:
        instant = at(clock, event[0])
        if instant != previous:
            form.append([])
            previous = instant
        form[-1].append(event[2])
    return form


def flat(form):
    return tuple(a for instant in form for a in instant)


def main():
    root = Path(sys.argv[1])
    for name, folder in (("itsm", "itsm-small"), ("o2c", "o2c-small"), ("onboarding", "onboarding-small")):
        model = MODELS[name]
        cases, events = load(root / folder / "events.csv")
        steps = {c: [e for e in evs if is_step(e)] for c, evs in cases.items()}
        true_steps = {c: sorted(s, key=lambda e: (e[0], e[1])) for c, s in steps.items()}
        sequences = {c: tuple(e[2] for e in s) for c, s in true_steps.items()}
        observed_activities = {a for s in sequences.values() for a in s}
        alphabet = sorted(observed_activities | symbols(model))
        print("model activities absent from the log:", sorted(symbols(model) - observed_activities))
        declared = DECLARED_DFG[name]
        print(f"== {name} ({folder})")
        print(
            f"cases {len(cases)}, events {events}, steps {sum(len(s) for s in steps.values())},"
            f" activities {len(alphabet)}, distinct sequences {len(set(sequences.values()))},"
            f" longest sequence {max(len(s) for s in sequences.values())}"
        )
        out_of_order = sum(
            1 for evs in cases.values() if any(b[0] < a[0] for a, b in zip(evs, evs[1:]))
        )
        print(f"cases written out of time order: {out_of_order}")
        print(
            "model: states", len(model_states(model, alphabet)),
            "| language DFG equals the declared one:", dfg_of_language(model, alphabet) == declared,
            "| declared pairs", len(declared[2]),
        )
        print(
            "clean cases accepted: block model",
            sum(accepts(model, s) for s in sequences.values()),
            "| declared DFG", sum(dfg_accepts(declared, s) for s in sequences.values()),
        )
        discovered = dfg_discovered(sequences.values())
        print(f"pairs in the DFG of this log: {len(discovered[2])} of {len(declared[2])} declared")

        def allowed_by_model(prefix):
            state = model
            for a in prefix:
                state = deriv(state, a)
            return sum(deriv(state, a) != EMPTY for a in alphabet) + nullable(state)

        def allowed_by(dfg):
            def count(prefix):
                if not prefix:
                    return len(dfg[0])
                return sum(1 for pair in dfg[2] if pair[0] == prefix[-1]) + (prefix[-1] in dfg[1])

            return count

        cases_in_order = list(sequences.values())
        print(
            "precision (observed next, allowed next): block model",
            precision(cases_in_order, allowed_by_model),
            "| declared DFG", precision(cases_in_order, allowed_by(declared)),
            "| DFG of this log", precision(cases_in_order, allowed_by(discovered)),
        )
        ordered_ids = list(cases)
        half = len(ordered_ids) // 2
        first = dfg_discovered(sequences[c] for c in ordered_ids[:half])
        print(
            f"DFG of the first {half} cases as the reference: flags",
            sum(not dfg_accepts(first, sequences[c]) for c in ordered_ids[half:]),
            f"of the other {len(ordered_ids) - half} clean cases",
        )

        # Single changes, at the recorded clock, one per case and site.
        totals = defaultdict(Counter)
        deviating = set()
        for sequence in sequences.values():
            n = len(sequence)
            changed = []
            changed += [("skip", sequence[:i] + sequence[i + 1 :]) for i in range(n)]
            changed += [
                ("swap", sequence[:i] + (sequence[i + 1], sequence[i]) + sequence[i + 2 :])
                for i in range(n - 1)
                if sequence[i] != sequence[i + 1]
            ]
            changed += [("repeat", sequence[: i + 1] + sequence[i:]) for i in range(n)]
            changed += [
                ("insert", sequence[:j] + (a,) + sequence[j:])
                for j in range(n + 1)
                for a in alphabet
                if not (j > 0 and sequence[j - 1] == a) and not (j < n and sequence[j] == a)
            ]
            for operator, result in changed:
                count = totals[operator]
                count["sites"] += 1
                if accepts(model, result):
                    count["still allowed by the block model"] += 1
                else:
                    deviating.add(result)
                    if dfg_accepts(declared, result):
                        count["deviating, accepted by the declared DFG"] += 1
                    if dfg_accepts(discovered, result):
                        count["deviating, accepted by the DFG of this log"] += 1
        for operator in ("skip", "swap", "repeat", "insert"):
            print(f"  {operator}: {dict(totals[operator])}")

        # Alignments of every distinct deviating sequence.
        began = time.perf_counter()
        costs = Counter()
        most = 0
        for sequence in sorted(deviating):
            cost, taken = alignment(model, sequence, alphabet)
            costs[cost] += 1
            most = max(most, taken)
        spent = time.perf_counter() - began
        print(
            f"  alignments: {len(deviating)} distinct deviating sequences, cost {dict(sorted(costs.items()))},"
            f" at most {most} search states, {spent:.2f} s in all"
        )

        # The clock.
        for clock in ("second", "hour", "day"):
            dependent = naive = rule = every = 0
            largest = 0
            for case, case_steps in steps.items():
                form = form_of(case_steps, clock)
                largest = max(largest, max(len(i) for i in form))
                dependent += any(len(set(i)) > 1 for i in form)
                naive += not accepts(model, flat(form))
                rule += not fits_in_some_order(model, form)
                every += fits_in_every_order(model, form)
            line = (
                f"  clock {clock}: order-dependent cases {dependent}, largest instant {largest} steps;"
                f" clean cases flagged in source order {naive}, by the rule {rule};"
                f" clean cases that fit in every order {every}"
            )
            tally = Counter()
            for case, ordered in true_steps.items():
                n = len(ordered)
                variants = [ordered[:i] + ordered[i + 1 :] for i in range(n)]
                for i in range(n - 1):
                    a, b = ordered[i], ordered[i + 1]
                    if a[2] != b[2]:
                        variants.append(
                            ordered[:i] + [(a[0], a[1], b[2], a[3]), (b[0], b[1], a[2], b[3])] + ordered[i + 2 :]
                        )
                for changed_steps in variants:
                    if accepts(model, tuple(e[2] for e in changed_steps)):
                        continue  # not a deviation
                    tally["true deviations"] += 1
                    form = form_of(changed_steps, clock)
                    if not fits_in_some_order(model, form):
                        tally["deviating"] += 1
                    elif accepts(model, flat(form)):
                        tally["read as conforming"] += 1
                    else:
                        tally["undetermined"] += 1
                    if not accepts(model, flat(form)):
                        tally["flagged in source order"] += 1
            print(line)
            print(f"    skip and swap: {dict(tally)}")


if __name__ == "__main__":
    main()
