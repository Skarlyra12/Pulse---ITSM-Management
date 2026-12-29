"""Reading an event log for either computation: which events are steps (ADR-0039), and the
lease that is renewed while they are read."""

from collections.abc import Callable, Sequence

import polars as pl

# ``progress`` is called once for every so many events read, and between the later stages.
PROGRESS_EVERY = 100_000

_COLUMNS = ("case_id", "activity", "lifecycle", "timestamp", "source_sequence")


def read_events(
    events: pl.DataFrame, more: Sequence[str], progress: Callable[[], None]
) -> pl.DataFrame:
    """The events with ``ts`` (microseconds of UTC), ``record`` (the source position) and
    ``is_step`` in place of the timestamp and the source position.

    ``more`` are the columns that one computation reads beside the common ones. A step is an
    event whose lifecycle is ``complete``, or that has none.
    """
    missing = [name for name in (*_COLUMNS, *more) if name not in events.columns]
    if missing:
        raise ValueError(f"missing event columns: {', '.join(missing)}")
    wanted = (
        pl.col("case_id"),
        pl.col("activity"),
        pl.col("lifecycle"),
        pl.col("timestamp").dt.epoch("us").alias("ts"),
        pl.col("source_sequence").cast(pl.Int32).alias("record"),
        (pl.col("lifecycle").is_null() | (pl.col("lifecycle") == "complete")).alias("is_step"),
        *(pl.col(name) for name in more),
    )
    parts = [events.clear().select(wanted)]
    for batch in events.iter_slices(PROGRESS_EVERY):
        parts.append(batch.select(wanted))
        progress()
    return pl.concat(parts)


def total(frame: pl.DataFrame, value: pl.Expr) -> int:
    """A sum in 64 bits; 0 for an empty frame."""
    return int(frame.select(value.cast(pl.Int64).sum()).item() or 0)
