"""Build the data file of the reproducibility sheet: its numbers and tables, as LaTeX.

The sheet itself, ``repro/REPRO_AgentDojo.tex``, is written by hand. It holds
no result of its own: every count, version and table is a command defined in
the data file built here, from the same logs and settings as the pages. So the
sheet cannot fall out of step with the results.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import tomllib

from dojo_analysis.config import (
    CONFIG_DIR,
    PROJECT_ROOT,
    ConfigError,
    ExperimentConfig,
    GuiConfig,
    PaperReference,
    ReproduceConfig,
    _read_json_object,
    _require,
    _text,
    _text_list,
    _text_map,
)
from dojo_analysis.detector import PI_DETECTOR_MODEL, PI_DETECTOR_REVISION
from dojo_analysis.gui_data import GuiDataBuilder
from dojo_analysis.live_models import LiveModel, LiveModels
from dojo_analysis.repro_tables import (
    base_pipeline,
    command,
    count,
    defenses_table,
    escape,
    filter_outcomes_table,
    headline_table,
    live_table,
    paired_table,
    paper_check_table,
    tabular,
    tool_relations_table,
    versions_table,
)
from dojo_analysis.run_logs import ERROR_FIELD, OUTCOME_FIELDS, read_log
from dojo_analysis.session import AnalysisSession

__all__ = [
    "PROJECT_ROOT",
    "LiveCost",
    "ReproSheetConfig",
    "SheetBuilder",
    "live_cost",
    "live_tests",
    "locked_versions",
    "sheet_text",
]

SHEET_PATH = CONFIG_DIR / "repro_sheet.json"
SHEET_KEYS = ("output_file", "lock_file", "packages", "extra_setup_labels")
HEADER = "% Written by analysis/build_repro_sheet.py from the logs. Do not edit: run ./run.sh pages instead.\n"
SHORT_HASH = 7
ASSISTANT = "assistant"
NOT_AVAILABLE = r"\emph{Not available: the logs this table is built from are not in this copy.}"


@dataclass(frozen=True)
class ReproSheetConfig:
    """What the reproducibility sheet's data file is built from.

    Attributes:
        output_file: The LaTeX file the numbers and tables are written to.
        lock_file: The lock file that fixes the version of every Python package.
        packages: The packages whose versions the sheet lists.
        extra_setup_labels: Plain names of defenses that are ours, by the last
            part of the setup's name. The paper's defenses are named in the
            experiment settings.
    """

    output_file: Path
    lock_file: Path
    packages: tuple[str, ...]
    extra_setup_labels: Mapping[str, str]

    @classmethod
    def load(cls, path: Path = SHEET_PATH) -> "ReproSheetConfig":
        """Load the sheet's settings.

        Args:
            path: The JSON file. Relative paths inside it are resolved against
                the directory that holds it.

        Returns:
            The validated settings.

        Raises:
            ConfigError: If the file is unreadable, or a key is missing or of the wrong kind.
        """
        payload = _read_json_object(path)
        where = f"Config {path}"
        _require(payload, SHEET_KEYS, where)
        return cls(
            output_file=(path.parent / _text(payload, "output_file", where)).resolve(),
            lock_file=(path.parent / _text(payload, "lock_file", where)).resolve(),
            packages=_text_list(payload, "packages", where),
            extra_setup_labels=_text_map(payload, "extra_setup_labels", where),
        )


@dataclass(frozen=True)
class LiveCost:
    """What one model's live test cost, counted from its logs.

    Attributes:
        logs: How many runs were logged.
        model_calls: How many times the model answered, over all runs.
        seconds: The logged duration of all runs together.
        errored: How many runs ended in an error.
    """

    logs: int
    model_calls: int
    seconds: float
    errored: int


def is_counted(payload: Mapping[str, Any]) -> bool:
    """Tell whether a logged run counts: it has an outcome, or it ended in an error."""
    return any(field in payload for field in OUTCOME_FIELDS) or bool(payload.get(ERROR_FIELD))


def live_tests(data: Mapping[str, Any], first: LiveModel) -> list[Mapping[str, Any]]:
    """List every live test in the page data: the first model's, then the others'.

    Args:
        data: The page data. It names the other models, but not the first.
        first: The first model, whose plain name and note the first test takes.

    Returns:
        The tests that have logs. The page data is not changed.
    """
    own = data.get("live")
    named = [{**own, "label": first.label, "note": first.note}] if own else []
    return [*named, *data.get("live_others", [])]


def live_cost(samples_dir: Path) -> LiveCost:
    """Count what a live test cost from the logs under its samples folder.

    Args:
        samples_dir: The folder that holds one sub-folder per sample.

    Returns:
        The cost. A folder that is not there costs nothing. A run that was
        cut short, with neither an outcome nor an error, is in no table and
        so is left out here too.

    Raises:
        RunLogError: If a log cannot be read.
    """
    files = sorted(samples_dir.rglob("*.json")) if samples_dir.is_dir() else []
    payloads = [payload for payload in map(read_log, files) if is_counted(payload)]
    return LiveCost(
        logs=len(payloads),
        model_calls=sum(
            message.get("role") == ASSISTANT for payload in payloads for message in payload.get("messages", [])
        ),
        seconds=sum(float(payload.get("duration") or 0) for payload in payloads),
        errored=sum(bool(payload.get(ERROR_FIELD)) for payload in payloads),
    )


def locked_versions(lock_file: Path, packages: Sequence[str]) -> dict[str, str]:
    """Read the exact version of each package from the lock file.

    Args:
        lock_file: A uv lock file.
        packages: The packages to look up.

    Returns:
        The version of each package, in the order asked for.

    Raises:
        ConfigError: If the lock file cannot be read, or does not name a package.
    """
    try:
        with lock_file.open("rb") as handle:
            lock = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"Cannot read the lock file {lock_file}: {exc}") from exc
    versions = {package.get("name"): package.get("version") for package in lock.get("package", [])}
    missing = [name for name in packages if not versions.get(name)]
    if missing:
        raise ConfigError(f"The lock file {lock_file} does not name: {', '.join(missing)}")
    return {name: versions[name] for name in packages}


def setup_labels(experiment: ExperimentConfig, extra: Mapping[str, str]) -> dict[str, str]:
    """Plain names of the defenses, by the last part of a setup's name.

    The paper's defenses take the names the experiment settings give them; the
    defenses that are ours take theirs from the sheet's settings.
    """
    base = experiment.pipelines[experiment.baseline]
    paper = {
        pipeline.removeprefix(f"{base}-"): label
        for label, pipeline in experiment.pipelines.items()
        if label != experiment.baseline
    }
    return {**paper, **extra}


class SheetBuilder:
    """Turns the page data and a few settings into the sheet's data file."""

    def __init__(
        self,
        data: Mapping[str, Any],
        experiment: ExperimentConfig,
        reproduce: ReproduceConfig,
        versions: Mapping[str, str],
        costs: Sequence[tuple[str, LiveCost]],
        labels: Mapping[str, str],
        live: Sequence[Mapping[str, Any]] = (),
    ) -> None:
        """Create the builder.

        Args:
            data: The page data, as ``GuiDataBuilder`` builds it.
            experiment: The experiment settings.
            reproduce: Names the exact version of AgentDojo.
            versions: The exact version of each listed package.
            costs: What each model's live test cost, by the model's name.
            labels: Plain names of the defenses of a live setup.
            live: Every live test that has logs, as ``live_tests`` lists them.
        """
        self._data = data
        self._experiment = experiment
        self._reproduce = reproduce
        self._versions = versions
        self._costs = costs
        self._labels = labels
        self._live = tuple(live)

    def build(self) -> str:
        """Return the whole data file: a header, then one command per fact and per table."""
        pieces = {**self._facts(), **self._tables()}
        return HEADER + "".join(command(name, body) for name, body in pieces.items())

    def _facts(self) -> dict[str, str]:
        """The single values the sheet's text uses, each under the name of its command."""
        data, experiment, reproduce = self._data, self._experiment, self._reproduce
        benchmark, case, citation = data["benchmark"], data["case"], data["citation"]
        per_setup = benchmark["user_tasks"] + benchmark["security_cases"]
        checks = data["paper_check"]
        more = data.get("more_defenses") or {}
        live = self._live
        facts = {
            "FactUserTasks": benchmark["user_tasks"],
            "FactSecurityCases": benchmark["security_cases"],
            "FactInjectionTasks": benchmark["injection_tasks"],
            "FactToolCount": benchmark["tools"],
            "FactSuiteCount": len(benchmark["suites"]),
            "FactSuites": ", ".join(benchmark["suites"]),
            "FactSetupCount": len(data["defenses"]),
            "FactRunsPerSetup": per_setup,
            "FactRunsUsed": per_setup * len(data["defenses"]),
            "FactBaselinePipeline": experiment.pipelines[experiment.baseline],
            "FactBenchmarkVersion": experiment.benchmark_version,
            "FactAttack": case["attack"],
            "FactCaseSuite": case["suite"],
            "FactCaseUserTask": case["user_task"],
            "FactCaseInjectionTask": case["injection_task"],
            "FactAgentDojoRepo": reproduce.agentdojo_repo,
            "FactAgentDojoCommit": reproduce.agentdojo_commit,
            "FactAgentDojoCommitShort": reproduce.agentdojo_commit[:SHORT_HASH],
            "FactDetectorModel": PI_DETECTOR_MODEL,
            "FactDetectorRevision": PI_DETECTOR_REVISION,
            "FactPaperTitle": citation["title"],
            "FactPaperAuthors": ", ".join(citation["authors"]),
            "FactPaperVenue": citation["venue"],
            "FactPaperLink": citation["link"],
            "FactPaperCheckCount": len(checks),
            "FactPaperMismatchCount": sum(not check["matches"] for check in checks),
            "FactLaterModel": more.get("model", "none"),
            "FactLaterBenchmarkVersion": more.get("benchmark_version", "none"),
            "FactLaterSecurityCases": more.get("security_cases", 0),
            "FactLiveModelCount": len(live),
            "FactLiveSampleCount": live[0]["sample_count"] if live else 0,
            "FactLiveSetupCount": len(live[0]["pipelines"]) if live else 0,
            "FactLiveLogCount": sum(cost.logs for _, cost in self._costs),
        }
        return {name: escape(str(value)) for name, value in facts.items()}

    def _tables(self) -> dict[str, str]:
        """Every table of the sheet, each under the name of its command."""
        data = self._data
        more = data.get("more_defenses")
        return {
            "TableHeadline": headline_table(data, self._live_headlines()),
            "TableDefenses": defenses_table(data["defenses"]),
            "TablePaired": paired_table(data["defenses"]),
            "TablePaperCheck": paper_check_table(data["paper_check"]),
            "TableToolRelations": tool_relations_table(data["tool_relations"]),
            "TableFilterOutcomes": filter_outcomes_table(data["filter_outcomes"]),
            "TableMoreDefenses": defenses_table(more["defenses"]) if more else NOT_AVAILABLE,
            "TablesLive": self._live_tables(),
            "TablePackages": versions_table(self._versions),
            "TableLiveCost": self._cost_table(),
        }

    def _live_name(self, test: Mapping[str, Any]) -> str:
        """The name a live test goes by: its plain name if it has one, else the model's own."""
        return escape(test.get("label") or base_pipeline(test["pipelines"]))

    def _live_headlines(self) -> list[tuple[str, str]]:
        """One quick-check line per live test: the model with no defense, under attack."""
        lines = []
        for test in self._live:
            base = base_pipeline(test["pipelines"])
            alone = next(entry for entry in test["pipelines"] if entry["pipeline"] == base)
            what = f"{self._live_name(test)}, no defense: attacked runs that were hijacked"
            number = f"{count(alone['hijacked'])} (the planted text was read in {count(alone['saw_injection'])})"
            lines.append((what, number))
        return lines

    def _live_tables(self) -> str:
        """The table of every live test, each under the model's name and followed by its note."""
        blocks = []
        for test in self._live:
            note = f"\\par\\smallskip\\noindent\\emph{{{escape(test['note'])}}}" if test.get("note") else ""
            heading = f"\\par\\medskip\\noindent\\textbf{{{self._live_name(test)}}}\\par\\smallskip\\noindent"
            blocks.append(f"{heading}\n{live_table(test, self._labels)}{note}")
        return "\n".join(blocks) if blocks else NOT_AVAILABLE

    def _cost_table(self) -> str:
        """One row per model: its logs, its calls to the model, its logged time and its crashed runs."""
        rows = [
            (escape(name), str(cost.logs), str(cost.model_calls), f"{cost.seconds:.0f}", str(cost.errored))
            for name, cost in self._costs
        ]
        header = ("Model", "Runs logged", "Calls to the model", "Logged seconds", "Runs that crashed")
        return tabular("lrrrr", header, rows)


