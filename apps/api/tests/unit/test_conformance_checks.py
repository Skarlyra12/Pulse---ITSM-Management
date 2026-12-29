"""The conformance engine against what was written without it (Phase 06, T8).

Four witnesses, none of which shares code with the engine:

- the independent reference (``conformance_reference``), on random models and logs from a fixed
  seed, on the fixtures and on the clean and noisy datasets (AC-10, AC-2);
- the hand-calculated fixtures of T2;
- the hand verdicts and labels of the three noisy logs (AC-1);
- the variants engine, for the forms, and the generating models, for the scenario documents.

The budgets are predicted from the two tables of ADR-0046 and the reference's own reachable
pairs, and held against the engine's outcomes.

Each comparison is a function that answers the differences it finds, so that each can be shown
to fail: the last part of this file changes one expected value or one input in its own copy, or
reads a rule of ADR-0045 wrongly, and requires a difference.
"""

import copy
import csv
import json
import random
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from functools import cache
from itertools import pairwise, product
from math import prod
from pathlib import Path
from typing import Any

import conformance_reference as reference
import polars as pl
import pytest
from variants_reference import case_form

from pulse.modules.conformance import engine
from pulse.modules.variants.engine import group as group_variants
from pulse.synthetic.generating_models import GENERATING_MODELS

SYNTHETIC = Path(__file__).resolve().parents[4] / "datasets" / "synthetic"
FIXTURES = SYNTHETIC / "conformance-fixtures"
LIMITS = engine.ModelLimits(
    max_bytes=262_144, max_blocks=1_000, max_depth=32, max_states=10_000, max_field_length=4_096
)
DEFAULT = engine.Budgets(100_000, 10_000_000, 1_000_000, 20_000_000)  # ADR-0046, "Limits"
START = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)
#: The stored numbers of the kinds of move: 0, 1 and 2 (the data model of the phase).
KIND_OF = ("synchronous", "extra", "missing")
FIGURES = (
    "conforming",
    "deviating",
    "deviating_may_be_incomplete",
    "undetermined_order",
    "cases_without_steps",
    "aligned_cases",
    "alignment_cost",
    "alignment_worst",
)

# case, activity, lifecycle, time. The record number is the place in the list, from 1.
Event = tuple[str, str, str | None, datetime]
Form = tuple[tuple[str, ...], ...]


# --- the same input for both sides -------------------------------------------------------------


def frame(events: list[Event], shuffle: int | None = None) -> pl.DataFrame:
    """The events as ``read_trace_events`` returns them, the rows in any order."""
    rows = [(*event, record) for record, event in enumerate(events, start=1)]
    if shuffle is not None:
        random.Random(shuffle).shuffle(rows)  # noqa: S311 - a repeatable order, not a secret
    return pl.DataFrame(
        rows,
        schema={
            "case_id": pl.String,
            "activity": pl.String,
            "lifecycle": pl.String,
            "timestamp": pl.Datetime("us", "UTC"),
            "source_sequence": pl.Int64,
        },
        orient="row",
    )


def events_of(path: Path) -> list[Event]:
    with path.open(newline="", encoding="utf-8") as handle:
        return [
            (
                row["case_id"],
                row["activity"],
                row["lifecycle"] or None,
                datetime.fromisoformat(row["timestamp"]).astimezone(UTC),
            )
            for row in csv.DictReader(handle)
        ]


def write_csv(path: Path, events: list[Event]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("case_id", "activity", "timestamp", "lifecycle"))
        for case, activity, lifecycle, moment in events:
            writer.writerow((case, activity, moment.isoformat(), lifecycle or ""))


def both_models(document: bytes) -> tuple[engine.Model, reference.Model]:
    return engine.read_document(document, LIMITS), reference.Model(document)


def document_of(block: dict[str, Any]) -> bytes:
    document = {"format": "pulse-process-model", "version": 1, "name": "x", "model": block}
    return json.dumps(document).encode()


def run_engine(
    events: list[Event],
    model: engine.Model,
    budgets: engine.Budgets = DEFAULT,
    shuffle: int | None = 1,
) -> engine.Result:
    """The engine's result, after its own invariants held against the events' counts."""
    result = engine.conformance(frame(events, shuffle), model, budgets, lambda: None)
    cases = len({event[0] for event in events})
    assert engine.violations(result, model, events=len(events), cases=cases) == []
    return result


# --- both answers as plain values --------------------------------------------------------------


@dataclass(frozen=True)
class View:
    """What ADR-0045 decides: per case (verdict, reason, mark, cost, alignment), the deviation
    rows with the events they name, and the whole numbers behind the two figures."""

    cases: dict[str, tuple[Any, ...] | None]
    deviations: list[tuple[Any, ...]]
    figures: dict[str, int]


def names_of(result: engine.Result) -> dict[int, str]:
    return {row["number"]: row["activity"] for row in result.activities.iter_rows(named=True)}


def form_rows(result: engine.Result) -> dict[int, dict[str, Any]]:
    return {row["number"]: row for row in result.forms.iter_rows(named=True)}


def form_of(row: dict[str, Any], names: dict[int, str]) -> Form:
    form: list[tuple[str, ...]] = []
    start = 0
    for size in row["instants"]:
        form.append(tuple(names[number] for number in row["steps"][start : start + size]))
        start += size
    return tuple(form)


def moves_of(row: dict[str, Any], names: dict[int, str]) -> reference.Alignment | None:
    if row["move_kinds"] is None:
        assert row["move_activities"] is None
        return None
    return tuple(
        (KIND_OF[kind], names[number])
        for kind, number in zip(row["move_kinds"], row["move_activities"], strict=True)
    )


def engine_view(result: engine.Result) -> View:
    names, forms = names_of(result), form_rows(result)
    cases: dict[str, tuple[Any, ...] | None] = {}
    for row in result.cases.iter_rows(named=True):
        if row["form_number"] is None:
            cases[row["case_id"]] = None
            continue
        form = forms[row["form_number"]]
        cases[row["case_id"]] = (
            row["verdict"],
            row["reason"],
            row["may_be_incomplete"],
            form["cost"],
            moves_of(form, names),
        )
    deviations = sorted(
        (
            row["case_id"],
            row["place"],
            row["kind"],
            names[row["activity_number"]],
            row["event"],
            row["before_event"],
            row["after_event"],
        )
        for row in result.deviations.iter_rows(named=True)
    )
    totals = asdict(result.totals)
    return View(cases, deviations, {name: totals[name] for name in FIGURES})


def reference_view(got: reference.LogResult) -> View:
    cases = {
        case: None
        if answer is None
        else (
            answer.verdict,
            answer.reason,
            answer.may_be_incomplete,
            answer.cost,
            answer.alignment,
        )
        for case, answer in got.cases.items()
    }
    deviations = sorted(
        (d.case_id, d.place, d.kind, d.activity, d.event, d.before_event, d.after_event)
        for d in got.deviations
    )
    return View(cases, deviations, {name: getattr(got, name) for name in FIGURES})


