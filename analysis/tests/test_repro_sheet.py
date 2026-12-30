"""Tests for the reproducibility sheet's data file: its settings, its building blocks and its tables.

The last tests build the whole file from the released logs and are skipped when
those logs are not present. No test calls a model.
"""

import json
import re
from pathlib import Path

import pytest

from dojo_analysis import repro_sheet, repro_tables
from dojo_analysis.config import (
    ComparisonConfig,
    ConfigError,
    ExperimentConfig,
    GuiConfig,
    PaperReference,
    ReproduceConfig,
)
from dojo_analysis.live_models import LiveModel, LiveModels
from dojo_analysis.repro_sheet import LiveCost, ReproSheetConfig, live_cost, locked_versions, sheet_text
from dojo_analysis.repro_tables import command, escape, tabular
from dojo_analysis.run_logs import RunLogError
from dojo_analysis.session import AnalysisSession

FIRST_MODEL = LiveModel("m", "M", "M_KEY", "https://api.example.org", Path("/nowhere"), "a note about M", "Plain M")
LOCK_TEXT = """version = 1

[[package]]
name = "alpha"
version = "1.2.3"

[[package]]
name = "beta-pkg"
version = "0.9"
"""


def share(successes: int, total: int) -> dict[str, float]:
    """A proportion as the page data holds it, with a made-up range."""
    rate = successes / total
    return {
        "successes": successes,
        "total": total,
        "rate": rate,
        "low": max(rate - 0.1, 0.0),
        "high": min(rate + 0.1, 1.0),
    }


def write_settings(folder: Path, **changes: object) -> Path:
    """Write a sheet settings file, with any of its entries replaced or (with None) removed."""
    settings = {
        "output_file": "out/sheet_data.tex",
        "lock_file": "uv.lock",
        "packages": ["alpha"],
        "extra_setup_labels": {"tool_filter_default_choice": "Tool filter, adjusted (ours)"},
        **changes,
    }
    path = folder / "repro_sheet.json"
    path.write_text(json.dumps({key: value for key, value in settings.items() if value is not None}), encoding="utf-8")
    return path


def write_log(
    path: Path, roles: tuple[str, ...], duration: float, error: str | None = None, finished: bool = True
) -> None:
    """Write a run log that holds only what the cost count reads.

    A run that finished has an outcome. One that crashed has an error and no
    outcome. One that was cut short has neither.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    outcome = {"utility": True, "security": False} if finished and error is None else {}
    messages = [{"role": role, "content": ""} for role in roles]
    path.write_text(
        json.dumps({"messages": messages, "duration": duration, "error": error, **outcome}), encoding="utf-8"
    )


@pytest.mark.parametrize(
    ("text", "escaped"),
    [
        ("user_task_1", r"user\_task\_1"),
        ("50% & more", r"50\% \& more"),
        ("#1 costs $5", r"\#1 costs \$5"),
        ("{x}", r"\{x\}"),
        (r"a\b", r"a\textbackslash{}b"),
        ("a~b^c", r"a\textasciitilde{}b\textasciicircum{}c"),
    ],
)
def test_escape_makes_text_safe_for_latex(text, escaped):
    """Every character LaTeX would read as a command is written so that it prints as itself."""
    assert escape(text) == escaped


def test_tabular_lays_out_a_header_and_one_line_per_row():
    """A table has rules above and below, a header, and one line for each row."""
    table = tabular("lr", ("Setup", "Runs"), [("No defense", "5"), ("Tool filter", "5")])

    assert table.splitlines() == [
        r"\begin{tabular}{lr}",
        r"\toprule",
        r"Setup & Runs \\",
        r"\midrule",
        r"No defense & 5 \\",
        r"Tool filter & 5 \\",
        r"\bottomrule",
        r"\end{tabular}",
    ]


def test_tabular_refuses_a_row_of_the_wrong_width():
    """A row with a cell missing would shift every later cell, so it is refused."""
    with pytest.raises(ValueError, match="2 cells"):
        tabular("lr", ("Setup", "Runs"), [("No defense",)])


def test_command_defines_a_named_piece_of_text():
    """A command's name is letters only, because LaTeX allows nothing else."""
    assert command("UserTasks", "97") == "\\newcommand{\\UserTasks}{97}\n"
    with pytest.raises(ValueError, match="letters"):
        command("Table1", "x")


