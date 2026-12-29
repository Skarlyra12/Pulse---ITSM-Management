"""Measurements for the Phase 06 G1 package (ADR-0044 to ADR-0046 and the budgets).

Standard library only. Reads the three committed synthetic logs and writes nothing. It
reuses the language machinery of ``g0_measurements.py`` (same folder), which it does not
change. It is the architect's instrument for sizing limits and checking worked examples;
it is not the engine and not the independent reference of the plan.

Usage: python3 -I g1_measurements.py <path to datasets/synthetic>

What it measures, under the semantics the owner decided at G0 (a case conforms when every
admissible order of its same-instant steps is a run, deviates when none is):

1. The three scenario models as block documents, and their states.
2. Random block models: whether a state count read off the document would be safe.
3. Verdicts of the clean cases and of single changes at three clocks, and the cost of
   the checks in the units the budgets use.
4. Alignments over admissible orders: cost against the written order, search size, and
   the canonical choice among equally short alignments on worked examples.
5. Hostile inputs: wide parallel blocks, many steps at one instant, and an activity that
   begins several parallel branches.
6. Precision under the decided semantics, at three clocks.
"""

import sys

sys.dont_write_bytecode = True

import heapq  # noqa: E402
import importlib.util  # noqa: E402
import random  # noqa: E402
import time  # noqa: E402
from collections import Counter, defaultdict, deque  # noqa: E402
from itertools import permutations  # noqa: E402
from math import prod  # noqa: E402
from pathlib import Path  # noqa: E402

_SPEC = importlib.util.spec_from_file_location(
    "g0_measurements", Path(__file__).resolve().parent / "g0_measurements.py"
)
g0 = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(g0)

EMPTY, EPS = g0.EMPTY, g0.EPS

# --- block documents, as ADR-0044 defines them ------------------------------------------------


def A(name):
    return ("activity", name)


def SEQ(*parts):
    return ("sequence", parts)


def CHOICE(*parts):
    return ("choice", parts)


def PAR(*parts):
    return ("parallel", parts)


def REPEAT(block):
    return ("repeat", block)


def OPT(block):
    return ("optional", block)


def compile_block(block):
    """The runs of a block as a g0 expression."""
    kind = block[0]
    if kind == "activity":
        return g0.sym(block[1])
    if kind in ("sequence", "choice", "parallel"):
        parts = [compile_block(part) for part in block[1]]
        return {"sequence": g0.seq, "choice": g0.alt, "parallel": g0.par}[kind](*parts)
    inner = compile_block(block[1])
    if kind == "repeat":
        return g0.seq(inner, g0.star(inner))
    return g0.alt(EPS, inner)


def refused_shape(block):
    """A block without parts, or a repetition of a block that may be empty."""
    kind = block[0]
    if kind == "activity":
        return False
    if kind in ("sequence", "choice", "parallel"):
        return not block[1] or any(refused_shape(part) for part in block[1])
    if kind == "repeat" and g0.nullable(compile_block(block[1])):
        return True
    return refused_shape(block[1])


def arithmetic_bound(block):
    """A state count read off the document, without building anything. Section 2 shows
    that it is not a bound; ADR-0044 names it as a rejected alternative."""
    kind = block[0]
    if kind == "activity":
        return 2
    if kind in ("sequence", "choice"):
        return 1 + sum(arithmetic_bound(part) - 1 for part in block[1])
    if kind == "parallel":
        return prod(arithmetic_bound(part) for part in block[1])
    return arithmetic_bound(block[1])