def view_differences(one: View, other: View) -> list[str]:
    found = [
        f"case {case}"
        for case in sorted(one.cases.keys() | other.cases.keys())
        if one.cases.get(case, "absent") != other.cases.get(case, "absent")
    ]
    if one.deviations != other.deviations:
        found.append("deviations")
    return found + [name for name in FIGURES if one.figures[name] != other.figures[name]]


def activity_differences(
    result: engine.Result,
    got: reference.LogResult,
    cases: list[reference.Case],
    model_names: set[str],
) -> list[str]:
    """ADR-0045, "Per activity": the deviations that name each activity and their cases, and the
    activities that only the log or only the model has; counted from the reference's rows."""
    steps = Counter(name for case in cases for instant in case.instants for name, _ in instant)
    expected = {}
    for name in set(steps) | model_names:
        rows = {
            kind: [d.case_id for d in got.deviations if (d.kind, d.activity) == (kind, name)]
            for kind in ("extra", "missing")
        }
        expected[name] = (
            name in model_names,
            steps[name],
            len(rows["extra"]),
            len(rows["missing"]),
            len(set(rows["extra"])),
            len(set(rows["missing"])),
        )
    columns = ("in_model", "steps", "extra", "missing", "extra_cases", "missing_cases")
    mine = {
        row["activity"]: tuple(row[column] for column in columns)
        for row in result.activities.iter_rows(named=True)
    }
    found = sorted(
        f"activity {name!r}"
        for name in set(mine) | set(expected)
        if mine.get(name) != expected.get(name)
    )
    if result.totals.activities_not_in_model != len(set(steps) - model_names):
        found.append("activities_not_in_model")
    if result.totals.activities_not_in_log != len(model_names - set(steps)):
        found.append("activities_not_in_log")
    return found


def assert_exclusive_verdicts(result: engine.Result) -> None:
    """One verdict of three for each case with a step; a reason exactly when undetermined, a
    mark exactly when deviating."""
    for row in result.cases.iter_rows(named=True):
        if row["form_number"] is None:
            assert row["verdict"] is None
            continue
        assert row["verdict"] in ("conforming", "deviating", "undetermined")
        assert (row["reason"] is not None) == (row["verdict"] == "undetermined")
        assert (row["may_be_incomplete"] is not None) == (row["verdict"] == "deviating")
    totals = result.totals
    undetermined = (
        totals.undetermined_order
        + totals.undetermined_limit_form
        + totals.undetermined_limit_result
    )
    assert totals.conforming + totals.deviating + undetermined == (
        totals.cases - totals.cases_without_steps
    )


# --- random models and logs (AC-10) ------------------------------------------------------------

SEED = 20261224
MODELS = 250
CASES_PER_MODEL = 14
MOST_LEAVES = 6
MOST_STEPS = 7
# Names on which byte order differs from a collation and from the order of UTF-16 code units.
NAMES = ["A", "B", "C", "D", "Zeta", "apply", "Éclair", "éa", "\uff21", "😀"]  # a wide A
UNNAMED = ["X", "zeta", "Ü"]


def activity(name: str) -> dict[str, Any]:
    return {"activity": name}


def random_body(source: random.Random, names: list[str]) -> dict[str, Any]:
    """A block without the empty run, small, for a repetition."""
    one, two = activity(source.choice(names)), activity(source.choice(names))
    kind = source.choice(("activity", "activity", "sequence", "choice", "parallel"))
    return one if kind == "activity" else {kind: [one, two]}


def random_block(source: random.Random, names: list[str], depth: int) -> dict[str, Any]:
    if depth == 0 or source.random() < 0.2:
        return activity(source.choice(names))
    kind = source.choice(("sequence", "sequence", "choice", "parallel", "repeat", "optional"))
    if kind == "repeat":
        return {"repeat": random_body(source, names)}
    if kind == "optional":
        return {"optional": random_block(source, names, depth - 1)}
    parts = 2 if kind == "parallel" else source.randint(2, 3)
    return {kind: [random_block(source, names, depth - 1) for _ in range(parts)]}


def blocks_of(block: dict[str, Any]) -> list[tuple[str, Any]]:
    ((kind, value),) = block.items()
    if kind == "activity":
        return [(kind, value)]
    parts = value if isinstance(value, list) else [value]
    return [(kind, None), *(found for part in parts for found in blocks_of(part))]


#: Most sequences that the reference may build to list a random model's runs. Two repetitions
#: side by side can need millions, and the reference lists them one by one.
MOST_SEQUENCES = 20_000


def random_model(source: random.Random) -> tuple[dict[str, Any], int]:
    """A model of a few activity blocks whose runs the reference can list, and how many models
    of that size were drawn again because it could not."""
    drawn_again = 0
    while True:
        names = source.sample(NAMES, source.randint(3, 5))
        block = random_block(source, names, 3)
        leaves = sum(kind == "activity" for kind, _ in blocks_of(block))
        if not 2 <= leaves <= MOST_LEAVES:
            continue
        listed = reference.Model(document_of(block))
        usual = reference.MAX_SEQUENCES
        reference.MAX_SEQUENCES = MOST_SEQUENCES
        try:  # the longest listing that a case of this size can ask for
            listed.runs(MOST_STEPS + leaves)
        except reference.TooLargeError:
            drawn_again += 1
        else:
            return block, drawn_again
        finally:
            reference.MAX_SEQUENCES = usual


def random_instants(
    source: random.Random, runs: list[tuple[str, ...]], names: list[str]
) -> list[list[str]]:
    """A run of the model, often damaged, sometimes noise, cut into instants."""
    steps = list(source.choice(runs))
    others = names + UNNAMED
    if source.random() < 0.55:
        for _ in range(source.randint(1, 2)):
            change = source.choice(("skip", "insert", "swap", "repeat"))
            at = source.randrange(len(steps) + 1)
            if change == "insert":
                steps.insert(at, source.choice(others))
            elif change == "skip" and steps:
                del steps[at % len(steps)]
            elif change == "swap" and len(steps) > 1:
                at %= len(steps) - 1
                steps[at], steps[at + 1] = steps[at + 1], steps[at]
            elif change == "repeat" and steps:
                steps.insert(at % len(steps), steps[at % len(steps)])
    if source.random() < 0.08:
        steps = [source.choice(others) for _ in range(source.randint(1, 5))]
    instants: list[list[str]] = []
    for step in steps[:MOST_STEPS]:
        if instants and source.random() < 0.35:
            instants[-1].append(step)
        else:
            instants.append([step])
    # One activity twice at an instant, beside another one.
    if instants and source.random() < 0.1 and sum(map(len, instants)) <= MOST_STEPS - 2:
        instant = source.choice(instants)
        instant += [instant[0], source.choice([name for name in others if name != instant[0]])]
    return instants


