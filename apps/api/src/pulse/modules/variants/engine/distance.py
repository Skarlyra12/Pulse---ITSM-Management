"""The edit distance of two sequences, and the operations that explain it (ADR-0042).

An operation adds a step, removes a step or replaces a step, and each counts as one. Two swapped
steps are therefore two operations.

``bounded_distance`` is the bit-parallel method of Myers (1999) in the form of Hyyrö (2003): one
column of the textbook table is held as two whole numbers with a bit per step, so a column costs
a few operations on whole numbers instead of one per cell.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

Operation = Literal["keep", "replace", "remove", "add"]


@dataclass(frozen=True)
class Change:
    """One line of a difference. Steps count from 1; what a side does not have is None."""

    op: Operation
    from_step: int | None
    from_activity: int | None
    to_step: int | None
    to_activity: int | None


def step_masks(steps: Sequence[int]) -> dict[int, int]:
    """Where each activity occurs in a sequence: bit 0 is the first step."""
    masks: dict[int, int] = {}
    for place, step in enumerate(steps):
        masks[step] = masks.get(step, 0) | (1 << place)
    return masks


def bounded_distance(masks: dict[int, int], length: int, other: Sequence[int], limit: int) -> int:
    """The distance of two sequences if it is at most ``limit``, and otherwise ``limit + 1``.

    ``masks`` and ``length`` describe the first sequence, so that one sequence can be compared
    with many for one preparation.
    """
    above = limit + 1
    if abs(length - len(other)) > limit:
        return above  # each operation changes the length by at most one
    if length == 0 or len(other) == 0:
        return length + len(other)

    every = (1 << length) - 1
    last = 1 << (length - 1)
    # The bits say where the column of the table rises and falls by one from step to step.
    rises, falls = every, 0
    # The distance between the first sequence and the part of the other one read so far. A step
    # changes it by at most one, so once it is more than the steps still to come above the
    # limit, the result is certain to be above the limit too.
    distance = length
    highest = range(limit + len(other) - 1, limit - 1, -1)
    for step, still_possible in zip(other, highest, strict=True):
        equal = masks.get(step, 0)
        diagonal = (((equal & rises) + rises) ^ rises) | equal | falls
        right_rises = falls | ~(diagonal | rises)
        right_falls = rises & diagonal
        if right_rises & last:
            distance += 1
        elif right_falls & last:
            distance -= 1
        if distance > still_possible:
            return above
        right_rises = (right_rises << 1) | 1
        rises = ((right_falls << 1) | ~(diagonal | right_rises)) & every
        falls = right_rises & diagonal & every
    return distance


def edit_distance(a: Sequence[int], b: Sequence[int]) -> int:
    """The smallest number of operations that turns ``a`` into ``b``."""
    # Replacing every step and adding the rest is always enough, so this limit never cuts.
    return bounded_distance(step_masks(a), len(a), b, max(len(a), len(b)))


def difference(a: Sequence[int], b: Sequence[int]) -> list[Change]:
    """One shortest list of operations that turns ``a`` into ``b``, always the same one.

    Steps that stay are listed as ``keep``, so the list is complete; every other line is one
    operation. Time and memory grow with the product of the lengths: the caller refuses
    sequences above its budget first.
    """
    table = _remaining_distances(a, b)
    changes: list[Change] = []
    i = j = 0
    while i < len(a) or j < len(b):
        both = i < len(a) and j < len(b)
        here = table[i][j]
        op: Operation
        # The first line that applies, in the order of ADR-0042.
        if both and a[i] == b[j] and here == table[i + 1][j + 1]:
            op = "keep"
        elif both and here == 1 + table[i + 1][j + 1]:
            op = "replace"
        elif i < len(a) and here == 1 + table[i + 1][j]:
            op = "remove"
        else:
            op = "add"
        from_step = None if op == "add" else i + 1
        to_step = None if op == "remove" else j + 1
        changes.append(
            Change(
                op=op,
                from_step=from_step,
                from_activity=None if from_step is None else a[i],
                to_step=to_step,
                to_activity=None if to_step is None else b[j],
            )
        )
        i = i if from_step is None else from_step
        j = j if to_step is None else to_step
    return changes


def _remaining_distances(a: Sequence[int], b: Sequence[int]) -> list[list[int]]:
    """``table[i][j]`` is the distance between ``a`` after i steps and ``b`` after j steps."""
    below = list(range(len(b), -1, -1))
    table = [below]
    for i in range(len(a) - 1, -1, -1):
        row = [len(a) - i] * (len(b) + 1)
        for j in range(len(b) - 1, -1, -1):
            if a[i] == b[j]:
                row[j] = below[j + 1]
            else:
                row[j] = 1 + min(below[j + 1], below[j], row[j + 1])
        table.append(row)
        below = row
    table.reverse()
    return table
