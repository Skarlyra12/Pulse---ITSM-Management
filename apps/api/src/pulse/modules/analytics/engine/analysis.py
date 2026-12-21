"""One analytics computation: events and their model in, an ``AnalyticsResult`` out.

Cost: ordering is O(N log N); every aggregation is O(N) with hash grouping, plus a sort
per distribution group; lifecycle pairing visits each start and complete event of the
recorded activities once. Memory is O(N) for the events, plus the observation tables.
"""

import time

import polars as pl

from pulse.modules.analytics.engine.config import AnalyticsConfig, ModelInput
from pulse.modules.analytics.engine.lifecycle import (
    ExecutionStatus,
    pair_executions,
    recorded_activities,
    settled_starts,
    waiting_times,
)
from pulse.modules.analytics.engine.result import (
    CASE_COLUMNS,
    EXECUTION_COLUMNS,
    REWORK_COLUMNS,
    ActivityMetric,
    AnalyticsResult,
    TransitionMetric,
)
from pulse.modules.analytics.engine.statistics import (
    Metric,
    distribution_aggregations,
    distribution_from_row,
    distribution_of,
)
from pulse.modules.analytics.engine.temporal import (
    CaseStatus,
    ModelMismatchError,
    case_observations,
    data_quality,
    execution_counts,
    finished,
    node_keys,
    order_events,
    transition_pairs,
)


class UnsupportedModelError(Exception):
    """The model was made by an algorithm or schema version this engine does not follow."""


def analyse(events: pl.DataFrame, model: ModelInput, config: AnalyticsConfig) -> AnalyticsResult:
    return analyse_ordered(order_events(events), model, config)


def analyse_ordered(
    ordered: pl.DataFrame,
    model: ModelInput,
    config: AnalyticsConfig,
    timings: dict[str, int] | None = None,
) -> AnalyticsResult:
    """Analytics on events already in canonical order (``order_events``).

    ``timings``, when given, receives the milliseconds spent deriving observations
    (``computation_ms``) and aggregating them into distributions (``aggregation_ms``):
    execution metadata, never part of the result.
    """
    if not model.supported:
        raise UnsupportedModelError(
            f"{model.algorithm} {model.algorithm_version} (schema {model.schema_version})"
        )
    if ordered.height != model.events:
        raise ModelMismatchError(f"{ordered.height} events read, the model counts {model.events}")
    started = time.perf_counter()

    pairs = transition_pairs(node_keys(ordered, model), model)
    counts = execution_counts(ordered)
    rework = (
        counts.filter(pl.col("executions") > 1).select(REWORK_COLUMNS).sort(["case_id", "activity"])
    )
    per_case_rework = rework.group_by("case_id").agg(
        (pl.col("executions") - 1).sum().alias("rework_executions")
    )
    # Pairing first: the completeness check at the last instant asks which starts there every
    # order of the instant's events would pair, and reads it from the pairing (ADR-0038).
    resources = config.lifecycle.resources
    executions = waiting_times(ordered, pair_executions(ordered, resources))
    cases = (
        case_observations(ordered, config.completion, settled_starts(executions, resources))
        .join(per_case_rework, on="case_id", how="left", maintain_order="left")
        .with_columns(pl.col("rework_executions").fill_null(0))
        .select(*CASE_COLUMNS, "first_sequence", "last_sequence")
    )
    if cases.height != model.cases:
        raise ModelMismatchError(f"{cases.height} cases read, the model counts {model.cases}")

    recorded = recorded_activities(ordered)
    observed = time.perf_counter()

    result = AnalyticsResult(
        config=config,
        model_id=model.id,
        model_checksum=model.checksum,
        summary=_summary(ordered, cases, pairs, counts, rework, executions, recorded),
        case_throughput=_throughput(cases, config),
        observed_span=_observed_span(cases),
        transitions=_transitions(pairs, model),
        activities=_activities(ordered, counts, executions, recorded),
        cases=cases,
        executions=executions.select(
            *EXECUTION_COLUMNS, "start_sequence", "complete_sequence", "previous_sequence"
        ),
        rework=rework,
    )
    if timings is not None:
        timings["computation_ms"] = round((observed - started) * 1000)
        timings["aggregation_ms"] = round((time.perf_counter() - observed) * 1000)
    return result


def _transitions(pairs: pl.DataFrame, model: ModelInput) -> tuple[TransitionMetric, ...]:
    grouped = pairs.group_by("edge").agg(distribution_aggregations("elapsed"))
    found = {row["edge"]: distribution_from_row(row) for row in grouped.iter_rows(named=True)}
    metrics = []
    for edge in sorted(model.edges, key=lambda edge: edge.position):
        distribution = found.pop(str(edge.id), None)
        if distribution is None or distribution.count != edge.occurrences:
            counted = 0 if distribution is None else distribution.count
            raise ModelMismatchError(
                f"transition {edge.id}: {counted} adjacent pairs, "
                f"the model counts {edge.occurrences}"
            )
        metrics.append(
            TransitionMetric(edge.id, edge.position, edge.source, edge.target, distribution)
        )
    if found:
        raise ModelMismatchError(f"{len(found)} transitions are not in the model")
    return tuple(metrics)


def _throughput(cases: pl.DataFrame, config: AnalyticsConfig) -> Metric:
    """Case throughput: first to last event of the cases the policy declares complete."""
    considered = cases.height
    if not config.completion.declared:
        return Metric.unavailable("no_completion_policy", considered)
    status = pl.col("status")
    single = pl.col("events") == 1
    eligible = cases.filter((status == CaseStatus.COMPLETE) & ~single)
    excluded = cases.select(
        (status == CaseStatus.OPEN).sum().alias("open"),
        (status == CaseStatus.MISSING_START).sum().alias("missing_start"),
        (status == CaseStatus.UNDETERMINED).sum().alias("undetermined"),
        ((status == CaseStatus.COMPLETE) & single).sum().alias("single_event"),
    ).row(0, named=True)
    return Metric(
        available=True,
        reason=None,
        considered=considered,
        eligible=eligible.height,
        excluded={key: int(value) for key, value in excluded.items()},
        distribution=distribution_of(eligible.get_column("span")),
    )