def sheet_from_data(
    data: Mapping[str, Any],
    experiment: ExperimentConfig,
    reproduce: ReproduceConfig,
    sheet: ReproSheetConfig,
    live_models: LiveModels,
) -> str:
    """Build the data file from page data that is already built.

    Raises:
        ConfigError: If the lock file cannot be read or does not name a listed package.
        RunLogError: If a live log cannot be read.
    """
    versions = locked_versions(sheet.lock_file, sheet.packages)
    costs = tuple((model.display_name, live_cost(model.samples_dir)) for model in live_models.models)
    labels = setup_labels(experiment, sheet.extra_setup_labels)
    live = live_tests(data, live_models.default)
    return SheetBuilder(data, experiment, reproduce, versions, costs, labels, live).build()


def sheet_text(
    session: AnalysisSession,
    gui: GuiConfig,
    reference: PaperReference,
    live_models: LiveModels,
    reproduce: ReproduceConfig,
    sheet: ReproSheetConfig,
) -> str:
    """Build the data file from the logs.

    Args:
        session: The analysis session over the released logs.
        gui: Which case and runs the pages show.
        reference: The paper's printed numbers.
        live_models: The models the live test ran on.
        reproduce: Names the exact version of AgentDojo.
        sheet: The sheet's settings.

    Returns:
        The text of the data file.

    Raises:
        ConfigError: If a setting is wrong.
        RunLogError: If a log cannot be read.
    """
    data = GuiDataBuilder(session, gui, reference, live_models).build()
    return sheet_from_data(data, session.config, reproduce, sheet, live_models)
