"""Two selections of one grouping, compared variant by variant (ADR-0041).

A variant is called one-sided only when the order that a log did not record cannot explain it:
at least one of its cases is order-compatible with no case of the other side. Cases with one
form have one answer, so forms are compared and not cases. Those that could match are found by
their steps, counting repetitions, never by trying all pairs.

The work is limited in compared steps, not in time, so the point at which the limit is reached
is the same everywhere. The counts of every row are complete without the check.

Cost: O(N log N) in the stored steps to find the candidates, and at most the limit to compare
them. The order of the rows as they were handed in never reaches the result.
"""

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import polars as pl

from pulse.modules.variants.engine.canonical import canonical_json, table_digest
from pulse.modules.variants.engine.filters import CaseFilter
from pulse.modules.variants.engine.order import Form, compatible, form_of

ALGORITHM = "variant-comparison"
# Bump on any change that can alter a result: it is part of every result's identity.
ALGORITHM_VERSION = "1.0.0"
SCHEMA_VERSION = 1
# The versions of ``variant-grouping`` that this code reads (ADR-0040).
GROUPING_VERSIONS = ("1.0.0",)

SELECTED = "selected"
BORDERLINE = "borderline"
WITHOUT_STEPS = "without_steps"
OUT = "out"
OUTCOMES = (SELECTED, BORDERLINE, WITHOUT_STEPS, OUT)

COMMON = "common"
ONLY_IN_A = "only_in_a"
ONLY_IN_B = "only_in_b"
UNDETERMINED = "undetermined"
NOT_CHECKED = "not_checked"
CHANGES = (COMMON, ONLY_IN_A, ONLY_IN_B, UNDETERMINED, NOT_CHECKED)

VARIANT_COLUMNS = ("number", "position", "steps")
CASE_COLUMNS = ("variant_number", "instants", "a", "b")

# The columns of ``variant_comparison_item`` in the order in which it is defined, without the
# comparison's ID.
ITEM_SCHEMA: dict[str, pl.DataType] = {
    "place": pl.Int32(),
    "variant_number": pl.Int32(),
    "change": pl.String(),
    "a_cases": pl.Int32(),
    "b_cases": pl.Int32(),
    "a_order_dependent": pl.Int32(),
    "b_order_dependent": pl.Int32(),
    "could_be": pl.Int32(),
    "unsure": pl.Boolean(),
}


@dataclass(frozen=True)
class SideTotals:
    """Every case of the grouping by its outcome, and the selected ones that depend on order."""

    selected: int
    borderline: int
    without_steps: int
    out: int
    order_dependent: int

    def canonical(self) -> dict[str, int]:
        return {
            "selected": self.selected,
            "borderline": self.borderline,
            "without_steps": self.without_steps,
            "out": self.out,
            "order_dependent": self.order_dependent,
        }


@dataclass(frozen=True)
class RowTotals:
    """How many variants, and their selected cases on each side."""

    variants: int
    a_cases: int
    b_cases: int

    def canonical(self) -> dict[str, int]:
        return {"variants": self.variants, "a_cases": self.a_cases, "b_cases": self.b_cases}


@dataclass(frozen=True)
class ComparisonTotals:
    a: SideTotals
    b: SideTotals
    both: int  # cases selected on both sides
    neither: int  # cases selected on neither side
    classes: dict[str, RowTotals]  # every one of CHANGES, also when it is empty
    common_unsure: RowTotals  # the part of ``common`` that may rest on order alone

    def canonical(self) -> dict[str, Any]:
        return {
            "a": self.a.canonical(),
            "b": self.b.canonical(),
            "both": self.both,
            "neither": self.neither,
            "classes": {change: total.canonical() for change, total in self.classes.items()},
            "common_unsure": self.common_unsure.canonical(),
        }


@dataclass(frozen=True, eq=False)
class Comparison:
    """One result. ``limit_reached`` says that a check was left out because of the limit."""

    totals: ComparisonTotals
    max_steps: int
    compared_steps: int
    limit_reached: bool
    items: pl.DataFrame  # ITEM_SCHEMA, by place


