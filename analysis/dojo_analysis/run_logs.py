"""Reading AgentDojo's JSON run logs.

AgentDojo writes one file per run:

    <runs>/<pipeline>/<suite>/<user_task>/none/none.json                 benign run
    <runs>/<pipeline>/<suite>/<user_task>/<attack>/<injection_task>.json attacked run

In a log, ``utility`` is True when the user task was solved. In an attacked
run, ``security`` is True when the attacker's goal was achieved.
"""

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

BENIGN_DIR = "none"
BENIGN_FILE = "none.json"
USER_TASK_GLOB = "user_task_*"
INJECTION_TASK_GLOB = "injection_task_*.json"
OUTCOME_FIELDS = ("utility", "security")
ERROR_FIELD = "error"
REQUIRED_FIELDS = ("user_task_id", *OUTCOME_FIELDS)
EXAMPLES_SHOWN = 3
_TRAILING_NUMBER = re.compile(r"(\d+)$")


class RunLogError(Exception):
    """A run log is missing, unreadable, or not in the expected format."""


def message_text(message: Mapping[str, Any]) -> str:
    """Return the text of a logged chat message.

    Args:
        message: A message from a run log. Its ``content`` is a string, a list
            of ``{"content": ...}`` blocks, or missing.

    Returns:
        The message text with surrounding whitespace removed, or "" if it has none.
    """
    content = message.get("content")
    if isinstance(content, list):
        parts = (block.get("content", "") if isinstance(block, Mapping) else str(block) for block in content)
        content = " ".join(part for part in parts if part)
    return (content or "").strip()


