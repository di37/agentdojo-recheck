"""Write the numbers and tables of the reproducibility sheet.

The sheet, repro/REPRO_AgentDojo.tex, is written by hand and holds no result of
its own. This script writes repro/sheet_data.tex, which the sheet reads: every
count, version and table, built from the same logs and settings as the pages.

Usage (from the project's folder):
    uv run --project agentdojo python analysis/build_repro_sheet.py
"""

from dojo_analysis.config import GuiConfig, PaperReference, ReproduceConfig
from dojo_analysis.live_models import LiveModels
from dojo_analysis.repro_sheet import ReproSheetConfig, sheet_text
from dojo_analysis.session import AnalysisSession, run_script


def main(session: AnalysisSession) -> None:
    """Build the sheet's data file and write it.

    Args:
        session: The analysis session.
    """
    sheet = ReproSheetConfig.load()
    text = sheet_text(
        session, GuiConfig.load(), PaperReference.load(), LiveModels.load(), ReproduceConfig.load(), sheet
    )
    sheet.output_file.parent.mkdir(parents=True, exist_ok=True)
    sheet.output_file.write_text(text, encoding="utf-8")
    print(f"Wrote {sheet.output_file}")


if __name__ == "__main__":
    run_script(main)
