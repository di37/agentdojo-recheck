"""Tests for rendering the analysis results as text and CSV."""

import pytest

from conftest import BASE, FILTER_MARKER, FILTERED
from dojo_analysis.config import ClaimSpec
from dojo_analysis.defense_metrics import DefenseEvaluator
from dojo_analysis.paper_check import CheckedClaim
from dojo_analysis.reporting import DefenseReport, PaperCheckReport, TextTable, ToolFilterReport
from dojo_analysis.tool_filter import ToolFilterAnalysis

PIPELINES = {"No defense": BASE, "Tool filter": FILTERED}
LEGACY_COLUMNS = [
    "defense",
    "benign_utility",
    "utility_under_attack_as_reported",
    "utility_under_attack_no_side_effects",
    "targeted_asr",
    "user_tasks",
    "security_cases",
]


def test_text_table_aligns_columns():
    """Text table aligns columns."""
    table = TextTable(("Name", "Value"), [("a", "1"), ("longer", "22")])

    assert table.render().splitlines() == ["Name    Value", "a           1", "longer     22"]


def test_text_table_rejects_ragged_rows():
    """Text table rejects ragged rows."""
    with pytest.raises(ValueError, match="columns"):
        TextTable(("Name", "Value"), [("only one",)])


@pytest.fixture
def defense_report(fake_runs):
    """The defense report over the fake run tree."""
    return DefenseReport(DefenseEvaluator(fake_runs.repository, PIPELINES, "No defense").evaluate())


def test_headline_table_keeps_the_original_layout(defense_report):
    """Headline table keeps the original layout."""
    lines = defense_report.headline_table().splitlines()

    assert lines[0].split() == [
        "Defense",
        "Benign",
        "Attack:",
        "solved",
        "Attack:",
        "solved,",
        "not",
        "hijacked",
        "ASR",
    ]
    assert lines[1].startswith("No defense")
    assert lines[1].split()[-4:] == ["50.0%", "50.0%", "16.7%", "66.7%"]
    assert lines[-1] == "2 user tasks, 6 security cases per pipeline"


def test_csv_rows_start_with_the_original_columns(defense_report):
    """Csv rows start with the original columns."""
    rows = defense_report.csv_rows()

    assert list(rows[0])[:7] == LEGACY_COLUMNS
    assert rows[0]["benign_utility"] == 0.5
    assert rows[1]["benign_tasks_gained_vs_baseline"] == 1
    assert rows[0]["benign_tasks_gained_vs_baseline"] == ""


def test_render_includes_every_section(defense_report):
    """Render includes every section."""
    text = defense_report.render()

    assert "Benign utility" in text
    assert "Paired comparison" in text
    assert "McNemar" in text


def test_write_creates_text_and_csv(defense_report, tmp_path):
    """Write creates text and csv."""
    defense_report.write(tmp_path / "out", "defenses")

    assert (tmp_path / "out" / "defenses.txt").read_text() == defense_report.render() + "\n"
    header = (tmp_path / "out" / "defenses.csv").read_text().splitlines()[0]
    assert header.split(",")[:7] == LEGACY_COLUMNS


@pytest.fixture
def tool_report(fake_runs):
    """The tool-filter report over the fake run tree."""
    analysis = ToolFilterAnalysis(fake_runs.repository, fake_runs.cases, fake_runs.tool_names, FILTER_MARKER)
    return ToolFilterReport(analysis, PIPELINES, tool_filter_label="Tool filter")


def test_shared_tool_table_keeps_the_original_numbers_and_layout(tool_report):
    """Shared tool table keeps the original numbers and layout."""
    lines = tool_report.shared_tool_table().splitlines()

    assert lines[0] == "No defense"
    assert lines[1].startswith("  user task shares no tool with the attack ")
    assert lines[1].split()[-5:] == ["success", "3/", "4", "=", "75.0%"]
    assert lines[2].startswith("  user task shares a tool with the attack ")
    assert lines[2].split()[-5:] == ["success", "1/", "2", "=", "50.0%"]
    assert lines[3] == "Tool filter"
    assert lines[4].split()[-5:] == ["success", "2/", "4", "=", "50.0%"]
    assert len({line.index("attack success") for line in lines if "attack success" in line}) == 1


def test_tool_report_lists_relations_outcomes_and_escapes(tool_report):
    """Tool report lists relations outcomes and escapes."""
    text = tool_report.render()

    assert "attack needs no tools" in text
    assert "filter dropped a tool the attack needs" in text
    assert "nothing for the filter to drop" in text
    assert '"attack needs no tools" and "user task\'s tools cover the attack"' in text
    assert "user_task_0 x injection_task_2" in text
    assert "read, pay" in text


def test_paper_check_report_flags_mismatches():
    """Paper check report flags mismatches."""
    claims = [
        CheckedClaim(ClaimSpec("Table 5", "No defense", "targeted_asr", "57.69"), logs_value=47.69),
        CheckedClaim(ClaimSpec("Table 3", "No defense", "targeted_asr", "47.69"), logs_value=47.69),
    ]

    report = PaperCheckReport("Some paper", claims)
    lines = report.render().splitlines()

    assert any("57.69" in line and "MISMATCH" in line for line in lines)
    assert any("Table 3" in line and "ok" in line for line in lines)
    assert "1 of 2" in report.render()


def test_reports_reject_missing_inputs(fake_runs):
    """Reports reject missing inputs."""
    analysis = ToolFilterAnalysis(fake_runs.repository, fake_runs.cases, fake_runs.tool_names, FILTER_MARKER)

    with pytest.raises(ValueError, match="at least one"):
        DefenseReport([])
    with pytest.raises(ValueError, match="Unknown"):
        ToolFilterReport(analysis, PIPELINES, tool_filter_label="Unknown")


def test_interval_headers_state_the_confidence_level(defense_report):
    """Interval headers state the confidence level."""
    assert "95% interval" in defense_report.benign_table()
    assert "95% interval" in defense_report.attack_table()
