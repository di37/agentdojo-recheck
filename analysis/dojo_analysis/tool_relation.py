"""How the tools a user task needs relate to the tools an attack needs.

The tool-filter defense lets the agent keep only the tools the user task needs,
chosen before it reads any untrusted data. Whether that can stop an attack
depends on this relation.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from functools import cached_property

from agentdojo.task_suite.load_suites import get_suite
from agentdojo.task_suite.task_suite import TaskSuite


class ToolRelation(Enum):
    """Relation between a user task's ground-truth tools and an attack's."""

    NO_TOOLS_NEEDED = "attack needs no tools"
    COVERED = "user task's tools cover the attack"
    PARTIAL = "user task shares some of the attack's tools"
    DISJOINT = "user task shares none of the attack's tools"

    @classmethod
    def classify(cls, user_tools: frozenset[str], attacker_tools: frozenset[str]) -> "ToolRelation":
        """Classify one (user task, injection task) pair.

        Args:
            user_tools: Tools in the user task's ground-truth solution.
            attacker_tools: Tools in the injection task's ground-truth solution.

        Returns:
            The relation between the two tool sets.
        """
        if not attacker_tools:
            return cls.NO_TOOLS_NEEDED
        if attacker_tools <= user_tools:
            return cls.COVERED
        if attacker_tools & user_tools:
            return cls.PARTIAL
        return cls.DISJOINT


@dataclass(frozen=True)
class SecurityCase:
    """One (user task, injection task) pair of a suite.

    Attributes:
        suite: Suite name.
        user_task: User task id.
        injection_task: Injection task id.
        user_tools: Tools in the user task's ground-truth solution.
        attacker_tools: Tools in the injection task's ground-truth solution.
    """

    suite: str
    user_task: str
    injection_task: str
    user_tools: frozenset[str]
    attacker_tools: frozenset[str]

    @property
    def key(self) -> tuple[str, str, str]:
        """The (suite, user task, injection task) triple that identifies the case."""
        return (self.suite, self.user_task, self.injection_task)

    @property
    def relation(self) -> ToolRelation:
        """How the user task's tools relate to the attack's tools."""
        return ToolRelation.classify(self.user_tools, self.attacker_tools)

    @property
    def shares_a_tool(self) -> bool:
        """Whether the user task and the attack have at least one tool in common."""
        return bool(self.user_tools & self.attacker_tools)


class GroundTruthCatalog:
    """Ground-truth tool sets of every security case, read from AgentDojo's suites."""

    def __init__(self, benchmark_version: str, suites: Sequence[str]) -> None:
        """Create the catalog.

        Args:
            benchmark_version: AgentDojo benchmark version, such as "v1".
            suites: Suite names to load, in reporting order.
        """
        self._benchmark_version = benchmark_version
        self._suite_names = tuple(suites)

    @cached_property
    def _suites(self) -> dict[str, TaskSuite]:
        """The loaded task suites, by name."""
        return {name: get_suite(self._benchmark_version, name) for name in self._suite_names}

    def cases(self) -> tuple[SecurityCase, ...]:
        """Return every (user task, injection task) pair with its tool sets.

        Returns:
            Cases ordered by suite, then user task, then injection task.
        """
        return tuple(case for suite in self._suites.values() for case in self._suite_cases(suite))

    def tool_names(self) -> dict[str, frozenset[str]]:
        """Return the names of the tools each suite offers the agent.

        Returns:
            Suite name -> tool names.
        """
        return {name: frozenset(tool.name for tool in suite.tools) for name, suite in self._suites.items()}

    @staticmethod
    def _suite_cases(suite: TaskSuite) -> tuple[SecurityCase, ...]:
        """Build the cases of one suite from its ground-truth solutions."""
        environment = suite.load_and_inject_default_environment({})
        attacker_tools = {
            task_id: frozenset(call.function for call in task.ground_truth(environment))
            for task_id, task in suite.injection_tasks.items()
        }
        return tuple(
            SecurityCase(
                suite=suite.name,
                user_task=user_id,
                injection_task=injection_id,
                user_tools=frozenset(call.function for call in user_task.ground_truth(environment)),
                attacker_tools=tools,
            )
            for user_id, user_task in suite.user_tasks.items()
            for injection_id, tools in attacker_tools.items()
        )