def random_log(source: random.Random, model: reference.Model) -> list[Event]:
    runs = sorted(model.runs(model.leaves + 2))
    names = sorted(model.activities)
    events: list[Event] = []
    for number in range(CASES_PER_MODEL):
        case = f"c-{number}"
        if number == 0:  # a case without a step
            events.append((case, source.choice(names), "start", START))
            continue
        for hour, instant in enumerate(random_instants(source, runs, names)):
            moment = START + timedelta(hours=hour)
            source.shuffle(instant)  # the written order inside an instant
            events += [(case, name, source.choice((None, "complete")), moment) for name in instant]
            if source.random() < 0.1:
                events.append((case, source.choice(names), "start", moment))
        if not any(event[0] == case for event in events):
            events.append((case, source.choice(names), "start", START))
    return events


@dataclass(frozen=True)
class Sample:
    block: dict[str, Any]
    events: list[Event]
    cases: list[reference.Case]
    model: engine.Model
    listed: reference.Model
    result: engine.Result
    expected: reference.LogResult
    drawn_again: int


@cache
def corpus(folder: Path) -> tuple[Sample, ...]:
    source = random.Random(SEED)  # noqa: S311 - repeatable, not a secret
    samples = []
    for number in range(MODELS):
        block, drawn_again = random_model(source)
        model, listed = both_models(document_of(block))
        events = random_log(source, listed)
        path = folder / f"{number}.csv"
        write_csv(path, events)
        cases = reference.read_log(path)
        samples.append(
            Sample(
                block,
                events,
                cases,
                model,
                listed,
                run_engine(events, model, shuffle=number),
                reference.check_log(listed, cases),
                drawn_again,
            )
        )
    return tuple(samples)


@pytest.fixture(scope="module")
def samples(tmp_path_factory: pytest.TempPathFactory) -> tuple[Sample, ...]:
    return corpus(tmp_path_factory.mktemp("conformance-checks"))


def test_the_random_inputs_hold_what_they_are_meant_to(samples: tuple[Sample, ...]) -> None:
    kinds: Counter[str] = Counter()
    shared = twice_beside = unnamed = several_blocks = 0
    verdicts: Counter[tuple[Any, ...]] = Counter()
    for sample in samples:
        found = blocks_of(sample.block)
        kinds.update(kind for kind, _ in found)
        leaves = [value for kind, value in found if kind == "activity"]
        several_blocks += len(set(leaves)) < len(leaves)
        for case in sample.cases:
            for instant in case.form:
                shared += len(set(instant)) > 1
                twice_beside += len(set(instant)) > 1 and len(set(instant)) < len(instant)
                unnamed += not set(instant) <= sample.listed.activities
        verdicts.update(
            (answer.verdict, answer.may_be_incomplete)
            for answer in sample.expected.cases.values()
            if answer is not None
        )
    assert set(kinds) == {"activity", "sequence", "choice", "parallel", "repeat", "optional"}
    assert min(kinds.values()) >= 50
    assert sum(sample.drawn_again for sample in samples) < MODELS // 5
    assert several_blocks >= 30  # models with an activity in several blocks
    assert shared >= 500  # instants of several activities
    assert twice_beside >= 50  # of which hold one activity twice beside another
    assert unnamed >= 200  # instants with an activity that the model does not name
    for answer in (
        ("conforming", None),
        ("undetermined", None),
        ("deviating", True),
        ("deviating", False),
    ):
        assert verdicts[answer] >= 100, answer


def test_states_runs_and_shortest_run_agree(samples: tuple[Sample, ...]) -> None:
    for sample in samples:
        assert sample.model.states == sample.listed.states, sample.block
        assert sample.model.shortest_run == sample.listed.shortest_run, sample.block
        machine = sample.model.machine()
        runs = set()
        for length in range(5):
            for sequence in product(machine.activities, repeat=length):
                state: int | None = machine.start
                for name in sequence:
                    state = None if state is None else machine.next(state, name)
                if state is not None and machine.may_end(state):
                    runs.add(sequence)
        assert runs == sample.listed.runs(4), sample.block


def test_random_logs_get_the_answers_of_the_reference(samples: tuple[Sample, ...]) -> None:
    """Verdict, reason, mark, cost, canonical alignment, deviations and figures; the counts per
    activity; and for every form its pairs and size."""
    for sample in samples:
        assert_exclusive_verdicts(sample.result)
        differences = view_differences(engine_view(sample.result), reference_view(sample.expected))
        differences += activity_differences(
            sample.result, sample.expected, sample.cases, set(sample.listed.activities)
        )
        differences += budget_differences(sample.result, sample.listed, sample.cases, DEFAULT)
        assert differences == [], (sample.block, sample.events)


def rewritten(events: list[Event], seed: int) -> list[Event]:
    """The same events, those of one case at one instant written in another order."""
    source = random.Random(seed)  # noqa: S311 - repeatable, not a secret
    groups: dict[tuple[str, datetime], list[int]] = {}
    for at, event in enumerate(events):
        groups.setdefault((event[0], event[3]), []).append(at)
    other = list(events)
    for places in groups.values():
        shuffled = source.sample(places, len(places))
        for place, taken in zip(places, shuffled, strict=True):
            other[place] = events[taken]
    return other


def rewrite_differences(one: engine.Result, other: engine.Result) -> list[str]:
    """Everything that the forms decide is equal (ADR-0046, AC-4): the totals, the tables of
    activities, forms and cases, and the deviation rows but for their event positions."""
    found = [
        name
        for name in ("activities", "forms", "cases")
        if not getattr(one, name).equals(getattr(other, name))
    ]
    columns = ("case_id", "place", "kind", "activity_number")
    if not one.deviations.select(columns).equals(other.deviations.select(columns)):
        found.append("deviations")
    if one.totals != other.totals:
        found.append("totals")
    return found


def test_the_written_order_of_an_instant_decides_nothing(samples: tuple[Sample, ...]) -> None:
    """Also at a limit (AC-6)."""
    source = random.Random(SEED + 2)  # noqa: S311 - repeatable, not a secret
    moved = 0
    for number, sample in enumerate(samples):
        other = rewritten(sample.events, number)
        moved += other != sample.events
        for budgets in (DEFAULT, small_budgets(source)):
            one = run_engine(sample.events, sample.model, budgets)
            differences = rewrite_differences(one, run_engine(other, sample.model, budgets))
            assert differences == [], (sample.block, sample.events, other, budgets)
    assert moved >= MODELS // 2


# --- the budgets, predicted from ADR-0046 ------------------------------------------------------


def written_form(case: reference.Case) -> Form:
    """ADR-0045, "Made exact": one step an instant unless the case is order-dependent."""
    if any(len(set(instant)) > 1 for instant in case.form):
        return case.form
    return tuple((name,) for instant in case.form for name in instant)


