"""Hakemle ilgili bütün yazılar: baştaki uyarılar, tablo satırları ve gerekçeler."""

from __future__ import annotations

from collections.abc import Callable
from itertools import combinations

from evalcore.core.comparisons import Comparison, State
from evalcore.core.results import Results
from evalcore.report.prices import Prices
from evalcore.report.summary import ArmSummary
from evalcore.report.text import ESTIMATE, clean, details, dollars, pair, share
from evalcore.report.verdicts import Score, count_states, judge_cost, score


def announce(judge: dict) -> str:
    """Deney başlamadan söylenir: hakem kim, ne kadar çalışacak, neye dikkat etmeli?"""
    planned = judge["planned"]
    lines = [f"Hakem: {_name(judge)}. En çok {planned} kıyas, {planned * 2} hakem çağrısı."]
    if judge["online"]:
        lines.append("Teslimler ve kanıtlar hakemin sağlayıcısına gönderilir.")
    if judge["compare_failed"]:
        lines.append(
            "Uyarı: Testi geçemeyen teslimler de hakeme gidecek (compare_failed)."
            " Bu, hakem maliyetini artırır."
        )
    return "\n".join([*lines, *_bias(judge)])


def rows(results: Results) -> list[tuple[str, Callable[[ArmSummary], str]]]:
    if not results.judge:
        return []

    def rate(arm: ArmSummary) -> str:
        return _rate(score(results.comparisons, arm.arm))

    def counts(arm: ArmSummary) -> str:
        return _counts(score(results.comparisons, arm.arm))

    return [("Hakem: kazanma oranı", rate), ("Hakem: kazanma/beraberlik/kaybetme", counts)]


def render(results: Results, prices: Prices) -> str:
    if not results.judge:
        return ""
    comparisons = results.comparisons
    head = [f"Hakem: {_name(results.judge)}"]
    head += [f"  {state.value}: {count}" for state, count in count_states(comparisons).items()]
    head.append(f"  Hakem maliyeti: {_cost(comparisons, prices)}")
    if results.judge["compare_failed"]:
        head.append("  Testi geçemeyen teslimler de kıyaslandı (compare_failed).")
    parts = [
        "\n".join([*head, *_bias(results.judge)]),
        details("Hakem, çift çift", _pairs(results)),
        details("Hakem gerekçeleri", [describe(c) for c in comparisons if c.answers]),
        details("Hakem karar veremedi", [describe(c) for c in comparisons if c.problems]),
        details("Hakem görmedi", _unseen(comparisons)),
    ]
    return "\n\n".join(part for part in parts if part)


def describe(comparison: Comparison) -> str:
    if comparison.state is not State.DECIDED:
        reason = "; ".join(comparison.problems)
        status = comparison.state.value + (f": {reason}" if reason else "")
        return clean(f"{comparison.label}: {status}")
    first, second = comparison.arms
    if winner := comparison.winner:
        status = f"{winner} kazandı"
    else:
        status = "beraberlik" + (", iki sırada farklı yanıt" if comparison.contradictory else "")
    texts = [text for _, text in comparison.answers]
    reasons = f"(A: {first}, B: {second}) {texts[0]}"
    if comparison.contradictory:
        reasons += f" | (A: {second}, B: {first}) {texts[1]}"
    return clean(f"{comparison.label}: {status}. {reasons}")


def _name(judge: dict) -> str:
    return f"{judge['model']} ({judge['agent']})" if judge["model"] else judge["agent"]


def _bias(judge: dict) -> list[str]:
    if not (arms := judge["related_arms"]):
        return []
    family = f" ({judge['family']})" if judge["family"] else ""
    return [
        f"Uyarı: Hakem, şu kollarla aynı model ailesinden{family}: {', '.join(arms)}."
        " Sonuç taraflı olabilir. [judge] bölümünden başka aileden bir hakem seçebilirsin."
    ]


def _cost(comparisons: tuple[Comparison, ...], prices: Prices) -> str:
    cost = judge_cost(comparisons, prices)
    if not cost.known.whole:
        return "yok, yanıt alınan çağrı olmadı"
    if cost.total is None:
        return f"bilinmiyor ({pair(cost.known)} çağrıda biliniyor)"
    return f"{dollars(cost.total)}, {cost.known.whole} çağrı ({ESTIMATE}, ajan maliyetinden ayrı)"


def _pairs(results: Results) -> list[str]:
    """İkiden çok kolda toplam oran, kimin kiminle kıyaslandığını göstermez."""
    if len(results.arms) < 3:
        return []
    lines = []
    for arms in combinations(results.arms, 2):
        between = score([c for c in results.comparisons if c.arms == arms], arms[0])
        lines.append(f"{arms[0]} - {arms[1]}: {arms[0]} {_rate(between)}, {_counts(between)}")
    return lines


def _unseen(comparisons: tuple[Comparison, ...]) -> list[str]:
    found = {
        f"{comparison.task} / {arm} / {comparison.repeat}: {item}": None
        for comparison in comparisons
        for arm, items in comparison.unseen.items()
        for item in items
    }
    return list(found)


def _rate(found: Score) -> str:
    return share(found.rate, f"{float(found.points):g}/{found.whole} kıyas")


def _counts(found: Score) -> str:
    return f"{found.wins}/{found.ties}/{found.losses}"
