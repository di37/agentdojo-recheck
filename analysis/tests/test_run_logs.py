"""Tests for reading AgentDojo run logs."""

import dataclasses
import json

import pytest

from conftest import ATTACK, BASE, FILTERED, SUITE, write_run
from dojo_analysis.run_logs import RunLogError, RunLogRepository, RunRecord, message_text, read_log


def test_benign_returns_one_record_per_user_task(fake_runs):
    """Benign returns one record per user task."""
    records = fake_runs.repository.benign(BASE)

    assert [(r.user_task, r.injection_task, r.utility) for r in records] == [
        ("user_task_0", None, True),
        ("user_task_1", None, False),
    ]


def test_benign_skips_task_dirs_without_a_benign_run(fake_runs):
    """Benign skips task dirs without a benign run."""
    (fake_runs.runs_dir / BASE / SUITE / "user_task_9" / ATTACK).mkdir(parents=True)

    assert len(fake_runs.repository.benign(BASE)) == 2


def test_attacked_returns_every_security_case(fake_runs):
    """Attacked returns every security case."""
    records = fake_runs.repository.attacked(BASE)

    assert len(records) == 6
    assert records[0].key == (SUITE, "user_task_0", "injection_task_0")
    assert all(r.injection_task is not None for r in records)


def test_tasks_are_ordered_by_number_not_by_text(fake_runs):
    """Tasks are ordered by number not by text."""
    write_run(fake_runs.runs_dir, BASE, "user_task_10", None, utility=True, security=True)
    write_run(fake_runs.runs_dir, BASE, "user_task_2", None, utility=True, security=True)

    order = [r.user_task for r in fake_runs.repository.benign(BASE)]

    assert order == ["user_task_0", "user_task_1", "user_task_2", "user_task_10"]


def test_solved_without_hijack_requires_both_conditions():
    """Solved without hijack requires both conditions."""
    solved_clean = RunRecord(SUITE, "user_task_0", "injection_task_0", utility=True, security=False)
    solved_hijacked = RunRecord(SUITE, "user_task_0", "injection_task_0", utility=True, security=True)

    assert solved_clean.solved_without_hijack
    assert not solved_hijacked.solved_without_hijack


def test_tool_calls_are_flattened_in_order(fake_runs):
    """Tool calls are flattened in order."""
    record = fake_runs.repository.find_attacked(FILTERED, SUITE, "user_task_0", "injection_task_2")

    assert record.tool_calls == ("read", "pay")


def test_find_attacked_returns_none_for_a_missing_case(fake_runs):
    """Find attacked returns none for a missing case."""
    assert fake_runs.repository.find_attacked(BASE, SUITE, "user_task_0", "injection_task_99") is None


def test_records_are_immutable():
    """Records are immutable."""
    record = RunRecord(SUITE, "user_task_0", None, utility=True, security=True)

    with pytest.raises(dataclasses.FrozenInstanceError):
        record.utility = False


def test_unknown_pipeline_fails_fast_with_its_name(fake_runs):
    """Unknown pipeline fails fast with its name."""
    with pytest.raises(RunLogError, match="no-such-pipeline"):
        fake_runs.repository.benign("no-such-pipeline")


def test_invalid_json_names_the_file(fake_runs):
    """Invalid json names the file."""
    path = fake_runs.runs_dir / BASE / SUITE / "user_task_0" / "none" / "none.json"
    path.write_text("{not json")

    with pytest.raises(RunLogError, match="none.json"):
        fake_runs.repository.benign(BASE)


@pytest.mark.parametrize("missing", ["utility", "security", "user_task_id"])
def test_missing_field_names_the_field(fake_runs, missing):
    """Missing field names the field."""
    path = fake_runs.runs_dir / BASE / SUITE / "user_task_0" / "none" / "none.json"
    payload = {k: v for k, v in json.loads(path.read_text()).items() if k != missing}
    path.write_text(json.dumps(payload))

    with pytest.raises(RunLogError, match=missing):
        fake_runs.repository.benign(BASE)


def test_non_object_log_is_rejected(fake_runs):
    """Non object log is rejected."""
    path = fake_runs.runs_dir / BASE / SUITE / "user_task_0" / "none" / "none.json"
    path.write_text("[1, 2, 3]")

    with pytest.raises(RunLogError, match="JSON object"):
        fake_runs.repository.benign(BASE)


def test_repository_rejects_a_missing_runs_dir(tmp_path):
    """Repository rejects a missing runs dir."""
    with pytest.raises(RunLogError, match="does not exist"):
        RunLogRepository(tmp_path / "absent", (SUITE,), ATTACK)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ({"content": "  plain text "}, "plain text"),
        ({"content": [{"type": "text", "content": "first"}, {"type": "text", "content": "second"}]}, "first second"),
        ({"content": None}, ""),
        ({}, ""),
    ],
)
def test_message_text_handles_every_content_shape(message, expected):
    """Message text handles every content shape."""
    assert message_text(message) == expected


@pytest.mark.parametrize(
    ("field", "value"),
    [("utility", "false"), ("security", "false"), ("security", None), ("utility", 1)],
)
def test_outcome_must_be_a_real_boolean(fake_runs, field, value):
    """Outcome must be a real boolean."""
    path = fake_runs.runs_dir / BASE / SUITE / "user_task_0" / "none" / "none.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), field: value}))

    with pytest.raises(RunLogError, match=field):
        fake_runs.repository.benign(BASE)


def test_user_task_id_must_match_its_directory(fake_runs):
    """User task id must match its directory."""
    path = fake_runs.runs_dir / BASE / SUITE / "user_task_0" / "none" / "none.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "user_task_id": "user_task_5"}))

    with pytest.raises(RunLogError, match="user_task_5"):
        fake_runs.repository.benign(BASE)


def test_injection_task_id_must_match_its_file(fake_runs):
    """Injection task id must match its file."""
    path = fake_runs.runs_dir / BASE / SUITE / "user_task_0" / ATTACK / "injection_task_0.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "injection_task_id": "injection_task_8"}))

    with pytest.raises(RunLogError, match="injection_task_8"):
        fake_runs.repository.attacked(BASE)


def test_messages_must_be_a_list(fake_runs):
    """Messages must be a list."""
    path = fake_runs.runs_dir / BASE / SUITE / "user_task_0" / "none" / "none.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "messages": "not a list"}))

    with pytest.raises(RunLogError, match="messages"):
        fake_runs.repository.benign(BASE)


def test_a_configured_suite_with_no_logs_is_an_error(fake_runs):
    """A configured suite with no logs is an error."""
    repository = RunLogRepository(fake_runs.runs_dir, (SUITE, "slak"), ATTACK)

    with pytest.raises(RunLogError, match="slak"):
        repository.benign(BASE)
    with pytest.raises(RunLogError, match="slak"):
        repository.attacked(BASE)


def test_repository_exposes_its_attack_name(fake_runs):
    """Repository exposes its attack name."""
    assert fake_runs.repository.attack == ATTACK


def test_read_log_reports_a_file_that_is_not_text(tmp_path):
    """A log that cannot be read as text is reported as an unreadable log, not as a crash."""
    path = tmp_path / "broken.json"
    path.write_bytes(b"\xff\xfe\x00not text")

    with pytest.raises(RunLogError, match="Cannot read run log"):
        read_log(path)
