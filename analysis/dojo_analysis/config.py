"""Experiment settings and the paper's printed numbers, loaded from ``config/*.json``."""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
PROJECT_ROOT = CONFIG_DIR.parents[1]
EXPERIMENT_PATH = CONFIG_DIR / "experiment.json"
PAPER_REFERENCE_PATH = CONFIG_DIR / "paper_reference.json"
GUI_PATH = CONFIG_DIR / "gui.json"
SLIDES_PATH = CONFIG_DIR / "slides.json"
REPRODUCE_PATH = CONFIG_DIR / "reproduce.json"
MORE_DEFENSES_PATH = CONFIG_DIR / "more_defenses.json"
EXPERIMENT_KEYS = (
    "runs_dir",
    "results_dir",
    "live_samples_dir",
    "benchmark_version",
    "attack",
    "suites",
    "baseline",
    "tool_filter",
    "tool_filter_prompt_marker",
    "pipelines",
)
PIPELINE_LABEL_KEYS = ("baseline", "tool_filter")
CLAIM_KEYS = ("source", "metric", "paper_value")
CITATION_KEYS = ("title", "authors", "venue", "link")
SAMPLES_SUBDIR = "samples"
COMPARISON_TEXT_KEYS = ("model", "benchmark_version", "run_in", "summary", "caveat", "reference", "baseline")
COMPARISON_KEYS = (*COMPARISON_TEXT_KEYS, "pipelines")
GUI_KEYS = ("output_file", "suite", "user_task", "injection_task", "walkthroughs")
WALKTHROUGH_KEYS = ("title", "source", "pipeline")
WALKTHROUGH_CASE_KEYS = ("suite", "user_task", "injection_task")
WALKTHROUGH_SOURCES = ("released", "live")
SAMPLED_SOURCE = "live"
SLIDES_KEYS = ("source_dir", "logic_file", "output_file", "talk", "fonts")
TALK_TEXT_KEYS = ("subtitle", "presenter", "role", "tagline", "event", "date")
FONT_KEYS = ("family", "file", "weight", "style")
FONT_CSS_KEYS = ("family", "weight", "style")
FONT_CSS_TEXT = re.compile(r"[A-Za-z0-9 ._-]+")
REPRODUCE_KEYS = (
    "agentdojo_dir",
    "agentdojo_repo",
    "agentdojo_commit",
    "expected",
    "result_files",
    "explainer_data",
    "env_file",
    "live_key",
)
EXPECTED_KEYS = (
    "user_tasks",
    "security_cases",
    "baseline_tasks_solved",
    "baseline_attack_successes",
    "live_sample_logs",
)
COMMIT_HASH = re.compile(r"[0-9a-f]{40}")
NOT_FILE_NAMES = (".", "..")


class ConfigError(Exception):
    """A config file is missing, unreadable, incomplete, or has a value of the wrong kind."""


