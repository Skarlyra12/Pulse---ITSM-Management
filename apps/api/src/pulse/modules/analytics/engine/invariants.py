"""Consistency checks run on every result before it is stored (ADR-0030).

Each check states something the definitions guarantee. A failure means a bug, or events
that are not the model's: the result is not stored, and the job fails.
"""

import polars as pl

from pulse.modules.analytics.engine.config import ModelInput
from pulse.modules.analytics.engine.lifecycle import ExecutionStatus
from pulse.modules.analytics.engine.result import AnalyticsResult


def violations(result: AnalyticsResult, model: ModelInput) -> list[str]:
    problems: list[str] = []
    summary = result.summary
    events, cases = summary["events"], summary["cases"]
    if (events, cases) != (model.events, model.cases):
        problems.append(
            f"{events} events in {cases} cases; the model counts {model.events} in {model.cases}"
        )
    pairs = sum(metric.elapsed.count for metric in result.transitions)
    if pairs != events - cases or pairs != summary["adjacent_pairs"]:
        problems.append(f"{pairs} pairs over transitions; events minus cases is {events - cases}")
    if sum(summary["completeness"].values()) != cases:
        problems.append("case statuses do not add up to the cases")
    for metric in (result.case_throughput, result.observed_span):
        if (
            metric.available
            and metric.eligible + sum(metric.excluded.values()) != metric.considered
        ):
            problems.append("a case metric's eligible and excluded do not add up")
    negative = {
        "span": result.cases.filter(pl.col("span") < 0).height,
        "duration": result.executions.filter(pl.col("duration") < 0).height,
        "waiting": result.executions.filter(pl.col("waiting") < 0).height,
    }
    problems.extend(f"{n} negative {name} values" for name, n in negative.items() if n)
    if any(metric.elapsed.minimum < 0 for metric in result.transitions):
        problems.append("a negative elapsed time")
    lifecycle = summary["lifecycle"]
    accounted = (
        2 * lifecycle["paired"]
        + lifecycle["missing_start"]
        + lifecycle["missing_complete"]
        + lifecycle["ambiguous"]
    )
    recorded = lifecycle["start_events"] + lifecycle["complete_events"]
    if accounted != recorded:
        problems.append(f"{accounted} lifecycle events accounted for, {recorded} recorded")
    paired = result.executions.filter(pl.col("status") == ExecutionStatus.PAIRED)
    if paired.get_column("duration").null_count():
        problems.append("a paired execution without a duration")
    for activity in result.activities:
        processing = activity.processing
        if (
            processing.available
            and processing.eligible + sum(processing.excluded.values()) != processing.considered
        ):
            problems.append(f"{activity.activity}: processing counts do not add up")
    return problems
