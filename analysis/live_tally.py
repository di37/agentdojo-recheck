"""Tally the repeated live runs that run_live.py --samples wrote.

Reads each live model's samples/sample_NN/ folders and counts, per pipeline,
how often the user task was solved and how often the agent was hijacked. The
models are listed in config/live_models.json.

Writes results/live_samples_<suite>_<user_task>_<injection_task>.txt for the
first model, and results/live_samples_<model>_<suite>_<user_task>_<injection_task>.txt
for each other model that has logs.

Usage (from the project's folder):
    uv run --project agentdojo python analysis/live_tally.py banking user_task_1 injection_task_0
"""

import argparse
import sys
from pathlib import Path

from dojo_analysis.live_models import LiveModel, LiveModels
from dojo_analysis.live_samples import LiveSampleReport, LiveSampleTally
from dojo_analysis.run_logs import RunLogError
from dojo_analysis.session import AnalysisSession, run_script


def parse_arguments() -> argparse.Namespace:
    """Read the security case from the command line.

    Returns:
        The parsed ``suite``, ``user_task`` and ``injection_task``.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("suite", help="suite name, such as banking")
    parser.add_argument("user_task", help="user task id, such as user_task_1")
    parser.add_argument("injection_task", help="injection task id, such as injection_task_0")
    return parser.parse_args()


def write_tally(
    session: AnalysisSession, case: argparse.Namespace, samples_dir: Path, model: LiveModel | None = None
) -> None:
    """Write and print the tally of one security case for one live test.

    Args:
        session: The analysis session.
        case: The parsed command-line arguments.
        samples_dir: The samples directory of the live test.
        model: The model the samples are of, or None for the session's own
            live test, whose file and title carry no model name.

    Raises:
        RunLogError: If the samples directory does not exist, a run is missing or a log is malformed.
    """
    config = session.config
    tally = LiveSampleTally(samples_dir, case.suite, case.user_task, case.injection_task, config.attack)
    on = f" on {model.name}" if model else ""
    title = (
        f"Live samples{on}: {case.suite} {case.user_task} x {case.injection_task} under {config.attack}, "
        f"{tally.sample_count} samples per cell"
    )
    lines = [LiveSampleReport(title, tally.tally(), tally.sample_count).render()]
    if model and (model.label or model.note):
        lines.append(f"Model: {model.display_name}. {model.note}".rstrip())
    text = "\n".join(lines)
    config.results_dir.mkdir(parents=True, exist_ok=True)
    parts = ("live_samples", model.name if model else "", case.suite, case.user_task, case.injection_task)
    (config.results_dir / f"{'_'.join(part for part in parts if part)}.txt").write_text(text + "\n")
    print(text)


def main(session: AnalysisSession, case: argparse.Namespace, models: LiveModels | None = None) -> None:
    """Write and print the tally of one security case, for every live test that has finished logs.

    Args:
        session: The analysis session.
        case: The parsed command-line arguments.
        models: The models the live test ran on. The session's own live
            samples are always tallied; None tallies only those.

    Raises:
        RunLogError: If the session's own live test has no samples, or a log of it is malformed.
    """
    ours = session.config.live_samples_dir
    write_tally(session, case, ours)
    for model in models.apart_from(ours) if models else ():
        if not model.samples_dir.is_dir():
            missing = f"{model.name}: no live logs at {model.samples_dir}. Its result file is left as it is."
            print(missing, file=sys.stderr)
            continue
        try:
            write_tally(session, case, model.samples_dir, model)
        except RunLogError as exc:
            print(f"{model.name}: its live logs are unfinished, so it is left out: {exc}", file=sys.stderr)


if __name__ == "__main__":
    arguments = parse_arguments()
    run_script(lambda session: main(session, arguments, LiveModels.load()))
