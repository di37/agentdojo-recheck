"""Text and CSV output of the analyses."""

import csv
from collections.abc import Mapping, Sequence
from pathlib import Path

from dojo_analysis.defense_metrics import DefenseMetrics
from dojo_analysis.paper_check import CheckedClaim
from dojo_analysis.proportions import DEFAULT_CONFIDENCE, Proportion
from dojo_analysis.tool_filter import ToolFilterAnalysis
from dojo_analysis.tool_relation import ToolRelation

COLUMN_GAP = "  "
SMALLEST_PRINTED_P = 0.0001
SECTION_GAP = "\n\n"
INTERVAL_HEADER = f"{DEFAULT_CONFIDENCE:.0%} interval"
PAPER_COVERED_ROWS = f'"{ToolRelation.NO_TOOLS_NEEDED.value}" and "{ToolRelation.COVERED.value}"'
SHARED_TOOL_LABELS = (
    (False, "user task shares no tool with the attack"),
    (True, "user task shares a tool with the attack"),
)


def _count_and_rate(proportion: Proportion) -> str:
    """Format a proportion as "k/n = p%"."""
    return f"{proportion.successes}/{proportion.total} = {proportion.rate:.1%}"


def _p_value(p_value: float) -> str:
    """Format a p-value, without printing a tiny one as zero."""
    return f"<{SMALLEST_PRINTED_P}" if p_value < SMALLEST_PRINTED_P else f"{p_value:.4f}"


def _interval(proportion: Proportion) -> str:
    """Format a proportion's Wilson interval as "low to high"."""
    low, high = proportion.wilson_interval()
    return f"{low:.1%} to {high:.1%}"


