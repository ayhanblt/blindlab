"""Pareto grafiği: tek başına duran SVG. Renkler sayfanın stilinden gelir, betik içermez."""

from __future__ import annotations

import math
from collections.abc import Callable
from itertools import pairwise

from blindlab.report.pareto import Point
from blindlab.report.text import ESTIMATE, dollars, percent

_WIDTH, _HEIGHT = 960, 440
_LEFT, _RIGHT, _TOP, _BOTTOM = 60, 20, 36, 60
_CHAR, _LINE, _GAP = 7.4, 18, 12  # yazı genişliği tahmini, satır yüksekliği, noktaya uzaklık
_NAME = 28  # grafikteki en uzun kol adı, tamamı tabloda durur

Box = tuple[float, float, float, float]  # sol, üst, sağ, alt


def draw(points: list[Point], text: Callable[[str], str]) -> str:
    """`text`, sayfaya girecek her metni güvenli hale getirir."""
    ticks, decimals = _ticks(max(point.cost for point in points))
    bottom, end = _HEIGHT - _BOTTOM, _WIDTH - _RIGHT

    def x(cost: float) -> float:
        return round(_LEFT + cost / ticks[-1] * (end - _LEFT), 1)

    def y(rate: float) -> float:
        return round(bottom - float(rate) * (bottom - _TOP), 1)

    # Öndeki kolların sınırı ve gerisinde kalan alan, ızgaranın altında durur.
    front = sorted({(p.cost, p.rate) for p in points if not p.ahead})
    path = f"M{x(front[0][0])} {bottom}V{y(front[0][1])}"
    path += "".join(f"H{x(right[0])}V{y(right[1])}" for _, right in pairwise(front)) + f"H{end}"
    parts = [f'<path class="reach" d="{path}V{bottom}Z"/>']
    for step in range(0, 101, 25):
        level = y(step / 100)
        parts.append(f'<path class="grid" d="M{_LEFT} {level}H{end}"/>')
        parts.append(
            f'<text class="tick number" x="{_LEFT - 8}" y="{level + 4}" text-anchor="end">'
        )
        parts.append(f"%{step}</text>")
    for cost in ticks:
        parts.append(
            f'<text class="tick number" x="{x(cost)}" y="{bottom + 20}" text-anchor="middle">'
        )
        parts.append(f"${cost:.{decimals}f}</text>")
    parts.append(f'<path class="axis" d="M{_LEFT} {bottom}H{end}"/>')
    parts.append(f'<text class="tick" x="{end}" y="{_HEIGHT - 10}" text-anchor="end">')
    parts.append(f"Koşu başına ortalama maliyet ({ESTIMATE})</text>")
    parts.append(f'<text class="tick" x="4" y="{_TOP - 14}">Başarı (pass@1)</text>')

    parts.append(f'<path class="front" d="{path}"/>')

    ends = [x(cost) for cost, _ in front[1:]] + [end]
    spots = [(x(point.cost), y(point.rate)) for point in points]
    taken: list[Box] = [(cx - 8, cy - 8, cx + 8, cy + 8) for cx, cy in spots]
    # Kol adı eksenin adının ve sınır çizgisinin üstüne de gelmez.
    taken.append((0, 0, 110, _TOP - 8))
    corners = [(x(cost), y(rate)) for cost, rate in front]
    taken += [(cx, cy - 1, right, cy + 1) for (cx, cy), right in zip(corners, ends, strict=True)]
    order = sorted(zip(points, spots, strict=True), key=lambda item: (bool(item[0].ahead), item[1]))
    marks, labels = [], []
    for point, (cx, cy) in order:
        name = _short(point.arm)
        tx, ty, anchor = _place(cx, cy, len(name) * _CHAR, taken)
        if abs(ty - cy) > _LINE:
            labels.append(f'<path class="leader" d="M{cx} {cy}L{tx} {ty}"/>')
        labels.append(f'<text class="name" x="{tx}" y="{ty + 4}" text-anchor="{anchor}">')
        labels.append(f"{text(name)}</text>")
        status = f"geride, önünde: {', '.join(point.ahead)}" if point.ahead else "önde"
        title = f"{point.arm}: {dollars(point.cost)}, {percent(point.rate)}, {status}"
        kind = "behind" if point.ahead else "ahead"
        marks.append(f'<circle class="{kind}" cx="{cx}" cy="{cy}" r="7">')
        marks.append(f"<title>{text(title)}</title></circle>")
    return (
        f'<svg class="pareto" viewBox="0 0 {_WIDTH} {_HEIGHT}" role="img"'
        ' aria-label="Pareto grafiği: yatayda'
        f' koşu başına ortalama maliyet, dikeyde pass@1">{"".join([*parts, *labels, *marks])}</svg>'
    )


def _ticks(largest: float) -> tuple[list[float], int]:
    """Sıfırdan başlayan, en büyük değeri kapsayan yuvarlak adımlar ve ondalık basamak sayısı."""
    if largest <= 0:
        return [0.0, 1.0], 2
    power = 10 ** math.floor(math.log10(largest / 4))
    step = next(s * power for s in (1, 2, 5, 10) if s * power * 5 >= largest)
    count = math.ceil(largest / step - 1e-9)
    return [i * step for i in range(count + 1)], max(2, -math.floor(math.log10(step) + 1e-9))


def _place(cx: float, cy: float, width: float, taken: list[Box]) -> tuple[float, float, str]:
    """Etiketi başka etiketin ve noktanın üstüne gelmeyen en yakın yere koyar."""
    shifts = [0.0] + [sign * step * _LINE / 2 for step in range(1, 40) for sign in (-1, 1)]
    for shift in shifts:
        for side in (1, -1):
            edge, middle = cx + side * _GAP, cy + shift
            left, right = sorted((edge, edge + side * width))
            box = (left, middle - _LINE / 2, right, middle + _LINE / 2)
            inside = left >= _LEFT and right <= _WIDTH and box[1] >= 0
            if inside and box[3] <= _HEIGHT - _BOTTOM and not any(_touch(box, b) for b in taken):
                taken.append(box)
                return round(edge, 1), round(middle, 1), "start" if side > 0 else "end"
    return cx + _GAP, cy, "start"


def _touch(one: Box, two: Box) -> bool:
    return one[0] < two[2] and two[0] < one[2] and one[1] < two[3] and two[1] < one[3]


def _short(name: str) -> str:
    """Uzun adın iki ucu kalır, çünkü benzer kolların farkı çoğu zaman sonundadır."""
    return name if len(name) <= _NAME else f"{name[: _NAME - 12]}…{name[-11:]}"