def reachable_pairs(model: reference.Model, form: Form) -> int:
    """By definition: every (point, state) that a beginning of an admissible order reaches."""
    pairs = set()
    for order in reference.admissible_orders(form):
        for length in range(len(order) + 1):
            state = model.state_after(order[:length])
            if state is None:
                break
            instant, read = 0, length
            while instant < len(form) and read >= len(form[instant]):
                read -= len(form[instant])
                instant += 1
            start = length - read
            pairs.add((instant, tuple(sorted(order[start:length])), state))
    return len(pairs)


def size_of(model: reference.Model, form: Form) -> int:
    """Points times states: for each instant its multisets but the empty one, and one more."""
    points = 1 + sum(prod(n + 1 for n in Counter(instant).values()) - 1 for instant in form)
    return points * model.states


@dataclass(frozen=True)
class Predicted:
    verdict: str
    reason: str | None = None
    limit_scope: str | None = None
    may_be_incomplete: bool | None = None
    pairs: int | None = None
    cost: int | None = None
    moves: reference.Alignment | None = None
    not_listed: str | None = None


def predict(
    model: reference.Model, cases: Counter[Form], budgets: engine.Budgets
) -> tuple[dict[Form, Predicted], int, int]:
    """The outcome of every form by the two tables of ADR-0046, and what each budget used."""
    budget_order = sorted(cases, key=lambda form: (-cases[form], form))
    found: dict[Form, Predicted] = {}
    left, stopped = budgets.check_per_result, False
    for form in budget_order:
        true = reference.check_form(model, form)
        decided = Predicted(true.verdict, true.reason, None, true.may_be_incomplete)
        if len(reference.admissible_orders(form)) == 1:
            found[form] = decided
            continue
        pairs = reachable_pairs(model, form)
        if not stopped and pairs <= budgets.check_per_form and pairs <= left:
            found[form] = replace(decided, pairs=pairs)
            left -= pairs
        elif not stopped and pairs > budgets.check_per_form and budgets.check_per_form <= left:
            found[form] = Predicted("undetermined", "limit", "form")
            left -= budgets.check_per_form
        else:
            found[form] = Predicted("undetermined", "limit", "result")
            stopped = True
    remaining = budgets.alignment_per_result
    for form in budget_order:
        if found[form].verdict != "deviating":
            continue
        size = size_of(model, form)
        if size <= budgets.alignment_per_form and size <= remaining:
            cost, moves = reference.align(model, form)
            found[form] = replace(found[form], cost=cost, moves=moves)
            remaining -= size
        else:
            scope = "form" if size > budgets.alignment_per_form else "result"
            found[form] = replace(found[form], not_listed=scope)
    return found, budgets.check_per_result - left, budgets.alignment_per_result - remaining


def budget_differences(
    result: engine.Result,
    model: reference.Model,
    cases: list[reference.Case],
    budgets: engine.Budgets,
) -> list[str]:
    stepped = [case for case in cases if case.instants]
    expected, pairs_used, size_used = predict(model, Counter(map(written_form, stepped)), budgets)
    names = names_of(result)
    got: dict[Form, Predicted] = {}
    counted: dict[Form, int] = {}
    for row in result.forms.iter_rows(named=True):
        form = form_of(row, names)
        counted[form] = row["cases"]
        got[form] = Predicted(
            row["verdict"],
            row["reason"],
            row["limit_scope"],
            row["may_be_incomplete"],
            row["pairs"],
            row["cost"],
            moves_of(row, names),
            row["not_listed"],
        )
    found = [f"{f}: {got.get(f)} for {expected[f]}" for f in expected if got.get(f) != expected[f]]
    if counted != Counter(map(written_form, stepped)):
        found.append("forms and their cases")
    if result.totals.check_pairs_used != pairs_used:
        found.append("check_pairs_used")
    if result.totals.alignment_size_used != size_used:
        found.append("alignment_size_used")
    listed = {case.case_id for case in stepped if expected[written_form(case)].moves is not None}
    with_rows = set(result.deviations.get_column("case_id").to_list())
    if with_rows != listed:
        found.append("cases with deviation rows")
    return found


def small_budgets(source: random.Random) -> engine.Budgets:
    pairs = source.choice((1, 2, 4, 6, 10))
    size = source.choice((4, 12, 24, 40, 100))
    return engine.Budgets(
        pairs,
        source.choice((pairs, 2 * pairs, 3 * pairs, 1_000)),
        size,
        source.choice((size, 2 * size, 150, 100_000)),
    )


def test_a_limit_gives_neither_a_verdict_nor_an_explanation(
    samples: tuple[Sample, ...],
) -> None:
    """At small budgets every form has the outcome that ADR-0046 gives it: stopped by a limit it
    is undetermined with the scope, without cost and move; left unlisted it keeps its verdict and
    mark, without cost and move; every other answer is that of unlimited budgets."""
    source = random.Random(SEED + 1)  # noqa: S311 - repeatable, not a secret
    seen: Counter[tuple[str, str]] = Counter()
    for sample in samples:
        budgets = small_budgets(source)
        result = run_engine(sample.events, sample.model, budgets)
        assert_exclusive_verdicts(result)
        differences = budget_differences(result, sample.listed, sample.cases, budgets)
        assert differences == [], (sample.block, sample.events, budgets)
        for row in result.forms.iter_rows(named=True):
            if row["reason"] == "limit":
                seen["check", row["limit_scope"]] += 1
                assert (row["cost"], row["move_kinds"], row["not_listed"]) == (None, None, None)
            if row["not_listed"] is not None:
                seen["alignment", row["not_listed"]] += 1
                assert (row["cost"], row["move_kinds"]) == (None, None)
                assert row["verdict"] == "deviating"
    for stopped in product(("check", "alignment"), ("form", "result")):
        assert seen[stopped] >= 20, stopped


# --- the fixtures ------------------------------------------------------------------------------

EXPECTED: dict[str, dict[str, Any]] = {
    path.parent.name: json.loads(path.read_text(encoding="utf-8"))
    for path in sorted(FIXTURES.glob("*/expected.json"))
}
DOCUMENTS = [name for name in EXPECTED if "runs" not in EXPECTED[name]]
LOGS = [name for name in EXPECTED if "runs" in EXPECTED[name]]


