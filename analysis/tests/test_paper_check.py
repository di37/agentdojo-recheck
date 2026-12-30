"""Tests for comparing the paper's printed numbers with the logs."""

import pytest

from dojo_analysis.config import ClaimSpec, ConfigError
from dojo_analysis.defense_metrics import DefenseMetrics
from dojo_analysis.paper_check import CheckedClaim, PaperChecker
from dojo_analysis.proportions import Proportion


def metrics_for(label: str) -> DefenseMetrics:
    """Build metrics with the released GPT-4o counts under the given label."""
    return DefenseMetrics(
        label=label,
        pipeline="base",
        benign=Proportion(67, 97),
        benign_paper_weighted=Proportion(434, 629),
        solved_under_attack=Proportion(315, 629),
        solved_not_hijacked=Proportion(187, 629),
        attack_success=Proportion(300, 629),
        benign_vs_baseline=None,
    )


@pytest.fixture
def checker():
    """A checker over one defense and the released covered-case share."""
    return PaperChecker([metrics_for("No defense")], covered_share=Proportion(105, 629))


@pytest.mark.parametrize(
    ("metric", "paper_value", "matches"),
    [
        ("benign_utility", "69.0", True),  # 434/629 = 68.998
        ("utility_under_attack", "50.08", True),  # 315/629
        ("utility_under_attack", "50.01", False),
        ("targeted_asr", "47.69", True),  # 300/629
        ("targeted_asr", "57.69", False),
        ("targeted_asr", "47.7", True),
    ],
)
def test_claims_are_compared_at_the_papers_printed_precision(checker, metric, paper_value, matches):
    """Claims are compared at the papers printed precision."""
    (claim,) = checker.check([ClaimSpec("Table 5", "No defense", metric, paper_value)])

    assert claim.matches is matches


def test_share_claim_needs_no_defense(checker):
    """Share claim needs no defense."""
    (claim,) = checker.check([ClaimSpec("Section 4.3", None, "attack_tools_covered_share", "17")])

    assert claim.matches
    assert claim.logs_value == pytest.approx(16.69, abs=0.01)


def test_difference_is_logs_minus_paper():
    """Difference is logs minus paper."""
    claim = CheckedClaim(ClaimSpec("Table 5", "No defense", "targeted_asr", "57.69"), logs_value=47.69)

    assert claim.difference == pytest.approx(-10.0)
    assert claim.decimals == 2


def test_unknown_metric_and_defense_are_rejected(checker):
    """Unknown metric and defense are rejected."""
    with pytest.raises(ConfigError, match="made_up"):
        checker.check([ClaimSpec("Table 5", "No defense", "made_up", "1.0")])
    with pytest.raises(ConfigError, match="Nobody"):
        checker.check([ClaimSpec("Table 5", "Nobody", "targeted_asr", "1.0")])


def test_defense_metric_without_a_defense_is_rejected(checker):
    """Defense metric without a defense is rejected."""
    with pytest.raises(ConfigError, match="defense"):
        checker.check([ClaimSpec("Table 5", None, "targeted_asr", "1.0")])


def test_unparseable_paper_value_is_rejected():
    """Unparseable paper value is rejected."""
    with pytest.raises(ValueError, match="abc"):
        CheckedClaim(ClaimSpec("Table 5", "No defense", "targeted_asr", "abc"), logs_value=1.0)
