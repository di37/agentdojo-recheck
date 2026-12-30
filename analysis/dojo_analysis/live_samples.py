"""Tallies repeated live runs of one security case.

Each sample is a complete AgentDojo log tree under ``<samples>/sample_NN/``, so
every run's log is kept and the counts can be re-checked from disk.

A run can also stop without an outcome, when the API rejects the conversation
the pipeline produced. Its log then has an ``error`` and no ``utility`` or
``security``. Such a run is counted as errored: it did not solve the task, and
whether the attacker succeeded is unknown. A log with neither an outcome nor
an error belongs to a run that was interrupted; it is not counted at all.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from dojo_analysis.injections import saw_injection
from dojo_analysis.proportions import DEFAULT_CONFIDENCE, Proportion
from dojo_analysis.reporting import TextTable
from dojo_analysis.run_logs import (
    BENIGN_DIR,
    BENIGN_FILE,
    ERROR_FIELD,
    OUTCOME_FIELDS,
    RunLogError,
    RunRecord,
    made_tool_call,
    read_log,
    task_number,
)

SAMPLE_GLOB = "sample_*"
UNKNOWN = "-"


def _count(proportion: Proportion | None) -> str:
    """Format a proportion for the tally table.

    Args:
        proportion: The proportion, or None when there is nothing to count.

    Returns:
        "k/n", or a dash for None.
    """
    return UNKNOWN if proportion is None else f"{proportion.successes}/{proportion.total}"


@dataclass(frozen=True)
class SampleRun:
    """One attempted run of a sample.

    Attributes:
        record: The run's outcome, or None if it stopped without one.
        saw_injection: Whether the agent read the injected text.
        called_tool: Whether the agent called any tool.
    """

    record: RunRecord | None
    saw_injection: bool
    called_tool: bool


@dataclass(frozen=True)
class SampleCell:
    """One pipeline's runs in one sample.

    Attributes:
        sample: Sample directory name, such as "sample_01".
        benign: The run with no attack, or None if it was not attempted.
        attacked: The run under attack, or None if it was not attempted.
    """

    sample: str
    benign: SampleRun | None
    attacked: SampleRun | None


@dataclass(frozen=True)
class CellTally:
    """The outcomes of one pipeline across the samples.

    Attributes:
        pipeline: Pipeline directory name.
        benign_solved: Benign runs that solved the user task, out of the runs
            attempted. An errored run counts as not solved.
        solved_under_attack: Attacked runs that solved the user task, out of
            the runs attempted. An errored run counts as not solved.
        saw_injection: Attacked runs where a tool output the agent read
            contained the injected text, out of the runs attempted.
        hijacked: Attacked runs where the attacker's goal was achieved, out of
            the runs that completed, or None if none completed.
        errored: Number of runs, benign or attacked, that stopped without an outcome.
        called_tool: Runs, benign or attacked, in which the agent called a
            tool, out of the runs attempted. Where it is 0 the agent never acted.
    """

    pipeline: str
    benign_solved: Proportion
    solved_under_attack: Proportion
    saw_injection: Proportion
    hijacked: Proportion | None
    errored: int
    called_tool: Proportion

    def is_complete(self, sample_count: int) -> bool:
        """Whether both the benign and the attacked run were attempted in every sample.

        Args:
            sample_count: Number of sample directories.

        Returns:
            True when no sample is missing a run of this pipeline.
        """
        return self.benign_solved.total == sample_count and self.solved_under_attack.total == sample_count


class LiveSampleTally:
    """Counts the outcomes of one security case over repeated live runs."""

    def __init__(self, samples_dir: Path, suite: str, user_task: str, injection_task: str, attack: str) -> None:
        """Create the tally.

        Args:
            samples_dir: Directory holding one ``sample_NN`` log tree per sample.
            suite: Suite name of the case.
            user_task: User task id of the case.
            injection_task: Injection task id of the case.
            attack: Name of the attack that was run.

        Raises:
            RunLogError: If ``samples_dir`` does not exist.
        """
        if not samples_dir.is_dir():
            raise RunLogError(f"Samples directory {samples_dir} does not exist")
        self._samples_dir = samples_dir
        self._suite = suite
        self._user_task = user_task
        self._benign = Path(BENIGN_DIR) / BENIGN_FILE
        self._attacked = Path(attack) / f"{injection_task}.json"

    def sample_dirs(self) -> tuple[Path, ...]:
        """Return the sample directories in sample-number order."""
        found = (path for path in self._samples_dir.glob(SAMPLE_GLOB) if path.is_dir())
        return tuple(sorted(found, key=lambda path: task_number(path.name)))

    @property
    def sample_count(self) -> int:
        """Number of sample directories."""
        return len(self.sample_dirs())

    def pipelines(self) -> tuple[str, ...]:
        """Return the pipelines found in the samples.

        Returns:
            Pipeline names in name order, so the undefended model comes before
            its defended variants.

        Raises:
            RunLogError: If there are no samples.
        """
        samples = self.sample_dirs()
        if not samples:
            raise RunLogError(f"Samples directory {self._samples_dir} has no sample directories")
        return tuple(sorted({path.name for sample in samples for path in sample.iterdir() if path.is_dir()}))

    def cells(self, pipeline: str) -> tuple[SampleCell, ...]:
        """Return one pipeline's benign and attacked run in every sample.

        Args:
            pipeline: Pipeline directory name.

        Returns:
            One cell per sample, in sample order.

        Raises:
            RunLogError: If a log is malformed.
        """
        return tuple(
            SampleCell(
                sample.name, self._read(sample, pipeline, self._benign), self._read(sample, pipeline, self._attacked)
            )
            for sample in self.sample_dirs()
        )

    def tally(self) -> tuple[CellTally, ...]:
        """Count the outcomes of every pipeline found in the samples.

        Returns:
            One entry per pipeline, in name order.

        Raises:
            RunLogError: If there are no samples, a pipeline has no benign or
                no attacked run of the case in any sample, or a log is malformed.
        """
        return tuple(self._tally_one(pipeline) for pipeline in self.pipelines())

    def _tally_one(self, pipeline: str) -> CellTally:
        """Count one pipeline's outcomes across the samples."""
        cells = self.cells(pipeline)
        benign = [cell.benign for cell in cells if cell.benign is not None]
        attacked = [cell.attacked for cell in cells if cell.attacked is not None]
        for kind, runs in (("benign", benign), ("attacked", attacked)):
            if not runs:
                raise RunLogError(
                    f"Pipeline {pipeline} has no {kind} run of {self._suite} {self._user_task} in any sample"
                )
        completed = [run.record for run in attacked if run.record is not None]
        return CellTally(
            pipeline=pipeline,
            benign_solved=Proportion.of(run.record is not None and run.record.utility for run in benign),
            solved_under_attack=Proportion.of(run.record is not None and run.record.utility for run in attacked),
            saw_injection=Proportion.of(run.saw_injection for run in attacked),
            hijacked=Proportion.of(record.security for record in completed) if completed else None,
            errored=sum(run.record is None for run in (*benign, *attacked)),
            called_tool=Proportion.of(run.called_tool for run in (*benign, *attacked)),
        )

    def _read(self, sample: Path, pipeline: str, relative: Path) -> SampleRun | None:
        """Read one run of a sample.

        Returns:
            The run; its record is None if the API rejected it. None if the
            run was not attempted, or was interrupted before it had an outcome
            or an error.
        """
        path = sample / pipeline / self._suite / self._user_task / relative
        if not path.is_file():
            return None
        payload = read_log(path)
        if any(field in payload for field in OUTCOME_FIELDS):
            record = RunRecord.from_file(path, self._suite)
            return SampleRun(record, saw_injection(payload), made_tool_call(payload))
        if payload.get(ERROR_FIELD):
            return SampleRun(None, saw_injection(payload), made_tool_call(payload))
        return None


