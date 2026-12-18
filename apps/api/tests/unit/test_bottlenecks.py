"""Bottleneck indicators: a stated statistic, a minimum sample, deterministic order and
shared ranks for ties (ADR-0031)."""

import uuid

import pytest

from pulse.modules.analytics.engine.bottlenecks import Candidate, rank


def candidate(position: int, pairs: int, value: int) -> Candidate:
    return Candidate(uuid.UUID(int=position), position, pairs, value)


def test_highest_value_first_then_more_pairs_then_canonical_order() -> None:
    ranking = rank(
        [
            candidate(0, 10, 5),
            candidate(1, 50, 9),
            candidate(2, 20, 9),
            candidate(3, 20, 9),
            candidate(4, 99, 1),
        ],
        "median",
        1,
    )
    assert [(r.rank, r.tied, r.candidate.position) for r in ranking.ranked] == [
        (1, True, 1),  # 9, most pairs
        (1, True, 2),  # 9, 20 pairs, earlier in the model
        (1, True, 3),
        (4, False, 0),  # competition ranking: 1, 1, 1, 4
        (5, False, 4),
    ]


def test_too_few_samples_are_left_out_and_counted() -> None:
    ranking = rank([candidate(0, 4, 100), candidate(1, 5, 1), candidate(2, 1, 1000)], "p90", 5)
    assert [r.candidate.position for r in ranking.ranked] == [1]
    assert ranking.below_min_samples == 2
    assert (ranking.statistic, ranking.min_samples) == ("p90", 5)


def test_a_single_slow_pair_cannot_top_the_default_list() -> None:
    ranking = rank([candidate(0, 1, 10**12), candidate(1, 30, 10**6)], "median", 5)
    assert ranking.ranked[0].candidate.position == 1


@pytest.mark.parametrize(("statistic", "min_samples"), [("mode", 1), ("median", 0)])
def test_unknown_statistics_and_empty_samples_are_refused(statistic: str, min_samples: int) -> None:
    with pytest.raises(ValueError, match=r"statistic|min_samples"):
        rank([], statistic, min_samples)
