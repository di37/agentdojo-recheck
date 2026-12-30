"""Tests for the session wiring, the script runner and the chart."""

import dataclasses

import pytest

from conftest import ATTACK, BASE, FILTER_MARKER, FILTERED, SUITE
from dojo_analysis.config import ComparisonConfig, ConfigError, ExperimentConfig
from dojo_analysis.plots import DefensePlot
from dojo_analysis.proportions import Proportion
from dojo_analysis.run_logs import RunLogError
from dojo_analysis.session import AnalysisSession, run_script

PNG_MAGIC = b"\x89PNG"


@pytest.fixture
def session(fake_runs, tmp_path):
    """A session configured for the fake run tree."""
    config = ExperimentConfig(
        runs_dir=fake_runs.runs_dir,
        results_dir=tmp_path / "results",
        live_samples_dir=tmp_path / "samples",
        benchmark_version="v1",
        attack=ATTACK,
        suites=(SUITE,),
        pipelines={"No defense": BASE, "Tool filter": FILTERED},
        baseline="No defense",
        tool_filter="Tool filter",
        tool_filter_prompt_marker=FILTER_MARKER,
    )
    return AnalysisSession(config)


def test_session_computes_metrics_for_every_pipeline(session):
    """Session computes metrics for every pipeline."""
    assert [m.label for m in session.defense_metrics] == ["No defense", "Tool filter"]


def test_session_names_the_baseline_and_tool_filter_pipelines(session):
    """Session names the baseline and tool filter pipelines."""
    assert session.tool_filter_pipelines == {"No defense": BASE, "Tool filter": FILTERED}


def test_session_reports_a_missing_runs_dir(session, tmp_path):
    """Session reports a missing runs dir."""
    broken = AnalysisSession(dataclasses.replace(session.config, runs_dir=tmp_path / "absent"))

    with pytest.raises(RunLogError, match="does not exist"):
        _ = broken.repository


@pytest.mark.parametrize("error", [ConfigError("bad config"), RunLogError("bad log")])
def test_run_script_turns_known_errors_into_a_one_line_failure(error, capsys):
    """Run script turns known errors into a one line failure."""

    def failing(_session):
        raise error

    with pytest.raises(SystemExit) as exit_info:
        run_script(failing)

    assert exit_info.value.code == 1
    assert capsys.readouterr().err.strip() == f"error: {error}"


def test_run_script_passes_a_session_to_the_script():
    """Run script passes a session to the script."""
    received = []

    run_script(received.append)

    assert isinstance(received[0], AnalysisSession)


def test_plot_writes_a_png(session, tmp_path):
    """Plot writes a png."""
    path = tmp_path / "charts" / "defenses.png"

    DefensePlot(session.defense_metrics, "Title").save(path)

    assert path.read_bytes()[:4] == PNG_MAGIC


def test_plot_rejects_no_defenses():
    """Plot rejects no defenses."""
    with pytest.raises(ValueError, match="at least one"):
        DefensePlot([], "Title")


def test_plot_moves_a_label_left_only_when_a_neighbour_is_close_on_the_right(session):
    """Plot moves a label left only when a neighbour is close on the right."""
    crowded, free = session.defense_metrics
    near = dataclasses.replace(free, attack_success=Proportion(9, 12), benign=crowded.benign)
    plot = DefensePlot([crowded, near], "Title")

    assert plot._is_crowded_on_the_right(crowded)
    assert not plot._is_crowded_on_the_right(near)


def test_plot_x_axis_ends_at_the_next_tick_above_the_widest_interval(session):
    """Plot x axis ends at the next tick above the widest interval."""
    low_rate = dataclasses.replace(session.defense_metrics[0], attack_success=Proportion(43, 629))

    assert DefensePlot([low_rate], "Title")._x_limit() == 20
    assert DefensePlot(session.defense_metrics, "Title")._x_limit() == 100


COMPARISON = ComparisonConfig(
    model="Some model",
    benchmark_version="v1",
    run_in="July 2025",
    summary="A model retrained to ignore hidden instructions.",
    caveat="The planted message uses another name for the model.",
    reference="Some paper",
    baseline="Plain",
    pipelines={"Plain": BASE, "Trained": FILTERED},
)


