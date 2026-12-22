"""The outcome of a filter for each case, as one SQL expression (ADR-0041).

The ranking, every case list and the worker's comparison use the expression built here, over
``variant_case`` joined with ``variant``. The comparison engine receives the outcomes and does
not decide them again.

Activity names are turned into the numbers of the grouping first, and only numbers, times and
outcomes reach the expression, as bound parameters. A filter stored with a comparison is read by
the code of its stored version, so that the lists behind its numbers stay the same.
"""

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, Integer, Select, and_, case, func, literal, or_, select

from pulse.modules.variants.engine.comparison import BORDERLINE, OUT, SELECTED, WITHOUT_STEPS
from pulse.modules.variants.engine.filters import CaseFilter
from pulse.modules.variants.models import Variant, VariantActivity, VariantCase


@dataclass(frozen=True)
class ResolvedFilter:
    """A filter whose activity names are numbers of one grouping."""

    version: int
    from_us: int | None
    to_us: int | None
    starts_with: tuple[int, ...] | None
    ends_with: tuple[int, ...] | None


def _names(case_filter: CaseFilter) -> tuple[str, ...]:
    return (case_filter.starts_with or ()) + (case_filter.ends_with or ())


def activity_query(grouping_id: uuid.UUID, *filters: CaseFilter) -> Select[str, int]:
    """The numbers of the named activities that have at least one step in the grouping."""
    # PostgreSQL text cannot hold a NUL, so such a name is no activity and is never sent.
    names = sorted({name for found in filters for name in _names(found) if "\x00" not in name})
    return select(VariantActivity.activity, VariantActivity.number).where(
        VariantActivity.grouping_id == grouping_id,
        VariantActivity.activity.in_(names),
        VariantActivity.steps > 0,
    )


def unknown_names(numbers: Mapping[str, int], *filters: CaseFilter) -> int:
    """How many distinct names of the filters are not an activity with a step."""
    return len({name for found in filters for name in _names(found) if name not in numbers})


def resolve(case_filter: CaseFilter, numbers: Mapping[str, int]) -> ResolvedFilter:
    """The filter in numbers. Every name has to be known: ask ``unknown_names`` first."""

    def numbered(names: tuple[str, ...] | None) -> tuple[int, ...] | None:
        return None if names is None else tuple(sorted(numbers[name] for name in names))

    return ResolvedFilter(
        version=case_filter.canonical()["version"],
        from_us=case_filter.from_us,
        to_us=case_filter.to_us,
        starts_with=numbered(case_filter.starts_with),
        ends_with=numbered(case_filter.ends_with),
    )


def with_variant(query: Select[*tuple[Any, ...]]) -> Select[*tuple[Any, ...]]:
    """A query over cases, joined with each case's variant: what the expression reads."""
    return query.select_from(VariantCase).outerjoin(
        Variant,
        and_(
            Variant.grouping_id == VariantCase.grouping_id,
            Variant.number == VariantCase.variant_number,
        ),
    )


def outcome_expression(resolved: ResolvedFilter) -> ColumnElement[str]:
    """``selected``, ``borderline``, ``without_steps`` or ``out``, for each case."""
    return _OUTCOMES[resolved.version](resolved)


def _outcome_1(resolved: ResolvedFilter) -> ColumnElement[str]:
    """Version 1, in the order of ADR-0041: period, steps at all, then the two conditions."""
    whens: list[tuple[ColumnElement[bool], ColumnElement[str]]] = []
    outside: list[ColumnElement[bool]] = []
    if resolved.from_us is not None:
        outside.append(VariantCase.started_us < resolved.from_us)
    if resolved.to_us is not None:
        outside.append(VariantCase.started_us >= resolved.to_us)
    if outside:
        whens.append((or_(*outside), literal(OUT)))
    whens.append((VariantCase.variant_number.is_(None), literal(WITHOUT_STEPS)))

    # Without instants a case has one possible first step, and the variant names it: the long
    # array of steps is read only for an order-dependent case.
    certain = VariantCase.instants.is_(None)
    instants = VariantCase.instants
    conditions = []
    if resolved.starts_with is not None:
        conditions.append(
            (Variant.first_activity, Variant.steps[1 : instants[1]], resolved.starts_with)
        )
    if resolved.ends_with is not None:
        last_size = instants[func.cardinality(instants, type_=Integer)]
        last_instant = Variant.steps[Variant.step_count - last_size + 1 : Variant.step_count]
        conditions.append((Variant.last_activity, last_instant, resolved.ends_with))
    if conditions:
        some_named = [
            case((certain, end.in_(allowed)), else_=block.overlap(list(allowed)))
            for end, block, allowed in conditions
        ]
        all_named = [
            case((certain, end.in_(allowed)), else_=block.contained_by(list(allowed)))
            for end, block, allowed in conditions
        ]
        whens.append((~and_(*some_named), literal(OUT)))
        whens.append((~and_(*all_named), literal(BORDERLINE)))
    return case(*whens, else_=literal(SELECTED))


# Every version that a stored comparison can use stays here.
_OUTCOMES: dict[int, Callable[[ResolvedFilter], ColumnElement[str]]] = {1: _outcome_1}
