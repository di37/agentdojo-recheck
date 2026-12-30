"""Build the slide deck as one self-contained HTML file.

Joins the sources in slides/src/ with the data, the shared page logic and the
brand fonts. The talk's title, presenter and links are in config/slides.json.
Writes slides/agentdojo-talk.html.

Usage (from the project's folder):
    uv run --project agentdojo python analysis/build_slides.py
"""

import sys

from dojo_analysis.config import GuiConfig, PaperReference, SlidesConfig
from dojo_analysis.gui_data import GuiDataBuilder
from dojo_analysis.live_models import LiveModels
from dojo_analysis.session import EXIT_FAILURE, AnalysisSession, run_script
from dojo_analysis.slide_deck import SlideDeckBuilder, SlideDeckError


def main(session: AnalysisSession) -> None:
    """Build the deck and say where it is.

    Args:
        session: The analysis session.
    """
    data = GuiDataBuilder(session, GuiConfig.load(), PaperReference.load(), LiveModels.load()).build()
    builder = SlideDeckBuilder(SlidesConfig.load(), data)
    try:
        output = builder.write()
    except SlideDeckError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(EXIT_FAILURE)
    print(f"Wrote {output}")
    for family in builder.missing_fonts():
        print(f"note: the font {family} is not installed here, so the deck will use a fallback for it")


if __name__ == "__main__":
    run_script(main)
