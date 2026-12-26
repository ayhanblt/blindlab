"""Pareto görünümü: hangi kol geride, grafikte nerede durur?"""

import re
from fractions import Fraction

import pytest

from evalcore.core.results import Results
from evalcore.report import chart
from evalcore.report.pareto import Point, pareto
from evalcore.report.summary import summarize
from fake_runs import WRONG, run


def _arms(**spots):
    """Kol adı → (koşu başına maliyet, iki koşudan kaçı başarılı)."""
    runs = tuple(
        run("g", repeat, arm=arm, cost=cost, **({} if repeat <= passed else {"test": WRONG}))
        for arm, (cost, passed) in spots.items()
        for repeat in (1, 2)
    )
    return summarize(Results(2, ("g",), tuple(spots), runs), {})


@pytest.mark.parametrize(
    ("a", "b", "ahead"),
    [
        ((1.0, 2), (2.0, 1), {"b": ("a",)}),
        ((1.0, 1), (1.0, 2), {"a": ("b",)}),
        ((1.0, 2), (2.0, 2), {"b": ("a",)}),
        ((1.0, 1), (2.0, 2), {}),  # biri ucuz, biri başarılı
        ((1.0, 1), (1.0, 1), {}),  # eşitler birbirini geride bırakmaz
        ((0.3, 1), (0.1 + 0.2, 1), {}),
        ((None, 2), (2.0, 1), {}),
    ],
)
def test_arm_is_behind_only_if_another_is_as_good_on_both_axes(a, b, ahead):
    points = pareto(_arms(a=a, b=b))
    assert {name: point.ahead for name, point in points.items() if point.ahead} == ahead
    assert ("a" in points) is (a[0] is not None)


def test_unknown_cost_and_unmeasured_success_stay_off_the_chart():
    excluded = run("g", 1, arm="x", failure="infra", cost=1.0)
    points = pareto(summarize(Results(1, ("g",), ("x",), (excluded,)), {}))
    assert points == {}


def test_chart_places_points_on_both_axes_and_labels_do_not_overlap():
    points = [Point(f"kol-{i}", 0.0101 + i / 10_000, Fraction(1), ()) for i in range(8)]
    points.append(Point("orta", 0.01, Fraction(1, 2), ("kol-0",)))
    svg = chart.draw(points, str)
    # Eksen 0-0,015 dolar ve 680 birim: 60 + 0,01 / 0,015 × 680. Dikeyde 28 ile 344'ün ortası.
    assert '<circle class="behind" cx="513.3" cy="186.0"' in svg
    boxes = []
    for x, y, anchor, name in re.findall(
        r'class="name" x="([\d.]+)" y="([\d.]+)" text-anchor="(\w+)">([^<]+)', svg
    ):
        width = len(name) * 7
        left = float(x) - (width if anchor == "end" else 0)
        boxes.append((left, float(y), left + width))
    assert len(boxes) == 9 and all(left > 0 and right < 760 for left, _, right in boxes)
    for i, one in enumerate(boxes):
        for two in boxes[i + 1 :]:
            assert abs(one[1] - two[1]) >= 17 or one[2] <= two[0] or two[2] <= one[0]


@pytest.mark.parametrize("cost", [0, 0.00003, 0.02, 0.7, 5, 1234.5])
def test_chart_axis_covers_every_cost(cost):
    svg = chart.draw([Point("a", cost, Fraction(1), ())], str)
    x = float(re.search(r'<circle[^>]* cx="([\d.]+)"', svg)[1])
    ticks = [float(value) for value in re.findall(r">\$([\d.]+)<", svg)]
    assert 60 <= x <= 740 and ticks[-1] >= cost and len(set(ticks)) == len(ticks) <= 6
