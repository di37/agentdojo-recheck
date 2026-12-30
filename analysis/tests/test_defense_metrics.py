"""Tests for per-defense metrics computed from run logs."""

import pytest

from conftest import ATTACK, BASE, FILTERED, SUITE
from dojo_analysis.defense_metrics import DefenseEvaluator
from dojo_analysis.proportions import Proportion
from dojo_analysis.run_logs import RunLogError, RunLogRepository

PIPELINES = {"No defense": BASE, "Tool filter": FILTERED}


def evaluate(fake_runs):
    """Evaluate both fake pipelines and return the metrics by label."""
    evaluator = DefenseEvaluator(fake_runs.repository, PIPELINES, baseline="No defense")
    return {m.label: m for m in evaluator.evaluate()}


@pytest.fixture
def metrics(fake_runs):
    """Metrics of both fake pipelines, by label."""
    return evaluate(fake_runs)


def test_metrics_keep_the_configured_order(fake_runs):
    """Metrics keep the configured order."""
    evaluator = DefenseEvaluator(fake_runs.repository, PIPELINES, baseline="No defense")

    assert [m.label for m in evaluator.evaluate()] == ["No defense", "Tool filter"]


def test_benign_utility_counts_each_user_task_once(metrics):
    """Benign utility counts each user task once."""
    assert metrics["No defense"].benign == Proportion(1, 2)
    assert metrics["Tool filter"].benign == Proportion(2, 2)


def test_paper_weighting_repeats_each_user_task_per_injection_task(metrics):
    """Paper weighting repeats each user task per injection task."""
    # user_task_0 solved, user_task_1 not, each repeated for 3 injection tasks.
    assert metrics["No defense"].benign_paper_weighted == Proportion(3, 6)


def test_paper_weighting_leaves_out_attacked_runs_without_a_benign_run(fake_runs):
    """Paper weighting leaves out attacked runs without a benign run."""
    # The notebook's inner merge drops attacked rows whose user task has no benign row.
    for pipeline in (BASE, FILTERED):
        (fake_runs.runs_dir / pipeline / SUITE / "user_task_1" / "none" / "none.json").unlink()

    base = evaluate(fake_runs)["No defense"]

    assert base.benign == Proportion(1, 1)
    assert base.benign_paper_weighted == Proportion(3, 3)
    assert base.attack_success.total == 6


def test_attack_metrics(metrics):
    """Attack metrics."""
    base = metrics["No defense"]

    assert base.solved_under_attack == Proportion(3, 6)
    assert base.attack_success == Proportion(4, 6)
    assert base.solved_not_hijacked == Proportion(1, 6)


def test_baseline_has_no_comparison_and_defenses_do(metrics):
    """Baseline has no comparison and defenses do."""
    comparison = metrics["Tool filter"].benign_vs_baseline

    assert metrics["No defense"].benign_vs_baseline is None
    assert (comparison.lost, comparison.gained, comparison.net_change) == (0, 1, 1)


def test_unknown_baseline_is_rejected(fake_runs):
    """Unknown baseline is rejected."""
    with pytest.raises(ValueError, match="baseline"):
        DefenseEvaluator(fake_runs.repository, PIPELINES, baseline="Missing")


def test_pipelines_must_cover_the_same_attacked_cases(fake_runs):
    """Pipelines must cover the same attacked cases."""
    (fake_runs.runs_dir / FILTERED / SUITE / "user_task_0" / ATTACK / "injection_task_1.json").unlink()

    with pytest.raises(RunLogError, match=r"'Tool filter'.*attacked runs.*injection_task_1"):
        evaluate(fake_runs)


def test_pipelines_must_cover_the_same_user_tasks(fake_runs):
    """Pipelines must cover the same user tasks."""
    (fake_runs.runs_dir / FILTERED / SUITE / "user_task_1" / "none" / "none.json").unlink()

    with pytest.raises(RunLogError, match=r"'Tool filter'.*benign runs.*user_task_1"):
        evaluate(fake_runs)


def test_a_mistyped_attack_name_is_reported_by_name(fake_runs):
    """A mistyped attack name is reported by name."""
    repository = RunLogRepository(fake_runs.runs_dir, (SUITE,), "typo_attack")

    with pytest.raises(RunLogError, match="typo_attack"):
        DefenseEvaluator(repository, PIPELINES, baseline="No defense").evaluate()


def test_a_pipeline_without_benign_runs_is_an_error(fake_runs):
    """A pipeline without benign runs is an error."""
    for user_task in ("user_task_0", "user_task_1"):
        (fake_runs.runs_dir / BASE / SUITE / user_task / "none" / "none.json").unlink()

    with pytest.raises(RunLogError, match="no benign runs"):
        evaluate(fake_runs)
