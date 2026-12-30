"""Check that everything needed to reproduce the project is in place.

Looks at the copy of AgentDojo, its released logs, the numbers they give, the
result files, the two pages, the fonts, the live logs and the optional tools.
The two pages are compared with what would be built right now. Prints one line
per check, with the command that fixes anything missing. Writes nothing.

Usage (from the project's folder):
    ./run.sh check
    uv run --project agentdojo python analysis/check_setup.py

Two more uses, for ./run.sh proof:
    uv run --project agentdojo python analysis/check_setup.py --list-generated
    uv run --project agentdojo python analysis/check_setup.py --same-as /path/to/another/copy
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from dojo_analysis.config import (
    PROJECT_ROOT,
    ComparisonConfig,
    ConfigError,
    ExperimentConfig,
    GuiConfig,
    PaperReference,
    ReproduceConfig,
    SlidesConfig,
)
from dojo_analysis.live_models import LiveModels
from dojo_analysis.repro_sheet import ReproSheetConfig
from dojo_analysis.session import AnalysisSession
from dojo_analysis.setup_check import CopyComparison, DoctorReport, SetupDoctor, expected_pages, generated_files

EXIT_FAILURE = 1
COMPARE_HEADING = "Comparing the files a fresh copy produced with the ones in this folder..."
COMPARE_ALL_CLEAR = "A fresh copy reproduces every file exactly."
COMPARE_ADVICE = "The fresh copy did not reproduce these files."


def parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the command line.

    Args:
        argv: The arguments, or None for the process's own.

    Returns:
        The parsed arguments.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--list-generated", action="store_true", help="print the files the project writes, one per line")
    modes.add_argument(
        "--same-as", type=Path, metavar="FOLDER", help="compare the files this project wrote with another copy's"
    )
    return parser.parse_args(argv)


def compare_with(copy: Path, files: tuple[Path, ...]) -> DoctorReport | None:
    """Compare this project's generated files with another copy's.

    Args:
        copy: The other copy's folder.
        files: This project's generated files.

    Returns:
        The report, or None if the folder does not exist.
    """
    if not copy.is_dir():
        return None
    results = CopyComparison(PROJECT_ROOT, copy.resolve(), files).compare()
    return DoctorReport(results, heading=COMPARE_HEADING, all_clear=COMPARE_ALL_CLEAR, advice=COMPARE_ADVICE)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the checks, or one of the two helpers, and print the outcome.

    Args:
        argv: The arguments, or None for the process's own.

    Returns:
        0 if everything is in place (or the copy matches), else 1.
    """
    arguments = parse_arguments(argv)
    try:
        reproduce, experiment, slides = ReproduceConfig.load(), ExperimentConfig.load(), SlidesConfig.load()
        gui, reference, comparison = GuiConfig.load(), PaperReference.load(), ComparisonConfig.load()
        live_models, sheet = LiveModels.load(), ReproSheetConfig.load()
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_FAILURE
    files = generated_files(reproduce, experiment, slides, sheet.output_file)
    if arguments.list_generated:
        print("\n".join(file.relative_to(PROJECT_ROOT).as_posix() for file in files))
        return 0
    if arguments.same_as is not None:
        report = compare_with(arguments.same_as, files)
        if report is None:
            print(f"error: the folder {arguments.same_as} does not exist", file=sys.stderr)
            return EXIT_FAILURE
    else:
        session = AnalysisSession(experiment, comparison)
        doctor = SetupDoctor(
            reproduce,
            experiment,
            slides,
            session=session,
            build_pages=lambda: expected_pages(session, gui, reference, slides, live_models, reproduce, sheet),
            live_dirs=tuple(model.samples_dir for model in live_models.models),
            sheet_data=sheet.output_file,
        )
        report = DoctorReport(doctor.examine())
    print(report.render())
    return report.exit_code


if __name__ == "__main__":
    sys.exit(main())
