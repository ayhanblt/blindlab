"""İnsan hakemiyle ilgili yazılar. AI hakemiyle birleştirilmez, kendi satırında durur."""

from __future__ import annotations

from collections.abc import Callable

from evalcore.core.comparisons import State
from evalcore.core.results import Results
from evalcore.core.reviews import Review
from evalcore.report.summary import ArmSummary
from evalcore.report.verdicts import count_states, counts, pair_scores, rate, score


def shown(results: Results) -> bool:
    """İnsan hakemi isteğe bağlıdır: karar yoksa raporda hiç görünmez."""
    return any(review.state is State.DECIDED for review in results.reviews)


def rows(results: Results) -> list[tuple[str, Callable[[ArmSummary], str]]]:
    if not shown(results):
        return []
    return [
        ("İnsan: kazanma oranı", lambda arm: rate(score(results.reviews, arm.arm))),
        ("İnsan: kazanma/beraberlik/kaybetme", lambda arm: counts(score(results.reviews, arm.arm))),
    ]


def overview(results: Results) -> list[str]:
    """Çiftlerin durumu."""
    lines = ["İnsan hakemi: kör A/B, kolun adını görmeden seçti"]
    return lines + [f"{s.value}: {n}" for s, n in count_states(results.reviews).items()]


def outcome(review: Review) -> str:
    return f"{review.winner} kazandı" if review.winner else "beraberlik"


def decisions(results: Results) -> list[Review]:
    return [review for review in results.reviews if review.state is State.DECIDED]


def describe(review: Review) -> str:
    return f"{review.label}: {outcome(review)}" + (f". Not: {review.note}" if review.note else "")


def pairs(results: Results) -> list[str]:
    return pair_scores(results.arms, results.reviews)