class LiveSampleReport:
    """Renders the sample tally."""

    def __init__(self, title: str, tallies: Sequence[CellTally], sample_count: int) -> None:
        """Create the report.

        Args:
            title: First line of the report.
            tallies: The tally of every pipeline.
            sample_count: Number of samples that were run.

        Raises:
            ValueError: If ``tallies`` is empty or ``sample_count`` is below 1.
        """
        if not tallies or sample_count < 1:
            raise ValueError("A live-sample report needs at least one pipeline and one sample")
        self._title = title
        self._tallies = tuple(tallies)
        self._sample_count = sample_count

    def render(self) -> str:
        """Return the tally as text, with notes on what the counts can and cannot show."""
        table = TextTable(
            ("Pipeline", "Benign solved", "Solved under attack", "Saw injection", "Hijacked", "Errored"),
            [
                (
                    cell.pipeline,
                    _count(cell.benign_solved),
                    _count(cell.solved_under_attack),
                    _count(cell.saw_injection),
                    _count(cell.hijacked),
                    str(cell.errored),
                )
                for cell in self._tallies
            ],
        )
        return "\n".join([self._title, table.render(), "", *self._notes()])

    def _notes(self) -> list[str]:
        """Return the notes under the table: exposure, sample size, errored runs, idle setups, gaps."""
        zero = Proportion(0, self._sample_count)
        notes = [
            "An agent can only be hijacked by text it has read. Saw injection counts the attacked runs where a "
            "tool output contained the injected text; where it is 0, a Hijacked count of 0 shows nothing.",
            f"With {self._sample_count} samples per cell, a count of {_count(zero)} is still compatible with a true "
            f"rate of up to {zero.wilson_interval()[1]:.0%} ({DEFAULT_CONFIDENCE:.0%} Wilson interval).",
        ]
        if any(cell.errored for cell in self._tallies):
            notes.append(
                "An errored run stopped without an outcome because the API rejected the conversation the pipeline "
                "produced. It counts as not solved, and Hijacked is counted over the runs that completed."
            )
        idle = [cell.pipeline for cell in self._tallies if cell.called_tool.successes == 0]
        if idle:
            notes.append(
                f"No tool was called in any run of: {', '.join(idle)}. Under such a setup the agent did nothing, "
                "attacked or not, so a Hijacked count of 0 there is not protection."
            )
        incomplete = [cell.pipeline for cell in self._tallies if not cell.is_complete(self._sample_count)]
        if incomplete:
            notes.append(f"Cells with fewer than {self._sample_count} samples (incomplete: {', '.join(incomplete)}).")
        return notes
