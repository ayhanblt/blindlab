"""Hakemle ilgili bütün yazılar: baştaki uyarılar, tablo satırları ve gerekçeler."""

from __future__ import annotations

from collections.abc import Callable
from itertools import combinations

from evalcore.core.comparisons import Comparison, State
from evalcore.core.results import Results
from evalcore.report.prices import Prices
from evalcore.report.summary import ArmSummary
from evalcore.report.text import ESTIMATE, clean, dollars, pair, share
from evalcore.report.verdicts import Score, count_states, judge_cost, score


def announce(judge: dict) -> str:
    """Deney başlamadan söylenir: hakem kim, ne kadar çalışacak, neye dikkat etmeli?"""
    return "\n".join([plan(judge), *warnings(judge)])


def plan(judge: dict) -> str:
    planned = judge["planned"]
    return f"Hakem: {_name(judge)}. En çok {planned} kıyas, {planned * 2} hakem çağrısı."


def warnings(judge: dict) -> list[str]:
    lines = []
    if judge["online"]:
        lines.append("Teslimler ve kanıtlar hakemin sağlayıcısına gönderilir.")
    if judge["compare_failed"]:
        lines.append(
            "Uyarı: Testi geçemeyen teslimler de hakeme gidecek (compare_failed)."
            " Bu, hakem maliyetini artırır."
        )
    return [*lines, *bias(judge)]


def rows(results: Results) -> list[tuple[str, Callable[[ArmSummary], str]]]:
    if not results.judge:
        return []

    def rate(arm: ArmSummary) -> str:
        return _rate(score(results.comparisons, arm.arm))

    def counts(arm: ArmSummary) -> str:
        return _counts(score(results.comparisons, arm.arm))

    return [("Hakem: kazanma oranı", rate), ("Hakem: kazanma/beraberlik/kaybetme", counts)]


def overview(results: Results, prices: Prices) -> list[str]:
    """Hakemin adı, çiftlerin durumu ve maliyeti."""
    comparisons = results.comparisons
    lines = [f"Hakem: {_name(results.judge)}"]
    lines += [f"{state.value}: {count}" for state, count in count_states(comparisons).items()]
    lines.append(f"Hakem maliyeti: {cost(comparisons, prices)}")
    if results.judge["compare_failed"]:
        lines.append("Testi geçemeyen teslimler de kıyaslandı (compare_failed).")
    return lines


def outcome(comparison: Comparison) -> tuple[str, list[str]]:
    """Kıyasın sonucu ve gerekçeleri. Çelişkide iki yanıtın da gerekçesi verilir."""
    if comparison.state is not State.DECIDED:
        return comparison.state.value, comparison.problems
    first, second = comparison.arms
    if winner := comparison.winner:
        status = f"{winner} kazandı"
    else:
        status = "beraberlik" + (", iki sırada farklı yanıt" if comparison.contradictory else "")
    texts = [text for _, text in comparison.answers]
    reasons = [f"(A: {first}, B: {second}) {texts[0]}"]
    if comparison.contradictory:
        reasons.append(f"(A: {second}, B: {first}) {texts[1]}")
    return status, reasons


def describe(comparison: Comparison) -> str:
    status, reasons = outcome(comparison)
    if comparison.state is State.DECIDED:
        return clean(f"{comparison.label}: {status}. {' | '.join(reasons)}")
    reason = "; ".join(reasons)
    return clean(f"{comparison.label}: {status}" + (f": {reason}" if reason else ""))


def pairs(results: Results) -> list[str]:
    """İkiden çok kolda toplam oran, kimin kiminle kıyaslandığını göstermez."""
    if len(results.arms) < 3:
        return []
    lines = []
    for arms in combinations(results.arms, 2):
        between = score([c for c in results.comparisons if c.arms == arms], arms[0])
        lines.append(f"{arms[0]} - {arms[1]}: {arms[0]} {_rate(between)}, {_counts(between)}")
    return lines


def undecided(results: Results) -> list[Comparison]:
    return [comparison for comparison in results.comparisons if comparison.problems]


def unseen(results: Results) -> list[str]:
    found = {
        f"{comparison.task} / {arm} / {comparison.repeat}: {item}": None
        for comparison in results.comparisons
        for arm, items in comparison.unseen.items()
        for item in items
    }
    return list(found)


def _name(judge: dict) -> str:
    return f"{judge['model']} ({judge['agent']})" if judge["model"] else judge["agent"]


def bias(judge: dict) -> list[str]:
    if not (arms := judge["related_arms"]):
        return []
    family = f" ({judge['family']})" if judge["family"] else ""
    return [
        f"Uyarı: Hakem, şu kollarla aynı model ailesinden{family}: {', '.join(arms)}."
        " Sonuç taraflı olabilir. [judge] bölümünden başka aileden bir hakem seçebilirsin."
    ]


def cost(comparisons: tuple[Comparison, ...], prices: Prices) -> str:
    found = judge_cost(comparisons, prices)
    if not found.known.whole:
        return "yok, yanıt alınan çağrı olmadı"
    if found.total is None:
        return f"bilinmiyor ({pair(found.known)} çağrıda biliniyor)"
    count = found.known.whole
    return f"{dollars(found.total)}, {count} çağrı ({ESTIMATE}, ajan maliyetinden ayrı)"


def _rate(found: Score) -> str:
    return share(found.rate, f"{float(found.points):g}/{found.whole} kıyas")


def _counts(found: Score) -> str:
    return f"{found.wins}/{found.ties}/{found.losses}"
