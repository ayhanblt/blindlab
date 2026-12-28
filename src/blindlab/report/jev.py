"""Jev ile ilgili yazılar: baştaki uyarı, madde madde tablo ve geçmeyen maddeler."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable

from blindlab.core.audits import Audit, AuditState
from blindlab.core.results import Results
from blindlab.report.prices import Prices
from blindlab.report.summary import ArmSummary, Ratio
from blindlab.report.text import ESTIMATE, dollars, pair, percent, share
from blindlab.report.verdicts import call_cost


def plan(jev: dict) -> str:
    return f"Jev: {jev['model']}. En çok {jev['planned']} teslim denetlenir, her biri bir çağrı."


def warnings(jev: dict) -> list[str]:
    return [
        f"Jev açık: değişen dosyalar ve metin kanıtları {jev['host']} adresine gönderilir."
        f" {jev['key']} ortam değişkenindeki anahtar kullanılır, çağrılar ücretli olabilir."
    ]


def rows(results: Results) -> list[tuple[str, Callable[[ArmSummary], str]]]:
    if not results.jev:
        return []
    return [("Jev: sağlanan madde", lambda arm: _rate(_answers(results, arm.arm)))]


def overview(results: Results, prices: Prices) -> list[str]:
    """Modelin adı, teslimlerin durumu ve maliyeti."""
    states = Counter(audit.state for audit in results.audits)
    lines = [f"Jev: {results.jev['model']} ({results.jev['host']})"]
    lines += [f"{state.value}: {states[state]}" for state in AuditState if states[state]]
    return [*lines, f"Jev maliyeti: {cost(results.audits, prices)}"]


def cost(audits: tuple[Audit, ...], prices: Prices) -> str:
    found = call_cost((call for audit in audits for call in audit.calls), prices)
    if not found.known.whole:
        return "yok, yanıt alınan çağrı olmadı"
    if found.total is None:
        return f"bilinmiyor ({pair(found.known)} çağrıda biliniyor)"
    # Bir çağrı çoğu zaman sentin yüzde birinden ucuzdur, dört basamakta sıfır görünürdü.
    amount = dollars(found.total) if found.total >= 0.01 else f"${found.total:.6f}"
    return f"{amount}, {found.known.whole} çağrı ({ESTIMATE}, ajan ve hakem maliyetinden ayrı)"


def item_rows(results: Results) -> list[tuple[str, list[str]]]:
    """Her maddede kolların kaç teslimi "evet" aldı?"""
    return [
        (
            f"{task} / {item['id']} ({item['question']})",
            [_rate(_answers(results, arm, task, item["id"]), "teslim") for arm in results.arms],
        )
        for task, items in results.jev["items"].items()
        for item in items
    ]


def missed(results: Results) -> list[str]:
    return [
        f"{audit.label}: {item}: hayır (evet olasılığı {percent(audit.probability(item))})"
        for audit in results.audits
        for item in audit.items
        if audit.passed(item) is False
    ]


def undecided(results: Results) -> list[str]:
    lines = [f"{audit.label}: {audit.problem}" for audit in results.audits if audit.problem]
    return lines + [
        f"{audit.label}: {item}: yanıt yok"
        for audit in results.audits
        if audit.state is AuditState.DECIDED
        for item in audit.items
        if audit.passed(item) is None
    ]


def unseen(results: Results) -> list[str]:
    return [f"{audit.label}: {name}" for audit in results.audits for name in audit.unseen]


def describe(audit: Audit) -> str:
    """Denetim biter bitmez yazılan tek satır."""
    if audit.state is not AuditState.DECIDED:
        return f"{audit.label}: {audit.problem or audit.state.value}"
    answers = [audit.passed(item) for item in audit.items]
    known = [answer for answer in answers if answer is not None]
    return f"{audit.label}: {sum(known)}/{len(known)} madde sağlandı"


def _answers(results: Results, arm: str, task: str | None = None, item: str | None = None) -> Ratio:
    """Karar verilmeyen madde paydaya girmez."""
    found = [
        answer
        for audit in results.audits
        if audit.arm == arm and task in (None, audit.task)
        for known in audit.items
        if item in (None, known) and (answer := audit.passed(known)) is not None
    ]
    return Ratio(sum(found), len(found))


def _rate(ratio: Ratio, unit: str = "madde") -> str:
    return share(ratio.value, f"{pair(ratio)} {unit}")
