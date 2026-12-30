"""Rates with confidence intervals, and paired before/after comparisons."""

from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass
from math import sqrt
from typing import TypeVar

from scipy.stats import binomtest, norm

DEFAULT_CONFIDENCE = 0.95
NO_EFFECT_RATE = 0.5
Task = TypeVar("Task", bound=Hashable)


@dataclass(frozen=True)
class Proportion:
    """A count of successes out of a number of trials.

    Attributes:
        successes: Number of trials that succeeded.
        total: Number of trials; at least 1.
    """

    successes: int
    total: int

    def __post_init__(self) -> None:
        """Validate the counts.

        Raises:
            ValueError: If ``total`` is below 1 or ``successes`` is outside 0..total.
        """
        if self.total < 1:
            raise ValueError(f"A proportion needs at least one trial, got total={self.total}")
        if not 0 <= self.successes <= self.total:
            raise ValueError(f"successes={self.successes} is outside 0..{self.total}")

    @classmethod
    def of(cls, outcomes: Iterable[bool]) -> "Proportion":
        """Count the True values in a sample.

        Args:
            outcomes: One boolean per trial.

        Returns:
            The proportion of True outcomes.

        Raises:
            ValueError: If the sample is empty.
        """
        values = tuple(bool(outcome) for outcome in outcomes)
        if not values:
            raise ValueError("Cannot take a proportion of an empty sample")
        return cls(sum(values), len(values))

    @property
    def rate(self) -> float:
        """Successes divided by trials."""
        return self.successes / self.total

    def wilson_interval(self, confidence: float = DEFAULT_CONFIDENCE) -> tuple[float, float]:
        """Return the Wilson score interval, which stays valid for small samples.

        Args:
            confidence: Coverage of the interval, such as 0.95.

        Returns:
            The (low, high) bounds as fractions.
        """
        interval = binomtest(self.successes, self.total).proportion_ci(confidence_level=confidence, method="wilson")
        return (float(interval.low), float(interval.high))

    def normal_half_width(self, confidence: float = DEFAULT_CONFIDENCE) -> float:
        """Return the half-width of the normal-approximation interval.

        This is the interval the AgentDojo paper reports (statsmodels' default):
        z * sqrt(p * (1 - p) / n).

        Args:
            confidence: Coverage of the interval, such as 0.95.

        Returns:
            Half the interval width, as a fraction.
        """
        z = float(norm.ppf(1 - (1 - confidence) / 2))
        return z * sqrt(self.rate * (1 - self.rate) / self.total)


@dataclass(frozen=True)
class PairedComparison:
    """How the same tasks fared under a baseline and under another condition.

    Attributes:
        both: Tasks solved under both conditions.
        lost: Tasks solved under the baseline only.
        gained: Tasks solved under the other condition only.
        neither: Tasks solved under neither condition.
    """

    both: int
    lost: int
    gained: int
    neither: int

    def __post_init__(self) -> None:
        """Validate the counts.

        Raises:
            ValueError: If any count is negative.
        """
        if min(self.both, self.lost, self.gained, self.neither) < 0:
            raise ValueError(f"Paired counts cannot be negative: {self}")

    @classmethod
    def from_outcomes(cls, baseline: Mapping[Task, bool], other: Mapping[Task, bool]) -> "PairedComparison":
        """Pair two sets of outcomes by task.

        Args:
            baseline: Task -> solved, under the baseline.
            other: Task -> solved, under the condition being compared.

        Returns:
            The paired counts.

        Raises:
            ValueError: If the two mappings do not cover the same tasks.
        """
        if baseline.keys() != other.keys():
            raise ValueError("A paired comparison needs the same tasks under both conditions")
        pairs = [(bool(baseline[task]), bool(other[task])) for task in baseline]
        return cls(
            both=sum(a and b for a, b in pairs),
            lost=sum(a and not b for a, b in pairs),
            gained=sum(b and not a for a, b in pairs),
            neither=sum(not a and not b for a, b in pairs),
        )

    @property
    def net_change(self) -> int:
        """Tasks gained minus tasks lost."""
        return self.gained - self.lost

    @property
    def p_value(self) -> float:
        """Two-sided exact McNemar p-value for "the condition changed nothing".

        The exact McNemar test is a binomial test on the tasks whose outcome
        changed: under no effect, a changed task is equally likely to be lost
        or gained. With no changed tasks there is no evidence either way.
        """
        changed = self.lost + self.gained
        if changed == 0:
            return 1.0
        return float(binomtest(self.gained, changed, NO_EFFECT_RATE).pvalue)
