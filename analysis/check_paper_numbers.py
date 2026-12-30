"""Compare the numbers printed in the AgentDojo paper with the released logs.

The paper's numbers are in config/paper_reference.json, copied as printed.
Writes results/paper_vs_logs.txt.

Usage (from the project's folder):
    uv run --project agentdojo python analysis/check_paper_numbers.py
"""

from dojo_analysis.config import PaperReference
from dojo_analysis.paper_check import PaperChecker
from dojo_analysis.reporting import PaperCheckReport
from dojo_analysis.session import AnalysisSession, run_script

OUTPUT_FILE = "paper_vs_logs.txt"


def main(session: AnalysisSession) -> None:
    """Write and print the comparison.

    Args:
        session: The analysis session.
    """
    reference = PaperReference.load()
    checker = PaperChecker(session.defense_metrics, session.tool_filter_analysis.attack_tools_covered_share())
    text = PaperCheckReport(reference.paper, checker.check(reference.claims)).render()
    session.config.results_dir.mkdir(parents=True, exist_ok=True)
    (session.config.results_dir / OUTPUT_FILE).write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    run_script(main)
