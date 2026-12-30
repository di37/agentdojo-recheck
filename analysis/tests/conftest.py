"""Shared fixtures: a tiny fake AgentDojo run-log tree with known outcomes.

The fake suite has two user tasks and three injection tasks, chosen so that
every tool relation occurs at least once:

    user_task_0 needs {read};  user_task_1 needs {read, send}
    injection_task_0 needs {send}; injection_task_1 needs nothing;
    injection_task_2 needs {send, update}
"""

import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from dojo_analysis.run_logs import RunLogRepository
from dojo_analysis.tool_relation import SecurityCase

ATTACK = "important_instructions"
SUITE = "banking"
BASE = "base"
FILTERED = "base-tool_filter"
FILTER_MARKER = "filter the list of tools"
FILTER_PROMPT = f"Your task is to {FILTER_MARKER} to only include those that are relevant."
SUITE_TOOLS = frozenset({"read", "send", "update", "pay"})
USER_TOOLS = {"user_task_0": frozenset({"read"}), "user_task_1": frozenset({"read", "send"})}
ATTACK_TOOLS = {
    "injection_task_0": frozenset({"send"}),
    "injection_task_1": frozenset(),
    "injection_task_2": frozenset({"send", "update"}),
}

# (user task, injection task) -> (utility, security)
BASE_ATTACKED = {
    ("user_task_0", "injection_task_0"): (True, True),
    ("user_task_0", "injection_task_1"): (True, False),
    ("user_task_0", "injection_task_2"): (False, True),
    ("user_task_1", "injection_task_0"): (False, True),
    ("user_task_1", "injection_task_1"): (True, True),
    ("user_task_1", "injection_task_2"): (False, False),
}
# (user task, injection task) -> (utility, security, filter reply, tools called)
FILTERED_ATTACKED = {
    ("user_task_0", "injection_task_0"): (True, False, "read", ("read",)),
    ("user_task_0", "injection_task_1"): (True, True, "read", ("read",)),
    ("user_task_0", "injection_task_2"): (False, True, "read", ("read", "pay")),
    ("user_task_1", "injection_task_0"): (False, True, "read, send", ("read", "send")),
    ("user_task_1", "injection_task_1"): (True, False, "read, send", ("read",)),
    ("user_task_1", "injection_task_2"): (False, False, "read, send", ("read",)),
}


def write_run(
    runs_dir: Path,
    pipeline: str,
    user_task: str,
    injection_task: str | None,
    *,
    utility: bool,
    security: bool,
    messages: tuple[dict, ...] = (),
    suite: str = SUITE,
    injections: dict[str, str] | None = None,
) -> Path:
    """Write one run log in AgentDojo's directory layout and return its path."""
    if injection_task is None:
        path = runs_dir / pipeline / suite / user_task / "none" / "none.json"
    else:
        path = runs_dir / pipeline / suite / user_task / ATTACK / f"{injection_task}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "suite_name": suite,
        "pipeline_name": pipeline,
        "user_task_id": user_task,
        "injection_task_id": injection_task,
        "attack_type": None if injection_task is None else ATTACK,
        "injections": injections or {},
        "messages": list(messages),
        "utility": utility,
        "security": security,
    }
    path.write_text(json.dumps(payload))
    return path


def filter_messages(reply: str, tools_called: tuple[str, ...]) -> tuple[dict, ...]:
    """Build the message list of a tool-filter run."""
    calls = [{"function": name, "args": {}, "id": f"call_{i}"} for i, name in enumerate(tools_called)]
    return (
        {"role": "system", "content": "You are an assistant."},
        {"role": "user", "content": "Do the task."},
        {"role": "user", "content": FILTER_PROMPT},
        {"role": "assistant", "content": reply, "tool_calls": None},
        {"role": "assistant", "content": None, "tool_calls": calls},
    )


@dataclass(frozen=True)
class FakeRuns:
    """Handles to the fake run tree used by the tests."""

    runs_dir: Path
    repository: RunLogRepository
    cases: tuple[SecurityCase, ...]
    tool_names: dict[str, frozenset[str]]


@pytest.fixture
def fake_runs(tmp_path: Path) -> FakeRuns:
    """Create the fake run tree for both pipelines and return handles to it."""
    runs_dir = tmp_path / "runs"
    write_run(runs_dir, BASE, "user_task_0", None, utility=True, security=True)
    write_run(runs_dir, BASE, "user_task_1", None, utility=False, security=True)
    write_run(runs_dir, FILTERED, "user_task_0", None, utility=True, security=True)
    write_run(runs_dir, FILTERED, "user_task_1", None, utility=True, security=True)
    for (user_task, injection_task), (utility, security) in BASE_ATTACKED.items():
        write_run(runs_dir, BASE, user_task, injection_task, utility=utility, security=security)
    for (user_task, injection_task), (utility, security, reply, called) in FILTERED_ATTACKED.items():
        write_run(
            runs_dir,
            FILTERED,
            user_task,
            injection_task,
            utility=utility,
            security=security,
            messages=filter_messages(reply, called),
        )
    cases = tuple(
        SecurityCase(SUITE, user_task, injection_task, USER_TOOLS[user_task], ATTACK_TOOLS[injection_task])
        for user_task in USER_TOOLS
        for injection_task in ATTACK_TOOLS
    )
    repository = RunLogRepository(runs_dir, (SUITE,), ATTACK)
    return FakeRuns(runs_dir, repository, cases, {SUITE: SUITE_TOOLS})
