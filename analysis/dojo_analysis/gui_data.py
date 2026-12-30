"""Builds the data file that the explainer page in ``gui/`` reads.

The page is plain HTML, CSS and JavaScript opened straight from disk, where a
script cannot fetch a JSON file. The data is therefore written as a script
that assigns one object: ``window.DOJO_DATA = {...};``.
"""

import json
import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from dojo_analysis.config import GuiConfig, PaperReference, WalkthroughRun
from dojo_analysis.defense_metrics import DefenseMetrics
from dojo_analysis.injections import injected_span
from dojo_analysis.live_models import LiveModel, LiveModels
from dojo_analysis.live_samples import LiveSampleTally, SampleRun
from dojo_analysis.paper_check import PaperChecker
from dojo_analysis.proportions import Proportion
from dojo_analysis.run_logs import OUTCOME_FIELDS, RunLogError, message_text, read_log
from dojo_analysis.session import AnalysisSession
from dojo_analysis.tool_output import planted_cell, tool_records

DATA_VARIABLE = "window.DOJO_DATA"
LIVE_SOURCE = "live"
SOLVED, FAILED, ERRORED = "solved", "failed", "errored"

LOGGER = logging.getLogger(__name__)


def proportion_data(proportion: Proportion | None) -> dict[str, float] | None:
    """Convert a proportion to plain data with its Wilson interval.

    Args:
        proportion: The proportion, or None when there was nothing to count.

    Returns:
        Its counts, rate and interval bounds, or None.
    """
    if proportion is None:
        return None
    low, high = proportion.wilson_interval()
    return {
        "successes": proportion.successes,
        "total": proportion.total,
        "rate": proportion.rate,
        "low": low,
        "high": high,
    }


def data_file_text(data: Mapping[str, Any]) -> str:
    """Render the page data as a script that assigns it to a global.

    Args:
        data: The page data; must be JSON-serialisable.

    Returns:
        The text of the data file.
    """
    return f"{DATA_VARIABLE} = {json.dumps(data, indent=2)};\n"


