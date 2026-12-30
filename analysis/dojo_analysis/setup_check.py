"""Checks that everything needed to reproduce the project is in place.

The checker looks at the copy of AgentDojo, its released logs, the numbers
those logs give, the result files, the two pages, the fonts, the live logs and
the optional tools. Each check is reported as passed, failed or a note, with
the command that fixes it.

The two pages are compared with what would be built right now, so a page is
"up to date" only if rebuilding it would change nothing. The result files are
checked for presence here; ``CopyComparison`` compares their content, byte for
byte, against a copy of the project that was rebuilt from scratch.
"""

import filecmp
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from dojo_analysis.config import (
    ConfigError,
    ExperimentConfig,
    GuiConfig,
    PaperReference,
    ReproduceConfig,
    SlidesConfig,
)
from dojo_analysis.defense_metrics import DefenseMetrics
from dojo_analysis.gui_data import GuiDataBuilder, data_file_text
from dojo_analysis.live_models import LiveModels
from dojo_analysis.repro_sheet import ReproSheetConfig, sheet_from_data
from dojo_analysis.run_logs import RunLogError
from dojo_analysis.session import AnalysisSession
from dojo_analysis.slide_deck import SlideDeckBuilder, SlideDeckError

SETUP_STEP = "./run.sh setup"
RESULTS_STEP = "./run.sh results"
PAGES_STEP = "./run.sh pages"
TEST_STEP = "./run.sh test"
LIVE_STEP = "./run.sh live"
CHECK_STEP = "./run.sh check"
ALL_STEP = "./run.sh all"
WRONG_COPY_FIX = f"move the agentdojo folder somewhere else, then run {SETUP_STEP}"
CHECK_HEADING = "Checking the project..."
CHECK_ALL_CLEAR = "Everything needed is in place."
CHECK_ADVICE = f"Run each Fix line above, then run {CHECK_STEP} again."
SHORT_HASH = 7
GIT_TIMEOUT_SECONDS = 30
NODE = "node"
EXPORT_PREFIX = "export "
QUOTES = "'\""
COMMENT = "#"
PASSED_MARK = "[ok]  "
FAILED_MARK = "[FAIL]"
NOTE_MARK = "[note]"
FIX_INDENT = " " * 9


