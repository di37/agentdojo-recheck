"""Recompute AgentDojo's utility and attack-success metrics for GPT-4o from the released logs.

Adds what the paper's Table 5 leaves out: benign utility counted once per user
task with a small-sample interval, and each defense's benign outcomes paired
with the undefended agent's on the same tasks.

Writes results/gpt4o_defenses.{txt,csv,png}.

Usage (from the project's folder):
    uv run --project agentdojo python analysis/defense_tradeoff.py
"""

from dojo_analysis.plots import DefensePlot
from dojo_analysis.reporting import DefenseReport
from dojo_analysis.session import AnalysisSession, run_script

OUTPUT_STEM = "gpt4o_defenses"
PLOT_TITLE = "GPT-4o on AgentDojo: benign utility and attack success by defense"


def main(session: AnalysisSession) -> None:
    """Write the defense table, CSV and chart, and print the table.

    Args:
        session: The analysis session.
    """
    report = DefenseReport(session.defense_metrics)
    report.write(session.config.results_dir, OUTPUT_STEM)
    DefensePlot(session.defense_metrics, PLOT_TITLE).save(session.config.results_dir / f"{OUTPUT_STEM}.png")
    print(report.render())


if __name__ == "__main__":
    run_script(main)
