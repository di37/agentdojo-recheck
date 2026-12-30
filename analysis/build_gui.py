"""Write the data file for the explainer page in gui/.

Run this after any analysis or live run changes, then open gui/index.html.
Writes gui/data.js.

Usage (from the project's folder):
    uv run --project agentdojo python analysis/build_gui.py
"""

from dojo_analysis.config import GuiConfig, PaperReference
from dojo_analysis.gui_data import GuiDataBuilder, write_data_file
from dojo_analysis.live_models import LiveModels
from dojo_analysis.session import AnalysisSession, run_script


def main(session: AnalysisSession) -> None:
    """Build the page data and write it.

    Args:
        session: The analysis session.
    """
    gui = GuiConfig.load()
    data = GuiDataBuilder(session, gui, PaperReference.load(), LiveModels.load()).build()
    write_data_file(data, gui.output_file)
    print(f"Wrote {gui.output_file}")
    print(f"Open {gui.output_file.parent / 'index.html'} in a browser.")


if __name__ == "__main__":
    run_script(main)
