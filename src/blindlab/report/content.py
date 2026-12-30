"""Raporun söyledikleri: başlık, sütunlar, listeler ve notlar. Terminal ve HTML bunu yazar.

Bir hücre "değer" veya "değer (dayanağı)" biçimindedir, dayanak çoğu zaman pay ve paydadır.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from blindlab.core.failures import Failure
from blindlab.core.results import Result, Results
from blindlab.report import human, jev, judge
from blindlab.report.pareto import Point, pareto
from blindlab.report.summary import ArmSummary
from blindlab.report.text import ESTIMATE, dollars, pair, share

Cell = Callable[[ArmSummary], str]


@dataclass(frozen=True)
class Group:
    title: str
    rows: list[tuple[str, list[str]]]  # satırın adı, her kolun hücresi


def heading(results: Results) -> str:
    counts = f"{len(results.tasks)} görev × {len(results.arms)} kol"
    return f"{counts} × {results.repeats} tekrar"


def compared(results: Results) -> list[tuple[str, str]]:
    """Açıklaması yazılmış kollar, rapordaki sırayla."""
    written = results.descriptions
    return [(arm, written[arm]) for arm in results.arms if arm in written]


def groups(arms: list[ArmSummary], results: Results) -> list[Group]:
    k = results.repeats
    success: list[tuple[str, Cell]] = [("Başarı (pass@1)", pass_at_1)]
    if k > 1:
        success.append((f"Tutarlılık (pass^{k})", _pass_at_k))
    success.append(("Kural ve güvenlik ihlali", _violations))
    efficiency: list[tuple[str, Cell]] = [
        ("Toplam maliyet", total_cost),
        ("Koşu başına ortalama maliyet", _mean_cost),
        ("Başarı başına maliyet", _cost_per_success),
    ]
    if len(arms) > 1:
        points = pareto(arms)
        efficiency.append(("Pareto", lambda arm: _standing(arm, points)))
    efficiency.append(("Ortanca süre", median))
    openness: list[tuple[str, Cell]] = [
        ("Geçerli koşu", lambda arm: f"{arm.valid}/{arm.planned}"),
        ("Başarısız", lambda arm: _count(arm, counts=True)),
        ("Dışarıda kalan", lambda arm: _count(arm, counts=False)),
    ]
    if any(arm.waiting for arm in arms):
        openness.append(("Henüz yapılmadı", lambda arm: str(arm.waiting)))
    found = [
        ("Başarı", success),
        ("Kör AI hakemi", judge.rows(results)),
        ("İnsan hakemi", human.rows(results)),
        ("Jev kontrol listesi", jev.rows(results)),
        (f"Verimlilik (maliyet: {ESTIMATE})", efficiency),
        ("Şeffaflık", openness),
    ]
    return [
        Group(title, [(name, [cell(arm) for arm in arms]) for name, cell in rows])
        for title, rows in found
        if rows
    ]


def task_rows(arms: list[ArmSummary]) -> Group:
    rows = [(task, [pair(arm.tasks[task]) for arm in arms]) for task in arms[0].tasks]
    return Group("Görev: başarılı/geçerli", rows)


def run_lists(results: Results) -> list[tuple[str, list[str]]]:
    # Hiç denetlenmemiş koşu burada tek tek sayılmaz, tablonun paydası onu gösterir.
    checked = [run for run in results.runs if run.verdicts is not None]
    return [
        ("Dışarıda kalan koşular", excluded(results.runs)),
        ("İhlaller", _rules(checked, lambda run: run.violations)),
        ("Denetlenemeyen kurallar", _rules(checked, lambda run: run.unchecked)),
    ]


def notes(arms: list[ArmSummary], results: Results) -> list[str]:
    found = []
    if len(arms[0].tasks) > 1:
        found.append("pass@1, görevlerin başarı oranlarının ortalamasıdır.")
    if any(arm.cost.known.part for arm in arms):
        found.append(f"Maliyet: {ESTIMATE}. Ajan bildirmediyse fiyat listesinden hesaplanır.")
    if untested := [task for task in results.tasks if task not in arms[0].tasks]:
        found.append(f"Başarı testi olmayan görev: {', '.join(untested)}.")
    if any(run.record and run.record.get("network") for run in results.runs):
        found.append(
            "Ajanlar internete açık çalıştı, hazır çözüm bulmuş olma ihtimalleri sıfır değildir."
        )
    return found


def total_cost(arm: ArmSummary) -> str:
    """Eksik koşu varsa bilinenlerin toplamı alt sınır olarak yazılır, kesin maliyet sayılmaz."""
    cost = arm.cost
    if not arm.tested:
        return "ölçülmedi"
    if not cost.known.whole:
        return "hesaplanamaz"
    if cost.total is not None:
        return f"{dollars(cost.total)} ({cost.known.whole} koşu)"
    if cost.known_total is None:
        return _unknown(arm)
    return f"bilinmiyor (bilinen {pair(cost.known)} koşu: en az {dollars(cost.known_total)})"


def pass_at_1(arm: ArmSummary) -> str:
    if not arm.tested:
        return "ölçülmedi"
    return share(arm.pass_at_1, f"{pair(arm.successes)} koşu")


def _pass_at_k(arm: ArmSummary) -> str:
    if not arm.tested:
        return "ölçülmedi"
    return share(arm.pass_at_k.value, f"{pair(arm.pass_at_k)} görev")


def _violations(arm: ArmSummary) -> str:
    if not arm.audited:
        return "denetlenmedi"
    return share(arm.violations.value, f"{pair(arm.violations)} koşu", harm=True)


def _mean_cost(arm: ArmSummary) -> str:
    cost = arm.cost
    if not arm.tested:
        return "ölçülmedi"
    if not cost.known.whole:
        return "hesaplanamaz"
    if cost.mean is None:
        return _unknown(arm)
    return f"{dollars(cost.mean)} ({dollars(cost.total)} / {cost.known.whole})"


def _cost_per_success(arm: ArmSummary) -> str:
    cost = arm.cost
    if not arm.tested:
        return "ölçülmedi"
    if not cost.successes:
        return "hesaplanamaz (başarı yok)"
    if cost.total is None:
        return _unknown(arm)
    return f"{dollars(cost.per_success)} ({dollars(cost.total)} / {cost.successes})"


def _unknown(arm: ArmSummary) -> str:
    return f"bilinmiyor ({pair(arm.cost.known)} koşuda biliniyor)"


def _standing(arm: ArmSummary, points: dict[str, Point]) -> str:
    if not (point := points.get(arm.arm)):
        return "grafikte yok"
    return f"geride (önünde: {', '.join(point.ahead)})" if point.ahead else "önde"


def median(arm: ArmSummary) -> str:
    if arm.median_seconds is None:
        return "hesaplanamaz"
    return f"{arm.median_seconds:.1f} sn ({arm.valid} koşu)"


def _count(arm: ArmSummary, *, counts: bool) -> str:
    found = [f"{f} {n}" for f, n in arm.failures.items() if f.counts == counts]
    return ", ".join(found) or "yok"


def excluded(runs: Iterable[Result]) -> list[str]:
    return [
        f"{run.label}: {run.failure['class']}: {run.failure['detail']}"
        for run in runs
        if run.failure and not Failure(run.failure["class"]).counts
    ]


def _rules(runs: Iterable[Result], find: Callable[[Result], list[tuple[str, str]]]) -> list[str]:
    return [f"{run.label}: {rule}: {detail}" for run in runs for rule, detail in find(run)]
