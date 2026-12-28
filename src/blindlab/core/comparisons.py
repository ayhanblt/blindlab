"""Hakemin iki yanıtından bir kıyasın sonucu. Yalnızca kayıtları okur."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from blindlab.core.results import Result

TIE = "tie"


class State(Enum):
    DECIDED = "kıyaslandı"
    FAILED = "testten geçmediği için kıyaslanmadı"
    EXCLUDED = "koşusu dışarıda kaldığı için kıyaslanmadı"
    UNDECIDED = "hakem karar veremedi"
    WAITING = "henüz kıyaslanmadı"


@dataclass(frozen=True)
class Comparison:
    task: str
    repeat: int
    arms: tuple[str, str]
    state: State
    # Hakemin iki kaydı. İlkinde A birinci koldur, ikincisinde A ikinci koldur.
    asks: tuple[dict | None, dict | None] = (None, None)
    # Sonuç veren bütün hakem çalışmaları, yanıtı okunamayıp yeniden sorulanlar dahil.
    calls: tuple[dict, ...] = ()

    @property
    def label(self) -> str:
        return f"{self.task} / {self.repeat} / {self.arms[0]} - {self.arms[1]}"

    @property
    def answers(self) -> list[tuple[str | None, str]]:
        """Her sıranın kazananı (beraberlikte None) ve gerekçesi."""
        found = []
        for ask, shown in zip(self.asks, self._shown(), strict=True):
            if answer := ask and ask.get("answer"):
                found.append((shown.get(answer["winner"]), answer["reason"]))
        return found

    @property
    def winner(self) -> str | None:
        """İki sırada da aynı kol kazandıysa o. Çelişki ve beraberlik None'dır."""
        winners = {winner for winner, _ in self.answers}
        decided = self.state is State.DECIDED and len(winners) == 1
        return winners.pop() if decided else None

    @property
    def contradictory(self) -> bool:
        return self.state is State.DECIDED and len({winner for winner, _ in self.answers}) == 2

    @property
    def problems(self) -> list[str]:
        """Hakem karar veremediyse nedenleri."""
        failures = (ask and ask["failure"] for ask in self.asks)
        return list(dict.fromkeys(f"{f['class']}: {f['detail']}" for f in failures if f))

    @property
    def unseen(self) -> dict[str, list[str]]:
        """Kol → hakemin görmediği kanıtlar."""
        found: dict[str, dict[str, None]] = {arm: {} for arm in self.arms}
        for ask, shown in zip(self.asks, self._shown(), strict=True):
            for side, items in (ask["unseen"] if ask else {}).items():
                found[shown[side]].update(dict.fromkeys(items))
        return {arm: list(items) for arm, items in found.items() if items}

    def _shown(self) -> tuple[dict[str, str], dict[str, str]]:
        first, second = self.arms
        return {"A": first, "B": second}, {"A": second, "B": first}


def eligible(first: Result, second: Result, compare_failed: bool) -> State | None:
    """Çift hakeme gitmiyorsa nedeni, gidiyorsa None."""
    if not first.done or not second.done:
        return State.WAITING
    if not first.valid or not second.valid:
        return State.EXCLUDED
    if not compare_failed and (first.failure or second.failure):
        return State.FAILED
    return None


def judged_state(asks: tuple[dict | None, dict | None]) -> State:
    if any(ask is None for ask in asks):
        return State.WAITING
    return State.UNDECIDED if any(ask["failure"] for ask in asks) else State.DECIDED
