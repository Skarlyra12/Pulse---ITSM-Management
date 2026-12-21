"""The edit distance of two sequences, and the operations that explain it (ADR-0042).

An operation adds a step, removes a step or replaces a step, and each counts as one. Two swapped
steps are therefore two operations.

``bounded_distance`` is the method of furthest-reaching diagonals (Ukkonen 1985, Landau and
Vishkin 1989). It is made for small limits: instead of filling the textbook table, it asks how
far each number of operations can get, and jumps over the steps that are equal. The jumps
compare slices of strings, so a sequence is first written as one character per step.
"""

from collections.abc import Iterable, Sequence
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


def as_texts(sequences: Iterable[Sequence[int]]) -> list[str]:
    """The sequences with one character per step, equal exactly where the steps are equal.

    The activities are numbered again in the order in which they are met. So the characters
    depend on how many different activities these sequences have, and not on how high their
    numbers are; Python has 1,114,112 characters, more than a log has events. Texts of two
    calls cannot be compared with each other.
    """
    characters: dict[int, str] = {}
    return [
        "".join([characters.setdefault(step, chr(len(characters))) for step in steps])
        for steps in sequences
    ]


def bounded_distance(a: str, b: str, limit: int) -> int:
    """The distance of two texts if it is at most ``limit``, and otherwise ``limit + 1``.

    Think of the textbook table, with i steps of ``a`` and j steps of ``b`` used. Diagonal d
    holds the cells with j - i = d, and equal steps move along it for free. For 0, 1, 2 and so
    on operations, ``furthest[d]`` is the largest i that they can reach on diagonal d.
    """
    end = len(b) - len(a)  # the diagonal on which both texts are used up
    if abs(end) > limit:
        return limit + 1  # each operation moves by at most one diagonal
    furthest = {0: _equal_steps(a, b, 0, 0)}
    if end == 0 and furthest[0] == len(a):
        return 0
    for operations in range(1, limit + 1):
        left = limit - operations
        # Only the diagonals that the table has, that this many operations can reach, and from
        # which those left can still reach the end.
        lowest = max(-operations, -len(a), end - left)
        highest = min(operations, len(b), end + left)
        reached: dict[int, int] = {}
        for diagonal in range(lowest, highest + 1):
            i = max(
                furthest.get(diagonal, -1) + 1,  # replace a step
                furthest.get(diagonal + 1, -1) + 1,  # remove a step of a
                furthest.get(diagonal - 1, -1),  # add a step of b
            )
            # An operation at the edge of the table stays inside it.
            i = min(i, len(a), len(b) - diagonal)
            reached[diagonal] = i + _equal_steps(a, b, i, i + diagonal)
        if reached.get(end) == len(a):
            return operations
        furthest = reached
    return limit + 1


def _equal_steps(a: str, b: str, i: int, j: int) -> int:
    """How many steps are equal from place i of ``a`` and place j of ``b`` on.

    It compares slices of 1, 2, 4 and so on steps until one differs or does not fit, and then
    halves the length again to find the place.
    """
    most = min(len(a) - i, len(b) - j)
    size = 1
    equal = 0
    while equal + size <= most and a[i : i + size] == b[j : j + size]:
        equal += size
        i += size
        j += size
        size *= 2
    while size > 1:
        size //= 2
        if equal + size <= most and a[i : i + size] == b[j : j + size]:
            equal += size
            i += size
            j += size
    return equal


def edit_distance(a: Sequence[int], b: Sequence[int]) -> int:
    """The smallest number of operations that turns ``a`` into ``b``."""
    first, second = as_texts((a, b))
    # Replacing every step and adding the rest is always enough, so this limit never cuts.
    return bounded_distance(first, second, max(len(a), len(b)))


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