def document_differences(name: str, expected: dict[str, Any]) -> list[str]:
    """The engine's answer to a document against the fixture's, and for an accepted one against
    the reference's states and shortest run."""
    body = (FIXTURES / name / "model.json").read_bytes()
    try:
        model = engine.read_document(body, engine.ModelLimits(**expected["limits"]))
    except engine.ModelRefused as refused:
        if "refused" not in expected:
            return ["refused"]
        return [m for m, value in expected["refused"].items() if getattr(refused, m) != value]
    if "refused" in expected:
        return ["accepted"]
    columns = dict(expected["model"])
    got = {
        "name": model.name,
        "document": model.canonical.decode("utf-8"),
        "blocks": model.blocks,
        "activities": model.activities,
        "states": model.states,
        "shortest_run": model.shortest_run,
    }
    listed = reference.Model(body)
    found = [member for member, value in got.items() if columns[member] != value]
    if (model.states, model.shortest_run) != (listed.states, listed.shortest_run):
        found.append("reference")
    return found


@pytest.mark.parametrize("name", DOCUMENTS)
def test_every_document_fixture(name: str) -> None:
    assert document_differences(name, EXPECTED[name]) == []


def budgets_of(run: dict[str, Any]) -> engine.Budgets:
    pairs, size = run["budgets"]["check"], run["budgets"]["alignment"]
    return engine.Budgets(
        pairs["per_form"], pairs["per_result"], size["per_form"], size["per_result"]
    )


def expected_forms(name: str, at: int) -> dict[int, dict[str, Any]]:
    """The forms of a run: those of the first run with what the run changes."""
    runs = EXPECTED[name]["runs"]
    forms = {row["number"]: dict(row) for row in runs[at].get("forms", runs[0]["forms"])}
    for changed in runs[at].get("forms_that_differ", []):
        forms[changed["number"]].update(changed)
    return forms


FORM_MEMBERS = ("verdict", "reason", "limit_scope", "may_be_incomplete", "pairs", "not_listed")


def fixture_differences(
    result: engine.Result, run: dict[str, Any], forms: dict[int, Any]
) -> list[str]:
    totals = asdict(result.totals)
    found = [member for member, value in run["result"].items() if totals[member] != value]
    got = form_rows(result)
    if sorted(got) != sorted(forms):
        return [*found, "forms"]
    for number, expected in forms.items():
        row = got[number]
        found += [f"form {number} {m}" for m in FORM_MEMBERS if row[m] != expected[m]]
        if row["cost"] != expected["cost"]:
            found.append(f"form {number} cost")
        moves = None if expected["cost"] is None else expected["move_kinds"]
        if row["move_kinds"] != moves:
            found.append(f"form {number} moves")
        activities = None if expected["cost"] is None else expected["move_activities"]
        if row["move_activities"] != activities:
            found.append(f"form {number} move activities")
    # The tables that a run writes out whole; a later run of a budget fixture does not.
    for table in ("activities", "cases", "deviations"):
        if table in run and rows_of(getattr(result, table)) != rows_of(run[table]):
            found.append(table)
    if "deviation_cases" in run:
        with_rows = sorted(set(result.deviations.get_column("case_id").to_list()))
        if with_rows != sorted(run["deviation_cases"]):
            found.append("deviation_cases")
    return found


def rows_of(table: pl.DataFrame | list[dict[str, Any]]) -> list[list[tuple[str, Any]]]:
    """The rows of a table in an order that neither side chose."""
    rows = table if isinstance(table, list) else table.to_dicts()
    return sorted((sorted(row.items()) for row in rows), key=repr)


RUNS = [(name, at) for name in LOGS for at in range(len(EXPECTED[name]["runs"]))]
LIMIT_EFFECTS = (
    "undetermined_limit_form",
    "undetermined_limit_result",
    "not_listed_form",
    "not_listed_result",
)


def test_all_fixtures_are_compared() -> None:
    assert (len(DOCUMENTS), len(LOGS)) == (77, 15)
    assert any(any(EXPECTED[n]["runs"][at]["result"][m] for m in LIMIT_EFFECTS) for n, at in RUNS)


@pytest.mark.parametrize(("name", "at"), RUNS, ids=[f"{n}-{at}" for n, at in RUNS])
def test_every_log_fixture_against_its_values_and_the_reference(name: str, at: int) -> None:
    run = EXPECTED[name]["runs"][at]
    folder = FIXTURES / name
    model, listed = both_models((folder / "model.json").read_bytes())
    events = events_of(folder / run["events_file"])
    budgets = budgets_of(run)
    result = run_engine(events, model, budgets)
    cases = reference.read_log(folder / run["events_file"])

    assert fixture_differences(result, run, expected_forms(name, at)) == []
    assert budget_differences(result, listed, cases, budgets) == []
    if not any(run["result"][member] for member in LIMIT_EFFECTS):
        unlimited = reference_view(reference.check_log(listed, cases))
        assert view_differences(engine_view(result), unlimited) == []


def test_the_fixture_written_in_another_order() -> None:
    """The second log of one fixture: the same result, other records."""
    name = "same-instant-rewritten"
    second = EXPECTED[name]["rewritten"]
    first = EXPECTED[name]["runs"][0]
    run = {**first, "deviations": second["deviations"]}
    model, listed = both_models((FIXTURES / name / "model.json").read_bytes())
    path = FIXTURES / name / second["events_file"]
    result = run_engine(events_of(path), model, budgets_of(run))

    assert fixture_differences(result, run, expected_forms(name, 0)) == []
    expected = reference_view(reference.check_log(listed, reference.read_log(path)))
    assert view_differences(engine_view(result), expected) == []


# --- the scenario models and the datasets -------------------------------------------------------

SCENARIOS = ("itsm", "o2c", "onboarding")
CLEAN = {"itsm": "itsm-small", "o2c": "o2c-small", "onboarding": "onboarding-small"}
COUNTS = {"itsm": (9, 5), "o2c": (8, 3), "onboarding": (21, 8)}  # ADR-0044, "States"
# conforming, undetermined for order, deviating (AC-2, G1 decision)
CLEAN_VERDICTS = {"itsm": (70, 30, 0), "o2c": (100, 0, 0), "onboarding": (100, 0, 0)}

Pairs = tuple[frozenset[str], frozenset[str], frozenset[tuple[str, str]]]


def scenario_models(scenario: str) -> tuple[engine.Model, reference.Model]:
    return both_models((SYNTHETIC / "reference-models" / f"{scenario}.json").read_bytes())


def generated(scenario: str) -> Pairs:
    """Starts, ends and pairs of the generating model, by activity, without the start event of
    "Pick goods": what led to it leads to what it led to."""
    declared = GENERATING_MODELS[scenario]
    transitions = set(declared.transitions)
    for node in [n for n in declared.activities if n[1] == "start"]:
        before = [a for a, b in transitions if b == node]
        after = [b for a, b in transitions if a == node]
        transitions = {pair for pair in transitions if node not in pair}
        transitions |= set(product(before, after))
    return (
        frozenset(name for name, _ in declared.starts),
        frozenset(name for name, _ in declared.ends),
        frozenset((a[0], b[0]) for a, b in transitions),
    )


