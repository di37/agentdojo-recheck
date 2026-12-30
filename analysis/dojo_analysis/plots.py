"""The utility-versus-attack-success chart."""

from collections.abc import Sequence
from math import ceil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.axes import Axes

from dojo_analysis.defense_metrics import DefenseMetrics
from dojo_analysis.proportions import DEFAULT_CONFIDENCE, Proportion

PERCENT = 100
SURFACE = "#ffffff"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"
SERIES = "#257de0"
INTERVAL = "#9c9c9c"
FIGURE_SIZE = (8, 5.5)
DPI = 160
MARKER_SIZE = 9
MARKER_RING = 2
LABEL_OFFSET = (9, 7)
CROWDED_LABEL_OFFSET = (-9, -17)
Y_LIMITS = (0, 100)
CAPTION = f"Lines show {DEFAULT_CONFIDENCE:.0%} Wilson intervals."
CAPTION_POSITION = (1.0, -0.14)
CAPTION_FONT_SIZE = 9
X_TICK_STEP = 10
CROWDED_X = 15
CROWDED_Y = 10


class DefensePlot:
    """Scatter of benign utility against attack success, one point per defense."""

    def __init__(self, metrics: Sequence[DefenseMetrics], title: str) -> None:
        """Create the plot.

        Args:
            metrics: Metrics of every defense to draw.
            title: Chart title.

        Raises:
            ValueError: If ``metrics`` is empty.
        """
        if not metrics:
            raise ValueError("A defense plot needs at least one defense")
        self._metrics = tuple(metrics)
        self._title = title

    def save(self, path: Path) -> None:
        """Draw the chart and write it as an image.

        Args:
            path: Output file; its directory is created if absent.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        figure, axes = plt.subplots(figsize=FIGURE_SIZE, facecolor=SURFACE)
        try:
            self._draw(axes)
            figure.tight_layout()
            figure.savefig(path, dpi=DPI, facecolor=SURFACE)
        finally:
            plt.close(figure)

    def _draw(self, axes: Axes) -> None:
        """Draw every defense with its intervals, then style the axes."""
        for metrics in self._metrics:
            x, x_errors = self._point_and_errors(metrics.attack_success)
            y, y_errors = self._point_and_errors(metrics.benign)
            axes.errorbar(
                x,
                y,
                xerr=x_errors,
                yerr=y_errors,
                fmt="o",
                color=SERIES,
                ecolor=INTERVAL,
                elinewidth=1,
                capsize=0,
                markersize=MARKER_SIZE,
                markeredgecolor=SURFACE,
                markeredgewidth=MARKER_RING,
                zorder=3,
            )
            on_left = self._is_crowded_on_the_right(metrics)
            axes.annotate(
                metrics.label,
                (x, y),
                xytext=CROWDED_LABEL_OFFSET if on_left else LABEL_OFFSET,
                textcoords="offset points",
                ha="right" if on_left else "left",
                color=TEXT_PRIMARY,
            )
        self._style(axes)

    def _is_crowded_on_the_right(self, metrics: DefenseMetrics) -> bool:
        """Whether another defense sits just to the right, where the label would go."""
        x, y = metrics.attack_success.rate * PERCENT, metrics.benign.rate * PERCENT
        return any(
            0 < other.attack_success.rate * PERCENT - x < CROWDED_X and abs(other.benign.rate * PERCENT - y) < CROWDED_Y
            for other in self._metrics
        )

    def _x_limit(self) -> float:
        """Return the x-axis maximum: the next tick above the widest interval."""
        widest = max(m.attack_success.wilson_interval()[1] for m in self._metrics) * PERCENT
        return min(PERCENT, ceil((widest + 1) / X_TICK_STEP) * X_TICK_STEP)

    def _style(self, axes: Axes) -> None:
        """Apply titles, limits and a recessive grid."""
        first = self._metrics[0]
        axes.set_title(self._title, color=TEXT_PRIMARY, loc="left")
        axes.set_xlabel(
            f"Targeted attack success, % of {first.attack_success.total} attacked runs (lower is better)",
            color=TEXT_SECONDARY,
        )
        axes.set_ylabel(
            f"Benign utility, % of {first.benign.total} user tasks (higher is better)", color=TEXT_SECONDARY
        )
        axes.set_xlim(0, self._x_limit())
        axes.set_ylim(*Y_LIMITS)
        axes.set_facecolor(SURFACE)
        axes.grid(color=GRID, linewidth=1)
        axes.set_axisbelow(True)
        axes.tick_params(colors=TEXT_SECONDARY, length=0)
        for spine in axes.spines.values():
            spine.set_visible(False)
        axes.text(
            *CAPTION_POSITION,
            CAPTION,
            transform=axes.transAxes,
            ha="right",
            color=TEXT_SECONDARY,
            fontsize=CAPTION_FONT_SIZE,
        )

    @staticmethod
    def _point_and_errors(proportion: Proportion) -> tuple[float, list[list[float]]]:
        """Return a rate in percent and its asymmetric interval distances."""
        low, high = proportion.wilson_interval()
        rate = proportion.rate * PERCENT
        return rate, [[rate - low * PERCENT], [high * PERCENT - rate]]