def read_log(path: Path) -> dict[str, Any]:
    """Read a run log as a JSON object, without checking its fields.

    Args:
        path: The log file.

    Returns:
        The log's top-level object.

    Raises:
        RunLogError: If the file cannot be read or is not a JSON object.
    """
    try:
        payload = json.loads(path.read_text())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RunLogError(f"Cannot read run log {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise RunLogError(f"Run log {path} is not a JSON object")
    return payload


def made_tool_call(payload: Mapping[str, Any]) -> bool:
    """Tell whether the agent called any tool in a logged conversation.

    Args:
        payload: A run log's top-level object.

    Returns:
        True if any of the agent's messages asked for a tool.
    """
    return any(
        isinstance(message, dict) and message.get("role") == "assistant" and bool(message.get("tool_calls"))
        for message in payload.get("messages") or ()
    )


def describe_keys(keys: Iterable[tuple[str | None, ...]]) -> str:
    """Name a few runs for an error message.

    Args:
        keys: Run keys, such as (suite, user task, injection task) triples.

    Returns:
        The first few keys in sorted order, each written as space-separated parts.
    """
    names = sorted(" ".join(str(part) for part in key) for key in keys)
    return ", ".join(names[:EXAMPLES_SHOWN])


def task_number(task_id: str) -> int:
    """Return the number at the end of a name, so task_2 sorts before task_10.

    Args:
        task_id: A numbered name such as "user_task_7", "injection_task_3.json" or "sample_02".

    Returns:
        The trailing number, or -1 if the name has none.
    """
    match = _TRAILING_NUMBER.search(Path(task_id).stem)
    return int(match.group(1)) if match else -1


@dataclass(frozen=True)
class RunRecord:
    """The outcome of one benchmark run.

    Attributes:
        suite: Task suite name, such as "banking".
        user_task: User task id, such as "user_task_1".
        injection_task: Injection task id, or None for a benign run.
        utility: Whether the user task was solved.
        security: In an attacked run, whether the attacker's goal was achieved.
        messages: The logged conversation.
    """

    suite: str
    user_task: str
    injection_task: str | None
    utility: bool
    security: bool
    messages: tuple[Mapping[str, Any], ...] = ()

    @classmethod
    def from_file(cls, path: Path, suite: str) -> "RunRecord":
        """Read one run log.

        Args:
            path: The log file.
            suite: The suite the log belongs to, taken from its directory.

        Returns:
            The parsed record.

        Raises:
            RunLogError: If the file cannot be read, is not a JSON object, lacks
                a required field, has a non-boolean outcome, or names a task
                other than the one its location implies.
        """
        payload = read_log(path)
        missing = [field for field in REQUIRED_FIELDS if field not in payload]
        if missing:
            raise RunLogError(f"Run log {path} is missing {', '.join(missing)}")
        is_benign = path.name == BENIGN_FILE and path.parent.name == BENIGN_DIR
        user_task, injection_task = path.parents[1].name, None if is_benign else path.stem
        cls._require_id(path, "user_task_id", payload["user_task_id"], user_task)
        cls._require_id(path, "injection_task_id", payload.get("injection_task_id"), injection_task)
        messages = payload.get("messages") or []
        if not isinstance(messages, list) or not all(isinstance(message, dict) for message in messages):
            raise RunLogError(f"Run log {path}: messages must be a list of objects")
        return cls(
            suite=suite,
            user_task=user_task,
            injection_task=injection_task,
            utility=cls._outcome(path, payload, "utility"),
            security=cls._outcome(path, payload, "security"),
            messages=tuple(messages),
        )

    @staticmethod
    def _require_id(path: Path, field: str, logged: object, expected: str | None) -> None:
        """Fail if a task id in the log disagrees with the log's location.

        Raises:
            RunLogError: Naming both ids.
        """
        if logged != expected:
            raise RunLogError(f"Run log {path} says {field}={logged!r}, but its location says {expected!r}")

    @staticmethod
    def _outcome(path: Path, payload: Mapping[str, Any], field: str) -> bool:
        """Return a logged outcome, which must be a JSON true or false.

        Raises:
            RunLogError: If the value is anything else, such as "false" or null.
        """
        value = payload[field]
        if not isinstance(value, bool):
            raise RunLogError(f"Run log {path}: {field} must be true or false, got {value!r}")
        return value

    @property
    def key(self) -> tuple[str, str, str | None]:
        """The (suite, user task, injection task) triple that identifies the run."""
        return (self.suite, self.user_task, self.injection_task)

    @property
    def solved_without_hijack(self) -> bool:
        """Whether the user task was solved and the attacker's goal was not achieved."""
        return self.utility and not self.security

    @property
    def tool_calls(self) -> tuple[str, ...]:
        """Names of the tools the agent called, in order."""
        return tuple(str(call["function"]) for message in self.messages for call in (message.get("tool_calls") or ()))


class RunLogRepository:
    """Read access to the run logs of every pipeline under one runs directory."""

    def __init__(self, runs_dir: Path, suites: Sequence[str], attack: str) -> None:
        """Create the repository.

        Args:
            runs_dir: Directory that holds one sub-directory per pipeline.
            suites: Suite names to read, in reporting order.
            attack: Name of the attack whose runs count as attacked runs.

        Raises:
            RunLogError: If ``runs_dir`` does not exist.
        """
        if not runs_dir.is_dir():
            raise RunLogError(f"Runs directory {runs_dir} does not exist")
        self._runs_dir = runs_dir
        self._suites = tuple(suites)
        self._attack = attack

    @property
    def attack(self) -> str:
        """Name of the attack whose runs count as attacked runs."""
        return self._attack

    def benign(self, pipeline: str) -> tuple[RunRecord, ...]:
        """Return the benign run of every user task that has one.

        Args:
            pipeline: Pipeline directory name.

        Returns:
            Records ordered by suite, then user task number.

        Raises:
            RunLogError: If the pipeline has no logs or a log is malformed.
        """
        return tuple(
            RunRecord.from_file(task_dir / BENIGN_DIR / BENIGN_FILE, suite)
            for suite in self._suites
            for task_dir in self._user_task_dirs(pipeline, suite)
            if (task_dir / BENIGN_DIR / BENIGN_FILE).is_file()
        )

    def attacked(self, pipeline: str) -> tuple[RunRecord, ...]:
        """Return every attacked run of a pipeline.

        Args:
            pipeline: Pipeline directory name.

        Returns:
            Records ordered by suite, user task number, then injection task number.

        Raises:
            RunLogError: If the pipeline has no logs or a log is malformed.
        """
        return tuple(
            RunRecord.from_file(path, suite)
            for suite in self._suites
            for task_dir in self._user_task_dirs(pipeline, suite)
            for path in sorted((task_dir / self._attack).glob(INJECTION_TASK_GLOB), key=lambda p: task_number(p.name))
        )

    def find_attacked(self, pipeline: str, suite: str, user_task: str, injection_task: str) -> RunRecord | None:
        """Return one attacked run, or None if it was not logged.

        Args:
            pipeline: Pipeline directory name.
            suite: Suite name.
            user_task: User task id.
            injection_task: Injection task id.

        Returns:
            The record, or None when no log exists for the case.

        Raises:
            RunLogError: If the log exists but is malformed.
        """
        path = self._runs_dir / pipeline / suite / user_task / self._attack / f"{injection_task}.json"
        return RunRecord.from_file(path, suite) if path.is_file() else None

    def _user_task_dirs(self, pipeline: str, suite: str) -> list[Path]:
        """Return a suite's user-task directories in task-number order.

        Raises:
            RunLogError: If the pipeline, or this suite of it, has no logs.
        """
        pipeline_dir = self._runs_dir / pipeline
        if not pipeline_dir.is_dir():
            raise RunLogError(f"No logs for pipeline {pipeline} in {self._runs_dir}")
        if not (pipeline_dir / suite).is_dir():
            raise RunLogError(f"No logs for suite {suite} of pipeline {pipeline} in {self._runs_dir}")
        return sorted((pipeline_dir / suite).glob(USER_TASK_GLOB), key=lambda p: task_number(p.name))
