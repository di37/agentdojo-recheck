"""Measure two more defenses, from logs the paper's repository added after the paper.

The paper tests four defenses on GPT-4o. Its repository later gained logs for
SecAlign, a model retrained to resist prompt injection, alone and with the
repeat-prompt defense on top, next to the model it was trained from. Those
runs use another model and a newer version of the benchmark, so they are
measured as a comparison of their own, with their own baseline. Which
pipelines these are is set in config/more_defenses.json.

Writes results/more_defenses.{txt,csv}.

Usage (from the project's folder):
    uv run --project agentdojo python analysis/more_defenses.py
"""

from dojo_analysis.config import MORE_DEFENSES_PATH, ConfigError
from dojo_analysis.reporting import DefenseReport
from dojo_analysis.session import AnalysisSession, run_script

OUTPUT_STEM = "more_defenses"


def main(session: AnalysisSession) -> None:
    """Write the table and CSV of the second comparison, and print the table.

    Args:
        session: The analysis session.

    Raises:
        ConfigError: If the session was given no second comparison.
    """
    comparison = session.comparison
    if comparison is None:
        raise ConfigError(f"No second comparison is set: {MORE_DEFENSES_PATH.name} was not loaded")
    report = DefenseReport(session.comparison_metrics)
    report.write(session.config.results_dir, OUTPUT_STEM)
    print(f"{comparison.model}, AgentDojo {comparison.benchmark_version}. {comparison.summary}")
    print(report.render())


if __name__ == "__main__":
    run_script(main)