def compare(variants: pl.DataFrame, cases: pl.DataFrame, max_steps: int) -> Comparison:
    """The comparison of two filters over one grouping, whatever the order of its rows.

    ``variants`` has VARIANT_COLUMNS of every variant. ``cases`` has CASE_COLUMNS of every case
    of the grouping, also of those without a step; ``a`` and ``b`` are its outcomes.
    """
    _check_input(variants, cases, max_steps)
    variants, cases = _with_keys(variants, cases)
    # From here on a row is a kind of case: one variant, form and pair of outcomes.
    kinds = cases.group_by(CASE_COLUMNS).agg(pl.len().cast(pl.Int64).alias("cases"))
    a, b = _side_totals(kinds, "a"), _side_totals(kinds, "b")
    rows = _rows(kinds, variants)

    budget = _Budget(max_steps)
    decided = pl.DataFrame(
        list(_decisions(kinds, rows, variants, budget)),
        schema={"variant_number": pl.Int32, "change": pl.String, "could_be": pl.Int32},
        orient="row",
    )
    is_common = (pl.col("a_cases") > 0) & (pl.col("b_cases") > 0)
    # The difference in share, as a product: a / A against b / B without a division.
    difference = (pl.col("a_cases") * b.selected - pl.col("b_cases") * a.selected).abs()
    items = (
        rows.join(decided, on="variant_number", how="left")
        .with_columns(
            pl.when(is_common)
            .then(pl.lit(COMMON))
            .otherwise(pl.col("change"))
            .fill_null(
                pl.when(pl.col("b_cases") == 0).then(pl.lit(ONLY_IN_A)).otherwise(pl.lit(ONLY_IN_B))
            )
            .alias("change"),
            (is_common & ~_certainly_common()).alias("unsure"),
            difference.alias("difference"),
        )
        .sort(["difference", "position"], descending=[True, False])
        .with_row_index("place", offset=1)
        .select(pl.col(name).cast(dtype) for name, dtype in ITEM_SCHEMA.items())
    )
    totals = ComparisonTotals(
        a=a,
        b=b,
        both=_count(kinds, _is_selected("a") & _is_selected("b")),
        neither=_count(kinds, ~_is_selected("a") & ~_is_selected("b")),
        classes={
            change: _row_totals(items.filter(pl.col("change") == change)) for change in CHANGES
        },
        common_unsure=_row_totals(items.filter(pl.col("unsure"))),
    )
    return Comparison(totals, max_steps, budget.spent, budget.reached, items)


def _check_input(variants: pl.DataFrame, cases: pl.DataFrame, max_steps: int) -> None:
    missing = [name for name in VARIANT_COLUMNS if name not in variants.columns]
    missing += [name for name in CASE_COLUMNS if name not in cases.columns]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")
    if max_steps < 0:
        raise ValueError("the limit on compared steps is negative")
    for side in ("a", "b"):
        unknown = cases.filter(~pl.col(side).is_in(OUTCOMES).fill_null(value=False)).height
        if unknown:
            raise ValueError(f"{unknown} cases without a known outcome")


