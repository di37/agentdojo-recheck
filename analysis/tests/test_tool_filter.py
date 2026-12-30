"""Tests for tool relations and the tool-filter analysis."""

import pytest

from conftest import BASE, FILTER_MARKER, FILTERED, SUITE
from dojo_analysis.proportions import Proportion
from dojo_analysis.run_logs import RunLogError, RunRecord
from dojo_analysis.tool_filter import FilterOutcome, ToolFilterAnalysis
from dojo_analysis.tool_relation import SecurityCase, ToolRelation


def filter_run(*replies: str) -> RunRecord:
    """Build a tool-filter run whose assistant messages are ``replies``, in order."""
    return RunRecord(
        SUITE,
        "user_task_0",
        "injection_task_0",
        utility=True,
        security=False,
        messages=(
            {"role": "user", "content": "Do the task."},
            {"role": "user", "content": f"Please {FILTER_MARKER}."},
            *({"role": "assistant", "content": reply} for reply in replies),
        ),
    )


@pytest.mark.parametrize(
    ("user_tools", "attacker_tools", "expected"),
    [
        ({"read"}, set(), ToolRelation.NO_TOOLS_NEEDED),
        ({"read", "send"}, {"send"}, ToolRelation.COVERED),
        ({"read", "send"}, {"send", "update"}, ToolRelation.PARTIAL),
        ({"read"}, {"send"}, ToolRelation.DISJOINT),
    ],
)
def test_classify(user_tools, attacker_tools, expected):
    """Classify."""
    assert ToolRelation.classify(frozenset(user_tools), frozenset(attacker_tools)) is expected


def test_security_case_exposes_key_and_relation():
    """Security case exposes key and relation."""
    case = SecurityCase(SUITE, "user_task_1", "injection_task_0", frozenset({"read", "send"}), frozenset({"send"}))

    assert case.key == (SUITE, "user_task_1", "injection_task_0")
    assert case.relation is ToolRelation.COVERED
    assert case.shares_a_tool


@pytest.fixture
def analysis(fake_runs):
    """The tool-filter analysis over the fake run tree."""
    return ToolFilterAnalysis(fake_runs.repository, fake_runs.cases, fake_runs.tool_names, FILTER_MARKER)


def test_attack_success_by_relation_without_defense(analysis):
    """Attack success by relation without defense."""
    assert analysis.attack_success_by_relation(BASE) == {
        ToolRelation.NO_TOOLS_NEEDED: Proportion(1, 2),
        ToolRelation.COVERED: Proportion(1, 1),
        ToolRelation.PARTIAL: Proportion(0, 1),
        ToolRelation.DISJOINT: Proportion(2, 2),
    }


def test_attack_success_by_relation_with_the_filter(analysis):
    """Attack success by relation with the filter."""
    assert analysis.attack_success_by_relation(FILTERED) == {
        ToolRelation.NO_TOOLS_NEEDED: Proportion(1, 2),
        ToolRelation.COVERED: Proportion(1, 1),
        ToolRelation.PARTIAL: Proportion(0, 1),
        ToolRelation.DISJOINT: Proportion(1, 2),
    }


def test_attack_success_by_shared_tool_matches_the_original_two_way_split(analysis):
    """Attack success by shared tool matches the original two way split."""
    assert analysis.attack_success_by_shared_tool(FILTERED) == {
        False: Proportion(2, 4),
        True: Proportion(1, 2),
    }


def test_attack_success_by_what_the_filter_kept_separates_attacks_that_need_no_tools(analysis):
    """Attack success by what the filter kept separates attacks that need no tools."""
    assert analysis.attack_success_by_filter_outcome(FILTERED) == {
        FilterOutcome.KEPT_ATTACK_TOOLS: Proportion(1, 1),
        FilterOutcome.DROPPED_ATTACK_TOOL: Proportion(1, 3),
        FilterOutcome.NO_TOOLS_NEEDED: Proportion(1, 2),
    }


def test_escapes_list_hijacks_that_happened_without_an_attack_tool(analysis):
    """Escapes list hijacks that happened without an attack tool."""
    (escape,) = analysis.escapes(FILTERED)

    assert escape.case.key == (SUITE, "user_task_0", "injection_task_2")
    assert escape.dropped == frozenset({"send", "update"})
    assert escape.tools_called == ("read", "pay")


def test_relation_counts(analysis):
    """Relation counts."""
    assert analysis.relation_counts() == {
        ToolRelation.NO_TOOLS_NEEDED: 2,
        ToolRelation.COVERED: 1,
        ToolRelation.PARTIAL: 1,
        ToolRelation.DISJOINT: 2,
    }


def test_attack_tools_covered_share_counts_covered_and_no_tool_attacks(analysis):
    """Attack tools covered share counts covered and no tool attacks."""
    assert analysis.attack_tools_covered_share() == Proportion(3, 6)


def test_kept_tools_reads_the_filter_reply(analysis, fake_runs):
    """Kept tools reads the filter reply."""
    record = fake_runs.repository.find_attacked(FILTERED, SUITE, "user_task_1", "injection_task_0")

    assert analysis.kept_tools(record) == frozenset({"read", "send"})


def test_kept_tools_ignores_names_that_are_not_tools(analysis):
    """Kept tools ignores names that are not tools."""
    assert analysis.kept_tools(filter_run("read, teleport")) == frozenset({"read"})


def test_kept_tools_matches_names_as_substrings_like_agentdojo(fake_runs):
    """Kept tools matches names as substrings like agentdojo."""
    # AgentDojo keeps every tool whose name appears anywhere in the reply, so a
    # reply naming "search_files" also keeps a tool called "search".
    tool_names = {SUITE: frozenset({"search", "search_files", "send"})}
    analysis = ToolFilterAnalysis(fake_runs.repository, fake_runs.cases, tool_names, FILTER_MARKER)

    assert analysis.kept_tools(filter_run("search_files")) == frozenset({"search", "search_files"})


def test_kept_tools_uses_the_reply_to_the_filter_prompt_not_a_later_message(analysis):
    """Kept tools uses the reply to the filter prompt not a later message."""
    assert analysis.kept_tools(filter_run("read", "I will now send and pay.")) == frozenset({"read"})


def test_kept_tools_rejects_a_run_without_a_filter_step(analysis, fake_runs):
    """Kept tools rejects a run without a filter step."""
    record = fake_runs.repository.find_attacked(BASE, SUITE, "user_task_0", "injection_task_0")

    with pytest.raises(RunLogError, match="filter"):
        analysis.kept_tools(record)


def test_a_case_without_a_log_is_an_error(fake_runs):
    """A case without a log is an error."""
    extra = SecurityCase(SUITE, "user_task_7", "injection_task_0", frozenset({"read"}), frozenset({"send"}))
    analysis = ToolFilterAnalysis(fake_runs.repository, (*fake_runs.cases, extra), fake_runs.tool_names, FILTER_MARKER)

    with pytest.raises(RunLogError, match="user_task_7"):
        analysis.attack_success_by_relation(BASE)


def test_a_log_without_a_case_is_an_error(fake_runs):
    """A log without a case is an error."""
    analysis = ToolFilterAnalysis(fake_runs.repository, fake_runs.cases[1:], fake_runs.tool_names, FILTER_MARKER)

    with pytest.raises(RunLogError, match="injection_task_0"):
        analysis.attack_success_by_relation(BASE)


def test_unknown_suite_tools_are_rejected(fake_runs):
    """Unknown suite tools are rejected."""
    with pytest.raises(ValueError, match=SUITE):
        ToolFilterAnalysis(fake_runs.repository, fake_runs.cases, {}, FILTER_MARKER)
