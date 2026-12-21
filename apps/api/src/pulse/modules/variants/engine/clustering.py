"""Near-identical variants, grouped around representatives (ADR-0042).

In ranking position, each variant joins the nearest representative within the threshold, or
becomes a representative itself. What that guarantees is the distance between a member and its
representative, and nothing about two members: they can be up to twice the threshold apart.

Cost: one distance for each variant and each representative ranked before it, so at most 499,500
for a budget of 1,000 variants. Only what is certain to be above the largest threshold is cut
short.
"""

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import polars as pl

from pulse.modules.variants.engine.canonical import canonical_json, table_digest
from pulse.modules.variants.engine.distance import bounded_distance, step_masks

ALGORITHM = "variant-clustering"
# Bump on any change that can alter a result: it is part of every result's identity.
ALGORITHM_VERSION = "1.0.0"
SCHEMA_VERSION = 1

# The most operations between a member and its representative. Each is a result of its own.
THRESHOLDS = (1, 2, 3)

INPUT_COLUMNS = ("number", "position", "cases", "steps")

# The columns of ``variant_cluster_member`` in the order in which it is defined, without the
# clustering's ID.
MEMBER_SCHEMA: dict[str, pl.DataType] = {
    "max_edits": pl.Int16(),
    "variant_number": pl.Int32(),
    "representative": pl.Int32(),
    "distance": pl.Int16(),
}
LEFT_OUT_SCHEMA: dict[str, pl.DataType] = {"variant_number": pl.Int32(), "reason": pl.String()}

Unavailable = Literal["too_few_variants", "too_many_distinct"]
Part = Literal["taking_part", "too_long", "too_rare", "alone"]
PARTS: tuple[Part, ...] = ("taking_part", "too_long", "too_rare", "alone")


@dataclass(frozen=True)
class Count:
    variants: int
    cases: int


@dataclass(frozen=True, eq=False)
class Clustering:
    """One result, named as the columns of ``variant_clustering``."""

    max_variants: int
    max_steps: int
    min_cases: int  # m of ADR-0042: variants with fewer cases are left out as too rare
    unavailable: Unavailable | None  # why there are no clusters, if there are none
    scope: dict[Part, Count]  # every variant of the grouping is in exactly one part
    members: pl.DataFrame  # MEMBER_SCHEMA, by threshold and variant; empty if unavailable
    # LEFT_OUT_SCHEMA, in ranking position. Not a table: it follows from the grouping, the
    # budgets and ``min_cases``.
    left_out: pl.DataFrame


def cluster(
    variants: pl.DataFrame, max_variants: int, max_steps: int, progress: Callable[[], None]
) -> Clustering:
    """The clusters of a grouping's variants for every threshold, whatever the order of the rows.

    ``variants`` has the number, position, cases and steps of every variant of the grouping.
    ``progress`` is called before each row of distances, so that a worker can renew its lease;
    an exception from it ends the computation.
    """
    missing = [name for name in INPUT_COLUMNS if name not in variants.columns]
    if missing:
        raise ValueError(f"missing variant columns: {', '.join(missing)}")
    if max_variants < 1 or max_steps < 1:
        raise ValueError("both budgets have to be at least 1")
    too_long = pl.col("steps").list.len() > max_steps
    ranked = variants.select(INPUT_COLUMNS).sort("position")
    short = ranked.filter(~too_long)
    min_cases = _min_cases(short.get_column("cases"), max_variants)
    remaining = short.filter(pl.col("cases") >= min_cases)

    unavailable: Unavailable | None = None
    if remaining.height < 2:
        unavailable = "too_few_variants" if short.height < 2 else "too_many_distinct"
        members = pl.DataFrame(schema=MEMBER_SCHEMA)
    else:
        members = _members(
            remaining.get_column("number").to_list(),
            remaining.get_column("steps").to_list(),
            progress,
        )
    parts = ranked.select(
        pl.col("number").alias("variant_number"),
        pl.col("cases").cast(pl.Int64),
        pl.when(too_long)
        .then(pl.lit("too_long"))
        .when(pl.col("cases") < min_cases)
        .then(pl.lit("too_rare"))
        .otherwise(pl.lit("alone" if unavailable else "taking_part"))
        .alias("reason"),
    )
    return Clustering(
        max_variants=max_variants,
        max_steps=max_steps,
        min_cases=min_cases,
        unavailable=unavailable,
        scope={part: _count(parts.filter(pl.col("reason") == part)) for part in PARTS},
        members=members,
        left_out=parts.filter(pl.col("reason") != "taking_part").select(
            pl.col(name).cast(dtype) for name, dtype in LEFT_OUT_SCHEMA.items()
        ),
    )