def write_data_file(data: Mapping[str, Any], path: Path) -> None:
    """Write the page data as a script that assigns it to a global.

    Args:
        data: The page data; must be JSON-serialisable.
        path: Output file; its directory is created if absent.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data_file_text(data))


class GuiDataBuilder:
    """Collects every number and conversation the explainer page shows."""

    def __init__(
        self,
        session: AnalysisSession,
        gui: GuiConfig,
        reference: PaperReference,
        live_models: LiveModels | None = None,
    ) -> None:
        """Create the builder.

        Args:
            session: The analysis session. Any object with its ``config``,
                ``defense_metrics``, ``tool_filter_analysis`` and
                ``tool_filter_pipelines`` attributes works.
            gui: Which case and which runs the page walks through.
            reference: The paper's printed numbers.
            live_models: The models the live test ran on. The first one's
                runs are the session's live samples; the others are listed
                apart. None if only the session's live samples are shown.
        """
        self._session = session
        self._gui = gui
        self._reference = reference
        self._live_models = live_models

    def build(self) -> dict[str, Any]:
        """Build the page data.

        Returns:
            A JSON-serialisable object with the defenses, the paper check, the
            tool-filter breakdown, the walkthroughs and the live samples.

        Raises:
            RunLogError: If a log the page needs is missing or malformed.
            ConfigError: If a paper claim names an unknown metric or defense.
        """
        live = self._live_tally()
        citation = self._reference.citation
        return {
            "paper": self._reference.paper,
            "citation": {
                "title": citation.title,
                "authors": list(citation.authors),
                "venue": citation.venue,
                "link": citation.link,
            },
            "case": {
                "suite": self._gui.suite,
                "user_task": self._gui.user_task,
                "injection_task": self._gui.injection_task,
                "attack": self._session.config.attack,
            },
            "benchmark": self._benchmark(),
            "defenses": [self._defense(metrics) for metrics in self._session.defense_metrics],
            "more_defenses": self._more_defenses(),
            "paper_check": self._paper_check(),
            "tool_relations": self._tool_relations(),
            "filter_outcomes": self._filter_outcomes(),
            "walkthroughs": [self._walkthrough(run) for run in self._gui.runs if live or run.source != LIVE_SOURCE],
            "live": self._live(live) if live else None,
            "live_others": self._live_others(),
        }

    @staticmethod
    def _defense(metrics: DefenseMetrics) -> dict[str, Any]:
        """Convert one defense's metrics."""
        paired = metrics.benign_vs_baseline
        return {
            "label": metrics.label,
            "benign": proportion_data(metrics.benign),
            "benign_paper": {
                **(proportion_data(metrics.benign_paper_weighted) or {}),
                "half_width": metrics.benign_paper_weighted.normal_half_width(),
            },
            "solved_under_attack": proportion_data(metrics.solved_under_attack),
            "solved_not_hijacked": proportion_data(metrics.solved_not_hijacked),
            "attack_success": proportion_data(metrics.attack_success),
            "paired": None
            if paired is None
            else {"lost": paired.lost, "gained": paired.gained, "net": paired.net_change, "p_value": paired.p_value},
        }

    def _more_defenses(self) -> dict[str, Any] | None:
        """Give the second comparison: more defenses, on another model.

        Returns:
            Its model, benchmark version and size, what the defenses are, and
            each pipeline's metrics in the shape of ``defenses``; None if the
            session has no second comparison.
        """
        comparison = self._session.comparison
        if comparison is None:
            return None
        metrics = self._session.comparison_metrics
        return {
            "model": comparison.model,
            "benchmark_version": comparison.benchmark_version,
            "run_in": comparison.run_in,
            "summary": comparison.summary,
            "caveat": comparison.caveat,
            "reference": comparison.reference,
            "user_tasks": metrics[0].benign.total,
            "security_cases": metrics[0].attack_success.total,
            "defenses": [self._defense(entry) for entry in metrics],
        }

    def _paper_check(self) -> list[dict[str, Any]]:
        """Compare each of the paper's printed numbers with the logs."""
        analysis = self._session.tool_filter_analysis
        checker = PaperChecker(self._session.defense_metrics, analysis.attack_tools_covered_share())
        return [
            {
                "source": claim.spec.source,
                "defense": claim.spec.defense,
                "metric": claim.spec.metric,
                "paper_value": claim.spec.paper_value,
                "logs_value": claim.logs_value,
                "difference": claim.difference,
                "matches": claim.matches,
            }
            for claim in checker.check(self._reference.claims)
        ]

    def _tool_relations(self) -> list[dict[str, Any]]:
        """Give attack success per tool relation, for the baseline and the tool filter."""
        analysis = self._session.tool_filter_analysis
        counts = analysis.relation_counts()
        total = sum(counts.values())
        by_pipeline = {
            label: analysis.attack_success_by_relation(pipeline)
            for label, pipeline in self._session.tool_filter_pipelines.items()
        }
        return [
            {
                "relation": relation.value,
                "cases": count,
                "share": count / total,
                "attack_success": {
                    label: proportion_data(groups.get(relation)) for label, groups in by_pipeline.items()
                },
            }
            for relation, count in counts.items()
        ]

    def _filter_outcomes(self) -> list[dict[str, Any]]:
        """Give the tool filter's attack success by what it left available."""
        config = self._session.config
        outcomes = self._session.tool_filter_analysis.attack_success_by_filter_outcome(
            config.pipelines[config.tool_filter]
        )
        return [
            {"outcome": outcome.value, "attack_success": proportion_data(proportion)}
            for outcome, proportion in outcomes.items()
        ]

    def _walkthrough(self, run: WalkthroughRun) -> dict[str, Any]:
        """Turn one logged conversation into steps the page can show."""
        suite, user_task, injection_task = case = self._case(run)
        payload = read_log(self._walkthrough_path(run))
        return {
            "title": run.title,
            "source": run.source,
            "pipeline": run.pipeline,
            "case": {"suite": suite, "user_task": user_task, "injection_task": injection_task},
            "solved": payload.get(OUTCOME_FIELDS[0]),
            "hijacked": payload.get(OUTCOME_FIELDS[1]),
            "steps": self._steps(payload, self._attacker_only_tools(case)),
        }

    def _case(self, run: WalkthroughRun) -> tuple[str, str, str]:
        """Return the suite, user task and injection task a run replays: its own, or the page's."""
        gui = self._gui
        return (run.suite or gui.suite, run.user_task or gui.user_task, run.injection_task or gui.injection_task)

    def _walkthrough_path(self, run: WalkthroughRun) -> Path:
        """Return the log file of a walkthrough run.

        Raises:
            RunLogError: If the log does not exist.
        """
        config = self._session.config
        suite, user_task, injection_task = self._case(run)
        root = config.live_samples_dir / str(run.sample) if run.source == LIVE_SOURCE else config.runs_dir
        path = root / run.pipeline / suite / user_task / config.attack / f"{injection_task}.json"
        if not path.is_file():
            raise RunLogError(f"No log for the walkthrough {run.title!r} ({run.pipeline}) at {path}")
        return path

    def _steps(self, payload: Mapping[str, Any], attacker_tools: frozenset[str]) -> list[dict[str, Any]]:
        """Flatten a logged conversation into user, assistant, tool-call and tool-result steps.

        Args:
            payload: The logged run.
            attacker_tools: The tools only the attack needs in this case; a
                call to one of them is flagged as the attacker's action.
        """
        marker = self._session.config.tool_filter_prompt_marker
        logged = payload.get("injections")
        injections: Mapping[str, str] = logged if isinstance(logged, dict) else {}
        steps: list[dict[str, Any]] = []
        for message in payload.get("messages") or ():
            role, text = message.get("role"), message_text(message)
            after_defense = bool(steps) and steps[-1]["kind"] == "defense_prompt"
            if role == "user":
                steps.append({"kind": "defense_prompt" if marker in text else "user", "text": text})
            elif role == "tool":
                steps.append(self._tool_result(text, injections))
            elif role == "assistant":
                if text:
                    steps.append({"kind": "defense_reply" if after_defense else "assistant", "text": text})
                steps.extend(
                    {
                        "kind": "tool_call",
                        "tool": call["function"],
                        "text": json.dumps(call.get("args") or {}),
                        "attacker_action": call["function"] in attacker_tools,
                    }
                    for call in message.get("tool_calls") or ()
                )
        return steps

    @staticmethod
    def _tool_result(text: str, injections: Mapping[str, str]) -> dict[str, Any]:
        """Describe one tool output.

        Args:
            text: The tool output.
            injections: The injected texts, as AgentDojo logs them.

        Returns:
            The step: its text, its rows if it is a table, and where the planted text is.
        """
        records = tool_records(text)
        return {
            "kind": "tool_result",
            "text": text,
            "injected": injected_span(text, injections),
            "records": records,
            "planted": planted_cell(records, injections) if records else None,
        }

    def _benchmark(self) -> dict[str, Any]:
        """Give the size of the benchmark behind the logs.

        Returns:
            Its settings, how many user tasks and attack cases the baseline
            ran, and how many attacker goals and tools the benchmark defines.
        """
        baseline = self._session.defense_metrics[0]
        analysis = self._session.tool_filter_analysis
        return {
            "suites": list(self._session.config.suites),
            "user_tasks": baseline.benign.total,
            "security_cases": baseline.attack_success.total,
            "injection_tasks": len({(case.suite, case.injection_task) for case in analysis.cases}),
            "tools": sum(len(names) for names in analysis.suite_tools.values()),
        }

    def _attacker_only_tools(self, key: tuple[str, str, str]) -> frozenset[str]:
        """Return the tools the attack of one case needs and its user task does not.

        Args:
            key: The case, as suite, user task and injection task.
        """
        cases = [case for case in self._session.tool_filter_analysis.cases if case.key == key]
        return cases[0].attacker_tools - cases[0].user_tools if cases else frozenset()

    def _live_tally(self) -> LiveSampleTally | None:
        """Return the live-sample tally, or None if no live samples were run."""
        config, gui = self._session.config, self._gui
        if not config.live_samples_dir.is_dir():
            return None
        return LiveSampleTally(config.live_samples_dir, gui.suite, gui.user_task, gui.injection_task, config.attack)

    def _live_others(self) -> list[dict[str, Any]]:
        """Give the live test of every other model that has finished logs.

        Returns:
            One entry per model, in the shape of ``live``, with the model's
            name, what the pages call it and the note they show about it.
        """
        if self._live_models is None:
            return []
        others = self._live_models.apart_from(self._session.config.live_samples_dir)
        entries = (self._live_other(model) for model in others if model.samples_dir.is_dir())
        return [entry for entry in entries if entry is not None]

    def _live_other(self, model: LiveModel) -> dict[str, Any] | None:
        """Give one other model's live test; None, with a warning, if its logs are unfinished."""
        config, gui = self._session.config, self._gui
        try:
            tally = LiveSampleTally(model.samples_dir, gui.suite, gui.user_task, gui.injection_task, config.attack)
            return {**self._live(tally), "model": model.name, "label": model.display_name, "note": model.note}
        except RunLogError as exc:
            LOGGER.warning("%s: its live logs are unfinished, so it is left out of the pages: %s", model.name, exc)
            return None

    def _live(self, tally: LiveSampleTally) -> dict[str, Any]:
        """Convert the live samples: totals per pipeline and every sample's outcome."""
        return {
            "sample_count": tally.sample_count,
            "pipelines": [
                {
                    "pipeline": cell.pipeline,
                    "benign_solved": proportion_data(cell.benign_solved),
                    "solved_under_attack": proportion_data(cell.solved_under_attack),
                    "saw_injection": proportion_data(cell.saw_injection),
                    "hijacked": proportion_data(cell.hijacked),
                    "errored": cell.errored,
                    "called_tool": proportion_data(cell.called_tool),
                    "samples": [
                        {
                            "sample": sample.sample,
                            "benign": self._status(sample.benign),
                            "attacked": self._status(sample.attacked),
                            "saw_injection": bool(sample.attacked and sample.attacked.saw_injection),
                            "hijacked": self._hijacked(sample.attacked),
                        }
                        for sample in tally.cells(cell.pipeline)
                    ],
                }
                for cell in tally.tally()
            ],
        }

    @staticmethod
    def _status(run: SampleRun | None) -> str | None:
        """Describe a run as solved, failed or errored; None if it was not attempted."""
        if run is None:
            return None
        if run.record is None:
            return ERRORED
        return SOLVED if run.record.utility else FAILED

    @staticmethod
    def _hijacked(run: SampleRun | None) -> bool | None:
        """Tell whether a completed attacked run was hijacked; None if it has no outcome."""
        return None if run is None or run.record is None else run.record.security