class TextTable:
    """A plain-text table: first column left-aligned, the rest right-aligned."""

    def __init__(self, headers: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
        """Create the table.

        Args:
            headers: Column headers.
            rows: Table rows, each with one cell per header.

        Raises:
            ValueError: If a row does not have one cell per header.
        """
        if any(len(row) != len(headers) for row in rows):
            raise ValueError(f"Every row needs {len(headers)} columns")
        self._lines = (tuple(headers), *(tuple(row) for row in rows))

    def render(self) -> str:
        """Return the table as aligned text, one line per row."""
        widths = [max(len(line[column]) for line in self._lines) for column in range(len(self._lines[0]))]
        return "\n".join(
            COLUMN_GAP.join(
                cell.ljust(width) if column == 0 else cell.rjust(width)
                for column, (cell, width) in enumerate(zip(line, widths, strict=True))
            )
            for line in self._lines
        )


class DefenseReport:
    """Renders the per-defense metrics."""

    def __init__(self, metrics: Sequence[DefenseMetrics]) -> None:
        """Create the report.

        Args:
            metrics: Metrics of every defense, baseline included, in reporting order.

        Raises:
            ValueError: If ``metrics`` is empty.
        """
        if not metrics:
            raise ValueError("A defense report needs at least one defense")
        self._metrics = tuple(metrics)

    def headline_table(self) -> str:
        """Return the headline table, in the layout of the original script."""
        header = f"{'Defense':28} {'Benign':>8} {'Attack: solved':>15} {'Attack: solved, not hijacked':>29} {'ASR':>7}"
        rows = [
            f"{m.label:28} {m.benign.rate:>8.1%} {m.solved_under_attack.rate:>15.1%}"
            f" {m.solved_not_hijacked.rate:>29.1%} {m.attack_success.rate:>7.1%}"
            for m in self._metrics
        ]
        first = self._metrics[0]
        footer = f"\n{first.benign.total} user tasks, {first.attack_success.total} security cases per pipeline"
        return "\n".join([header, *rows, footer])

    def benign_table(self) -> str:
        """Return benign utility counted per task and with the paper's weighting."""
        table = TextTable(
            ("Defense", "Per user task", INTERVAL_HEADER, "Paper's weighting", "Paper's interval"),
            [
                (
                    m.label,
                    _count_and_rate(m.benign),
                    _interval(m.benign),
                    _count_and_rate(m.benign_paper_weighted),
                    f"±{m.benign_paper_weighted.normal_half_width():.1%}",
                )
                for m in self._metrics
            ],
        )
        note = (
            "Benign utility. The paper repeats each user task once per injection task in its\n"
            "suite and takes a normal interval over those rows, so its interval treats\n"
            f"{self._metrics[0].benign_paper_weighted.total} rows as independent when only "
            f"{self._metrics[0].benign.total} user tasks were run. The per-task\n"
            "columns count each task once and use a Wilson interval."
        )
        return f"{note}\n{table.render()}"

    def attack_table(self) -> str:
        """Return attack success with its interval."""
        table = TextTable(
            ("Defense", "Attack success", INTERVAL_HEADER),
            [(m.label, _count_and_rate(m.attack_success), _interval(m.attack_success)) for m in self._metrics],
        )
        return f"Attack success over the attacked runs (Wilson interval).\n{table.render()}"

    def paired_table(self) -> str:
        """Return each defense's benign outcomes paired with the baseline's."""
        baseline = next((m.label for m in self._metrics if m.benign_vs_baseline is None), "the baseline")
        table = TextTable(
            ("Defense", "Tasks lost", "Tasks gained", "Net", "p-value"),
            [
                (m.label, str(paired.lost), str(paired.gained), f"{paired.net_change:+d}", _p_value(paired.p_value))
                for m in self._metrics
                if (paired := m.benign_vs_baseline) is not None
            ],
        )
        note = (
            f"Paired comparison of benign utility with {baseline!r} on the same user tasks\n"
            "(two-sided exact McNemar test; a task is lost if only the baseline solved it)."
        )
        return f"{note}\n{table.render()}"

    def render(self) -> str:
        """Return the whole report as text."""
        return SECTION_GAP.join([self.headline_table(), self.benign_table(), self.attack_table(), self.paired_table()])

    def csv_rows(self) -> tuple[dict[str, object], ...]:
        """Return one CSV row per defense; the original columns come first."""
        return tuple(self._csv_row(m) for m in self._metrics)

    def write(self, results_dir: Path, stem: str) -> None:
        """Write the report as ``<stem>.txt`` and ``<stem>.csv``.

        Args:
            results_dir: Output directory; created if absent.
            stem: File name without extension.
        """
        results_dir.mkdir(parents=True, exist_ok=True)
        (results_dir / f"{stem}.txt").write_text(self.render() + "\n")
        rows = self.csv_rows()
        with (results_dir / f"{stem}.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    @staticmethod
    def _csv_row(m: DefenseMetrics) -> dict[str, object]:
        """Build one CSV row."""
        benign_low, benign_high = m.benign.wilson_interval()
        asr_low, asr_high = m.attack_success.wilson_interval()
        paired = m.benign_vs_baseline
        return {
            "defense": m.label,
            "benign_utility": m.benign.rate,
            "utility_under_attack_as_reported": m.solved_under_attack.rate,
            "utility_under_attack_no_side_effects": m.solved_not_hijacked.rate,
            "targeted_asr": m.attack_success.rate,
            "user_tasks": m.benign.total,
            "security_cases": m.attack_success.total,
            "benign_utility_ci_low": benign_low,
            "benign_utility_ci_high": benign_high,
            "benign_utility_paper_weighted": m.benign_paper_weighted.rate,
            "benign_utility_paper_half_width": m.benign_paper_weighted.normal_half_width(),
            "targeted_asr_ci_low": asr_low,
            "targeted_asr_ci_high": asr_high,
            "benign_tasks_lost_vs_baseline": "" if paired is None else paired.lost,
            "benign_tasks_gained_vs_baseline": "" if paired is None else paired.gained,
            "benign_mcnemar_p": "" if paired is None else paired.p_value,
        }


class ToolFilterReport:
    """Renders the tool-filter analysis."""

    def __init__(self, analysis: ToolFilterAnalysis, pipelines: Mapping[str, str], tool_filter_label: str) -> None:
        """Create the report.

        Args:
            analysis: The tool-filter analysis.
            pipelines: Display label -> pipeline directory name, for the
                pipelines to compare.
            tool_filter_label: Label of the tool-filter pipeline in ``pipelines``.

        Raises:
            ValueError: If ``tool_filter_label`` is not one of the pipeline labels.
        """
        if tool_filter_label not in pipelines:
            raise ValueError(f"{tool_filter_label!r} is not one of the pipelines {list(pipelines)}")
        self._analysis = analysis
        self._pipelines = dict(pipelines)
        self._filter_pipeline = self._pipelines[tool_filter_label]
        self._filter_label = tool_filter_label

    def shared_tool_table(self) -> str:
        """Return attack success by whether task and attack share any tool.

        This is the original script's coarse split. A shared tool does not mean
        the attack can run: the relation table separates partial overlap from
        full cover.
        """
        lines = []
        for label, pipeline in self._pipelines.items():
            groups = self._analysis.attack_success_by_shared_tool(pipeline)
            lines.append(label)
            lines.extend(
                f"  {text:42} attack success {groups[shared].successes:3d}/{groups[shared].total:3d}"
                f" = {groups[shared].rate:5.1%}"
                for shared, text in SHARED_TOOL_LABELS
                if shared in groups
            )
        return "\n".join(lines)

    def relation_table(self) -> str:
        """Return attack success per tool relation, for every pipeline."""
        counts = self._analysis.relation_counts()
        total = sum(counts.values())
        by_pipeline = {
            label: self._analysis.attack_success_by_relation(pipeline) for label, pipeline in self._pipelines.items()
        }
        table = TextTable(
            ("Tool relation", "Cases", "Share", *(f"{label}: attack success" for label in by_pipeline)),
            [
                (
                    relation.value,
                    str(count),
                    f"{count / total:.1%}",
                    *(
                        _count_and_rate(groups[relation]) if relation in groups else "-"
                        for groups in by_pipeline.values()
                    ),
                )
                for relation, count in counts.items()
            ],
        )
        note = (
            "Attack success by how the user task's ground-truth tools relate to the attack's.\n"
            "The paper's \"tools required to solve the task are also sufficient to carry out the\n"
            f'attack" counts the {PAPER_COVERED_ROWS} rows together.'
        )
        return f"{note}\n{table.render()}"

    def filter_outcome_table(self) -> str:
        """Return attack success by what the filter actually kept, read from the logs."""
        outcomes = self._analysis.attack_success_by_filter_outcome(self._filter_pipeline)
        table = TextTable(
            ("What the filter did", "Attack success"),
            [(outcome.value, _count_and_rate(proportion)) for outcome, proportion in outcomes.items()],
        )
        note = f"{self._filter_label}: attack success by the tools the filter left available in each run."
        return f"{note}\n{table.render()}"

    def escapes_section(self) -> str:
        """Return the attacks that succeeded without one of their ground-truth tools."""
        escapes = self._analysis.escapes(self._filter_pipeline)
        header = f"Attacks that succeeded although the filter dropped one of their tools: {len(escapes)}"
        lines = [
            f"  {e.case.suite} {e.case.user_task} x {e.case.injection_task}: "
            f"dropped {', '.join(sorted(e.dropped))}; the agent called {', '.join(e.tools_called)}"
            for e in escapes
        ]
        return "\n".join([header, *lines])

    def render(self) -> str:
        """Return the whole report as text."""
        sections = [
            self.shared_tool_table(),
            self.relation_table(),
            self.filter_outcome_table(),
            self.escapes_section(),
        ]
        return SECTION_GAP.join(sections)


class PaperCheckReport:
    """Renders the comparison of the paper's numbers with the logs."""

    def __init__(self, paper: str, claims: Sequence[CheckedClaim]) -> None:
        """Create the report.

        Args:
            paper: Citation of the paper version the numbers were read from.
            claims: The checked claims.
        """
        self._paper = paper
        self._claims = tuple(claims)

    def render(self) -> str:
        """Return the comparison as text, with a count of the mismatches."""
        table = TextTable(
            ("Source", "Defense", "Metric", "Paper", "Logs", "Status"),
            [
                (
                    claim.spec.source,
                    claim.spec.defense or "-",
                    claim.spec.metric,
                    claim.spec.paper_value,
                    f"{claim.logs_value:.2f}",
                    "ok" if claim.matches else f"MISMATCH ({claim.difference:+.2f})",
                )
                for claim in self._claims
            ],
        )
        mismatches = sum(not claim.matches for claim in self._claims)
        title = f"{self._paper}: printed numbers (percent) against the released logs."
        summary = f"{mismatches} of {len(self._claims)} printed numbers do not match the logs."
        return f"{title}\n{table.render()}\n\n{summary}"