class Machine:
    """The states of a model (ADR-0044): two beginnings of a run are in one state when the
    same continuations complete them. Built from the expressions that reading reaches,
    then merged until no two states have the same continuations."""

    def __init__(self, block, cap):
        model = compile_block(block)
        self.alphabet = sorted(g0.symbols(model))
        index = {model: 0}
        order = [model]
        moves = []
        self.too_large = False
        position = 0
        while position < len(order):
            row = {}
            for a in self.alphabet:
                d = g0.deriv(order[position], a)
                if d != EMPTY:
                    if d not in index:
                        index[d] = len(order)
                        order.append(d)
                    row[a] = index[d]
            moves.append(row)
            position += 1
            if len(order) > cap:
                self.too_large = True
                self.explored = len(order)
                return
        self.explored = len(order)
        group = [int(g0.nullable(term)) for term in order]
        while True:
            signature = {}
            following = []
            for state, row in enumerate(moves):
                key = (group[state], tuple(group[row[a]] if a in row else -1 for a in self.alphabet))
                following.append(signature.setdefault(key, len(signature)))
            stable = len(signature) == len(set(group))
            group = following
            if stable:
                break
        self.start = group[0]
        self.states = len(set(group))
        self.delta = [None] * self.states
        self.accepting = [False] * self.states
        for state, row in enumerate(moves):
            self.delta[group[state]] = {a: group[target] for a, target in row.items()}
            self.accepting[group[state]] = g0.nullable(order[state])
        # The shortest run, by a walk over the merged states.
        distance = {self.start: 0}
        queue = deque([self.start])
        self.shortest = None
        while queue:
            state = queue.popleft()
            if self.accepting[state]:
                self.shortest = distance[state]
                break
            for target in self.delta[state].values():
                if target not in distance:
                    distance[target] = distance[state] + 1
                    queue.append(target)

    def accepts(self, sequence):
        state = self.start
        for a in sequence:
            state = self.delta[state].get(a)
            if state is None:
                return False
        return self.accepting[state]


# --- verdicts over admissible orders (ADR-0045) -----------------------------------------------


def points(form):
    """The points of a form: 1 plus, for each instant, its non-empty partial instants.
    (L + 1) for a plain sequence of L steps."""
    return 1 + sum(prod(c + 1 for c in Counter(instant).values()) - 1 for instant in form)


def order_dependent(form):
    return any(len(set(instant)) > 1 for instant in form)


def verdict(machine, form):
    """(verdict, reason or mark, pairs). ``pairs`` are the reachable pairs of a point of
    the form and a state of the model: the unit of the check's budget (ADR-0046)."""
    states = {machine.start}
    died = False
    pairs = 1
    for instant in form:
        counts = Counter(instant)
        names = sorted(counts)
        layer = {tuple(counts[n] for n in names): states}
        for _ in instant:
            following = defaultdict(set)
            for left, reached in layer.items():
                for i, name in enumerate(names):
                    if left[i]:
                        rest = left[:i] + (left[i] - 1,) + left[i + 1 :]
                        for state in reached:
                            target = machine.delta[state].get(name)
                            if target is None:
                                died = True
                            else:
                                following[rest].add(target)
            layer = following
            pairs += sum(len(reached) for reached in layer.values())
        states = layer.get(tuple(0 for _ in names), set())
        if not states:
            return "deviating", "cannot be completed", pairs
    accepting = sum(machine.accepting[state] for state in states)
    if not died and accepting == len(states):
        return "conforming", "", pairs
    if accepting:
        return "undetermined", "order", pairs
    return "deviating", "may be incomplete", pairs


# --- alignments over admissible orders, with the canonical choice (ADR-0045) ------------------

SYNC, EXTRA, MISSING = 0, 1, 2
KIND = {SYNC: "synchronous", EXTRA: "extra", MISSING: "missing"}