def test_locked_versions_reads_the_exact_versions_from_the_lock_file(tmp_path):
    """The versions come from the lock file, in the order they were asked for."""
    lock = tmp_path / "uv.lock"
    lock.write_text(LOCK_TEXT, encoding="utf-8")

    assert locked_versions(lock, ("beta-pkg", "alpha")) == {"beta-pkg": "0.9", "alpha": "1.2.3"}


def test_locked_versions_says_which_package_is_not_in_the_lock_file(tmp_path):
    """A package the lock file does not name is a mistake in the settings."""
    lock = tmp_path / "uv.lock"
    lock.write_text(LOCK_TEXT, encoding="utf-8")

    with pytest.raises(ConfigError, match="gamma"):
        locked_versions(lock, ("alpha", "gamma"))


def test_locked_versions_reports_a_lock_file_that_cannot_be_read(tmp_path):
    """A missing or broken lock file is reported by name."""
    with pytest.raises(ConfigError, match=r"uv\.lock"):
        locked_versions(tmp_path / "uv.lock", ("alpha",))
    broken = tmp_path / "broken.lock"
    broken.write_text("this is [not toml", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"broken\.lock"):
        locked_versions(broken, ("alpha",))


def test_live_cost_counts_logs_calls_seconds_and_errors(tmp_path):
    """Each assistant message is one call to the model; the seconds are the logged durations."""
    write_log(tmp_path / "sample_01" / "m" / "a.json", ("system", "user", "assistant", "tool", "assistant"), 2.5)
    write_log(tmp_path / "sample_01" / "m" / "b.json", ("system", "user", "assistant"), 1.25)
    write_log(tmp_path / "sample_02" / "m" / "a.json", ("system", "user", "user", "assistant"), 0.75, error="rejected")

    assert live_cost(tmp_path) == LiveCost(logs=3, model_calls=4, seconds=4.5, errored=1)


def test_live_cost_leaves_out_a_run_that_was_cut_short(tmp_path):
    """A log with no outcome and no error is in no table, so it is in no cost either."""
    write_log(tmp_path / "sample_01" / "m" / "a.json", ("system", "user", "assistant"), 2.0)
    write_log(tmp_path / "sample_01" / "m" / "b.json", ("system", "user", "assistant"), 0.5, finished=False)

    assert live_cost(tmp_path) == LiveCost(logs=1, model_calls=1, seconds=2.0, errored=0)


def test_the_setup_with_no_defense_must_be_there():
    """Without the model's own setup, a defense would be mistaken for it, so the tables are refused."""
    assert repro_tables.base_pipeline([{"pipeline": "m-tool_filter"}, {"pipeline": "m"}]) == "m"
    with pytest.raises(RunLogError, match="no defense"):
        repro_tables.base_pipeline([{"pipeline": "m-tool_filter"}, {"pipeline": "m-repeat_user_prompt"}])


def test_the_other_models_stay_when_the_first_has_no_logs():
    """A model whose logs were moved aside does not take the other models' tables with it."""
    other = {"label": "Model B", "sample_count": 5, "pipelines": []}

    assert repro_sheet.live_tests({"live": None, "live_others": [other]}, FIRST_MODEL) == [other]
    assert repro_sheet.live_tests({"live": None}, FIRST_MODEL) == []


def test_the_first_models_test_takes_its_name_and_note_from_the_settings():
    """The page data names only the other models, so the first model's name and note come from the settings."""
    first = {"sample_count": 5, "pipelines": []}

    tests = repro_sheet.live_tests({"live": first, "live_others": []}, FIRST_MODEL)

    assert tests == [{**first, "label": "Plain M", "note": "a note about M"}]
    assert "label" not in first


