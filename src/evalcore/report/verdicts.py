"""Hakem sütununun sayıları. Formülün dayanağı: docs/product/rules.md, "Ölçüm standardı"."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from evalcore.core.comparisons import Comparison, State
from evalcore.report.prices import Prices, run_cost
from evalcore.report.summary import Ratio


@dataclass(frozen=True)
class Score:
    """Bir kolun geçerli kıyasları."""

    wins: int
    ties: int
    losses: int

    @property
    def whole(self) -> int:
        return self.wins + self.ties + self.losses

    @property
    def points(self) -> Fraction:
        return self.wins + Fraction(self.ties, 2)

    @property
    def rate(self) -> Fraction | None:
        return self.points / self.whole if self.whole else None


@dataclass(frozen=True)
class JudgeCost:
    known: Ratio  # maliyeti bilinen çağrı / yapılan çağrı
    total: float | None


def score(comparisons: Iterable[Comparison], arm: str) -> Score:
    decided = [c for c in comparisons if c.state is State.DECIDED and arm in c.arms]
    wins = sum(c.winner == arm for c in decided)
    ties = sum(c.winner is None for c in decided)
    return Score(wins, ties, len(decided) - wins - ties)


def count_states(comparisons: Iterable[Comparison]) -> dict[State, int]:
    counts = Counter(comparison.state for comparison in comparisons)
    return {state: counts[state] for state in State if counts[state]}


def judge_cost(comparisons: Iterable[Comparison], prices: Prices) -> JudgeCost:
    """Yanıtı okunamayan çağrı da sayılır. Sağlayıcı hatası kollardaki gibi dışarıda kalır."""
    costs = [run_cost(call, prices) for c in comparisons for call in c.calls]
    known = [cost for cost in costs if cost is not None]
    total = math.fsum(known) if known and len(known) == len(costs) else None
    return JudgeCost(Ratio(len(known), len(costs)), total)
