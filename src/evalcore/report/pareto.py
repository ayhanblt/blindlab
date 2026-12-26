"""Pareto görünümü: hangi kol, başka bir kolun hem maliyette hem başarıda gerisinde kalıyor?

Dayanağı: docs/product/rules.md, "Pareto görünümü".
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from evalcore.report.summary import ArmSummary

_DIGITS = 9  # 0,1 + 0,2 ile 0,3 arasındaki yuvarlama farkı kolu geride göstermesin


@dataclass(frozen=True)
class Point:
    arm: str
    cost: float  # koşu başına ortalama maliyet
    rate: Fraction  # pass@1
    ahead: tuple[str, ...]  # bu kolu geride bırakan kollar


def pareto(arms: list[ArmSummary]) -> dict[str, Point]:
    """Grafiğe giren kollar. Maliyeti veya başarısı bilinmeyen kol girmez."""
    placed = {
        arm.arm: (round(arm.cost.mean, _DIGITS), arm.pass_at_1)
        for arm in arms
        if arm.cost.mean is not None and arm.pass_at_1 is not None
    }
    return {
        name: Point(
            name, *spot, tuple(other for other, rival in placed.items() if _beats(rival, spot))
        )
        for name, spot in placed.items()
    }


def _beats(rival: tuple[float, Fraction], spot: tuple[float, Fraction]) -> bool:
    """İki eksende de en az onun kadar iyi ve birinde daha iyi."""
    return rival != spot and rival[0] <= spot[0] and rival[1] >= spot[1]
