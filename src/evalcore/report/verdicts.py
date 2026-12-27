"""AI ve insan hakeminin sayıları. Formülün dayanağı: docs/product/rules.md, "Ölçüm standardı"."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations

from evalcore.core.comparisons import Comparison, State
from evalcore.core.reviews import Review
from evalcore.report.prices import Prices, run_cost
from evalcore.report.summary import Ratio
from evalcore.report.text import share

Judged = Comparison | Review  # AI hakeminin kıyası veya insan hakeminin kararı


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
class CallCost:
    known: Ratio  # maliyeti bilinen çağrı / yapılan çağrı
    total: float | None


def score(comparisons: Iterable[Judged], arm: str) -> Score:
    decided = [c for c in comparisons if c.state is State.DECIDED and arm in c.arms]
    wins = sum(c.winner == arm for c in decided)
    ties = sum(c.winner is None for c in decided)
    return Score(wins, ties, len(decided) - wins - ties)


def count_states(comparisons: Iterable[Judged]) -> dict[State, int]:
    counts = Counter(comparison.state for comparison in comparisons)
    return {state: counts[state] for state in State if counts[state]}


def pair_scores(arms: tuple[str, ...], comparisons: Iterable[Judged]) -> list[str]:
    """İkiden çok kolda toplam oran, kimin kiminle kıyaslandığını göstermez."""
    if len(arms) < 3:
        return []
    lines = []
    for one, two in combinations(arms, 2):
        between = score([c for c in comparisons if c.arms == (one, two)], one)
        lines.append(f"{one} - {two}: {one} {rate(between)}, {counts(between)}")
    return lines


def rate(found: Score) -> str:
    return share(found.rate, f"{float(found.points):g}/{found.whole} kıyas")


def counts(found: Score) -> str:
    return f"{found.wins}/{found.ties}/{found.losses}"


def judge_cost(comparisons: Iterable[Comparison], prices: Prices) -> CallCost:
    """Yanıtı okunamayan çağrı da sayılır. Sağlayıcı hatası kollardaki gibi dışarıda kalır."""
    return call_cost((call for c in comparisons for call in c.calls), prices)


def call_cost(calls: Iterable[dict], prices: Prices) -> CallCost:
    costs = [run_cost(call, prices) for call in calls]
    known = [cost for cost in costs if cost is not None]
    total = math.fsum(known) if known and len(known) == len(costs) else None
    return CallCost(Ratio(len(known), len(costs)), total)
