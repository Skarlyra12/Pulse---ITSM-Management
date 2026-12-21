"""What a log recorded about the order of a case, and which cases agree with it (ADR-0039).

A form is a case without the convention that orders an instant. Two cases are order-compatible
when some order inside their instants gives both the same sequence. That is not transitive, so
it is asked of pairs and never used to group cases.
"""

from collections.abc import Sequence

# The instants in time order, each as its sorted activity numbers with repetitions. Tuples
# compare instant by instant, which is the ascending order of ADR-0041.
type Form = tuple[tuple[int, ...], ...]


def form_of(steps: Sequence[int], instants: Sequence[int] | None) -> Form:
    """The form of a case: its steps cut at the sizes of its instants.

    ``instants`` is null for a case that is not order-dependent. It has one possible sequence,
    so its form has one step an instant.
    """
    if instants is None:
        return tuple((step,) for step in steps)
    if sum(instants) != len(steps) or min(instants, default=1) < 1:
        raise ValueError("the instants do not make up the sequence")
    form = []
    start = 0
    for size in instants:
        form.append(tuple(sorted(steps[start : start + size])))
        start += size
    return tuple(form)


def compatible(a: Form, b: Form) -> bool:
    """Whether some order inside the instants gives both forms the same sequence.

    The walk of ADR-0039: whichever instant ends first has to lie inside what remains of the
    other. Each step is counted once and removed once, so the walk is linear in the steps.
    """
    if sum(map(len, a)) != sum(map(len, b)):
        return False
    next_a = next_b = 0
    rest_a: dict[int, int] = {}
    rest_b: dict[int, int] = {}
    left_a = left_b = 0
    while True:
        # Both sides have lost the same number of steps, so they are used up together.
        if left_a == 0:
            if next_a == len(a):
                return True
            rest_a, left_a = _counted(a[next_a]), len(a[next_a])
            next_a += 1
        if left_b == 0:
            rest_b, left_b = _counted(b[next_b]), len(b[next_b])
            next_b += 1
        if left_a <= left_b:
            smaller, larger, removed = rest_a, rest_b, left_a
        else:
            smaller, larger, removed = rest_b, rest_a, left_b
        for activity, times in smaller.items():
            remaining = larger.get(activity, 0) - times
            if remaining < 0:
                return False
            if remaining:
                larger[activity] = remaining
            else:
                del larger[activity]
        left_a -= removed
        left_b -= removed


def _counted(instant: tuple[int, ...]) -> dict[int, int]:
    counts: dict[int, int] = {}
    for activity in instant:
        counts[activity] = counts.get(activity, 0) + 1
    return counts