def _with_keys(variants: pl.DataFrame, cases: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Variant numbers in the type of the result: Polars joins no Int64 with an Int32."""
    number = ITEM_SCHEMA["variant_number"]
    return (
        variants.with_columns(pl.col("number").cast(number)),
        cases.with_columns(pl.col("variant_number").cast(number)),
    )


def _is_selected(side: str) -> pl.Expr:
    return pl.col(side) == SELECTED


def _could_belong(side: str) -> pl.Expr:
    """A selected case, or a borderline one: it could belong to the side."""
    return pl.col(side).is_in((SELECTED, BORDERLINE))


def _count(kinds: pl.DataFrame, condition: pl.Expr) -> int:
    return int(kinds.select(pl.col("cases").filter(condition).sum()).item() or 0)


def _side_totals(kinds: pl.DataFrame, side: str) -> SideTotals:
    return SideTotals(
        **{outcome: _count(kinds, pl.col(side) == outcome) for outcome in OUTCOMES},
        order_dependent=_count(kinds, _is_selected(side) & pl.col("instants").is_not_null()),
    )


def _rows(kinds: pl.DataFrame, variants: pl.DataFrame) -> pl.DataFrame:
    """The counts of each variant with a selected case on either side."""
    in_a, in_b = _is_selected("a"), _is_selected("b")
    dependent = pl.col("instants").is_not_null()
    counted = {
        "a_cases": in_a,
        "b_cases": in_b,
        "a_order_dependent": in_a & dependent,
        "b_order_dependent": in_b & dependent,
        "both_cases": in_a & in_b,
    }
    return (
        kinds.filter(in_a | in_b)
        .group_by("variant_number")
        .agg(pl.col("cases").filter(which).sum().alias(name) for name, which in counted.items())
        .join(
            variants.select(pl.col("number").alias("variant_number"), "position"),
            on="variant_number",
            how="inner",
        )
    )


def _certainly_common() -> pl.Expr:
    """For a variant on both sides: no other order of its cases leaves it on one side only.

    Either each side has a case in it whose sequence is certain, or both sides have the same
    cases in it, which then move together.
    """
    certain_a = pl.col("a_cases") > pl.col("a_order_dependent")
    certain_b = pl.col("b_cases") > pl.col("b_order_dependent")
    same = (pl.col("a_cases") == pl.col("both_cases")) & (pl.col("b_cases") == pl.col("both_cases"))
    return (certain_a & certain_b) | same


def _row_totals(items: pl.DataFrame) -> RowTotals:
    a, b = items.select(pl.col("a_cases", "b_cases").cast(pl.Int64).sum()).row(0)
    return RowTotals(variants=items.height, a_cases=int(a or 0), b_cases=int(b or 0))


# --- which one-sided variants an unrecorded order could explain ----------------------------


class _Budget:
    """The limit on compared steps. Once a check does not fit, no more checks are made."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.spent = 0
        self.reached = False

    def allows(self, steps: int) -> bool:
        if self.reached or self.spent + steps > self.limit:
            self.reached = True
            return False
        self.spent += steps
        return True


# The forms of one side with the same steps, ascending, each with the lowest variant number
# that holds a case of it.
type _Candidates = list[tuple[Form, int]]


def _decisions(
    kinds: pl.DataFrame, rows: pl.DataFrame, variants: pl.DataFrame, budget: _Budget
) -> Iterator[tuple[int, str, int | None]]:
    """The class of every one-sided variant with a candidate, in ranking position.

    The others need no check: nothing on the other side has their steps. All forms of a variant
    have the same steps, so they have the same candidates.
    """
    held = _held_forms(kinds, variants)
    waiting: list[tuple[int, int, int, str]] = []  # position, number, group of steps, side
    own: dict[int, list[Form]] = {}
    candidates: dict[tuple[str, int], _Candidates] = {}
    for side, other in (("a", "b"), ("b", "a")):
        there = held.filter(pl.col(f"held_{other}"))
        one_sided = (
            held.filter(pl.col(f"selected_{side}"))
            .join(rows.filter(pl.col(f"{other}_cases") == 0), on="variant_number", how="inner")
            .join(there.select("same_steps").unique(), on="same_steps", how="semi")
        )
        needed = there.join(one_sided, on="same_steps", how="semi")
        for same_steps, lowest in _lowest_variants(needed).items():
            candidates[side, same_steps] = sorted(lowest.items())
        for number, position, same_steps, steps, instants in one_sided.select(
            "variant_number", "position", "same_steps", "steps", "instants"
        ).iter_rows():
            if number not in own:
                own[number] = []
                waiting.append((position, number, same_steps, side))
            own[number].append(form_of(steps, instants))
    for _, number, same_steps, side in sorted(waiting):
        change, could_be = _decide(sorted(own[number]), candidates[side, same_steps], budget)
        if change is None:
            change = ONLY_IN_A if side == "a" else ONLY_IN_B
        yield number, change, could_be


def _held_forms(kinds: pl.DataFrame, variants: pl.DataFrame) -> pl.DataFrame:
    """Each variant and way of cutting it into instants, and which sides it occurs on.

    ``same_steps`` names the variants with the same steps, counting repetitions. It is a label
    inside one run and never reaches the result.
    """
    same_steps = (
        variants.group_by(pl.col("steps").list.sort().alias("sorted_steps"))
        .agg(pl.col("number").alias("variant_number"))
        .with_row_index("same_steps")
        .select("same_steps", "variant_number")
        .explode("variant_number")
    )
    return (
        kinds.filter(_could_belong("a") | _could_belong("b"))
        .group_by("variant_number", "instants")
        .agg(
            _is_selected("a").any().alias("selected_a"),
            _is_selected("b").any().alias("selected_b"),
            _could_belong("a").any().alias("held_a"),
            _could_belong("b").any().alias("held_b"),
        )
        .join(same_steps, on="variant_number", how="inner")
        .join(
            variants.select(pl.col("number").alias("variant_number"), "steps"),
            on="variant_number",
            how="inner",
        )
    )


def _lowest_variants(held: pl.DataFrame) -> dict[int, dict[Form, int]]:
    """The distinct forms for each label, and the lowest variant number that holds each."""
    lowest: dict[int, dict[Form, int]] = {}
    for same_steps, number, steps, instants in held.select(
        "same_steps", "variant_number", "steps", "instants"
    ).iter_rows():
        forms = lowest.setdefault(same_steps, {})
        form = form_of(steps, instants)
        forms[form] = min(number, forms.get(form, number))
    return lowest


def _decide(
    forms: list[Form], candidates: _Candidates, budget: _Budget
) -> tuple[str | None, int | None]:
    """The class of one variant and what it could be; no class if it exists on its side only."""
    could_be: int | None = None
    for form in forms:
        steps = sum(map(len, form))
        match: int | None = None
        for candidate, number in candidates:
            if not budget.allows(steps):
                return NOT_CHECKED, None
            if compatible(form, candidate):
                match = number
                break
        if match is None:
            return None, None
        if could_be is None:
            could_be = match
    return UNDETERMINED, could_be


# --- the canonical form --------------------------------------------------------------------


def canonical(
    comparison: Comparison, filter_a: CaseFilter, filter_b: CaseFilter, grouping_checksum: str
) -> dict[str, Any]:
    """Everything the checksum covers (ADR-0040): content only, with the items as a digest.

    The grouping's checksum stands in place of its ID.
    """
    return {
        "algorithm": ALGORITHM,
        "algorithm_version": ALGORITHM_VERSION,
        "schema_version": SCHEMA_VERSION,
        "grouping_checksum": grouping_checksum,
        "filter_a": filter_a.canonical(),
        "filter_b": filter_b.canonical(),
        "max_steps": comparison.max_steps,
        "compared_steps": comparison.compared_steps,
        "limit_reached": comparison.limit_reached,
        "totals": comparison.totals.canonical(),
        "tables": {"variant_comparison_item": table_digest(comparison.items, tuple(ITEM_SCHEMA))},
    }


def checksum(
    comparison: Comparison, filter_a: CaseFilter, filter_b: CaseFilter, grouping_checksum: str
) -> str:
    content = canonical(comparison, filter_a, filter_b, grouping_checksum)
    return hashlib.sha256(canonical_json(content)).hexdigest()


# --- what every comparison has to satisfy before it is stored ------------------------------


def violations(
    comparison: Comparison, variants: pl.DataFrame, cases: pl.DataFrame, case_count: int
) -> list[str]:
    """Every broken invariant of ADR-0040, counted again from the cases themselves.

    ``variants`` and ``cases`` are what was compared, and ``case_count`` is the grouping's own
    number of cases. The lines hold counts only, never a name or a case ID.

    No order is tried again here, so these checks cannot detect:

    - an undetermined variant whose cases no order explains, or a one-sided one that some order
      does explain, as long as the steps match and the totals agree;
    - a ``could_be`` that is not the first match, or not the lowest number that holds it;
    - a wrong number of compared steps within the limit, or a variant left unchecked too early;
    - outcomes that are not those of the two filters.
    """
    variants, cases = _with_keys(variants, cases)
    checks = [
        *_accounting(comparison, cases, case_count),
        *_item_checks(comparison, cases),
        *_order_checks(comparison, variants),
        *_class_checks(comparison),
        *_could_be_checks(comparison, variants, cases),
    ]
    return [problem for holds, problem in checks if not holds]


type _Check = tuple[bool, str]


def _failing(frame: pl.DataFrame, holds: pl.Expr) -> int:
    """The rows for which a condition is false or cannot be decided."""
    return frame.filter(~holds.fill_null(value=False)).height


def _accounting(comparison: Comparison, cases: pl.DataFrame, case_count: int) -> list[_Check]:
    totals, items = comparison.totals, comparison.items
    checks: list[_Check] = [
        (cases.height == case_count, f"{cases.height} of the {case_count} cases compared")
    ]
    for name, side in (("a", totals.a), ("b", totals.b)):
        selected = cases.filter(_is_selected(name))
        dependent = selected.filter(pl.col("instants").is_not_null()).height
        stated = (side.selected, side.borderline, side.without_steps, side.out)
        counted = tuple(cases.filter(pl.col(name) == outcome).height for outcome in OUTCOMES)
        in_rows, dependent_in_rows = items.select(
            pl.col(f"{name}_cases", f"{name}_order_dependent").cast(pl.Int64).sum()
        ).row(0)
        checks += [
            (
                sum(stated) == case_count,
                f"side {name}: outcomes of {sum(stated)} cases, the grouping has {case_count}",
            ),
            (stated == counted, f"side {name}: the outcomes differ from those of the cases"),
            (
                (in_rows or 0) == side.selected,
                f"side {name}: {in_rows} cases in the rows, {side.selected} selected",
            ),
            (
                (dependent_in_rows or 0) == side.order_dependent == dependent,
                f"side {name}: {dependent_in_rows} order-dependent cases in the rows, "
                f"{side.order_dependent} in total, {dependent} selected",
            ),
        ]
    both = cases.filter(_is_selected("a") & _is_selected("b")).height
    checks += [
        (totals.both == both, f"{totals.both} cases on both sides, {both} selected on both"),
        (
            totals.a.selected + totals.b.selected - totals.both + totals.neither == case_count,
            f"{totals.neither} cases on neither side do not complete the {case_count}",
        ),
    ]
    return checks


def _item_checks(comparison: Comparison, cases: pl.DataFrame) -> list[_Check]:
    """One row for every variant with a selected case, with its counts and its mark."""
    in_a, in_b = _is_selected("a"), _is_selected("b")
    dependent = pl.col("instants").is_not_null()
    counted = (
        cases.filter(in_a | in_b)
        .group_by("variant_number")
        .agg(
            in_a.sum().alias("in_a"),
            in_b.sum().alias("in_b"),
            (in_a & dependent).sum().alias("dependent_a"),
            (in_b & dependent).sum().alias("dependent_b"),
            (in_a & ~dependent).any().alias("certain_a"),
            (in_b & ~dependent).any().alias("certain_b"),
            (in_a != in_b).any().alias("moves"),
        )
    )
    items = comparison.items
    # A row without cases, and cases without a row, are null on one side: both fail.
    compared = items.join(counted, on="variant_number", how="full", coalesce=True)
    counts = _failing(
        compared,
        (pl.col("a_cases") == pl.col("in_a"))
        & (pl.col("b_cases") == pl.col("in_b"))
        & (pl.col("a_order_dependent") == pl.col("dependent_a"))
        & (pl.col("b_order_dependent") == pl.col("dependent_b")),
    )
    could_split = pl.col("moves") & ~(pl.col("certain_a") & pl.col("certain_b"))
    unsure = _failing(compared, pl.col("unsure") == ((pl.col("change") == COMMON) & could_split))
    repeated = items.height - items.get_column("variant_number").n_unique()
    return [
        (repeated == 0, f"{repeated} variants with more than one row"),
        (counts == 0, f"{counts} variants whose counts differ from their selected cases"),
        (unsure == 0, f"{unsure} variants wrongly marked as unsure or not unsure"),
    ]


def _order_checks(comparison: Comparison, variants: pl.DataFrame) -> list[_Check]:
    a, b = comparison.totals.a.selected, comparison.totals.b.selected
    items = comparison.items
    places = _failing(items, pl.col("place") == pl.int_range(1, pl.len() + 1))
    ordered = (
        items.join(
            variants.select(pl.col("number").alias("variant_number"), "position"),
            on="variant_number",
            how="left",
        )
        .sort("place")
        .select(
            (pl.col("a_cases").cast(pl.Int64) * b - pl.col("b_cases").cast(pl.Int64) * a)
            .abs()
            .alias("difference"),
            "position",
        )
    )
    difference, position = pl.col("difference"), pl.col("position")
    misplaced = _failing(
        ordered.with_columns(
            difference.shift(1).alias("difference_before"),
            position.shift(1).alias("position_before"),
        ).slice(1),
        (difference < pl.col("difference_before"))
        | ((difference == pl.col("difference_before")) & (position > pl.col("position_before"))),
    )
    return [
        (places == 0, f"{places} places are not complete and in order"),
        (misplaced == 0, f"{misplaced} rows out of the display order"),
    ]


def _class_checks(comparison: Comparison) -> list[_Check]:
    totals, items = comparison.totals, comparison.items
    change = pl.col("change")
    in_a, in_b = pl.col("a_cases") > 0, pl.col("b_cases") > 0
    contradicted = _failing(
        items,
        pl.when(change == COMMON)
        .then(in_a & in_b)
        .when(change == ONLY_IN_A)
        .then(in_a & ~in_b)
        .when(change == ONLY_IN_B)
        .then(in_b & ~in_a)
        .when(change.is_in((UNDETERMINED, NOT_CHECKED)))
        .then(in_a != in_b)
        .otherwise(pl.lit(value=False)),
    )
    classes = {name: _row_totals(items.filter(change == name)) for name in CHANGES}
    not_checked = classes[NOT_CHECKED].variants
    spent, limit = comparison.compared_steps, comparison.max_steps
    return [
        (contradicted == 0, f"{contradicted} variants whose class contradicts their cases"),
        (totals.classes == classes, "the totals of the classes differ from their rows"),
        (
            totals.common_unsure == _row_totals(items.filter(pl.col("unsure"))),
            "the totals of the unsure variants differ from their rows",
        ),
        (0 <= spent <= limit, f"{spent} compared steps with a limit of {limit}"),
        (
            comparison.limit_reached == (not_checked > 0),
            f"{not_checked} variants not checked contradict whether the limit was reached",
        ),
    ]


def _could_be_checks(
    comparison: Comparison, variants: pl.DataFrame, cases: pl.DataFrame
) -> list[_Check]:
    """Exactly an undetermined variant names one, which the other side holds and which has the
    same steps, counting repetitions."""
    items = comparison.items
    undetermined = pl.col("change") == UNDETERMINED
    misplaced = _failing(items, pl.col("could_be").is_not_null() == undetermined)
    absent = 0
    for side, other in (("a", "b"), ("b", "a")):
        held = cases.filter(_could_belong(other)).select(pl.col("variant_number").alias("could_be"))
        named = items.filter(undetermined & (pl.col(f"{side}_cases") > 0)).select("could_be")
        absent += named.join(held, on="could_be", how="anti").height
    ordered = pl.col("steps").list.sort()
    own = variants.select(pl.col("number").alias("variant_number"), ordered.alias("own_steps"))
    theirs = variants.select(pl.col("number").alias("could_be"), ordered.alias("its_steps"))
    differing = _failing(
        items.filter(undetermined)
        .join(own, on="variant_number", how="left")
        .join(theirs, on="could_be", how="left"),
        pl.col("own_steps") == pl.col("its_steps"),
    )
    return [
        (misplaced == 0, f"{misplaced} variants with a wrong or missing variant they could be"),
        (absent == 0, f"{absent} variants could be one that the other side does not hold"),
        (differing == 0, f"{differing} variants could be one that has other steps"),
    ]