def canonical(clustering: Clustering, grouping_checksum: str) -> dict[str, Any]:
    """Everything the checksum covers (ADR-0040), with the table as a digest.

    The grouping's checksum stands for the grouping, whose ID is not content.
    """
    return {
        "algorithm": ALGORITHM,
        "algorithm_version": ALGORITHM_VERSION,
        "schema_version": SCHEMA_VERSION,
        "grouping_checksum": grouping_checksum,
        "max_variants": clustering.max_variants,
        "max_steps": clustering.max_steps,
        "min_cases": clustering.min_cases,
        "unavailable": clustering.unavailable,
        "scope": scope_json(clustering),
        "tables": {
            "variant_cluster_member": table_digest(clustering.members, tuple(MEMBER_SCHEMA))
        },
    }


def scope_json(clustering: Clustering) -> dict[str, dict[str, int]]:
    """The scope as it is stored: variants and cases for each part."""
    return {
        part: {"variants": count.variants, "cases": count.cases}
        for part, count in clustering.scope.items()
    }


def checksum(clustering: Clustering, grouping_checksum: str) -> str:
    return hashlib.sha256(canonical_json(canonical(clustering, grouping_checksum))).hexdigest()


def _count(variants: pl.DataFrame) -> Count:
    return Count(variants.height, int(variants.get_column("cases").sum()))


def _min_cases(cases: pl.Series, max_variants: int) -> int:
    """The smallest count, from 1, that at most ``max_variants`` variants reach.

    If they are too many, the first one over the budget, with the most cases first, must not
    reach it, and then no variant with the same count does.
    """
    if cases.len() <= max_variants:
        return 1
    return int(cases.sort(descending=True)[max_variants]) + 1


def _members(
    numbers: list[int], sequences: list[list[int]], progress: Callable[[], None]
) -> pl.DataFrame:
    """The representative and distance of each variant, for each threshold.

    Both lists are in ranking position. One row of distances serves the three thresholds. It
    holds the variants ranked before that are a representative for at least one of them: no
    other distance is ever read.
    """
    largest = max(THRESHOLDS)
    representatives: dict[int, list[int]] = {threshold: [] for threshold in THRESHOLDS}
    # Not the same as the representatives of any one threshold: a variant can be a member at 1
    # and a representative at 2, when the one it joined is itself a member there.
    compared: list[int] = []
    rows: list[tuple[int, int, int, int]] = []
    for place, steps in enumerate(sequences):
        progress()
        masks, length = step_masks(steps), len(steps)
        distances = {
            other: bounded_distance(masks, length, sequences[other], largest) for other in compared
        }
        represents = False
        for threshold in THRESHOLDS:
            near = (
                (distances[other], other)
                for other in representatives[threshold]
                if distances[other] <= threshold
            )
            # The smallest distance, and of those the first in ranking position.
            distance, chosen = min(near, default=(0, place))
            if chosen == place:
                representatives[threshold].append(place)
                represents = True
            rows.append((threshold, numbers[place], numbers[chosen], distance))
        if represents:
            compared.append(place)
    return pl.DataFrame(rows, schema=MEMBER_SCHEMA, orient="row").sort(
        "max_edits", "variant_number"
    )


# --- what every clustering has to satisfy before it is stored (ADR-0040) -------------------

Check = tuple[bool, str]


def violations(clustering: Clustering, variants: pl.DataFrame) -> list[str]:
    """Every broken invariant, against the variants that the clustering was computed from.

    Each check reads the definition again, in another way than the engine where possible. A
    line in the answer means a bug: the job fails and stores nothing. The lines hold counts
    only, never a name.

    Two mistakes pass, because finding them would take every distance again: a member that did
    not join the nearest representative, or not the first of the nearest, and a variant that
    became a representative although an earlier one was within the threshold. The tests of the
    engine and the check against the reference have to rule those out.
    """
    checks = [*_scope_checks(clustering, variants), *_member_checks(clustering, variants)]
    return [problem for holds, problem in checks if not holds]


def _parts(clustering: Clustering, variants: pl.DataFrame) -> dict[Part, dict[int, int]]:
    """The cases of each variant by number, in the part that the definitions put it in."""
    parts: dict[Part, dict[int, int]] = {part: {} for part in PARTS}
    lengths = variants.select("number", "cases", pl.col("steps").list.len())
    for number, cases, length in lengths.iter_rows():
        if length > clustering.max_steps:
            parts["too_long"][number] = cases
        elif cases < clustering.min_cases:
            parts["too_rare"][number] = cases
        else:
            parts["taking_part"][number] = cases
    if len(parts["taking_part"]) < 2:
        parts["alone"], parts["taking_part"] = parts["taking_part"], {}
    return parts


