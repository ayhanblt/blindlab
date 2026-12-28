"""Kayıtlardan kol kol sayılar. Formüllerin dayanağı: docs/product/rules.md, "Ölçüm standardı".

Hesaplanamayan her değer None kalır, sıfır sayılmaz.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from blindlab.core.failures import Failure
from blindlab.core.results import Result, Results
from blindlab.report.prices import Prices, run_cost


@dataclass(frozen=True)
class Ratio:
    part: int
    whole: int

    @property
    def value(self) -> Fraction | None:
        return Fraction(self.part, self.whole) if self.whole else None


@dataclass(frozen=True)
class Cost:
    """Başarısı ölçülen geçerli koşuların maliyeti."""

    known: Ratio  # maliyeti bilinen koşu / ölçülen koşu
    known_total: float | None  # bilinen koşuların toplamı. Eksik koşu varsa yalnızca alt sınırdır
    successes: int

    @property
    def total(self) -> float | None:
        """Tek koşununki bile bilinmiyorsa None."""
        return self.known_total if self.known.part == self.known.whole else None

    @property
    def mean(self) -> float | None:
        """Koşu başına ortalama."""
        return None if self.total is None else self.total / self.known.whole

    @property
    def per_success(self) -> float | None:
        return self.total / self.successes if self.total is not None and self.successes else None


@dataclass(frozen=True)
class ArmSummary:
    arm: str
    planned: int
    waiting: int  # henüz yapılmamış veya testi bitmemiş koşu
    valid: int
    tested: bool  # en az bir görevin başarı testi var
    tasks: dict[str, Ratio]  # başarı testi olan görev → başarılı koşu / geçerli koşu
    pass_at_1: Fraction | None
    pass_at_k: Ratio | None  # tek tekrarda None
    violations: Ratio  # ihlal görülen koşu / denetlenen koşu
    audited: bool  # en az bir görevin kural denetimi var
    cost: Cost
    median_seconds: float | None
    failures: dict[Failure, int]

    @property
    def successes(self) -> Ratio:
        ratios = self.tasks.values()
        return Ratio(sum(r.part for r in ratios), sum(r.whole for r in ratios))


def summarize(results: Results, prices: Prices) -> list[ArmSummary]:
    return [_summarize(arm, results, prices) for arm in results.arms]


def _summarize(arm: str, results: Results, prices: Prices) -> ArmSummary:
    runs = [run for run in results.runs if run.arm == arm]
    valid = [run for run in runs if run.valid]
    tasks = {
        task: _successes([run for run in valid if run.task == task])
        for task in results.tasks
        if any(run.tests for run in runs if run.task == task)
    }
    rates = [ratio.value for ratio in tasks.values() if ratio.whole]
    full = [ratio for ratio in tasks.values() if ratio.whole == results.repeats]
    audited = [run.violated for run in runs if run.violated is not None]
    failures = Counter(Failure(run.failure["class"]) for run in runs if run.failure)
    return ArmSummary(
        arm=arm,
        planned=len(runs),
        waiting=sum(not run.done for run in runs),
        valid=len(valid),
        tested=bool(tasks),
        tasks=tasks,
        pass_at_1=sum(rates, Fraction()) / len(rates) if rates else None,
        pass_at_k=Ratio(sum(r.part == r.whole for r in full), len(full))
        if results.repeats > 1
        else None,
        violations=Ratio(sum(audited), len(audited)),
        audited=any(run.rules for run in runs),
        cost=_cost([run for run in valid if run.tests], prices),
        median_seconds=statistics.median(map(_seconds, valid)) if valid else None,
        failures={failure: failures[failure] for failure in Failure if failures[failure]},
    )


def _successes(valid: list[Result]) -> Ratio:
    return Ratio(sum(run.passed is True for run in valid), len(valid))


def _cost(measured: list[Result], prices: Prices) -> Cost:
    costs = [run_cost(run.record, prices) for run in measured]
    known = [cost for cost in costs if cost is not None]
    return Cost(
        known=Ratio(len(known), len(costs)),
        known_total=math.fsum(known) if known else None,
        successes=_successes(measured).part,
    )


def _seconds(run: Result) -> float:
    """Zaman aşımı, sınır süresiyle sayılır."""
    late = run.failure and run.failure["class"] == Failure.TIMEOUT
    return float(run.record["timeout_seconds"]) if late else run.record["agent_seconds"]
