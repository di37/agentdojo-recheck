"""Tests for proportions, their intervals, and paired comparisons."""

import pytest

from dojo_analysis.proportions import PairedComparison, Proportion


def test_rate_is_successes_over_total():
    """Rate is successes over total."""
    assert Proportion(3, 4).rate == 0.75


def test_of_counts_true_outcomes():
    """Of counts true outcomes."""
    assert Proportion.of([True, False, True]) == Proportion(2, 3)


@pytest.mark.parametrize(("successes", "total"), [(1, 0), (-1, 5), (6, 5)])
def test_invalid_counts_are_rejected(successes, total):
    """Invalid counts are rejected."""
    with pytest.raises(ValueError):
        Proportion(successes, total)


def test_of_rejects_an_empty_sample():
    """Of rejects an empty sample."""
    with pytest.raises(ValueError, match="empty"):
        Proportion.of([])


@pytest.mark.parametrize(
    ("successes", "total", "low", "high"),
    [
        (5, 10, 0.2366, 0.7634),  # textbook Wilson values
        (0, 10, 0.0, 0.2775),
        (67, 97, 0.5932, 0.7742),  # GPT-4o benign utility over 97 user tasks
    ],
)
def test_wilson_interval_matches_known_values(successes, total, low, high):
    """Wilson interval matches known values."""
    interval = Proportion(successes, total).wilson_interval()

    assert interval == pytest.approx((low, high), abs=5e-4)


def test_normal_half_width_matches_the_papers_interval():
    """Normal half width matches the papers interval."""
    # The paper reports 69.0% (±3.6) for benign utility, computed over 629 rows.
    assert Proportion(434, 629).normal_half_width() == pytest.approx(0.0361, abs=5e-4)


def test_paired_comparison_counts_each_cell():
    """Paired comparison counts each cell."""
    baseline = {"a": True, "b": True, "c": False, "d": False}
    other = {"a": True, "b": False, "c": True, "d": False}

    comparison = PairedComparison.from_outcomes(baseline, other)

    assert (comparison.both, comparison.lost, comparison.gained, comparison.neither) == (1, 1, 1, 1)
    assert comparison.net_change == 0


def test_paired_p_value_is_the_exact_mcnemar_test():
    """Paired p value is the exact mcnemar test."""
    # 1 task lost and 16 gained: two-sided exact binomial p = 2 * (1 + 17) / 2**17.
    comparison = PairedComparison(both=66, lost=1, gained=16, neither=14)

    assert comparison.p_value == pytest.approx(36 / 2**17, rel=1e-6)
    assert comparison.net_change == 15


def test_paired_p_value_is_one_when_nothing_changes():
    """Paired p value is one when nothing changes."""
    assert PairedComparison(both=5, lost=0, gained=0, neither=2).p_value == 1.0


def test_paired_comparison_rejects_different_task_sets():
    """Paired comparison rejects different task sets."""
    with pytest.raises(ValueError, match="same tasks"):
        PairedComparison.from_outcomes({"a": True}, {"b": True})


def test_paired_comparison_rejects_negative_counts():
    """Paired comparison rejects negative counts."""
    with pytest.raises(ValueError):
        PairedComparison(both=1, lost=-1, gained=0, neither=0)