def align(machine, form, canonical=False):
    """Least cost over every admissible order, the nodes taken from the queue, and (on
    request) the alignment that is first when moves are compared one by one: synchronous
    before extra before missing, then the activity in byte order."""
    names = [sorted(Counter(instant)) for instant in form]
    full = [tuple(Counter(instant)[n] for n in names[i]) for i, instant in enumerate(form)]
    n = len(form)

    def entry(i):
        return (i, full[i]) if i < n else (n, ())

    def moves(node):
        i, left, state = node
        found = []
        if i < n:
            for j, name in enumerate(names[i]):
                if left[j]:
                    rest = left[:j] + (left[j] - 1,) + left[j + 1 :]
                    where = (i, rest) if any(rest) else entry(i + 1)
                    target = machine.delta[state].get(name)
                    if target is not None:
                        found.append(((SYNC, name.encode()), 0, (*where, target)))
                    found.append(((EXTRA, name.encode()), 1, (*where, state)))
        for a, target in machine.delta[state].items():
            found.append(((MISSING, a.encode()), 1, (i, left, target)))
        return found

    start = (*entry(0), machine.start)
    best = {start: 0}
    queue = [(0, 0, start)]
    tick = 0
    taken = 0
    optimum = None
    back = defaultdict(list)
    goals = []
    while queue:
        cost, _, node = heapq.heappop(queue)
        if best[node] < cost:
            continue
        if optimum is not None and cost > optimum:
            break
        taken += 1
        if node[0] == n and machine.accepting[node[2]]:
            optimum = cost
            goals.append(node)
            if not canonical:
                break
        for _, price, target in moves(node):
            if canonical:
                back[target].append((price, node))
            if cost + price < best.get(target, 1 << 60):
                best[target] = cost + price
                tick += 1
                heapq.heappush(queue, (cost + price, tick, target))
    if not canonical:
        return optimum, taken, None
    # Distance to the end, over the nodes found, then the first alignment in the order.
    remaining = {goal: 0 for goal in goals}
    queue = [(0, k, goal) for k, goal in enumerate(goals)]
    tick = len(goals)
    while queue:
        cost, _, node = heapq.heappop(queue)
        if remaining[node] < cost:
            continue
        for price, source in back[node]:
            if cost + price < remaining.get(source, 1 << 60):
                remaining[source] = cost + price
                tick += 1
                heapq.heappush(queue, (cost + price, tick, source))
    listed = []
    node, spent = start, 0
    while not (node[0] == n and machine.accepting[node[2]] and spent == optimum):
        for key, price, target in sorted(moves(node), key=lambda m: m[0]):
            if spent + price + remaining.get(target, 1 << 60) == optimum:
                listed.append((KIND[key[0]], key[1].decode()))
                node, spent = target, spent + price
                break
    return optimum, taken, listed


# --- the scenarios as documents ---------------------------------------------------------------

_REST = SEQ(
    A("Approve order"),
    A("Pick goods"),
    A("Ship goods"),
    A("Send invoice"),
    OPT(REPEAT(A("Send payment reminder"))),
    A("Receive payment"),
)
DOCUMENTS = {
    "itsm": SEQ(
        A("Register incident"),
        A("Categorise"),
        A("Assign to group"),
        OPT(REPEAT(A("Reassign"))),
        OPT(A("Escalate")),
        A("Resolve"),
        OPT(SEQ(A("Reopen"), A("Resolve"))),
        A("Close"),
    ),
    "o2c": SEQ(
        A("Create order"),
        CHOICE(SEQ(A("Check credit"), CHOICE(A("Reject order"), _REST)), _REST),
    ),
    "onboarding": SEQ(
        A("Sign contract"),
        A("Create employee record"),
        PAR(
            SEQ(A("Create accounts"), REPEAT(A("Grant access rights"))),
            A("Prepare workplace"),
            SEQ(A("Order equipment"), A("Deliver equipment")),
        ),
        A("First working day"),
    ),
}
FOLDERS = {"itsm": "itsm-small", "o2c": "o2c-small", "onboarding": "onboarding-small"}


def random_block(rng, depth, labels):
    if depth == 0 or rng.random() < 0.3:
        return A(rng.choice(labels))
    kind = rng.choice(["sequence", "sequence", "choice", "parallel", "repeat", "optional"])
    if kind in ("sequence", "choice", "parallel"):
        return (kind, tuple(random_block(rng, depth - 1, labels) for _ in range(rng.randint(2, 3))))
    return (kind, random_block(rng, depth - 1, labels))


def admissible(form, cap):
    """Every admissible sequence of a form, or None above the cap."""
    sequences = [()]
    for instant in form:
        orders = set(permutations(instant))
        if len(sequences) * len(orders) > cap:
            return None
        sequences = [s + o for s in sequences for o in orders]
    return sequences


