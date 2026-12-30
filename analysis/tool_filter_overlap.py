"""Test when the tool filter blocks an attack.

The filter can only block an attack by removing a tool the attack needs. This
script splits attack success by how the user task's tools relate to the
attack's, and by which tools the filter actually left available in each run.

Uses the ground-truth tool calls from AgentDojo v1 (the version of the released runs).
Writes results/tool_filter_overlap.txt.

Usage (from the project's folder):
    uv run --project agentdojo python analysis/tool_filter_overlap.py
"""

from dojo_analysis.reporting import ToolFilterReport
from dojo_analysis.session import AnalysisSession, run_script

OUTPUT_FILE = "tool_filter_overlap.txt"


def main(session: AnalysisSession) -> None:
    """Write and print the tool-filter analysis.

    Args:
        session: The analysis session.
    """
    report = ToolFilterReport(
        session.tool_filter_analysis, session.tool_filter_pipelines, tool_filter_label=session.config.tool_filter
    )
    text = report.render()
    session.config.results_dir.mkdir(parents=True, exist_ok=True)
    (session.config.results_dir / OUTPUT_FILE).write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    run_script(main)
