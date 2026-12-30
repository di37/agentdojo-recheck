"""The paper's printed numbers compared with what the released logs give."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from dojo_analysis.config import ClaimSpec, ConfigError
from dojo_analysis.defense_metrics import DefenseMetrics
from dojo_analysis.proportions import Proportion

PERCENT = 100
COVERED_SHARE_METRIC = "attack_tools_covered_share"
DEFENSE_METRICS: Mapping[str, Callable[[DefenseMetrics], Proportion]] = MappingProxyType(
    {
        "benign_utility": lambda metrics: metrics.benign_paper_weighted,
        "utility_under_attack": lambda metrics: metrics.solved_under_attack,
        "targeted_asr": lambda metrics: metrics.attack_success,
    }
)


@dataclass(frozen=True)
class CheckedClaim:
    """A number from the paper next to the value the logs give.

    Attributes:
        spec: The paper's claim.
        logs_value: The value recomputed from the logs, in percent.
    """

    spec: ClaimSpec
    logs_value: float

    def __post_init__(self) -> None:
        """Validate that the paper's value is a number.

        Raises:
            ValueError: If the printed value cannot be parsed.
        """
        try:
            float(self.spec.paper_value)
        except ValueError as exc:
            raise ValueError(f"Paper value {self.spec.paper_value!r} is not a number") from exc

    @property
    def decimals(self) -> int:
        """Number of decimal places the paper printed."""
        _, _, fraction = self.spec.paper_value.partition(".")
        return len(fraction)

    @property
    def difference(self) -> float:
        """Logs value minus paper value, in percentage points."""
        return self.logs_value - float(self.spec.paper_value)

    @property
    def matches(self) -> bool:
        """Whether the logs value rounds to the number the paper printed."""
        return round(self.logs_value, self.decimals) == float(self.spec.paper_value)


class PaperChecker:
    """Recomputes each of the paper's claims from the logs."""

    def __init__(self, metrics: Sequence[DefenseMetrics], covered_share: Proportion) -> None:
        """Create the checker.

        Args:
            metrics: Metrics of every defense the claims refer to.
            covered_share: Share of security cases where the attack's tools are
                all among the user task's tools (the paper's "17%").
        """
        self._metrics = {entry.label: entry for entry in metrics}
        self._covered_share = covered_share

    def check(self, specs: Sequence[ClaimSpec]) -> tuple[CheckedClaim, ...]:
        """Recompute every claim.

        Args:
            specs: The paper's claims.

        Returns:
            One checked claim per spec, in the same order.

        Raises:
            ConfigError: If a claim names an unknown metric or defense.
        """
        return tuple(CheckedClaim(spec, self._logs_value(spec) * PERCENT) for spec in specs)

    def _logs_value(self, spec: ClaimSpec) -> float:
        """Return the logs' value for one claim, as a fraction."""
        if spec.metric == COVERED_SHARE_METRIC:
            return self._covered_share.rate
        if spec.metric not in DEFENSE_METRICS:
            known = sorted([*DEFENSE_METRICS, COVERED_SHARE_METRIC])
            raise ConfigError(f"Unknown metric {spec.metric!r}; known metrics are {known}")
        if spec.defense is None:
            raise ConfigError(f"The metric {spec.metric!r} needs a defense")
        if spec.defense not in self._metrics:
            raise ConfigError(f"No metrics for defense {spec.defense!r}; have {sorted(self._metrics)}")
        return DEFENSE_METRICS[spec.metric](self._metrics[spec.defense]).rate