def _scope_checks(clustering: Clustering, variants: pl.DataFrame) -> list[Check]:
    parts = _parts(clustering, variants)
    fewest = clustering.min_cases
    remaining = [*parts["taking_part"].values(), *parts["alone"].values()]
    short = [*remaining, *parts["too_rare"].values()]
    one_less = sum(1 for cases in short if cases >= fewest - 1)
    expected: Unavailable | None = None
    if len(remaining) < 2:
        expected = "too_few_variants" if len(short) < 2 else "too_many_distinct"

    counted = clustering.scope.values()
    in_scope = sum(count.variants for count in counted)
    cases_in_scope = sum(count.cases for count in counted)
    cases = sum(variants.get_column("cases").to_list())
    miscounted = sum(
        1
        for part, found in parts.items()
        if clustering.scope.get(part) != Count(len(found), sum(found.values()))
    )
    stated = sorted(clustering.left_out.select("variant_number", "reason").iter_rows())
    left_out = sorted(
        (number, part) for part, found in parts.items() if part != "taking_part" for number in found
    )
    return [
        (
            in_scope == variants.height,
            f"{in_scope} variants in the scope, the grouping has {variants.height}",
        ),
        (
            cases_in_scope == cases,
            f"{cases_in_scope} cases in the scope, the grouping's variants have {cases}",
        ),
        (miscounted == 0, f"{miscounted} parts of the scope differ from their definition"),
        (stated == left_out, "the variants left out are not those that the definitions leave out"),
        (
            fewest >= 1 and len(remaining) <= clustering.max_variants,
            f"{len(remaining)} variants have at least {fewest} cases, "
            f"the budget is {clustering.max_variants}",
        ),
        (
            fewest <= 1 or one_less > clustering.max_variants,
            f"{fewest} cases are not the smallest count that meets the budget",
        ),
        (clustering.unavailable == expected, "the reason for having no clusters is wrong"),
    ]


def _member_checks(clustering: Clustering, variants: pl.DataFrame) -> list[Check]:
    members = [
        (int(threshold), int(number), int(representative), int(distance))
        for threshold, number, representative, distance in clustering.members.select(
            tuple(MEMBER_SCHEMA)
        ).iter_rows()
    ]
    taking_part = _parts(clustering, variants)["taking_part"]
    expected = [(threshold, number) for threshold in THRESHOLDS for number in sorted(taking_part)]
    known = variants.filter(
        (pl.col("steps").list.len() <= clustering.max_steps)
        & (pl.col("cases") >= clustering.min_cases)
    )
    position = dict(known.select("number", "position").iter_rows())
    steps = dict(known.select("number", "steps").iter_rows())
    heads = {(threshold, number) for threshold, number, head, _ in members if number == head}

    # A representative names itself, and it does so at distance 0; nothing else is at 0.
    strayed = sum(1 for threshold, _, head, _ in members if (threshold, head) not in heads)
    at_zero = sum(1 for _, number, head, distance in members if (number == head) != (distance == 0))
    too_far = sum(1 for threshold, _, _, distance in members if not 0 <= distance <= threshold)
    pairs = {
        (number, head, distance)
        for _, number, head, distance in members
        if number != head and number in steps and head in steps
    }
    # Trying operations is only affordable for few of them; more are too far in any case.
    untrue = sum(
        1
        for number, head, distance in pairs
        if distance <= max(THRESHOLDS)
        and (
            not _reachable(steps[head], steps[number], distance)
            or _reachable(steps[head], steps[number], distance - 1)
        )
    )
    ranked_after = sum(1 for number, head, _ in pairs if position[head] >= position[number])
    return [
        (
            [(threshold, number) for threshold, number, _, _ in members] == expected,
            f"{len(members)} member rows are not one for each threshold and variant taking part, "
            f"{len(expected)}, in order",
        ),
        (strayed == 0, f"{strayed} members of a variant that is not a representative"),
        (at_zero == 0, f"{at_zero} rows where a distance of 0 and a representative disagree"),
        (too_far == 0, f"{too_far} members further from their representative than the threshold"),
        (untrue == 0, f"{untrue} distances to a representative are not those of the sequences"),
        (ranked_after == 0, f"{ranked_after} members ranked before their representative"),
    ]


def _reachable(a: Sequence[int], b: Sequence[int], operations: int) -> bool:
    """Whether at most this many operations turn ``a`` into ``b``, by trying them.

    It follows the definition and not the table: steps that both begin with stay, and then the
    next step is replaced, removed or added. That is fast for the small numbers used here.
    """
    if operations < 0:
        return False
    same = 0
    while same < len(a) and same < len(b) and a[same] == b[same]:
        same += 1
    a, b = a[same:], b[same:]
    if not a or not b:
        return len(a) + len(b) <= operations
    return (
        _reachable(a[1:], b[1:], operations - 1)
        or _reachable(a[1:], b, operations - 1)
        or _reachable(a, b[1:], operations - 1)
    )