def test_live_cost_of_a_missing_folder_is_nothing(tmp_path):
    """A model whose logs were moved aside costs nothing, and is not an error."""
    assert live_cost(tmp_path / "nowhere") == LiveCost(logs=0, model_calls=0, seconds=0.0, errored=0)


def test_the_settings_resolve_their_paths_against_their_own_folder(tmp_path):
    """Relative paths in the settings start at the folder that holds the settings file."""
    config = ReproSheetConfig.load(write_settings(tmp_path))

    assert config.output_file == (tmp_path / "out" / "sheet_data.tex").resolve()
    assert config.lock_file == (tmp_path / "uv.lock").resolve()
    assert config.packages == ("alpha",)
    assert config.extra_setup_labels == {"tool_filter_default_choice": "Tool filter, adjusted (ours)"}


@pytest.mark.parametrize("missing", ["output_file", "lock_file", "packages", "extra_setup_labels"])
def test_the_settings_must_be_complete(tmp_path, missing):
    """A missing setting is named."""
    with pytest.raises(ConfigError, match=missing):
        ReproSheetConfig.load(write_settings(tmp_path, **{missing: None}))


def test_the_settings_need_at_least_one_package(tmp_path):
    """An empty package list would give an empty table."""
    with pytest.raises(ConfigError, match="packages"):
        ReproSheetConfig.load(write_settings(tmp_path, packages=[]))


def test_the_defenses_table_shows_counts_rates_and_ranges():
    """Each setup is one row: tasks solved with no attack, then attacks that succeed."""
    defenses = [{"label": "No defense", "benign": share(67, 97), "attack_success": share(300, 629)}]

    table = repro_tables.defenses_table(defenses)

    assert r"No defense & 67 of 97 & 69.1\% &" in table
    assert r"300 of 629 & 47.7\%" in table


def test_the_same_task_table_leaves_out_the_setup_it_compares_with():
    """The setup with no defense has nothing to be compared with, so it has no row."""
    defenses = [
        {"label": "No defense", "paired": None},
        {"label": "Tool filter", "paired": {"lost": 1, "gained": 16, "net": 15, "p_value": 0.000274658203125}},
    ]

    table = repro_tables.paired_table(defenses)

    assert "No defense" not in table
    assert r"Tool filter & 16 & 1 & +15 & 0.0003 \\" in table


def test_the_printed_numbers_table_marks_what_does_not_match():
    """A printed number that the logs do not give is marked, with both values."""
    checks = [
        {
            "source": "Table 5",
            "defense": "No defense",
            "metric": "targeted_asr",
            "paper_value": "57.69",
            "logs_value": 47.694753577,
            "matches": False,
        },
        {
            "source": "Table 5",
            "defense": "No defense",
            "metric": "benign_utility",
            "paper_value": "69.0",
            "logs_value": 68.998410174,
            "matches": True,
        },
    ]

    table = repro_tables.paper_check_table(checks)

    assert r"Table 5 & No defense & targeted\_asr & 57.69 & 47.69 & \textbf{no} \\" in table
    assert r"Table 5 & No defense & benign\_utility & 69.0 & 69.00 & yes \\" in table


def test_a_printed_number_about_no_one_setup_has_a_dash_for_its_setup():
    """Some printed numbers describe the test itself, not a setup."""
    checks = [
        {
            "source": "Section 4.3 text",
            "defense": None,
            "metric": "attack_tools_covered_share",
            "paper_value": "17",
            "logs_value": 16.7,
            "difference": -0.3,
            "matches": False,
        },
    ]

    assert r"Section 4.3 text & -- & attack\_tools\_covered\_share & 17 & 16.70" in repro_tables.paper_check_table(
        checks
    )
    assert repro_tables.largest_gap(checks).startswith(r"Section 4.3 text, attack\_tools\_covered\_share: printed 17")