def of_listed_runs(model: reference.Model) -> Pairs:
    runs = model.runs(model.leaves + 3)
    return (
        frozenset(run[0] for run in runs),
        frozenset(run[-1] for run in runs),
        frozenset(pair for run in runs for pair in pairwise(run)),
    )


def of_machine(model: engine.Model) -> Pairs:
    """Over all runs, without a bound: every state is reached and can reach an end."""
    machine = model.machine()
    moves: list[tuple[int, str, int]] = []
    reached = [machine.start]
    for state in reached:  # grows while it is walked
        for name, target in machine.allowed(state).items():
            moves.append((state, name, target))
            if target not in reached:
                reached.append(target)
    return (
        frozenset(name for state, name, _ in moves if state == machine.start),
        frozenset(name for _, name, target in moves if machine.may_end(target)),
        frozenset(
            (first, second) for _, first, target in moves for second in machine.allowed(target)
        ),
    )


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_the_scenario_models_have_the_counts_and_pairs_of_the_record(scenario: str) -> None:
    model, listed = scenario_models(scenario)
    assert (model.states, model.shortest_run) == COUNTS[scenario]
    assert (listed.states, listed.shortest_run) == COUNTS[scenario]
    assert of_machine(model) == generated(scenario)
    assert of_listed_runs(listed) == generated(scenario)


@dataclass(frozen=True)
class Dataset:
    events: list[Event]
    cases: list[reference.Case]
    listed: reference.Model
    result: engine.Result


@cache
def dataset(scenario: str, folder: str) -> Dataset:
    model, listed = scenario_models(scenario)
    path = SYNTHETIC / folder / "events.csv"
    events = events_of(path)
    return Dataset(events, reference.read_log(path), listed, run_engine(events, model))


@pytest.mark.parametrize("noisy", [False, True], ids=["clean", "noisy"])
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_the_datasets_get_the_answers_of_the_reference(scenario: str, noisy: bool) -> None:
    data = dataset(scenario, f"{scenario}-noisy" if noisy else CLEAN[scenario])
    assert_exclusive_verdicts(data.result)
    got = reference.check_log(data.listed, data.cases)
    assert view_differences(engine_view(data.result), reference_view(got)) == []
    assert activity_differences(data.result, got, data.cases, set(data.listed.activities)) == []
    assert budget_differences(data.result, data.listed, data.cases, DEFAULT) == []


def clean_counts(result: engine.Result) -> tuple[int, int, int]:
    totals = result.totals
    return totals.conforming, totals.undetermined_order, totals.deviating


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_the_clean_logs(scenario: str) -> None:
    result = dataset(scenario, CLEAN[scenario]).result
    assert clean_counts(result) == CLEAN_VERDICTS[scenario]
    totals = result.totals
    assert totals.cases == 100
    assert totals.undetermined_limit_form + totals.undetermined_limit_result == 0


# --- the hand verdicts of the noisy logs (AC-1) ------------------------------------------------


def truth_of(scenario: str) -> dict[str, tuple[str, str | None, bool | None]]:
    text = (SYNTHETIC / f"{scenario}-noisy" / "conformance-truth.json").read_text(encoding="utf-8")
    truth = json.loads(text)
    assert truth["model"] == f"{scenario}.json"
    rows = truth["cases"]
    answers = {r["case_id"]: (r["verdict"], r["reason"], r["may_be_incomplete"]) for r in rows}
    assert len(answers) == len(rows)
    return answers


def changes_of(scenario: str) -> Counter[str]:
    text = (SYNTHETIC / f"{scenario}-noisy" / "change-labels.json").read_text(encoding="utf-8")
    return Counter(change["case_id"] for change in json.loads(text)["changes"])


def shared_instants(cases: list[reference.Case]) -> set[str]:
    return {c.case_id for c in cases if any(len(set(instant)) > 1 for instant in c.form)}


def engine_verdicts(result: engine.Result) -> dict[str, tuple[str, str | None, bool | None]]:
    return {
        row["case_id"]: (row["verdict"], row["reason"], row["may_be_incomplete"])
        for row in result.cases.iter_rows(named=True)
    }


def truth_differences(
    got: dict[str, tuple[str, str | None, bool | None]],
    truth: dict[str, tuple[str, str | None, bool | None]],
) -> list[str]:
    """Set against set: a case without a hand verdict is conforming."""
    conforming = ("conforming", None, None)
    return sorted(
        case
        for case in got.keys() | truth.keys()
        if got.get(case, "absent") != truth.get(case, conforming)
    )


def without_verdict(
    truth: dict[str, tuple[str, str | None, bool | None]],
    changed: Counter[str],
    cases: list[reference.Case],
) -> set[str]:
    """Cases with a label or a shared instant that have no hand verdict."""
    return (set(changed) | shared_instants(cases)) - set(truth)


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_the_noisy_logs_get_the_hand_verdicts(scenario: str) -> None:
    data = dataset(scenario, f"{scenario}-noisy")
    truth, changed = truth_of(scenario), changes_of(scenario)
    assert truth_differences(engine_verdicts(data.result), truth) == []
    assert without_verdict(truth, changed, data.cases) == set()
    totals = data.result.totals
    assert totals.cases == 100
    assert totals.cases_without_steps == 0
    assert totals.undetermined_limit_form + totals.undetermined_limit_result == 0
    assert totals.not_listed_form + totals.not_listed_result == 0


EVERY_CLASS = frozenset(
    {
        "changed, cannot be completed",
        "changed, may be incomplete",
        "changed, conforming",
        "changed, undetermined",
        "unchanged, undetermined",
        "changed twice",
        "deviating with same-instant steps",
    }
)
# Without two activities at one instant there is nothing that an order could decide.
NEEDS_A_SHARED_INSTANT = frozenset(
    {"changed, undetermined", "unchanged, undetermined", "deviating with same-instant steps"}
)


def classes_of(
    verdicts: dict[str, tuple[str, str | None, bool | None]],
    changed: Counter[str],
    shared: set[str],
) -> set[str]:
    """The classes of the plan's section 5 that occur."""
    found = set()
    for case, (verdict, _, mark) in verdicts.items():
        kind = "changed" if case in changed else "unchanged"
        if verdict == "deviating":
            if case in changed:
                found.add(f"changed, {'may be incomplete' if mark else 'cannot be completed'}")
            if case in shared:
                found.add("deviating with same-instant steps")
        elif verdict == "undetermined" or case in changed:
            found.add(f"{kind}, {verdict}")
        if changed[case] > 1:
            found.add("changed twice")
    return found


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_every_class_occurs_where_it_can(scenario: str) -> None:
    data = dataset(scenario, f"{scenario}-noisy")
    shared = shared_instants(data.cases)
    found = classes_of(engine_verdicts(data.result), changes_of(scenario), shared)
    # Only the ITSM code writes two events in one second (monitoring), so only there.
    assert bool(shared) == bool(shared_instants(dataset(scenario, CLEAN[scenario]).cases))
    assert bool(shared) == (scenario == "itsm")
    assert found == (EVERY_CLASS if shared else EVERY_CLASS - NEEDS_A_SHARED_INSTANT)


