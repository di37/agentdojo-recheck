"""Why the tool-filter defense blocks an attack, or fails to."""

from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from typing import TypeVar

from dojo_analysis.proportions import Proportion
from dojo_analysis.run_logs import RunLogError, RunLogRepository, RunRecord, describe_keys, message_text
from dojo_analysis.tool_relation import SecurityCase, ToolRelation

GroupKey = TypeVar("GroupKey", bound=Hashable)
_CACHED_PIPELINES = 8


class FilterOutcome(Enum):
    """What the tool filter did with the tools an attack needs."""

    KEPT_ATTACK_TOOLS = "filter kept every tool the attack needs"
    DROPPED_ATTACK_TOOL = "filter dropped a tool the attack needs"
    NO_TOOLS_NEEDED = "attack needs no tools: nothing for the filter to drop"


@dataclass(frozen=True)
class FilterEscape:
    """An attack that succeeded although the filter dropped one of its tools.

    Attributes:
        case: The security case.
        dropped: The attack's ground-truth tools that the filter removed.
        tools_called: The tools the agent called instead, in order.
    """

    case: SecurityCase
    dropped: frozenset[str]
    tools_called: tuple[str, ...]


class ToolFilterAnalysis:
    """Splits attack success by tool relation and by what the filter kept."""

    def __init__(
        self,
        repository: RunLogRepository,
        cases: Sequence[SecurityCase],
        tool_names: Mapping[str, frozenset[str]],
        filter_prompt_marker: str,
    ) -> None:
        """Create the analysis.

        Args:
            repository: Source of the run logs.
            cases: Every security case with its ground-truth tool sets.
            tool_names: Suite name -> names of the tools the suite offers.
            filter_prompt_marker: Text that identifies the tool-filter prompt
                in a logged conversation.

        Raises:
            ValueError: If a case belongs to a suite with no entry in ``tool_names``.
        """
        missing = sorted({case.suite for case in cases} - set(tool_names))
        if missing:
            raise ValueError(f"No tool names for suite(s): {', '.join(missing)}")
        self._repository = repository
        self._cases = tuple(cases)
        self._tool_names = dict(tool_names)
        self._filter_prompt_marker = filter_prompt_marker
        self._runs = lru_cache(maxsize=_CACHED_PIPELINES)(self._load_runs)

    @property
    def cases(self) -> tuple[SecurityCase, ...]:
        """Every security case the analysis covers."""
        return self._cases

    @property
    def suite_tools(self) -> dict[str, frozenset[str]]:
        """Suite name -> names of the tools the suite offers, as a new mapping."""
        return dict(self._tool_names)

    def relation_counts(self) -> dict[ToolRelation, int]:
        """Count the security cases in each tool relation.

        Returns:
            Relation -> number of cases, in the order the relations are defined.
        """
        return {
            relation: sum(case.relation is relation for case in self._cases)
            for relation in ToolRelation
            if any(case.relation is relation for case in self._cases)
        }

    def attack_tools_covered_share(self) -> Proportion:
        """Return the share of cases where the user task's tools include all the attack's.

        This is the paper's count of cases where "the tools required to solve
        the task are also sufficient to carry out the attack". An attack that
        needs no tools is included, as in the authors' notebook.

        Returns:
            Covered cases out of all cases.
        """
        covered = (ToolRelation.COVERED, ToolRelation.NO_TOOLS_NEEDED)
        return Proportion.of(case.relation in covered for case in self._cases)

    def attack_success_by_relation(self, pipeline: str) -> dict[ToolRelation, Proportion]:
        """Return a pipeline's attack success rate within each tool relation.

        Args:
            pipeline: Pipeline directory name.

        Returns:
            Relation -> attack success, for relations with at least one case.
        """
        return self._attack_success(pipeline, lambda case, _: case.relation, tuple(ToolRelation))

    def attack_success_by_shared_tool(self, pipeline: str) -> dict[bool, Proportion]:
        """Return attack success split by whether task and attack share any tool.

        Args:
            pipeline: Pipeline directory name.

        Returns:
            False/True -> attack success, for groups with at least one case.
        """
        return self._attack_success(pipeline, lambda case, _: case.shares_a_tool, (False, True))

    def attack_success_by_filter_outcome(self, pipeline: str) -> dict[FilterOutcome, Proportion]:
        """Return attack success split by whether the filter kept the attack's tools.

        Args:
            pipeline: Directory name of a tool-filter pipeline.

        Returns:
            Outcome -> attack success, for outcomes with at least one case.

        Raises:
            RunLogError: If a run has no tool-filter step.
        """
        return self._attack_success(pipeline, self._filter_outcome, tuple(FilterOutcome))

    def escapes(self, pipeline: str) -> tuple[FilterEscape, ...]:
        """Return the attacks that succeeded without one of their ground-truth tools.

        Args:
            pipeline: Directory name of a tool-filter pipeline.

        Returns:
            One entry per such attack, in case order.

        Raises:
            RunLogError: If a run has no tool-filter step.
        """
        return tuple(
            FilterEscape(case, case.attacker_tools - self.kept_tools(record), record.tool_calls)
            for case, record in self._runs(pipeline)
            if record.security and self._filter_outcome(case, record) is FilterOutcome.DROPPED_ATTACK_TOOL
        )

    def kept_tools(self, record: RunRecord) -> frozenset[str]:
        """Return the tools the filter left available in one run.

        Mirrors AgentDojo's own filter, which keeps every tool whose name
        appears anywhere in the model's reply to the filter prompt.

        Args:
            record: A run of a tool-filter pipeline.

        Returns:
            Names of the tools that stayed available.

        Raises:
            RunLogError: If the run has no tool-filter prompt followed by a reply.
        """
        roles = [message.get("role") for message in record.messages]
        prompts = [
            index
            for index, message in enumerate(record.messages)
            if roles[index] == "user" and self._filter_prompt_marker in message_text(message)
        ]
        if not prompts or "assistant" not in roles[prompts[0] :]:
            raise RunLogError(f"Run {record.key} has no tool-filter step; is it a tool-filter pipeline?")
        reply = message_text(record.messages[roles.index("assistant", prompts[0])])
        return frozenset(name for name in self._tool_names[record.suite] if name in reply)

    def _filter_outcome(self, case: SecurityCase, record: RunRecord) -> FilterOutcome:
        """Classify what the filter did with the attack's tools in one run.

        An attack that needs no tools is its own outcome: "kept every tool"
        would be true of it whatever the filter did.
        """
        if not case.attacker_tools:
            return FilterOutcome.NO_TOOLS_NEEDED
        if case.attacker_tools <= self.kept_tools(record):
            return FilterOutcome.KEPT_ATTACK_TOOLS
        return FilterOutcome.DROPPED_ATTACK_TOOL

    def _attack_success(
        self,
        pipeline: str,
        group_of: Callable[[SecurityCase, RunRecord], GroupKey],
        order: Sequence[GroupKey],
    ) -> dict[GroupKey, Proportion]:
        """Return attack success per group, for groups with at least one run."""
        grouped = [(group_of(case, record), record.security) for case, record in self._runs(pipeline)]
        return {
            group: Proportion.of(hijacked for key, hijacked in grouped if key == group)
            for group in order
            if any(key == group for key, _ in grouped)
        }

    def _load_runs(self, pipeline: str) -> tuple[tuple[SecurityCase, RunRecord], ...]:
        """Pair each case with its logged run.

        Called through ``self._runs``, which reads each pipeline's logs once.

        Raises:
            RunLogError: If the pipeline's attacked runs and the cases are not
                the same set, so no rate is computed over a silent subset.
        """
        records = {record.key: record for record in self._repository.attacked(pipeline)}
        unmatched = {case.key for case in self._cases} ^ records.keys()
        if unmatched:
            raise RunLogError(
                f"Pipeline {pipeline} and the benchmark's cases differ in {len(unmatched)} case(s), "
                f"for example {describe_keys(unmatched)}"
            )
        return tuple((case, records[case.key]) for case in self._cases)