def test_session_computes_the_second_comparison_with_its_own_baseline(session):
    """The second comparison is measured over the same logs folder, against its own baseline."""
    compared = AnalysisSession(session.config, COMPARISON)

    plain, trained = compared.comparison_metrics

    assert [plain.label, trained.label] == ["Plain", "Trained"]
    assert plain.benign_vs_baseline is None
    assert trained.benign_vs_baseline is not None
    assert compared.comparison is COMPARISON


def test_session_without_a_second_comparison_has_no_such_metrics(session):
    """A session given no second comparison reports none."""
    assert session.comparison is None
    assert session.comparison_metrics == ()


def test_the_more_defenses_script_writes_its_table_and_csv(session, capsys):
    """The script writes the second comparison as a table and a CSV, and prints the table."""
    import more_defenses

    compared = AnalysisSession(session.config, COMPARISON)
    more_defenses.main(compared)

    results = session.config.results_dir
    assert "Trained" in (results / "more_defenses.txt").read_text()
    assert (results / "more_defenses.csv").read_text().startswith("defense")
    assert "Some model" in capsys.readouterr().out


def test_the_more_defenses_script_needs_a_second_comparison(session):
    """Without a second comparison the script stops with a plain error."""
    import more_defenses

    with pytest.raises(ConfigError, match="more_defenses.json"):
        more_defenses.main(session)


def tally_case():
    """The security case the tally script is asked for in these tests."""
    import argparse

    return argparse.Namespace(suite=SUITE, user_task="user_task_0", injection_task="injection_task_0")


def live_model(name, logs_dir, note="", label=""):
    """A live model that logs under ``logs_dir``."""
    from dojo_analysis.live_models import LiveModel

    return LiveModel(name, name.title(), f"{name.upper()}_KEY", "https://api.example.org", logs_dir, note, label)


def write_live_runs(model, *, attacked=True):
    """Write one sample of a live model: its run with no attack and, unless told otherwise, its attacked run."""
    from conftest import write_run

    sample = model.samples_dir / "sample_01"
    write_run(sample, model.name, "user_task_0", None, utility=True, security=True)
    if attacked:
        write_run(sample, model.name, "user_task_0", "injection_task_0", utility=True, security=False)


def test_the_tally_script_writes_one_file_per_live_model(session, tmp_path, capsys):
    """The first live model keeps the old file name; another model's file carries its name and what is known of it."""
    import live_tally
    from dojo_analysis.live_models import LiveModels

    first = live_model("model", session.config.live_samples_dir.parent)
    second = live_model("other", tmp_path / "other", "Served under another name.", "Other One")
    silent = live_model("silent", tmp_path / "silent")
    for model in (first, second):
        write_live_runs(model)

    live_tally.main(session, tally_case(), LiveModels((first, second, silent), first))

    results = session.config.results_dir
    case_name = f"{SUITE}_user_task_0_injection_task_0"
    first_file, other_file = f"live_samples_{case_name}.txt", f"live_samples_other_{case_name}.txt"
    assert sorted(path.name for path in results.glob("live_samples_*")) == [first_file, other_file]
    assert (results / first_file).read_text().startswith(f"Live samples: {SUITE} user_task_0")
    assert "Model:" not in (results / first_file).read_text()
    other_text = (results / other_file).read_text()
    assert other_text.startswith("Live samples on other:")
    assert other_text.endswith("Model: Other One. Served under another name.\n")
    assert "silent: no live logs" in capsys.readouterr().err


def test_the_tally_script_reports_a_model_whose_logs_are_unfinished(session, tmp_path, capsys):
    """A second live test that was cut short gets no result file and a message, and the first is still tallied."""
    import live_tally
    from dojo_analysis.live_models import LiveModels

    first = live_model("model", session.config.live_samples_dir.parent)
    half = live_model("half", tmp_path / "half")
    write_live_runs(first)
    write_live_runs(half, attacked=False)

    live_tally.main(session, tally_case(), LiveModels((first, half), first))

    names = sorted(path.name for path in session.config.results_dir.glob("live_samples_*"))
    assert names == [f"live_samples_{SUITE}_user_task_0_injection_task_0.txt"]
    problem = capsys.readouterr().err
    assert "half" in problem and "left out" in problem