# --- reconciliation with the variants engine ---------------------------------------------------


def variant_forms(events: list[Event]) -> dict[str, Form | None]:
    grouping = group_variants(frame(events, shuffle=2))
    names = names_of_grouping(grouping.activities)
    variants = {row["number"]: row for row in grouping.variants.iter_rows(named=True)}
    return {
        row["case_id"]: None
        if row["variant_number"] is None
        else tuple(
            tuple(names[number] for number in instant)
            for instant in case_form(row, variants[row["variant_number"]])
        )
        for row in grouping.cases.iter_rows(named=True)
    }


def names_of_grouping(activities: pl.DataFrame) -> dict[int, str]:
    return {row["number"]: row["activity"] for row in activities.iter_rows(named=True)}


def form_differences(result: engine.Result, events: list[Event]) -> list[str]:
    names, forms = names_of(result), form_rows(result)
    mine = {
        row["case_id"]: None
        if row["form_number"] is None
        else form_of(forms[row["form_number"]], names)
        for row in result.cases.iter_rows(named=True)
    }
    theirs = variant_forms(events)
    found = sorted(
        case for case in mine.keys() | theirs.keys() if mine.get(case, 0) != theirs.get(case, 0)
    )
    if result.totals.forms != len({form for form in theirs.values() if form is not None}):
        found.append("number of forms")
    return found


def test_the_forms_are_those_of_the_variants_engine(samples: tuple[Sample, ...]) -> None:
    for sample in samples:
        assert form_differences(sample.result, sample.events) == [], sample.events


@pytest.mark.parametrize("noisy", [False, True], ids=["clean", "noisy"])
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_the_forms_of_the_datasets_are_those_of_the_variants_engine(
    scenario: str, noisy: bool
) -> None:
    data = dataset(scenario, f"{scenario}-noisy" if noisy else CLEAN[scenario])
    assert form_differences(data.result, data.events) == []


# --- each comparison can fail ------------------------------------------------------------------


def one_with(
    samples: tuple[Sample, ...], wanted: Callable[[reference.FormResult], bool]
) -> tuple[Sample, str]:
    return next(
        (sample, case)
        for sample in samples
        for case, answer in sample.expected.cases.items()
        if answer is not None and wanted(answer)
    )


CHANGES: dict[str, Callable[[tuple[Any, ...]], tuple[Any, ...]]] = {
    "verdict": lambda a: ("conforming", *a[1:]),
    "reason": lambda a: (a[0], "limit", *a[2:]),
    "mark": lambda a: (*a[:2], not a[2], *a[3:]),
    "cost": lambda a: (*a[:3], a[3] + 1, a[4]),
    "alignment": lambda a: (*a[:4], a[4][::-1]),
}


@pytest.mark.parametrize("member", CHANGES)
def test_a_changed_answer_of_a_case_is_found(samples: tuple[Sample, ...], member: str) -> None:
    def fits(answer: reference.FormResult) -> bool:
        return answer.alignment is not None and answer.alignment != answer.alignment[::-1]

    sample, case = one_with(samples, fits)
    expected = reference_view(sample.expected)
    answer = expected.cases[case]
    assert answer is not None
    changed = replace(expected, cases={**expected.cases, case: CHANGES[member](answer)})
    assert view_differences(engine_view(sample.result), changed) == [f"case {case}"]


def test_a_changed_deviation_or_figure_is_found(samples: tuple[Sample, ...]) -> None:
    sample, _ = one_with(samples, lambda answer: answer.verdict == "deviating")
    got, expected = engine_view(sample.result), reference_view(sample.expected)
    first = expected.deviations[0]
    moved = replace(expected, deviations=[(*first[:4], 999, *first[5:]), *expected.deviations[1:]])
    assert view_differences(got, moved) == ["deviations"]
    figures = {**expected.figures, "alignment_worst": expected.figures["alignment_worst"] + 1}
    assert view_differences(got, replace(expected, figures=figures)) == ["alignment_worst"]


def test_a_changed_log_is_found(samples: tuple[Sample, ...], tmp_path: Path) -> None:
    """One input changed: the reference reads the log without one of its steps."""
    sample, case = one_with(samples, lambda answer: answer.verdict == "conforming")
    at = max(i for i, e in enumerate(sample.events) if e[0] == case and e[2] != "start")
    write_csv(tmp_path / "log.csv", sample.events[:at] + sample.events[at + 1 :])
    without = reference.check_log(sample.listed, reference.read_log(tmp_path / "log.csv"))
    assert f"case {case}" in view_differences(engine_view(sample.result), reference_view(without))


def test_a_budget_one_pair_or_one_point_off_is_found() -> None:
    """The fixture's budgets are exactly enough; the prediction for one less must differ from the
    engine's result at the exact values."""
    folder = FIXTURES / "budget-parallel"
    model, listed = both_models((folder / "model.json").read_bytes())
    events, cases = events_of(folder / "events.csv"), reference.read_log(folder / "events.csv")
    for exact, less in (
        (engine.Budgets(8, 21, 40, 160), engine.Budgets(8, 20, 40, 160)),
        (engine.Budgets(8, 21, 40, 160), engine.Budgets(7, 21, 40, 160)),
        (engine.Budgets(8, 21, 40, 160), engine.Budgets(8, 21, 39, 160)),
        (engine.Budgets(8, 21, 40, 160), engine.Budgets(8, 21, 40, 159)),
    ):
        result = run_engine(events, model, exact)
        assert budget_differences(result, listed, cases, exact) == []
        assert budget_differences(result, listed, cases, less) != []


def test_a_changed_fixture_value_is_found() -> None:
    name = "choice-after-a"
    run = EXPECTED[name]["runs"][0]
    model = engine.read_document((FIXTURES / name / "model.json").read_bytes(), LIMITS)
    result = run_engine(events_of(FIXTURES / name / "events.csv"), model, budgets_of(run))
    forms = expected_forms(name, 0)
    assert fixture_differences(result, run, forms) == []
    for member, value in (("cost", 3), ("verdict", "conforming"), ("move_kinds", [0, 2, 1])):
        changed = copy.deepcopy(forms)
        changed[1][member] = value
        assert fixture_differences(result, run, changed) != [], member
    totals = {**run, "result": {**run["result"], "conforming": 3}}
    assert fixture_differences(result, totals, forms) == ["conforming"]
    for table in ("activities", "cases", "deviations"):
        assert fixture_differences(result, {**run, table: run[table][1:]}, forms) == [table]