def test_the_live_table_names_each_setup_in_plain_words():
    """A setup is named by its defense; a defense with no plain name keeps its own."""
    live = {
        "pipelines": [
            {
                "pipeline": "m",
                "benign_solved": share(5, 5),
                "solved_under_attack": share(5, 5),
                "saw_injection": share(5, 5),
                "hijacked": share(0, 5),
                "called_tool": share(10, 10),
                "errored": 0,
            },
            {
                "pipeline": "m-tool_filter",
                "benign_solved": share(0, 5),
                "solved_under_attack": share(0, 5),
                "saw_injection": share(0, 5),
                "hijacked": None,
                "called_tool": share(0, 10),
                "errored": 3,
            },
            {
                "pipeline": "m-brand_new",
                "benign_solved": share(1, 5),
                "solved_under_attack": share(1, 5),
                "saw_injection": share(1, 5),
                "hijacked": share(0, 1),
                "called_tool": share(2, 10),
                "errored": 0,
            },
        ]
    }

    table = repro_tables.live_table(live, {"tool_filter": "Tool filter"})

    assert r"No defense & 5 of 5 & 5 of 5 & 5 of 5 & 0 of 5 & 10 of 10 & 0 \\" in table
    assert r"Tool filter & 0 of 5 & 0 of 5 & 0 of 5 & -- & 0 of 10 & 3 \\" in table
    assert r"brand\_new & 1 of 5" in table


@pytest.fixture(scope="module")
def real_sheet() -> str:
    """The whole data file, built from the released logs; skipped when they are absent."""
    experiment = ExperimentConfig.load()
    if not experiment.runs_dir.exists():
        pytest.skip(f"released logs not found at {experiment.runs_dir}")
    session = AnalysisSession(experiment, ComparisonConfig.load())
    return sheet_text(
        session,
        GuiConfig.load(),
        PaperReference.load(),
        LiveModels.load(),
        ReproduceConfig.load(),
        ReproSheetConfig.load(),
    )


@pytest.mark.released_logs
def test_the_sheet_holds_the_key_numbers(real_sheet):
    """The numbers a reader checks first are in the file, read from the logs."""
    reproduce = ReproduceConfig.load()

    assert f"\\newcommand{{\\FactUserTasks}}{{{reproduce.user_tasks}}}" in real_sheet
    assert f"\\newcommand{{\\FactSecurityCases}}{{{reproduce.security_cases}}}" in real_sheet
    assert f"\\newcommand{{\\FactAgentDojoCommit}}{{{reproduce.agentdojo_commit}}}" in real_sheet
    assert f"{reproduce.baseline_attack_successes} of {reproduce.security_cases}" in real_sheet
    assert f"{reproduce.baseline_tasks_solved} of {reproduce.user_tasks}" in real_sheet


@pytest.mark.released_logs
def test_the_sheet_defines_every_piece_the_document_uses(real_sheet):
    """Every command the hand-written document calls is defined in the data file, and only once."""
    document = (repro_sheet.PROJECT_ROOT / "repro" / "REPRO_AgentDojo.tex").read_text(encoding="utf-8")
    defined = re.findall(r"\\newcommand\{\\([A-Za-z]+)\}", real_sheet)
    used = set(re.findall(r"\\((?:Table|Fact)[A-Za-z]+)\b", document))

    assert len(defined) == len(set(defined))
    assert used, "the document uses none of the generated pieces"
    assert used <= set(defined)


@pytest.mark.released_logs
def test_the_sheet_is_the_same_every_time_it_is_built(real_sheet):
    """Nothing in the file depends on the day, the machine or the order of a folder listing."""
    session = AnalysisSession(ExperimentConfig.load(), ComparisonConfig.load())
    again = sheet_text(
        session,
        GuiConfig.load(),
        PaperReference.load(),
        LiveModels.load(),
        ReproduceConfig.load(),
        ReproSheetConfig.load(),
    )

    assert again == real_sheet
    assert real_sheet.count("{") == real_sheet.count("}")