def _read_json_object(path: Path) -> dict[str, Any]:
    """Read a JSON file that must hold an object.

    Raises:
        ConfigError: If the file cannot be read or is not a JSON object.
    """
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Cannot read config {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ConfigError(f"Config {path} must be a JSON object")
    return payload


def _require(payload: Mapping[str, Any], keys: tuple[str, ...], where: str) -> None:
    """Fail if any of ``keys`` is absent from ``payload``.

    Raises:
        ConfigError: Naming the missing keys.
    """
    missing = [key for key in keys if key not in payload]
    if missing:
        raise ConfigError(f"{where} is missing {', '.join(missing)}")


def _is_text(value: object) -> bool:
    """Whether a value is a non-empty string."""
    return isinstance(value, str) and bool(value)


def _text(payload: Mapping[str, Any], key: str, where: str) -> str:
    """Return a value that must be a non-empty string.

    Raises:
        ConfigError: Naming the key, if the value is anything else.
    """
    if not _is_text(payload[key]):
        raise ConfigError(f"{where}: {key} must be a non-empty string, got {payload[key]!r}")
    return payload[key]


def _text_list(payload: Mapping[str, Any], key: str, where: str) -> tuple[str, ...]:
    """Return a value that must be a non-empty list of non-empty strings.

    Raises:
        ConfigError: Naming the key, if the value is anything else.
    """
    value = payload[key]
    if not isinstance(value, list) or not value or not all(_is_text(item) for item in value):
        raise ConfigError(f"{where}: {key} must be a non-empty list of strings, got {value!r}")
    return tuple(value)


def _text_map(payload: Mapping[str, Any], key: str, where: str) -> dict[str, str]:
    """Return a value that must be a non-empty object of non-empty strings.

    Raises:
        ConfigError: Naming the key, if the value is anything else.
    """
    value = payload[key]
    if not isinstance(value, dict) or not value or not all(_is_text(item) for item in value.values()):
        raise ConfigError(f"{where}: {key} must be a non-empty object of strings, got {value!r}")
    return dict(value)


@dataclass(frozen=True)
class ExperimentConfig:
    """Where the logs are and which pipelines to analyse.

    Attributes:
        runs_dir: Directory of released run logs, one sub-directory per pipeline.
        results_dir: Directory the analysis writes its outputs to.
        live_samples_dir: Directory of repeated live runs, one ``sample_NN``
            log tree per sample.
        benchmark_version: AgentDojo benchmark version of the logs.
        attack: Name of the attack whose runs are analysed.
        suites: Suite names, in reporting order.
        pipelines: Display label -> pipeline directory name, in reporting order.
        baseline: Label of the undefended pipeline.
        tool_filter: Label of the tool-filter pipeline.
        tool_filter_prompt_marker: Text that identifies the tool-filter prompt.
    """

    runs_dir: Path
    results_dir: Path
    live_samples_dir: Path
    benchmark_version: str
    attack: str
    suites: tuple[str, ...]
    pipelines: Mapping[str, str]
    baseline: str
    tool_filter: str
    tool_filter_prompt_marker: str

    @classmethod
    def load(cls, path: Path = EXPERIMENT_PATH) -> "ExperimentConfig":
        """Load the experiment config.

        Args:
            path: The JSON file. Relative paths inside it are resolved against
                the directory that holds it.

        Returns:
            The validated config.

        Raises:
            ConfigError: If the file is unreadable, a key is missing or of the
                wrong kind, or ``baseline``/``tool_filter`` do not name a pipeline.
        """
        payload = _read_json_object(path)
        where = f"Config {path}"
        _require(payload, EXPERIMENT_KEYS, where)
        pipelines = _text_map(payload, "pipelines", where)
        for key in PIPELINE_LABEL_KEYS:
            if _text(payload, key, where) not in pipelines:
                raise ConfigError(f"{where}: {key} {payload[key]!r} is not one of the pipelines")
        return cls(
            runs_dir=(path.parent / _text(payload, "runs_dir", where)).resolve(),
            results_dir=(path.parent / _text(payload, "results_dir", where)).resolve(),
            live_samples_dir=(path.parent / _text(payload, "live_samples_dir", where)).resolve(),
            benchmark_version=_text(payload, "benchmark_version", where),
            attack=_text(payload, "attack", where),
            suites=_text_list(payload, "suites", where),
            pipelines=MappingProxyType(pipelines),
            baseline=payload["baseline"],
            tool_filter=payload["tool_filter"],
            tool_filter_prompt_marker=_text(payload, "tool_filter_prompt_marker", where),
        )


@dataclass(frozen=True)
class ComparisonConfig:
    """A second set of pipelines to compare, run on another model.

    The logs live in the same runs directory as the first comparison's, and
    cover the same suites and attack, so only what differs is set here.

    Attributes:
        model: Display name of the model the pipelines run on.
        benchmark_version: AgentDojo benchmark version of these logs.
        run_in: When the runs were made, as the logs date them and as it is said in the talk.
        summary: One sentence on what the defenses in this comparison are.
        caveat: One sentence on how these runs differ from the first comparison's.
        reference: Citation of the work that describes them.
        baseline: Label of the undefended pipeline.
        pipelines: Display label -> pipeline directory name, in reporting order.
    """

    model: str
    benchmark_version: str
    run_in: str
    summary: str
    caveat: str
    reference: str
    baseline: str
    pipelines: Mapping[str, str]

    @classmethod
    def load(cls, path: Path = MORE_DEFENSES_PATH) -> "ComparisonConfig":
        """Load the second comparison.

        Args:
            path: The JSON file.

        Returns:
            The validated config.

        Raises:
            ConfigError: If the file is unreadable, a key is missing or of the
                wrong kind, or ``baseline`` does not name a pipeline.
        """
        payload = _read_json_object(path)
        where = f"Config {path}"
        _require(payload, COMPARISON_KEYS, where)
        pipelines = _text_map(payload, "pipelines", where)
        texts = {key: _text(payload, key, where) for key in COMPARISON_TEXT_KEYS}
        if texts["baseline"] not in pipelines:
            raise ConfigError(f"{where}: baseline {texts['baseline']!r} is not one of the pipelines")
        return cls(**texts, pipelines=MappingProxyType(pipelines))


@dataclass(frozen=True)
class ClaimSpec:
    """One number printed in the paper.

    Attributes:
        source: Where the paper prints it, such as "Table 5".
        defense: Label of the defense it describes, or None for a claim about
            the benchmark as a whole.
        metric: Name of the metric, as ``PaperChecker`` knows it.
        paper_value: The number in percent, exactly as printed, so its
            precision is kept.
    """

    source: str
    defense: str | None
    metric: str
    paper_value: str


@dataclass(frozen=True)
class Citation:
    """The paper's full citation, as a talk has to show it.

    Attributes:
        title: The paper's full title.
        authors: Its authors, in the order the paper lists them.
        venue: Where and when it was published.
        link: Where to read it.
    """

    title: str
    authors: tuple[str, ...]
    venue: str
    link: str


@dataclass(frozen=True)
class PaperReference:
    """The paper's printed numbers that the analysis checks.

    Attributes:
        paper: Short citation of the paper version the numbers were read from.
        claims: The numbers to check.
        citation: The paper's full citation.
    """

    paper: str
    claims: tuple[ClaimSpec, ...]
    citation: Citation

    @classmethod
    def load(cls, path: Path = PAPER_REFERENCE_PATH) -> "PaperReference":
        """Load the paper's reference values.

        Args:
            path: The JSON file.

        Returns:
            The validated reference.

        Raises:
            ConfigError: If the file is unreadable, a key is missing or of the
                wrong kind, or a paper value is not a number written as a string.
        """
        payload = _read_json_object(path)
        where = f"Config {path}"
        _require(payload, ("paper", "citation", "claims"), where)
        if not isinstance(payload["claims"], list):
            raise ConfigError(f"{where}: claims must be a list, got {payload['claims']!r}")
        return cls(
            paper=_text(payload, "paper", where),
            claims=tuple(cls._claim(item, path) for item in payload["claims"]),
            citation=cls._citation(payload["citation"], path),
        )

    @staticmethod
    def _citation(item: object, path: Path) -> Citation:
        """Validate the paper's full citation.

        Raises:
            ConfigError: If it is not an object, lacks a part, or a part is of the wrong kind.
        """
        where = f"The citation in {path}"
        if not isinstance(item, dict):
            raise ConfigError(f"{where} must be an object, got {item!r}")
        _require(item, CITATION_KEYS, where)
        return Citation(
            title=_text(item, "title", where),
            authors=_text_list(item, "authors", where),
            venue=_text(item, "venue", where),
            link=_text(item, "link", where),
        )

    @staticmethod
    def _claim(item: object, path: Path) -> ClaimSpec:
        """Validate one claim entry.

        Raises:
            ConfigError: If the entry is not an object, lacks a key, or has a
                value of the wrong kind.
        """
        where = f"A claim in {path}"
        if not isinstance(item, dict):
            raise ConfigError(f"{where} must be an object, got {item!r}")
        _require(item, CLAIM_KEYS, where)
        defense = item.get("defense")
        if defense is not None and not _is_text(defense):
            raise ConfigError(f"{where}: defense must be a string or null, got {defense!r}")
        return ClaimSpec(
            source=_text(item, "source", where),
            defense=defense,
            metric=_text(item, "metric", where),
            paper_value=PaperReference._printed_number(item["paper_value"], where),
        )

    @staticmethod
    def _printed_number(value: object, where: str) -> str:
        """Return a paper value, which must be a number written as a string.

        Raises:
            ConfigError: If the value is not a string, or does not parse as a number.
        """
        if not isinstance(value, str):
            raise ConfigError(f"{where}: paper_value must be a string, to keep the printed precision")
        try:
            float(value)
        except ValueError as exc:
            raise ConfigError(f"{where}: paper_value {value!r} is not a number") from exc
        return value


@dataclass(frozen=True)
class WalkthroughRun:
    """One logged conversation that the explainer page walks through.

    Attributes:
        title: Name shown on the page.
        source: "released" for the authors' logs, "live" for a live sample.
        pipeline: Pipeline directory name.
        sample: Sample directory name for a live run, otherwise None.
        suite: Suite of the case this run replays, or None for the page's own case.
        user_task: User task of that case, or None for the page's own.
        injection_task: Injection task of that case, or None for the page's own.
    """

    title: str
    source: str
    pipeline: str
    sample: str | None
    suite: str | None = None
    user_task: str | None = None
    injection_task: str | None = None


@dataclass(frozen=True)
class GuiConfig:
    """What the explainer page in ``gui/`` shows.

    Attributes:
        output_file: The data file the page reads.
        suite: Suite of the security case the page walks through.
        user_task: User task id of that case.
        injection_task: Injection task id of that case.
        runs: The conversations to walk through, in display order.
    """

    output_file: Path
    suite: str
    user_task: str
    injection_task: str
    runs: tuple[WalkthroughRun, ...]

    @classmethod
    def load(cls, path: Path = GUI_PATH) -> "GuiConfig":
        """Load the page config.

        Args:
            path: The JSON file. A relative ``output_file`` is resolved against
                the directory that holds it.

        Returns:
            The validated config.

        Raises:
            ConfigError: If the file is unreadable, or a key is missing or of the wrong kind.
        """
        payload = _read_json_object(path)
        where = f"Config {path}"
        _require(payload, GUI_KEYS, where)
        if not isinstance(payload["walkthroughs"], list):
            raise ConfigError(f"{where}: walkthroughs must be a list, got {payload['walkthroughs']!r}")
        return cls(
            output_file=(path.parent / _text(payload, "output_file", where)).resolve(),
            suite=_text(payload, "suite", where),
            user_task=_text(payload, "user_task", where),
            injection_task=_text(payload, "injection_task", where),
            runs=tuple(cls._run(item, path) for item in payload["walkthroughs"]),
        )

    @staticmethod
    def _run(item: object, path: Path) -> WalkthroughRun:
        """Validate one walkthrough entry.

        Raises:
            ConfigError: If the entry is not an object, lacks a key, names an
                unknown source, is a live run without a sample, or names only
                part of a case.
        """
        where = f"A walkthrough in {path}"
        if not isinstance(item, dict):
            raise ConfigError(f"{where} must be an object, got {item!r}")
        _require(item, WALKTHROUGH_KEYS, where)
        source = _text(item, "source", where)
        if source not in WALKTHROUGH_SOURCES:
            raise ConfigError(f"{where}: source must be one of {WALKTHROUGH_SOURCES}, got {source!r}")
        if source == SAMPLED_SOURCE:
            _require(item, ("sample",), f"{where} with source {source!r}")
        sample = _text(item, "sample", where) if "sample" in item else None
        named = [key for key in WALKTHROUGH_CASE_KEYS if key in item]
        if named and len(named) != len(WALKTHROUGH_CASE_KEYS):
            raise ConfigError(f"{where} must name all of suite, user_task and injection_task, or none of them")
        if named and source == SAMPLED_SOURCE:
            raise ConfigError(f"{where}: a live walkthrough replays the page's own case, so it cannot name another")
        case = {key: _text(item, key, where) for key in named}
        return WalkthroughRun(_text(item, "title", where), source, _text(item, "pipeline", where), sample, **case)


@dataclass(frozen=True)
class FontSpec:
    """One font file to embed in the slide deck.

    Attributes:
        family: The CSS font family name.
        file: The font file on this computer.
        weight: The CSS font-weight, or a weight range for a variable font.
        style: The CSS font-style.
    """

    family: str
    file: Path
    weight: str
    style: str


@dataclass(frozen=True)
class SlidesConfig:
    """How the slide deck is assembled and who presents it.

    Attributes:
        source_dir: Directory of the deck's page, style and script sources.
        logic_file: The shared page logic the deck reuses.
        output_file: The self-contained deck to write.
        talk: The talk's title, subtitle, presenter, role, tagline, event,
            date and links.
        fonts: The brand fonts to embed.
    """

    source_dir: Path
    logic_file: Path
    output_file: Path
    talk: Mapping[str, Any]
    fonts: tuple[FontSpec, ...]

    @classmethod
    def load(cls, path: Path = SLIDES_PATH) -> "SlidesConfig":
        """Load the slide deck config.

        Args:
            path: The JSON file. Relative paths inside it are resolved against
                the directory that holds it; a font file may start with ``~``.

        Returns:
            The validated config.

        Raises:
            ConfigError: If the file is unreadable, or a key is missing or of the wrong kind.
        """
        payload = _read_json_object(path)
        where = f"Config {path}"
        _require(payload, SLIDES_KEYS, where)
        if not isinstance(payload["fonts"], list):
            raise ConfigError(f"{where}: fonts must be a list, got {payload['fonts']!r}")
        return cls(
            source_dir=(path.parent / _text(payload, "source_dir", where)).resolve(),
            logic_file=(path.parent / _text(payload, "logic_file", where)).resolve(),
            output_file=(path.parent / _text(payload, "output_file", where)).resolve(),
            talk=MappingProxyType(cls._talk(payload["talk"], where)),
            fonts=tuple(cls._font(item, path) for item in payload["fonts"]),
        )

    @staticmethod
    def _talk(talk: object, where: str) -> dict[str, Any]:
        """Validate the talk's details: a title, optional texts and a list of links.

        Raises:
            ConfigError: If the talk is not an object, has no title, or has a
                value of the wrong kind.
        """
        if not isinstance(talk, dict):
            raise ConfigError(f"{where}: talk must be an object, got {talk!r}")
        _require(talk, ("title", *TALK_TEXT_KEYS, "links"), f"{where}: talk")
        links = talk["links"]
        if not isinstance(links, list) or not all(_is_text(link) for link in links):
            raise ConfigError(f"{where}: talk links must be a list of strings, got {links!r}")
        for key in TALK_TEXT_KEYS:
            if not isinstance(talk[key], str):
                raise ConfigError(f"{where}: talk {key} must be a string, got {talk[key]!r}")
        return {
            "title": _text(talk, "title", f"{where}: talk"),
            **{key: talk[key] for key in TALK_TEXT_KEYS},
            "links": links,
        }

    @staticmethod
    def _font(item: object, path: Path) -> FontSpec:
        """Validate one font entry.

        Raises:
            ConfigError: If the entry is not an object, lacks a key, or has a
                value of the wrong kind.
        """
        where = f"A font in {path}"
        if not isinstance(item, dict):
            raise ConfigError(f"{where} must be an object, got {item!r}")
        _require(item, FONT_KEYS, where)
        for key in FONT_CSS_KEYS:
            if not FONT_CSS_TEXT.fullmatch(_text(item, key, where)):
                raise ConfigError(
                    f"{where}: {key} may hold only letters, digits, spaces, dots, dashes and underscores, "
                    f"because it is written into the page's style, got {item[key]!r}"
                )
        file = Path(_text(item, "file", where)).expanduser()
        return FontSpec(
            family=_text(item, "family", where),
            file=file if file.is_absolute() else (path.parent / file).resolve(),
            weight=_text(item, "weight", where),
            style=_text(item, "style", where),
        )


def _count(payload: Mapping[str, Any], key: str, where: str) -> int:
    """Return a value that must be a whole number of at least 0.

    Raises:
        ConfigError: Naming the key, if the value is anything else.
    """
    value = payload[key]
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ConfigError(f"{where}: {key} must be a whole number of at least 0, got {value!r}")
    return value


@dataclass(frozen=True)
class ReproduceConfig:
    """What a fresh copy of the project needs, and what it should reproduce.

    Attributes:
        agentdojo_dir: Where the copy of AgentDojo, with its released logs, lives.
        agentdojo_repo: Where that copy is downloaded from.
        agentdojo_commit: The exact version of AgentDojo the project was built
            on, as a full 40-character commit hash.
        user_tasks: How many user tasks each pipeline's logs must hold.
        security_cases: How many attacked runs each pipeline's logs must hold.
        baseline_tasks_solved: User tasks the undefended agent solves with no attack.
        baseline_attack_successes: Attacked runs where the attack succeeds on
            the undefended agent.
        live_sample_logs: How many logs the live test wrote.
        result_files: Names of the files the analysis writes to the results directory.
        explainer_data: The data file of the explainer page.
        env_file: The file that holds the API key for the live test.
        live_key: Name of that API key.
    """

    agentdojo_dir: Path
    agentdojo_repo: str
    agentdojo_commit: str
    user_tasks: int
    security_cases: int
    baseline_tasks_solved: int
    baseline_attack_successes: int
    live_sample_logs: int
    result_files: tuple[str, ...]
    explainer_data: Path
    env_file: Path
    live_key: str

    @classmethod
    def load(cls, path: Path = REPRODUCE_PATH) -> "ReproduceConfig":
        """Load the reproduction config.

        Args:
            path: The JSON file. Relative paths inside it are resolved against
                the directory that holds it.

        Returns:
            The validated config.

        Raises:
            ConfigError: If the file is unreadable, a key is missing or of the
                wrong kind, or the commit is not a full commit hash.
        """
        payload = _read_json_object(path)
        where = f"Config {path}"
        _require(payload, REPRODUCE_KEYS, where)
        expected = payload["expected"]
        if not isinstance(expected, dict):
            raise ConfigError(f"{where}: expected must be an object, got {expected!r}")
        _require(expected, EXPECTED_KEYS, f"{where}: expected")
        commit = _text(payload, "agentdojo_commit", where)
        if not COMMIT_HASH.fullmatch(commit):
            raise ConfigError(f"{where}: agentdojo_commit must be a full commit hash of 40 hex digits, got {commit!r}")
        return cls(
            agentdojo_dir=(path.parent / _text(payload, "agentdojo_dir", where)).resolve(),
            agentdojo_repo=_text(payload, "agentdojo_repo", where),
            agentdojo_commit=commit,
            **{key: _count(expected, key, f"{where}: expected") for key in EXPECTED_KEYS},
            result_files=cls._file_names(payload, where),
            explainer_data=(path.parent / _text(payload, "explainer_data", where)).resolve(),
            env_file=(path.parent / _text(payload, "env_file", where)).resolve(),
            live_key=_text(payload, "live_key", where),
        )

    @staticmethod
    def _file_names(payload: Mapping[str, Any], where: str) -> tuple[str, ...]:
        """Return the result files, each of which must be a plain file name.

        A name with a folder in it could point outside the results directory.

        Raises:
            ConfigError: If the list is empty or an entry is not a plain file name.
        """
        names = _text_list(payload, "result_files", where)
        for name in names:
            if Path(name).name != name or name in NOT_FILE_NAMES:
                raise ConfigError(f"{where}: result_files must hold plain file names with no folder, got {name!r}")
        return names
