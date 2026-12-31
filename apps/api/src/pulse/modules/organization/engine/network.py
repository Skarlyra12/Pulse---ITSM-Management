"""The organisational analysis of an event log (ADR-0047).

Steps, places, the four classes of neighbouring pairs, handovers with their records, common
cases, steps and cases per resource, and returns. Every class and every return follows from the
rules of the record, read off the instants of a case: no order inside an instant is tried, and
none is taken from the source file. The source position decides one thing, which of several
steps of one resource at one instant a handover names.

These counts are recorded steps and cases. They are no measure of productivity, utilisation or
individual performance, and a return is by itself neither rework nor inefficiency.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

import polars as pl

from pulse.modules.organization.engine.canonical import SCHEMA_VERSION, sha256, table_digest
from pulse.modules.organization.engine.events import read_events, total

NETWORK_ALGORITHM = "organization"
# Bump on any change that can alter a result: it is part of every result's identity.
NETWORK_ALGORITHM_VERSION = "1.0.0"
# The names of the rules of ADR-0047, which are part of the identity as well.
NETWORK_CONFIG = {
    "missing_resource": "counted",
    "numbering": "first_appearance",
    "places": "recorded_in_every_order",
    "returns": "three_instants",
    "steps": "completed_activities",
}

# The four classes of neighbouring pairs.
HANDOVER = "handover"
SAME_RESOURCE = "same_resource"
RESOURCE_NOT_RECORDED = "resource_not_recorded"
ORDER_NOT_RECORDED = "order_not_recorded"
# The class of a case: ``ORDER_NOT_RECORDED`` as well, and these.
RETURNS = "returns"
NONE = "none"
NO_RESOURCE = "no_resource"

# The count columns of the four classes, as the tables name them.
CLASS_COLUMNS = {
    HANDOVER: "handovers",
    SAME_RESOURCE: "same_resource",
    RESOURCE_NOT_RECORDED: "resource_not_recorded",
    ORDER_NOT_RECORDED: "order_not_recorded",
}

# The pairs of resources summed over the cases, for each pair that a result may have (ADR-0050).
PAIRS_OVER_CASES = 100
# How many pairs of one case are formed at once, about: it bounds the memory of the count.
_FORMED_AT_ONCE = 1_000_000

# The result tables: the columns of ``organization_resource``, ``organization_pair``,
# ``organization_case`` and ``organization_handover`` in the order in which those are defined,
# without the result's ID.
RESOURCE_SCHEMA: dict[str, pl.DataType] = {
    "number": pl.Int32(),
    "name": pl.String(),
    "steps": pl.Int64(),
    "cases": pl.Int32(),
    "handovers_out": pl.Int64(),
    "handovers_in": pl.Int64(),
    "partners": pl.Int32(),
    "cases_returned_to": pl.Int32(),
    "cases_may_return_to": pl.Int32(),
}
PAIR_SCHEMA: dict[str, pl.DataType] = {
    "a": pl.Int32(),
    "b": pl.Int32(),
    "handovers_ab": pl.Int64(),
    "handovers_ba": pl.Int64(),
    "handovers": pl.Int64(),
    "cases": pl.Int32(),
}
NETWORK_CASE_SCHEMA: dict[str, pl.DataType] = {
    "case_id": pl.String(),
    "steps": pl.Int32(),
    "attributed_steps": pl.Int32(),
    "other_events": pl.Int32(),
    "resources": pl.List(pl.Int32()),
    "handovers": pl.Int32(),
    "same_resource": pl.Int32(),
    "resource_not_recorded": pl.Int32(),
    "order_not_recorded": pl.Int32(),
    "returns": pl.String(),
    "returned_to": pl.List(pl.Int32()),
    "may_return_to": pl.List(pl.Int32()),
}
HANDOVER_SCHEMA: dict[str, pl.DataType] = {
    "case_id": pl.String(),
    "place": pl.Int32(),
    "from_number": pl.Int32(),
    "to_number": pl.Int32(),
    "from_record": pl.Int32(),
    "to_record": pl.Int32(),
}


@dataclass(frozen=True)
class NetworkLimits:
    """What an analysis may hold (ADR-0050). Both limits refuse the whole of it."""

    max_resources: int
    max_pairs: int

    @property
    def max_pairs_over_cases(self) -> int:
        return PAIRS_OVER_CASES * self.max_pairs


class TooManyResources(Exception):  # noqa: N818 - the name of the plan's fixed interface
    """The log has more resources than an analysis may hold. Two numbers, and no name."""

    def __init__(self, count: int, limit: int) -> None:
        super().__init__(f"{count} resources, and the limit is {limit}")
        self.count = count
        self.limit = limit


class TooManyResourcePairs(Exception):  # noqa: N818 - the name of the plan's fixed interface
    """More pairs of resources with a common case than an analysis may hold, or more of them
    summed over the cases than may be formed (``over_cases``). Numbers, and no name.

    The sum is exact. The count of different pairs is the one at which the counting stopped.
    """

    def __init__(self, count: int, limit: int, *, over_cases: bool) -> None:
        where = "pairs of resources summed over the cases" if over_cases else "pairs of resources"
        super().__init__(f"at least {count} {where}, and the limit is {limit}")
        self.count = count
        self.limit = limit
        self.over_cases = over_cases


@dataclass(frozen=True)
class NetworkTotals:
    """Every count column of ``organization_result``, in the order in which they are defined."""

    events: int
    steps: int
    attributed_steps: int
    other_events: dict[str, int]  # events that are not steps, by lifecycle value
    cases: int
    cases_without_steps: int
    cases_with_other_events: int
    cases_without_resource: int
    cases_with_unattributed_step: int
    resources: int
    pairs: int
    handover_pairs: int
    handovers: int
    same_resource: int
    resource_not_recorded: int
    order_not_recorded: int
    cases_with_handover: int
    cases_with_same_resource: int
    cases_with_resource_not_recorded: int
    cases_with_order_not_recorded: int
    cases_returning: int
    cases_return_order_not_recorded: int
    cases_not_returning: int

    @property
    def handovers_at_least(self) -> int:
        """The handovers that every admissible order holds, at the least."""
        return self.handovers

    @property
    def handovers_at_most(self) -> int:
        """No admissible order holds more. A bound: an order need not reach it."""
        return self.handovers + self.order_not_recorded


@dataclass(frozen=True, eq=False)
class Network:
    """One analysis. Every table is in primary-key order."""

    totals: NetworkTotals
    resources: pl.DataFrame  # RESOURCE_SCHEMA
    pairs: pl.DataFrame  # PAIR_SCHEMA
    cases: pl.DataFrame  # NETWORK_CASE_SCHEMA
    handovers: pl.DataFrame  # HANDOVER_SCHEMA

    def canonical(self) -> dict[str, Any]:
        """Everything the checksum covers, with the tables as digests (ADR-0050)."""
        return {
            "algorithm": NETWORK_ALGORITHM,
            "algorithm_version": NETWORK_ALGORITHM_VERSION,
            "schema_version": SCHEMA_VERSION,
            "config": NETWORK_CONFIG,
            **asdict(self.totals),
            "tables": {
                "organization_resource": table_digest(self.resources),
                "organization_pair": table_digest(self.pairs),
                "organization_case": table_digest(self.cases),
                "organization_handover": table_digest(self.handovers),
            },
        }

    def checksum(self) -> str:
        return sha256(self.canonical())


def analyse(events: pl.DataFrame, limits: NetworkLimits, progress: Callable[[], None]) -> Network:
    """The analysis of an event log, whatever the order of its rows.

    ``events`` has the columns case_id, activity, lifecycle (or null), timestamp,
    source_sequence and resource (or null). Raises ``TooManyResources`` before anything is
    computed per resource, and ``TooManyResourcePairs`` before a row of any table is built.
    """
    read = read_events(events, ("resource",), progress)
    del events
    event_count = read.height
    others = read.filter(~pl.col("is_step")).group_by("lifecycle").agg(pl.len()).sort("lifecycle")
    observed = (
        read.group_by("case_id")
        .agg((~pl.col("is_step")).sum().alias("other_events"))
        .sort("case_id")  # Polars sorts text in UTF-8 byte order
        .with_row_index("case")
    )
    steps = (
        read.filter(pl.col("is_step"))
        .select("case_id", "ts", "record", "resource")
        .join(observed.select("case_id", "case"), on="case_id", how="inner")
        .drop("case_id")
    )
    del read
    progress()

    names = _numbered(steps, limits)
    steps = steps.join(names, left_on="resource", right_on="name", how="left").drop("resource")
    members = _members(steps)
    progress()
    common = _common_cases(members, limits, progress)

    instants = _instants(steps)
    del steps
    progress()
    handovers = _handovers(instants, observed)
    cases = _cases(observed, instants, members)
    progress()
    pairs = _pairs(common, handovers)
    resources = _resources(names, members, pairs, handovers)
    progress()
    totals = _totals(
        event_count,
        {str(value): int(count) for value, count in others.iter_rows()},
        cases,
        resources,
        pairs,
    )
    return Network(totals, resources, pairs, cases, handovers)


# --- resources and their cases ---------------------------------------------------------------


def _numbered(steps: pl.DataFrame, limits: NetworkLimits) -> pl.DataFrame:
    """The resources of the steps, numbered from 1 by first appearance: by case, then by time,
    and by name in UTF-8 byte order where both are the same."""
    attributed = steps.filter(pl.col("resource").is_not_null())
    count = attributed.get_column("resource").n_unique()
    if count > limits.max_resources:
        raise TooManyResources(count, limits.max_resources)
    return (
        attributed.group_by(pl.col("resource").alias("name"))
        .agg(
            pl.col("case").min().alias("first_case"),
            pl.col("ts").filter(pl.col("case") == pl.col("case").min()).min().alias("first_ts"),
        )
        .sort("first_case", "first_ts", "name")
        .with_row_index("number", offset=1)
        .select("name", pl.col("number").cast(pl.Int32))
    )


def _members(steps: pl.DataFrame) -> pl.DataFrame:
    """One row per case and resource with a step in it: ``steps``, and whether the case
    ``returns`` to the resource or ``may_return`` to it.

    A case returns to R when a step of another resource lies strictly between the first and the
    last instant of R. It may return when that is not so, R has two steps, and a step of
    another resource lies between those instants or at one of them. Such steps are counted:
    all attributed steps of the stretch, less those of R.
    """
    attributed = steps.filter(pl.col("number").is_not_null()).select("case", "ts", "number")
    along = (
        attributed.group_by("case", "ts")
        .agg(pl.len().cast(pl.Int64).alias("here"))
        .sort("case", "ts")
        .with_columns(pl.col("here").cum_sum().over("case").alias("through"))
        .select("case", "ts", "through", (pl.col("through") - pl.col("here")).alias("before"))
    )
    ts = pl.col("ts")
    between = pl.col("before_last") - pl.col("through_first")
    own_between = pl.col("steps") - pl.col("at_first") - pl.col("at_last")
    around = pl.col("through_last") - pl.col("before_first")
    beside = (pl.col("steps") >= 2) & (around - pl.col("steps") > 0)
    return (
        attributed.join(along, on=["case", "ts"], how="inner")
        .group_by("case", "number")
        .agg(
            pl.len().cast(pl.Int64).alias("steps"),
            (ts.min() < ts.max()).alias("apart"),
            (ts == ts.min()).sum().cast(pl.Int64).alias("at_first"),
            (ts == ts.max()).sum().cast(pl.Int64).alias("at_last"),
            # Both counts grow with time, so the least belongs to the first instant.
            pl.col("before").min().alias("before_first"),
            pl.col("through").min().alias("through_first"),
            pl.col("before").max().alias("before_last"),
            pl.col("through").max().alias("through_last"),
        )
        .with_columns((pl.col("apart") & (between - own_between > 0)).alias("returns"))
        .with_columns((~pl.col("returns") & beside).alias("may_return"))
        .select("case", "number", "steps", "returns", "may_return")
        .sort("case", "number")
    )


def _common_cases(
    members: pl.DataFrame, limits: NetworkLimits, progress: Callable[[], None]
) -> pl.DataFrame:
    """Every pair of resources with a common case, ``a`` the smaller number, and its cases.

    The pairs summed over the cases follow from the number of resources of each case, so that
    limit is compared before any pair is formed, and it bounds the pairs formed here. Cases with
    the same resources are taken together, and the different pairs are counted as they appear.
    """
    held = members.group_by("case", maintain_order=True).agg("number")
    size = pl.col("number").list.len().cast(pl.Int64)
    summed = total(held, size * (size - 1) // 2)
    if summed > limits.max_pairs_over_cases:
        raise TooManyResourcePairs(summed, limits.max_pairs_over_cases, over_cases=True)
    rows = (
        held.filter(size > 1)
        .group_by("number", maintain_order=True)  # in the order of the case IDs
        .agg(pl.len().cast(pl.Int64).alias("cases"))
        .with_row_index("set")
        .explode("number")
        .with_row_index("row")
        .with_columns(pl.col("row").cast(pl.Int64))
        .with_columns(pl.col("row").max().over("set").alias("last"))
    )
    numbers = rows.get_column("number")
    # Each row stands for the pairs of its resource with those after it in the same set.
    first = rows.filter(pl.col("row") < pl.col("last")).select(
        pl.col("number").alias("a"),
        "cases",
        "row",
        "last",
        (((pl.col("last") - pl.col("row")).cum_sum() - 1) // _FORMED_AT_ONCE).alias("part"),
    )
    found = pl.DataFrame(schema={"a": pl.Int32, "b": pl.Int32, "cases": pl.Int64})
    if first.is_empty():
        return found
    after = pl.int_ranges(pl.col("row") + 1, pl.col("last") + 1).alias("other")
    for part in first.partition_by("part", maintain_order=True):
        formed = part.select("a", "cases", after).explode("other")
        others = numbers.gather(formed.get_column("other")).alias("b")
        formed = formed.select("a", others, "cases")
        found = pl.concat([found, formed]).group_by("a", "b").agg(pl.col("cases").sum())
        if found.height > limits.max_pairs:
            raise TooManyResourcePairs(found.height, limits.max_pairs, over_cases=False)
        progress()
    return found


# --- places and neighbouring pairs -----------------------------------------------------------


def _instants(steps: pl.DataFrame) -> pl.DataFrame:
    """The instants of every case in time order, each with the pairs that it decides.

    An instant is recorded when it holds one resource value, "not recorded" being a value: then
    every admissible order has that value at each of its places. ``size`` steps make
    ``size`` - 1 pairs inside the instant, all of the class ``inside``, and one pair with the
    instant before it, of the class ``across``, unless it is the case's first.
    """
    number, before = pl.col("number"), pl.col("number").shift(1)
    recorded = pl.col("values") == 1
    first = (pl.col("case") != pl.col("case").shift(1)).fill_null(value=True)
    return (
        steps.group_by("case", "ts")
        .agg(
            pl.len().cast(pl.Int64).alias("size"),
            pl.col("number").n_unique().alias("values"),  # null counts as one value
            pl.col("number").min(),
            pl.col("record").min().alias("first_record"),
            pl.col("record").max().alias("last_record"),
        )
        .sort("case", "ts")
        .select(
            "case",
            "size",
            # The place of the last step before this instant.
            (pl.col("size").cum_sum().over("case") - pl.col("size")).alias("place"),
            pl.when(~recorded)
            .then(pl.lit(ORDER_NOT_RECORDED))
            .when(number.is_null())
            .then(pl.lit(RESOURCE_NOT_RECORDED))
            .otherwise(pl.lit(SAME_RESOURCE))
            .alias("inside"),
            pl.when(first)
            .then(pl.lit(None, dtype=pl.String))
            .when(~recorded | ~recorded.shift(1))
            .then(pl.lit(ORDER_NOT_RECORDED))
            .when(number.is_null() | before.is_null())
            .then(pl.lit(RESOURCE_NOT_RECORDED))
            .when(number == before)
            .then(pl.lit(SAME_RESOURCE))
            .otherwise(pl.lit(HANDOVER))
            .alias("across"),
            before.alias("from_number"),
            number.alias("to_number"),
            pl.col("last_record").shift(1).alias("from_record"),
            pl.col("first_record").alias("to_record"),
        )
    )


def _handovers(instants: pl.DataFrame, observed: pl.DataFrame) -> pl.DataFrame:
    return (
        instants.filter(pl.col("across") == HANDOVER)
        .join(observed.select("case", "case_id"), on="case", how="inner")
        .sort("case", "place")
        .select(pl.col(name).cast(dtype) for name, dtype in HANDOVER_SCHEMA.items())
    )


def _pairs_of(name: str) -> pl.Expr:
    """The neighbouring pairs of one class in a group of instants."""
    across = (pl.col("across") == name).sum().cast(pl.Int64)
    return across + (pl.col("size") - 1).filter(pl.col("inside") == name).sum()


def _cases(observed: pl.DataFrame, instants: pl.DataFrame, members: pl.DataFrame) -> pl.DataFrame:
    by_class = instants.group_by("case").agg(
        pl.col("size").sum().alias("steps"),
        *(_pairs_of(name).alias(column) for name, column in CLASS_COLUMNS.items()),
    )
    # A case without a resource has one row of nulls here, which leaves its lists empty.
    held = (
        observed.select("case")
        .join(members.rename({"steps": "own"}), on="case", how="left")
        .sort("case", "number")
        .group_by("case", maintain_order=True)
        .agg(
            pl.col("own").sum().alias("attributed_steps"),
            pl.col("number").drop_nulls().alias("resources"),
            pl.col("number").filter(pl.col("returns")).alias("returned_to"),
            pl.col("number").filter(pl.col("may_return")).alias("may_return_to"),
        )
    )
    counted = ("steps", *CLASS_COLUMNS.values())
    return (
        observed.join(by_class, on="case", how="left")
        .join(held, on="case", how="left")
        .sort("case")
        .with_columns(pl.col(name).fill_null(0) for name in counted)
        .with_columns(
            pl.when(pl.col("steps") == 0)
            .then(pl.lit(None, dtype=pl.String))
            .when(pl.col("attributed_steps") == 0)
            .then(pl.lit(NO_RESOURCE))
            .when(pl.col("returned_to").list.len() > 0)
            .then(pl.lit(RETURNS))
            .when(pl.col("may_return_to").list.len() > 0)
            .then(pl.lit(ORDER_NOT_RECORDED))
            .otherwise(pl.lit(NONE))
            .alias("returns")
        )
        .select(pl.col(name).cast(dtype) for name, dtype in NETWORK_CASE_SCHEMA.items())
    )


# --- the tables of pairs and resources, and the totals ---------------------------------------


def _pairs(common: pl.DataFrame, handovers: pl.DataFrame) -> pl.DataFrame:
    """Both networks. Two resources with a handover have a common case, so no pair is lost."""
    upwards = pl.col("from_number") < pl.col("to_number")
    directed = handovers.group_by(
        pl.min_horizontal("from_number", "to_number").alias("a"),
        pl.max_horizontal("from_number", "to_number").alias("b"),
    ).agg(
        upwards.sum().cast(pl.Int64).alias("handovers_ab"),
        (~upwards).sum().cast(pl.Int64).alias("handovers_ba"),
    )
    return (
        common.join(directed, on=["a", "b"], how="left")
        .with_columns(pl.col("handovers_ab", "handovers_ba").fill_null(0))
        .with_columns((pl.col("handovers_ab") + pl.col("handovers_ba")).alias("handovers"))
        .sort("a", "b")
        .select(pl.col(name).cast(dtype) for name, dtype in PAIR_SCHEMA.items())
    )


def _resources(
    names: pl.DataFrame, members: pl.DataFrame, pairs: pl.DataFrame, handovers: pl.DataFrame
) -> pl.DataFrame:
    work = members.group_by("number").agg(
        pl.col("steps").sum(),
        pl.len().alias("cases"),
        pl.col("returns").sum().alias("cases_returned_to"),
        pl.col("may_return").sum().alias("cases_may_return_to"),
    )
    given = handovers.group_by(pl.col("from_number").alias("number")).agg(
        pl.len().alias("handovers_out")
    )
    received = handovers.group_by(pl.col("to_number").alias("number")).agg(
        pl.len().alias("handovers_in")
    )
    ends = pl.concat([pairs.get_column("a"), pairs.get_column("b").alias("a")])
    partners = ends.to_frame("number").group_by("number").agg(pl.len().alias("partners"))
    return (
        names.join(work, on="number", how="left")
        .join(given, on="number", how="left")
        .join(received, on="number", how="left")
        .join(partners, on="number", how="left")
        .sort("number")
        .select(
            pl.col(name) if name == "name" else pl.col(name).fill_null(0).cast(dtype)
            for name, dtype in RESOURCE_SCHEMA.items()
        )
    )


def _totals(
    events: int,
    other_events: dict[str, int],
    cases: pl.DataFrame,
    resources: pl.DataFrame,
    pairs: pl.DataFrame,
) -> NetworkTotals:
    def having(holds: pl.Expr) -> int:
        return total(cases, holds)

    directed = total(pairs, pl.col("handovers_ab") > 0) + total(pairs, pl.col("handovers_ba") > 0)
    return NetworkTotals(
        events=events,
        steps=total(cases, pl.col("steps")),
        attributed_steps=total(cases, pl.col("attributed_steps")),
        other_events=other_events,
        cases=cases.height,
        cases_without_steps=having(pl.col("steps") == 0),
        cases_with_other_events=having(pl.col("other_events") > 0),
        cases_without_resource=having(pl.col("returns") == NO_RESOURCE),
        cases_with_unattributed_step=having(pl.col("attributed_steps") < pl.col("steps")),
        resources=resources.height,
        pairs=pairs.height,
        handover_pairs=directed,
        handovers=total(cases, pl.col("handovers")),
        same_resource=total(cases, pl.col("same_resource")),
        resource_not_recorded=total(cases, pl.col("resource_not_recorded")),
        order_not_recorded=total(cases, pl.col("order_not_recorded")),
        cases_with_handover=having(pl.col("handovers") > 0),
        cases_with_same_resource=having(pl.col("same_resource") > 0),
        cases_with_resource_not_recorded=having(pl.col("resource_not_recorded") > 0),
        cases_with_order_not_recorded=having(pl.col("order_not_recorded") > 0),
        cases_returning=having(pl.col("returns") == RETURNS),
        cases_return_order_not_recorded=having(pl.col("returns") == ORDER_NOT_RECORDED),
        cases_not_returning=having(pl.col("returns") == NONE),
    )
