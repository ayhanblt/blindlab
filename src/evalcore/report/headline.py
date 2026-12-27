"""Raporun başındaki özet: her ölçümde hangi kol önde? Ölçümler tek puanda birleştirilmez."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from evalcore.core.results import Results
from evalcore.report.summary import ArmSummary
from evalcore.report.text import ESTIMATE, dollars, pair, percent
from evalcore.report.verdicts import Score, score

_DIGITS = 9  # yuvarlama farkı yüzünden eşit maliyetler farklı görünmesin


@dataclass(frozen=True)
class Card:
    title: str
    holder: str  # öndeki kol
    figure: str = ""  # öndekinin değeri
    aside: str = ""  # dayanağı veya neden hesaplanamadığı


def cards(arms: list[ArmSummary], results: Results) -> list[Card]:
    """Tek kolda önde olan yoktur."""
    if len(arms) < 2:
        return []
    return [_success(arms), _judge(results), _efficiency(arms)]


def _success(arms: list[ArmSummary]) -> Card:
    title = "En yüksek başarı (pass@1)"
    known = [arm for arm in arms if arm.pass_at_1 is not None]
    if not known:
        tested = any(arm.tested for arm in arms)
        return Card(
            title, "Belli değil", aside="Geçerli koşu yok" if tested else "Başarı testi yok"
        )
    best = max(arm.pass_at_1 for arm in known)
    first = [arm for arm in known if arm.pass_at_1 == best]
    counts = _each(first, lambda arm: arm.arm, lambda arm: f"{pair(arm.successes)} koşu")
    return Card(title, _holder([arm.arm for arm in first]), percent(best), counts)


def _judge(results: Results) -> Card:
    title = "Hakemin tercihi (kazanma oranı)"
    if not results.judge:
        return Card(title, "Hakem kapalı")
    scores = {arm: score(results.comparisons, arm) for arm in results.arms}
    known = {arm: found for arm, found in scores.items() if found.whole}
    if not known:
        return Card(title, "Belli değil", aside="Sonuçlanan kıyas yok")
    best = max(found.rate for found in known.values())
    first = [arm for arm, found in known.items() if found.rate == best]

    def basis(arm: str) -> str:
        found: Score = known[arm]
        return f"{found.wins} kazanma, {found.ties} beraberlik, {found.losses} kaybetme"

    return Card(title, _holder(first), percent(best), _each(first, str, basis))


def _efficiency(arms: list[ArmSummary]) -> Card:
    title = "En verimli kol (başarı başına maliyet)"
    costs = {
        arm.arm: round(arm.cost.per_success, _DIGITS)
        for arm in arms
        if arm.cost.per_success is not None
    }
    unknown = [arm.arm for arm in arms if arm.cost.known.whole and arm.cost.total is None]
    missing = f"Maliyeti bilinmeyen: {', '.join(unknown)}" if unknown else ""
    if not costs:
        return Card(title, "Belli değil", aside=missing or "Başarılı koşu yok")
    best = min(costs.values())
    first = [arm for arm, cost in costs.items() if cost == best]
    aside = ". ".join(part for part in (ESTIMATE, missing) if part)
    return Card(title, _holder(first), dollars(best), aside)


def _holder(first: list[str]) -> str:
    return first[0] if len(first) == 1 else "Berabere"


def _each[T](first: Sequence[T], name: Callable[[T], str], basis: Callable[[T], str]) -> str:
    """Tek kol öndeyse adı zaten yazıyor, beraberlikte her kolun dayanağı ayrı söylenir."""
    if len(first) == 1:
        return basis(first[0])
    return "; ".join(f"{name(arm)}: {basis(arm)}" for arm in first)