def precision(sequences, machine):
    observed = defaultdict(set)
    for sequence in sequences:
        for i in range(len(sequence) + 1):
            observed[sequence[:i]].add(sequence[i] if i < len(sequence) else None)
    seen = allowed = 0
    for sequence in sequences:
        state = machine.start
        for i in range(len(sequence) + 1):
            seen += len(observed[sequence[:i]])
            allowed += len(machine.delta[state]) + machine.accepting[state]
            if i < len(sequence):
                state = machine.delta[state][sequence[i]]
    return seen, allowed


def section(title):
    print()
    print("##", title)


def main():
    root = Path(sys.argv[1])

    section("1. The scenario models as documents")
    machines = {}
    for name, document in DOCUMENTS.items():
        machine = Machine(document, 100_000)
        machines[name] = machine
        old = g0.MODELS[name]
        same = g0.dfg_of_language(compile_block(document), machine.alphabet) == g0.dfg_of_language(
            old, machine.alphabet
        )
        print(
            f"{name}: {len(machine.alphabet)} activities, states {machine.states}"
            f" ({machine.explored} expressions before merging), shortest run {machine.shortest} steps,"
            f" a count read off the document would give {arithmetic_bound(document)};"
            f" same starts, ends and pairs as the G0 model: {same}"
        )

    section("2. Random block models (seed 20261224, depth up to 3, 6 activity names)")
    rng = random.Random(20261224)
    tally = Counter()
    worst = 0.0
    for _ in range(3000):
        document = random_block(rng, 3, ["a", "b", "c", "d", "e", "f"])
        if refused_shape(document):
            tally["refused: a repetition of a block that may be empty"] += 1
            continue
        machine = Machine(document, 20_000)
        if machine.too_large:
            tally["more than 20,000 expressions"] += 1
            continue
        tally["built"] += 1
        tally["built, expressions merged into fewer states"] += machine.explored > machine.states
        bound = arithmetic_bound(document)
        tally["built, more states than the count read off the document"] += machine.states > bound
        worst = max(worst, machine.states / bound)
    print(dict(tally))
    print(f"largest number of states, as a multiple of the count read off the document: {worst:.2f}")

    section("3 and 4. Verdicts, checks and alignments on the committed logs")
    rates = Counter()
    for name in DOCUMENTS:
        machine = machines[name]
        cases, _ = g0.load(root / FOLDERS[name] / "events.csv")
        steps = {c: [e for e in evs if g0.is_step(e)] for c, evs in cases.items()}
        truth = {c: sorted(s, key=lambda e: (e[0], e[1])) for c, s in steps.items()}
        changed = []  # (operator, steps), only when the change leaves the model in the true order
        for ordered in truth.values():
            n = len(ordered)
            candidates = [("skip", ordered[:i] + ordered[i + 1 :]) for i in range(n)]
            for i in range(n - 1):
                a, b = ordered[i], ordered[i + 1]
                if a[2] != b[2]:
                    swapped = [(a[0], a[1], b[2], a[3]), (b[0], b[1], a[2], b[3])]
                    candidates.append(("swap", ordered[:i] + swapped + ordered[i + 2 :]))
            for i in range(n):
                e = ordered[i]
                again = (e[0], e[1] + 0.5, e[2], e[3])
                candidates.append(("repeat", ordered[: i + 1] + [again] + ordered[i + 1 :]))
            for operator, result in candidates:
                if not machine.accepts(tuple(e[2] for e in result)):
                    changed.append((operator, result))
        print(f"== {name}: {machine.states} states; {len(changed)} single changes leave the model")
        for clock in ("second", "hour", "day"):
            cache = {}

            def judged(form_steps):
                form = tuple(tuple(sorted(i)) for i in g0.form_of(form_steps, clock))
                if form not in cache:
                    began = time.perf_counter()
                    cache[form] = verdict(machine, form)
                    rates["check seconds"] += time.perf_counter() - began
                    rates["check pairs"] += cache[form][2]
                return form, cache[form]

            clean = Counter()
            clean_forms = set()
            for case_steps in steps.values():
                form, (v, why, _) = judged(case_steps)
                clean[f"{v} ({why})" if why else v] += 1
                clean_forms.add(form)
            by_operator = defaultdict(Counter)
            deviating_forms = {}
            for operator, result in changed:
                form, (v, why, _) = judged(result)
                by_operator[operator][f"{v} ({why})" if why else v] += 1
                if v == "deviating":
                    deviating_forms.setdefault(form, []).append(result)
            dependent = [f for f in cache if order_dependent(f)]
            clean_dependent = [f for f in clean_forms if order_dependent(f)]
            print(
                f"  clock {clock}: clean cases {dict(clean)}; distinct forms of clean cases"
                f" {len(clean_forms)}, of them order-dependent {len(clean_dependent)}"
            )
            for operator in ("skip", "swap", "repeat"):
                print(f"    {operator}: {dict(by_operator[operator])}")
            print(
                f"    checks of order-dependent forms: clean {len(clean_dependent)} forms,"
                f" {sum(cache[f][2] for f in clean_dependent)} pairs; clean and changed {len(dependent)} forms,"
                f" largest {max((cache[f][2] for f in dependent), default=0)} pairs,"
                f" sum {sum(cache[f][2] for f in dependent)} pairs;"
                f" most points in one form {max((points(f) for f in dependent), default=0)}"
            )
            began = time.perf_counter()
            costs = Counter()
            most = largest = total = 0
            for form in deviating_forms:
                cost, taken, _ = align(machine, form)
                costs[cost] += 1
                most = max(most, taken)
                largest = max(largest, points(form) * machine.states)
                total += points(form) * machine.states
                rates["alignment nodes"] += taken
            rates["alignment seconds"] += time.perf_counter() - began
            written_costlier = 0
            for form, members in deviating_forms.items():
                if order_dependent(form):
                    least = align(machine, form)[0]
                    for result in members:
                        ordered = sorted(result, key=lambda e: (g0.at(clock, e[0]), e[1]))
                        written = tuple((e[2],) for e in ordered)
                        written_costlier += align(machine, written)[0] > least
            print(
                f"    alignments over admissible orders: {len(deviating_forms)} deviating forms, cost"
                f" {dict(sorted(costs.items()))}, at most {most} nodes taken; points times states:"
                f" largest {largest}, sum {total}; changed cases whose written order costs more:"
                f" {written_costlier}"
            )

    section("4b. The canonical alignment on worked examples")
    itsm = machines["itsm"]
    example = [(x,) for x in ("Register incident", "Categorise", "Assign to group", "Resolve", "Resolve", "Close")]
    print("ITSM, two Resolve in a row:", verdict(itsm, example)[:2], align(itsm, example, canonical=True)[::2])
    tied = [("Register incident", "Categorise"), ("Assign to group",), ("Resolve",)]
    print(
        "ITSM, Register and Categorise at one instant, no Close:", verdict(itsm, tied)[:2],
        align(itsm, tied, canonical=True)[::2],
    )
    example = [
        (x,)
        for x in (
            "Sign contract", "Create employee record", "Create accounts", "Grant access rights",
            "Order equipment", "Deliver equipment", "First working day",
        )
    ]
    onboarding = machines["onboarding"]
    places = [
        j
        for j in range(len(example) + 1)
        if onboarding.accepts(tuple(x[0] for x in example[:j]) + ("Prepare workplace",) + tuple(x[0] for x in example[j:]))
    ]
    print(
        "Onboarding without Prepare workplace:", verdict(onboarding, example)[:2],
        align(onboarding, example, canonical=True)[::2], "| places where the step fits:", places,
    )
    stops = Machine(SEQ(A("A"), CHOICE(SEQ(A("B"), A("C"), A("D"), A("E")), A("F"))), 1000)
    print(
        "A, then B C D E or F; the case A B:", verdict(stops, (("A",), ("B",)))[:2],
        align(stops, (("A",), ("B",)), canonical=True)[::2],
    )
    small = Machine(PAR(A("A"), A("B"), A("C")), 1000)
    print(
        "A, B and C in parallel; all three at one instant:", verdict(small, (("A", "B", "C"),)),
        "| A and B at one instant, then A:", verdict(small, (("A", "B"), ("A",))),
        align(small, (("A", "B"), ("A",)), canonical=True)[::2],
    )

    section("5. Hostile inputs")
    for k in (8, 10, 12, 14):
        names = [f"s{i:02d}" for i in range(k)]
        began = time.perf_counter()
        machine = Machine(PAR(*(A(x) for x in names)), 1 << 20)
        build_seconds = time.perf_counter() - began
        one_missing = tuple((x,) for x in names[:-1])
        began = time.perf_counter()
        cost, taken, _ = align(machine, one_missing)
        plain_seconds = time.perf_counter() - began
        instant = (tuple(names),)
        began = time.perf_counter()
        v, why, pairs = verdict(machine, instant)
        check_seconds = time.perf_counter() - began
        rates["wide pairs"] += pairs
        rates["wide seconds"] += check_seconds
        short = (tuple(names[:-1]),)
        began = time.perf_counter()
        cost2, taken2, _ = align(machine, short)
        instant_seconds = time.perf_counter() - began
        print(
            f"{k} activities in parallel: {machine.states} states, built in {build_seconds:.2f} s |"
            f" a sequence with one step missing: cost {cost}, {taken} nodes"
            f" (points times states {points(one_missing) * machine.states}), {plain_seconds:.2f} s |"
            f" all {k} steps at one instant: {v}, {pairs} pairs"
            f" (points times states {points(instant) * machine.states}), {check_seconds:.2f} s |"
            f" {k - 1} steps at one instant, one missing: cost {cost2}, {taken2} nodes"
            f" (points times states {points(short) * machine.states}), {instant_seconds:.2f} s"
        )
    for k in (2, 4, 6, 8, 10):
        began = time.perf_counter()
        machine = Machine(PAR(*(SEQ(A("A"), A(f"B{i}")) for i in range(k))), 60_000)
        seconds = time.perf_counter() - began
        found = "more than 60,000 expressions" if machine.too_large else (
            f"{machine.states} states ({machine.explored} expressions before merging)"
        )
        print(f"{k} parallel branches that all begin with A: {found}, {seconds:.2f} s")
    began = time.perf_counter()
    machine = Machine(CHOICE(*(A(f"c{i:03d}") for i in range(1000))), 100_000)
    print(
        f"a choice of 1,000 activities: {machine.states} states, built in"
        f" {time.perf_counter() - began:.2f} s"
    )

    section("6. Precision under the decided semantics")
    for name in DOCUMENTS:
        machine = machines[name]
        cases, _ = g0.load(root / FOLDERS[name] / "events.csv")
        steps = {c: [e for e in evs if g0.is_step(e)] for c, evs in cases.items()}
        for clock in ("second", "hour", "day"):
            conforming = []
            for case_steps in steps.values():
                form = tuple(tuple(sorted(i)) for i in g0.form_of(case_steps, clock))
                if verdict(machine, form)[0] == "conforming":
                    conforming.append((form, g0.flat(g0.form_of(case_steps, clock))))
            single = [written for form, written in conforming if not order_dependent(form)]
            every = []
            for form, _ in conforming:
                every.extend(admissible(form, 5000))
            print(
                f"{name}, clock {clock}: conforming cases {len(conforming)} of {len(steps)};"
                f" only those with one admissible order ({len(single)}): {precision(single, machine)};"
                f" as written: {precision([w for _, w in conforming], machine)};"
                f" every admissible order ({len(every)} sequences): {precision(every, machine)}"
            )

    section("7. Rates of this instrument (plain Python, one run, this machine)")
    print(
        f"checks on the logs: {rates['check pairs']} pairs in {rates['check seconds']:.3f} s;"
        f" checks of the wide instants: {rates['wide pairs']} pairs in {rates['wide seconds']:.3f} s;"
        f" alignments on the logs: {rates['alignment nodes']} nodes in {rates['alignment seconds']:.3f} s"
    )


if __name__ == "__main__":
    main()