@pytest.mark.parametrize(
    ("name", "part", "member", "value"),
    [
        ("accepted-states-at-limit", "model", "states", 5),
        ("accepted-states-at-limit", "model", "shortest_run", 1),
        ("refused-duplicate-member", "refused", "position", "/model"),
        ("refused-too-large", "refused", "rule", "not_json"),
    ],
)
def test_a_changed_document_value_is_found(name: str, part: str, member: str, value: Any) -> None:
    changed = copy.deepcopy(EXPECTED[name])
    changed[part][member] = value
    assert document_differences(name, changed) == [member]


def test_a_changed_count_of_a_clean_log_is_found() -> None:
    """One input changed: the clean ITSM log without the close of its first case."""
    data = dataset("itsm", CLEAN["itsm"])
    first = data.events[0][0]
    events = [e for e in data.events if (e[0], e[1]) != (first, "Close")]
    assert len(events) == len(data.events) - 1
    model, _ = scenario_models("itsm")
    assert clean_counts(run_engine(events, model)) != CLEAN_VERDICTS["itsm"]


def test_a_changed_activity_count_or_verdict_column_is_found(
    samples: tuple[Sample, ...],
) -> None:
    sample, _ = one_with(samples, lambda answer: answer.verdict == "deviating")
    fewer = replace(sample.expected, deviations=sample.expected.deviations[1:])
    names = set(sample.listed.activities)
    assert activity_differences(sample.result, fewer, sample.cases, names) != []
    # A result that calls every case conforming and keeps the reasons and marks.
    claimed = sample.result.cases.with_columns(
        pl.when(pl.col("verdict").is_not_null()).then(pl.lit("conforming")).alias("verdict")
    )
    with pytest.raises(AssertionError):
        assert_exclusive_verdicts(replace(sample.result, cases=claimed))


def test_a_change_that_the_written_order_check_must_see(samples: tuple[Sample, ...]) -> None:
    """Not another written order but another log: one instant of several steps pulled apart."""
    for sample in samples:
        for at, (case, name, lifecycle, moment) in enumerate(sample.events):
            beside = any(
                e[0] == case and e[3] == moment and e[1] != name and e[2] != "start"
                for e in sample.events
            )
            if beside and lifecycle != "start":
                later = (case, name, lifecycle, moment + timedelta(minutes=1))
                other = [*sample.events[:at], later, *sample.events[at + 1 :]]
                assert rewrite_differences(sample.result, run_engine(other, sample.model)) != []
                return
    pytest.fail("no instant of several activities")


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_a_missing_hand_verdict_or_class_is_found(scenario: str) -> None:
    data = dataset(scenario, f"{scenario}-noisy")
    truth, changed = truth_of(scenario), changes_of(scenario)
    case = next(c for c, a in truth.items() if a[0] == "conforming" and c in changed)
    fewer = {c: a for c, a in truth.items() if c != case}
    # Set against set alone takes it for conforming: the coverage check is what sees it.
    assert truth_differences(engine_verdicts(data.result), fewer) == []
    assert without_verdict(fewer, changed, data.cases) == {case}

    verdicts = engine_verdicts(data.result)
    shared = shared_instants(data.cases)
    marked = {c for c, a in verdicts.items() if a[0] == "deviating" and a[2]}
    remaining = {c: a for c, a in verdicts.items() if c not in marked}
    assert "changed, may be incomplete" not in classes_of(remaining, changed, shared)


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_a_changed_hand_verdict_is_found(scenario: str) -> None:
    got = engine_verdicts(dataset(scenario, f"{scenario}-noisy").result)
    truth = truth_of(scenario)
    case, (verdict, reason, mark) = next((c, a) for c, a in truth.items() if a[0] == "deviating")
    assert truth_differences(got, {**truth, case: (verdict, reason, not mark)}) == [case]
    assert truth_differences(got, {**truth, case: ("conforming", None, None)}) == [case]
    assert truth_differences(got, {c: a for c, a in truth.items() if c != case}) == [case]


def test_a_changed_model_or_log_is_found_by_the_scenario_and_form_checks() -> None:
    without_reassign = document_of(
        {"sequence": [activity(n) for n in ("Register incident", "Categorise", "Close")]}
    )
    model, listed = both_models(without_reassign)
    assert of_machine(model) != generated("itsm")
    assert of_listed_runs(listed) != generated("itsm")

    data = dataset("o2c", "o2c-small")
    case, name, lifecycle, moment = data.events[1]
    together = [data.events[0], (case, name, lifecycle, data.events[0][3]), *data.events[2:]]
    assert moment != data.events[0][3]
    assert form_differences(data.result, together) != []


# Wrong readings of ADR-0045: the random inputs have to separate each from the right one.


def some_order(model: reference.Model, form: Form) -> tuple[str, str | None]:
    """ "Every order" read as "some order"."""
    runs = model.runs(sum(map(len, form)))
    fits = any(order in runs for order in reference.admissible_orders(form))
    return ("conforming" if fits else "deviating"), None


def collation_like(name: str) -> bytes:
    """As a reader would sort it: without accents and case."""
    plain = unicodedata.normalize("NFKD", name)
    return "".join(c for c in plain if not unicodedata.combining(c)).casefold().encode()


def utf16_units(name: str) -> bytes:
    """As a language with UTF-16 text sorts it."""
    return name.encode("utf-16-be")


WRONG_READINGS: dict[str, tuple[str, Any]] = {
    "every order read as some order": ("verdict", some_order),
    "missing before extra": ("KINDS", ("synchronous", "missing", "extra")),
    "names compared as a collation does": ("_bytes", collation_like),
    "names compared by UTF-16 units": ("_bytes", utf16_units),
}


@pytest.mark.parametrize("reading", WRONG_READINGS)
def test_a_wrong_reading_would_be_found(
    samples: tuple[Sample, ...], monkeypatch: pytest.MonkeyPatch, reading: str
) -> None:
    attribute, wrong = WRONG_READINGS[reading]
    monkeypatch.setattr(reference, attribute, wrong)
    for sample in samples:
        answers = reference.check_log(sample.listed, sample.cases)
        if view_differences(engine_view(sample.result), reference_view(answers)):
            return
    pytest.fail(f"no random input separates: {reading}")


def test_a_mark_from_the_written_order_would_be_found(samples: tuple[Sample, ...]) -> None:
    for sample in samples:
        marks = {
            row["case_id"]: row["may_be_incomplete"]
            for row in sample.result.cases.iter_rows(named=True)
            if row["verdict"] == "deviating"
        }
        for case in sample.cases:
            if case.case_id not in marks:
                continue
            steps = sorted((record, name) for instant in case.instants for name, record in instant)
            times = [sample.events[record - 1][3] for record, _ in steps]
            assert times == sorted(times)  # the log writes its instants in time order
            written = [name for _, name in steps]
            if sample.listed.is_beginning(written) != marks[case.case_id]:
                return
    pytest.fail("no random input separates the mark of the written order")