def _observed_span(cases: pl.DataFrame) -> Metric:
    """First to last observed event of every case with two events or more, complete or not."""
    spans = cases.filter(pl.col("events") > 1).get_column("span")
    return Metric(
        available=True,
        reason=None,
        considered=cases.height,
        eligible=spans.len(),
        excluded={"single_event": cases.height - spans.len()},
        distribution=distribution_of(spans),
    )


def _activities(
    ordered: pl.DataFrame,
    counts: pl.DataFrame,
    executions: pl.DataFrame,
    recorded: list[str],
) -> tuple[ActivityMetric, ...]:
    names = sorted(
        ordered.get_column("activity").unique().to_list(), key=lambda name: name.encode()
    )
    per_activity = {
        row["activity"]: row
        for row in counts.group_by("activity")
        .agg(
            pl.col("executions").sum().alias("executions"),
            pl.len().alias("cases"),
            (pl.col("executions") > 1).sum().alias("rework_cases"),
            (pl.col("executions") - 1).sum().alias("extra_executions"),
        )
        .iter_rows(named=True)
    }
    statuses: dict[str, dict[str, int]] = {}
    for row in (
        executions.group_by("activity", "status").agg(pl.len().alias("n")).iter_rows(named=True)
    ):
        statuses.setdefault(row["activity"], {})[row["status"]] = int(row["n"])
    processing = {
        row["activity"]: distribution_from_row(row)
        for row in executions.filter(pl.col("status") == ExecutionStatus.PAIRED)
        .group_by("activity")
        .agg(distribution_aggregations("duration"))
        .iter_rows(named=True)
    }
    waiting = {
        row["activity"]: distribution_from_row(row)
        for row in executions.filter(pl.col("waiting").is_not_null())
        .group_by("activity")
        .agg(distribution_aggregations("waiting"))
        .iter_rows(named=True)
    }
    recorded_set = set(recorded)
    metrics = []
    for name in names:
        counted = per_activity.get(name)
        if name in recorded_set:
            seen = statuses.get(name, {})
            paired = seen.get(ExecutionStatus.PAIRED, 0)
            processing_metric = Metric(
                available=True,
                reason=None,
                considered=sum(seen.values()),
                eligible=paired,
                excluded={
                    "missing_start": seen.get(ExecutionStatus.MISSING_START, 0),
                    "missing_complete": seen.get(ExecutionStatus.MISSING_COMPLETE, 0),
                    "ambiguous": seen.get(ExecutionStatus.AMBIGUOUS, 0),
                },
                distribution=processing.get(name),
            )
            waited = waiting.get(name)
            waited_count = 0 if waited is None else waited.count
            waiting_metric = Metric(
                available=True,
                reason=None,
                considered=paired,
                eligible=waited_count,
                excluded={"first_in_case": paired - waited_count},
                distribution=waited,
            )
        else:
            processing_metric = waiting_metric = Metric.unavailable("no_start_events")
        metrics.append(
            ActivityMetric(
                activity=name,
                executions=int(counted["executions"]) if counted else 0,
                cases=int(counted["cases"]) if counted else 0,
                rework_cases=int(counted["rework_cases"]) if counted else 0,
                extra_executions=int(counted["extra_executions"]) if counted else 0,
                lifecycle_recorded=name in recorded_set,
                processing=processing_metric,
                waiting=waiting_metric,
            )
        )
    return tuple(metrics)


def _summary(
    ordered: pl.DataFrame,
    cases: pl.DataFrame,
    pairs: pl.DataFrame,
    counts: pl.DataFrame,
    rework: pl.DataFrame,
    executions: pl.DataFrame,
    recorded: list[str],
) -> dict[str, object]:
    status_counts = dict(cases.group_by("status").agg(pl.len()).iter_rows())
    lifecycle_events = ordered.filter(pl.col("activity").is_in(recorded))
    execution_status = dict(executions.group_by("status").agg(pl.len()).iter_rows())
    return {
        "events": ordered.height,
        "cases": cases.height,
        "single_event_cases": int(cases.filter(pl.col("events") == 1).height),
        "completeness": {status: int(status_counts.get(status, 0)) for status in CaseStatus.ALL},
        "adjacent_pairs": pairs.height,
        "zero_elapsed_pairs": int(pairs.filter(pl.col("elapsed") == 0).height),
        **data_quality(ordered),
        "lifecycle": {
            "recorded_activities": len(recorded),
            "start_events": int(lifecycle_events.filter(pl.col("lifecycle") == "start").height),
            "complete_events": int(lifecycle_events.filter(finished()).height),
            "paired": int(execution_status.get(ExecutionStatus.PAIRED, 0)),
            "missing_start": int(execution_status.get(ExecutionStatus.MISSING_START, 0)),
            "missing_complete": int(execution_status.get(ExecutionStatus.MISSING_COMPLETE, 0)),
            "ambiguous": int(execution_status.get(ExecutionStatus.AMBIGUOUS, 0)),
        },
        "rework": {
            "executions": int(counts.get_column("executions").sum() or 0),
            "cases_with_rework": int(rework.get_column("case_id").n_unique()),
            "extra_executions": int((rework.get_column("executions") - 1).sum() or 0),
        },
    }
