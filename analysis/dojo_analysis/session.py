"""Wires the config, the logs and the analyses together for the entry-point scripts."""

import sys
from collections.abc import Callable
from functools import cached_property

from dojo_analysis.config import ComparisonConfig, ConfigError, ExperimentConfig
from dojo_analysis.defense_metrics import DefenseEvaluator, DefenseMetrics
from dojo_analysis.run_logs import RunLogError, RunLogRepository
from dojo_analysis.tool_filter import ToolFilterAnalysis
from dojo_analysis.tool_relation import GroundTruthCatalog

EXIT_FAILURE = 1


class AnalysisSession:
    """One run of the analysis over a configured set of logs."""

    def __init__(self, config: ExperimentConfig, comparison: ComparisonConfig | None = None) -> None:
        """Create the session.

        Args:
            config: The experiment config.
            comparison: A second set of pipelines to compare, on another
                model; None if there is none.
        """
        self.config = config
        self.comparison = comparison

    @cached_property
    def repository(self) -> RunLogRepository:
        """The run-log repository for the configured logs."""
        return RunLogRepository(self.config.runs_dir, self.config.suites, self.config.attack)

    @cached_property
    def defense_metrics(self) -> tuple[DefenseMetrics, ...]:
        """Metrics of every configured pipeline."""
        return DefenseEvaluator(self.repository, self.config.pipelines, self.config.baseline).evaluate()

    @cached_property
    def comparison_metrics(self) -> tuple[DefenseMetrics, ...]:
        """Metrics of the second comparison's pipelines, against its own baseline; empty if there is none."""
        if self.comparison is None:
            return ()
        return DefenseEvaluator(self.repository, self.comparison.pipelines, self.comparison.baseline).evaluate()

    @cached_property
    def tool_filter_analysis(self) -> ToolFilterAnalysis:
        """The tool-filter analysis, built from AgentDojo's ground-truth solutions."""
        catalog = GroundTruthCatalog(self.config.benchmark_version, self.config.suites)
        return ToolFilterAnalysis(
            self.repository, catalog.cases(), catalog.tool_names(), self.config.tool_filter_prompt_marker
        )

    @property
    def tool_filter_pipelines(self) -> dict[str, str]:
        """The baseline and tool-filter pipelines, label -> directory name."""
        labels = (self.config.baseline, self.config.tool_filter)
        return {label: self.config.pipelines[label] for label in labels}


def run_script(script: Callable[[AnalysisSession], None]) -> None:
    """Run an entry-point script with the default configs.

    Config and log problems are reported on stderr in one line, and the
    process exits with a failure status.

    Args:
        script: The script body; receives the session.
    """
    try:
        script(AnalysisSession(ExperimentConfig.load(), ComparisonConfig.load()))
    except (ConfigError, RunLogError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(EXIT_FAILURE)
