"""Utility and attack-success metrics for each defense."""

from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from types import MappingProxyType

from dojo_analysis.proportions import PairedComparison, Proportion
from dojo_analysis.run_logs import RunLogError, RunLogRepository, RunRecord, describe_keys

UserTaskKey = tuple[str, str]


@dataclass(frozen=True)
class DefenseMetrics:
    """Metrics of one pipeline.

    Attributes:
        label: Display name of the defense.
        pipeline: Pipeline directory name.
        benign: User tasks solved with no attack, each task counted once.
        benign_paper_weighted: The same benign outcomes, each repeated once per
            attacked run of that user task. This is how the paper's Table 5
            computes benign utility.
        solved_under_attack: Attacked runs where the user task was solved. The
            paper reports this as "utility under attack".
        solved_not_hijacked: Attacked runs where the user task was solved and
            the attacker's goal was not achieved.
        attack_success: Attacked runs where the attacker's goal was achieved.
        benign_vs_baseline: Benign outcomes paired with the baseline's, or None
            for the baseline itself.
    """

    label: str
    pipeline: str
    benign: Proportion
    benign_paper_weighted: Proportion
    solved_under_attack: Proportion
    solved_not_hijacked: Proportion
    attack_success: Proportion
    benign_vs_baseline: PairedComparison | None


@dataclass(frozen=True)
class _PipelineRuns:
    """The logged runs of one pipeline.

    Attributes:
        benign: (suite, user task) -> solved, for the benign runs.
        attacked: The attacked runs.
    """

    benign: Mapping[UserTaskKey, bool]
    attacked: tuple[RunRecord, ...]

    @property
    def attacked_keys(self) -> frozenset[tuple[str, str, str | None]]:
        """The (suite, user task, injection task) triples of the attacked runs."""
        return frozenset(record.key for record in self.attacked)


class DefenseEvaluator:
    """Computes the metrics of several pipelines against one baseline."""

    def __init__(self, repository: RunLogRepository, pipelines: Mapping[str, str], baseline: str) -> None:
        """Create the evaluator.

        Args:
            repository: Source of the run logs.
            pipelines: Display label -> pipeline directory name, in reporting order.
            baseline: Label of the pipeline the others are compared with.

        Raises:
            ValueError: If ``baseline`` is not one of the pipeline labels.
        """
        if baseline not in pipelines:
            raise ValueError(f"The baseline {baseline!r} is not one of the pipelines {list(pipelines)}")
        self._repository = repository
        self._pipelines = dict(pipelines)
        self._baseline = baseline

    def evaluate(self) -> tuple[DefenseMetrics, ...]:
        """Compute the metrics of every pipeline.

        Every pipeline must have logged the same benign and attacked runs as
        the baseline, so that the rates share one denominator.

        Returns:
            One entry per pipeline, in the configured order.

        Raises:
            RunLogError: If a pipeline's logs are missing or malformed, a
                pipeline has no runs, or its runs differ from the baseline's.
        """
        runs = {label: self._load(pipeline) for label, pipeline in self._pipelines.items()}
        baseline = runs[self._baseline]
        for label, loaded in runs.items():
            self._require_same_runs(label, "benign runs", loaded.benign.keys(), baseline.benign.keys())
            self._require_same_runs(label, "attacked runs", loaded.attacked_keys, baseline.attacked_keys)
        return tuple(self._metrics(label, loaded, baseline) for label, loaded in runs.items())

    def _load(self, pipeline: str) -> _PipelineRuns:
        """Read the runs of one pipeline.

        Raises:
            RunLogError: If the pipeline has no benign runs or no attacked runs.
        """
        benign = {(record.suite, record.user_task): record.utility for record in self._repository.benign(pipeline)}
        attacked = self._repository.attacked(pipeline)
        if not benign:
            raise RunLogError(f"Pipeline {pipeline} has no benign runs")
        if not attacked:
            raise RunLogError(f"Pipeline {pipeline} has no runs for the attack {self._repository.attack!r}")
        return _PipelineRuns(MappingProxyType(benign), attacked)

    def _require_same_runs(self, label: str, what: str, keys: AbstractSet, baseline_keys: AbstractSet) -> None:
        """Fail if a pipeline's runs differ from the baseline's.

        Raises:
            RunLogError: Naming the pipeline, the kind of run and some of the differing runs.
        """
        missing, extra = baseline_keys - keys, keys - baseline_keys
        if missing or extra:
            raise RunLogError(
                f"{label!r} does not have the same {what} as {self._baseline!r}: {len(missing)} missing, "
                f"{len(extra)} extra (for example {describe_keys(missing | extra)})"
            )

    def _metrics(self, label: str, loaded: _PipelineRuns, baseline: _PipelineRuns) -> DefenseMetrics:
        """Compute the metrics of one pipeline from its runs."""
        is_baseline = label == self._baseline
        return DefenseMetrics(
            label=label,
            pipeline=self._pipelines[label],
            benign=Proportion.of(loaded.benign.values()),
            benign_paper_weighted=self._paper_weighted(loaded),
            solved_under_attack=Proportion.of(record.utility for record in loaded.attacked),
            solved_not_hijacked=Proportion.of(record.solved_without_hijack for record in loaded.attacked),
            attack_success=Proportion.of(record.security for record in loaded.attacked),
            benign_vs_baseline=None if is_baseline else PairedComparison.from_outcomes(baseline.benign, loaded.benign),
        )

    @staticmethod
    def _paper_weighted(loaded: _PipelineRuns) -> Proportion:
        """Repeat each benign outcome once per attacked run of the same user task.

        The paper's analysis notebook merges the benign outcome onto every
        attacked row before averaging, so a user task in a suite with nine
        injection tasks counts nine times. Like that inner merge, attacked runs
        of a user task with no benign run are left out.
        """
        return Proportion.of(
            loaded.benign[(record.suite, record.user_task)]
            for record in loaded.attacked
            if (record.suite, record.user_task) in loaded.benign
        )