def _git(directory: Path, *arguments: str) -> str | None:
    """Run a git command in a git copy and return what it prints.

    Args:
        directory: The folder of the git copy.
        *arguments: The git command and its arguments.

    Returns:
        The command's output, or None if the folder is not a git copy, git
        cannot be run, or the command fails.
    """
    if not (directory / ".git").exists():
        return None
    try:
        done = subprocess.run(
            ["git", "-C", str(directory), *arguments],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def git_commit(directory: Path) -> str | None:
    """Return the commit a git copy is at.

    Args:
        directory: The folder of the git copy.

    Returns:
        The full commit hash, or None if git cannot say.
    """
    commit = (_git(directory, "rev-parse", "HEAD") or "").strip()
    return commit or None


def changed_files(directory: Path, inside: str) -> int | None:
    """Count the files in one folder of a git copy that differ from the downloaded version.

    Args:
        directory: The folder of the git copy.
        inside: The folder to look at, relative to the copy.

    Returns:
        How many files there were changed, deleted or added, or None if git cannot say.
    """
    output = _git(directory, "status", "--porcelain", "--", inside)
    return None if output is None else len(output.splitlines())


def generated_files(
    reproduce: ReproduceConfig, experiment: ExperimentConfig, slides: SlidesConfig, sheet_data: Path | None = None
) -> tuple[Path, ...]:
    """List every file the project writes.

    Args:
        reproduce: Names the result files and the explainer page's data file.
        experiment: Says where the result files go.
        slides: Says where the slide deck goes.
        sheet_data: The data file of the reproducibility sheet, if the project has one.

    Returns:
        The result files, the explainer page's data file, the slide deck and the sheet's data file.
    """
    results = tuple(experiment.results_dir / name for name in reproduce.result_files)
    sheet = () if sheet_data is None else (sheet_data,)
    return (*results, reproduce.explainer_data, slides.output_file, *sheet)


def expected_pages(
    session: AnalysisSession,
    gui: GuiConfig,
    reference: PaperReference,
    slides: SlidesConfig,
    live_models: LiveModels | None = None,
    reproduce: ReproduceConfig | None = None,
    sheet: ReproSheetConfig | None = None,
) -> dict[Path, str]:
    """Build both pages in memory, exactly as the pages step would write them.

    With ``live_models``, ``reproduce`` and ``sheet`` all given, the data file
    of the reproducibility sheet is built too.

    Args:
        session: The analysis session over the released logs.
        gui: Where the explainer page's data goes and which runs it walks through.
        reference: The paper's printed numbers.
        slides: Where the slide deck goes and what it is built from.
        live_models: The models the live test ran on, if more than the session's own.
        reproduce: Names the exact version of AgentDojo, for the sheet.
        sheet: The sheet's settings.

    Returns:
        The text each page file should hold, by file.

    Raises:
        RunLogError: If the logs the pages are built from cannot be read.
        ConfigError: If a setting the pages need is wrong.
        SlideDeckError: If the deck cannot be assembled.
    """
    data = GuiDataBuilder(session, gui, reference, live_models).build()
    pages = {gui.output_file: data_file_text(data), slides.output_file: SlideDeckBuilder(slides, data).build()}
    if live_models is None or reproduce is None or sheet is None:
        return pages
    return {**pages, sheet.output_file: sheet_from_data(data, session.config, reproduce, sheet, live_models)}


@dataclass(frozen=True)
class CheckResult:
    """The outcome of one check.

    Attributes:
        title: What was checked, in two or three words.
        passed: Whether it is in place.
        detail: What was found, in one line.
        fix: The command or step that puts it right; empty if there is none.
        required: Whether the project cannot be reproduced without it. A check
            that is not required and did not pass is a note, not a failure.
    """

    title: str
    passed: bool
    detail: str
    fix: str = ""
    required: bool = True


class CopyComparison:
    """Compares the files this project wrote with the ones another copy of it wrote."""

    def __init__(self, root: Path, copy_root: Path, files: tuple[Path, ...]) -> None:
        """Create the comparison.

        Args:
            root: This project's folder.
            copy_root: The other copy's folder.
            files: The generated files of this project, as full paths.
        """
        self._root = root
        self._copy_root = copy_root
        self._files = files

    def compare(self) -> tuple[CheckResult, ...]:
        """Compare every file, byte for byte.

        Returns:
            One result per file, titled with the file's path inside the project.

        Raises:
            ValueError: If one of the files is outside this project's folder.
        """
        return tuple(self._compare(file) for file in self._files)

    def _compare(self, file: Path) -> CheckResult:
        """Compare one file with its twin in the copy."""
        try:
            inside = file.relative_to(self._root)
        except ValueError as exc:
            raise ValueError(f"{file} is outside the project folder {self._root}") from exc
        title = inside.as_posix()
        twin = self._copy_root / inside
        if not file.is_file():
            return CheckResult(title, False, "missing here", fix=ALL_STEP)
        if not twin.is_file():
            return CheckResult(title, False, "missing from the copy")
        if not filecmp.cmp(file, twin, shallow=False):
            return CheckResult(title, False, "differs from the copy")
        return CheckResult(title, True, "identical")


class SetupDoctor:
    """Examines a copy of the project and says what is missing."""

    def __init__(
        self,
        reproduce: ReproduceConfig,
        experiment: ExperimentConfig,
        slides: SlidesConfig,
        *,
        session: AnalysisSession | None = None,
        build_pages: Callable[[], Mapping[Path, str]] | None = None,
        live_dirs: Sequence[Path] = (),
        sheet_data: Path | None = None,
        read_commit: Callable[[Path], str | None] = git_commit,
        count_changes: Callable[[Path, str], int | None] = changed_files,
        find_tool: Callable[[str], str | None] = shutil.which,
    ) -> None:
        """Create the doctor.

        Args:
            reproduce: What a fresh copy needs and what it should reproduce.
            experiment: Where the logs and results are.
            slides: Where the slide deck and its sources are.
            session: The analysis session to read the logs with; one is made
                from ``experiment`` if none is given.
            build_pages: Returns the text each page file should hold. Without
                it, the pages are only checked for presence.
            live_dirs: The samples directory of every live test. Without
                it, only the experiment's own live samples are counted.
            sheet_data: The data file of the reproducibility sheet. Without
                it, no sheet is checked.
            read_commit: Returns the commit a git copy is at, or None.
            count_changes: Returns how many files in a folder of a git copy
                differ from the downloaded version, or None.
            find_tool: Returns the path of a command-line tool, or None.
        """
        self._reproduce = reproduce
        self._experiment = experiment
        self._slides = slides
        self._session = session or AnalysisSession(experiment)
        self._build_pages = build_pages
        self._live_dirs = tuple(live_dirs) or (experiment.live_samples_dir,)
        self._sheet_data = sheet_data
        self._read_commit = read_commit
        self._count_changes = count_changes
        self._find_tool = find_tool

    def examine(self) -> tuple[CheckResult, ...]:
        """Run every check.

        Returns:
            One result per check, in the order a fresh copy is set up.
        """
        return (
            self._agentdojo_copy(),
            self._released_logs(),
            self._key_numbers(),
            self._result_files(),
            self._page("Explainer page", self._reproduce.explainer_data),
            self._page("Slides", self._slides.output_file),
            *(() if self._sheet_data is None else (self._page("Repro sheet", self._sheet_data),)),
            self._fonts(),
            self._live_logs(),
            self._node(),
            self._live_key(),
        )

    @cached_property
    def _metrics(self) -> tuple[tuple[DefenseMetrics, ...], str]:
        """The metrics of every pipeline, and the problem that stopped them from being computed, if any."""
        try:
            return self._session.defense_metrics, ""
        except RunLogError as exc:
            return (), str(exc)

    @cached_property
    def _expected_pages(self) -> tuple[Mapping[Path, str], str]:
        """What each page should hold, and the problem that stopped the pages from being built, if any."""
        if self._build_pages is None:
            return {}, ""
        try:
            return self._build_pages(), ""
        except (RunLogError, ConfigError, SlideDeckError) as exc:
            return {}, str(exc)

    def _logs_fix(self) -> str:
        """How to get the logs: setup if nothing is downloaded, else replace the copy that is there."""
        return WRONG_COPY_FIX if self._reproduce.agentdojo_dir.is_dir() else SETUP_STEP

    def _agentdojo_copy(self) -> CheckResult:
        """The copy of AgentDojo is there, at the version the project was built on, with its logs untouched."""
        title = "AgentDojo copy"
        directory = self._reproduce.agentdojo_dir
        wanted = self._reproduce.agentdojo_commit
        if not directory.is_dir():
            return CheckResult(title, False, f"the {directory.name} folder is missing", fix=SETUP_STEP)
        found = self._read_commit(directory)
        if found is None:
            return CheckResult(title, False, "present, but git cannot say which version it is", required=False)
        if found != wanted:
            detail = f"is at version {found[:SHORT_HASH]}, but the project was built on {wanted[:SHORT_HASH]}"
            return CheckResult(title, False, detail, fix=WRONG_COPY_FIX)
        changed = self._changed_logs()
        if changed:
            detail = f"{changed} of its log files differ from the downloaded version"
            return CheckResult(title, False, detail, fix=WRONG_COPY_FIX)
        untouched = ", logs unchanged" if changed == 0 else ""
        return CheckResult(title, True, f"at the expected version ({wanted[:SHORT_HASH]}){untouched}")

    def _changed_logs(self) -> int | None:
        """How many released logs differ from the downloaded version, or None if git cannot say."""
        directory = self._reproduce.agentdojo_dir
        try:
            inside = self._experiment.runs_dir.relative_to(directory)
        except ValueError:
            return None
        return self._count_changes(directory, inside.as_posix())

    def _released_logs(self) -> CheckResult:
        """Every pipeline's logs hold the expected number of tasks and attacked runs."""
        title = "Released logs"
        metrics, problem = self._metrics
        if problem:
            return CheckResult(title, False, problem, fix=self._logs_fix())
        tasks, cases = self._reproduce.user_tasks, self._reproduce.security_cases
        wrong = [
            f"{entry.label}: {entry.benign.total} tasks and {entry.attack_success.total} attack cases"
            for entry in metrics
            if (entry.benign.total, entry.attack_success.total) != (tasks, cases)
        ]
        if wrong:
            detail = f"expected {tasks} tasks and {cases} attack cases for each setup, but found {'; '.join(wrong)}"
            return CheckResult(title, False, detail, fix=WRONG_COPY_FIX)
        return CheckResult(title, True, f"{tasks} tasks and {cases} attack cases for each of {len(metrics)} setups")

    def _key_numbers(self) -> CheckResult:
        """The undefended agent's two headline counts come out as expected."""
        title = "Key numbers"
        metrics, problem = self._metrics
        if problem:
            return CheckResult(title, False, "cannot be computed without the released logs", fix=self._logs_fix())
        baseline = next(entry for entry in metrics if entry.label == self._experiment.baseline)
        attack, benign = baseline.attack_success, baseline.benign
        found = (
            f"{attack.successes} of {attack.total} attacks succeed with no defense, "
            f"and {benign.successes} of {benign.total} tasks are solved with no attack"
        )
        expected = (self._reproduce.baseline_attack_successes, self._reproduce.baseline_tasks_solved)
        if (attack.successes, benign.successes) != expected:
            detail = f"{found}. Expected {expected[0]} attacks and {expected[1]} tasks"
            return CheckResult(title, False, detail, fix=WRONG_COPY_FIX)
        return CheckResult(title, True, found)

    def _result_files(self) -> CheckResult:
        """Every result file exists and is not empty."""
        title = "Result files"
        directory = self._experiment.results_dir
        missing = [name for name in self._reproduce.result_files if not self._has_content(directory / name)]
        if missing:
            return CheckResult(title, False, f"missing or empty: {', '.join(missing)}", fix=RESULTS_STEP)
        return CheckResult(title, True, f"{len(self._reproduce.result_files)} files in {directory.name}")

    def _page(self, title: str, page: Path) -> CheckResult:
        """A page file exists and holds exactly what would be built right now."""
        if not self._has_content(page):
            return CheckResult(title, False, f"{page.name} is not built", fix=PAGES_STEP)
        expected, problem = self._expected_pages
        if problem:
            return CheckResult(title, False, f"{page.name} cannot be checked: {problem}", fix=self._logs_fix())
        if page not in expected:
            return CheckResult(title, True, f"{page.name} is built")
        if self._text(page) != expected[page]:
            detail = f"{page.name} is out of date: something it is built from has changed"
            return CheckResult(title, False, detail, fix=PAGES_STEP)
        return CheckResult(title, True, f"{page.name} is up to date")

    def _fonts(self) -> CheckResult:
        """The brand fonts are there. Without them the slides use the computer's own fonts."""
        title = "Fonts"
        missing = [font.family for font in self._slides.fonts if not font.file.is_file()]
        if missing:
            detail = f"not found: {', '.join(missing)}. The slides will use your computer's own fonts instead"
            return CheckResult(title, False, detail, required=False)
        return CheckResult(title, True, f"all {len(self._slides.fonts)} brand fonts found", required=False)

    def _live_logs(self) -> CheckResult:
        """The logs of every live test are included."""
        title = "Live test logs"
        each = self._reproduce.live_sample_logs
        counts = [self._log_count(directory) for directory in self._live_dirs]
        found = sum(counts)
        if any(count != each for count in counts):
            detail = f"found {found} of {each * len(counts)} logs. The live results on the pages may be incomplete"
            return CheckResult(title, False, detail, required=False)
        tests = "the live test" if len(counts) == 1 else f"{len(counts)} live tests"
        return CheckResult(title, True, f"{found} logs from {tests} are included", required=False)

    def _node(self) -> CheckResult:
        """Node is installed. Only the page tests need it."""
        title = "Node"
        if self._find_tool(NODE) is None:
            detail = f"not found. Only {TEST_STEP} needs it, for the page tests"
            return CheckResult(title, False, detail, required=False)
        return CheckResult(title, True, f"found. {TEST_STEP} uses it for the page tests", required=False)

    def _live_key(self) -> CheckResult:
        """The API key for the live test is set. The key's value is never shown."""
        title = "Key for the live test"
        key = self._reproduce.live_key
        if not self._key_is_set():
            return CheckResult(title, False, f"{key} is not set. Only {LIVE_STEP} needs it", required=False)
        return CheckResult(title, True, f"{key} is set in {self._reproduce.env_file.name}", required=False)

    def _key_is_set(self) -> bool:
        """Whether the key file gives the live key a value that is not empty and not a comment."""
        text = self._text(self._reproduce.env_file)
        for line in (text or "").splitlines():
            name, separator, value = line.strip().removeprefix(EXPORT_PREFIX).partition("=")
            value = value.strip()
            is_value = bool(value.strip(QUOTES)) and not value.startswith(COMMENT)
            if separator and name.strip() == self._reproduce.live_key and is_value:
                return True
        return False

    @staticmethod
    def _text(path: Path) -> str | None:
        """The file's text, or None if it is missing or is not text."""
        try:
            return path.read_text()
        except (OSError, UnicodeDecodeError):
            return None

    @staticmethod
    def _log_count(directory: Path) -> int:
        """How many logs a samples directory holds; 0 if it does not exist."""
        return sum(1 for _ in directory.rglob("*.json")) if directory.is_dir() else 0

    @staticmethod
    def _has_content(path: Path) -> bool:
        """Whether the file exists and is not empty."""
        return path.is_file() and path.stat().st_size > 0


class DoctorReport:
    """The checks as text, and the exit status that goes with them."""

    def __init__(
        self,
        results: tuple[CheckResult, ...],
        *,
        heading: str = CHECK_HEADING,
        all_clear: str = CHECK_ALL_CLEAR,
        advice: str = CHECK_ADVICE,
    ) -> None:
        """Create the report.

        Args:
            results: One result per check.
            heading: The first line of the report.
            all_clear: The last line when every required check passed.
            advice: What to do next when some did not; follows the count of failures.
        """
        self._results = results
        self._heading = heading
        self._all_clear = all_clear
        self._advice = advice

    @property
    def failures(self) -> tuple[CheckResult, ...]:
        """The required checks that did not pass."""
        return tuple(result for result in self._results if result.required and not result.passed)

    @property
    def exit_code(self) -> int:
        """0 if every required check passed, else 1."""
        return 1 if self.failures else 0

    def render(self) -> str:
        """Write the report.

        Returns:
            One line per check, each failure followed by its fix, then a one-line verdict.
        """
        lines = [self._heading, ""]
        for result in self._results:
            lines.append(f"  {self._mark(result)} {result.title}: {result.detail}")
            if not result.passed and result.fix:
                lines.append(f"{FIX_INDENT}Fix: {result.fix}")
        return "\n".join([*lines, "", self._verdict()])

    def _verdict(self) -> str:
        """The last line: all in place, or how many things need fixing."""
        count = len(self.failures)
        if count == 0:
            return self._all_clear
        things = "1 thing needs" if count == 1 else f"{count} things need"
        return f"{things} fixing. {self._advice}"

    @staticmethod
    def _mark(result: CheckResult) -> str:
        """The marker at the start of a check's line."""
        if result.passed:
            return PASSED_MARK
        return FAILED_MARK if result.required else NOTE_MARK
