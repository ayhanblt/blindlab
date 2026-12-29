"""V0 pilotunun sonucu görev görev: başarı, bant, süre ve maliyet. Sayılar rapordakiyle aynıdır."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace

from blindlab.core.results import Results
from blindlab.report.content import excluded, median, pass_at_1, total_cost
from blindlab.report.prices import Prices
from blindlab.report.summary import ArmSummary, Ratio, summarize
from blindlab.report.text import clean, pair


@dataclass(frozen=True)
class Band:
    name: str
    label: str
    meaning: str


CEILING = Band(
    "ceiling", "Tavan", "Görev kolay olabilir, asıl deneye geçmeden önce görevi kontrol et."
)
FLOOR = Band("floor", "Taban", "Görev aşırı zor veya test hatalı olabilir.")
MIDDLE = Band("middle", "Orta bant", "Kıyas için uygun.")


def band_of(successes: Ratio) -> Band | None:
    """Geçerli koşu yoksa bant da yoktur."""
    if not successes.whole:
        return None
    if successes.part == successes.whole:
        return CEILING
    return MIDDLE if successes.part else FLOOR


def rows(results: Results, prices: Prices) -> list[dict]:
    return [_row(task, results, prices) for task in results.tasks]


def _row(task: str, results: Results, prices: Prices) -> dict:
    runs = tuple(run for run in results.runs if run.task == task)
    [arm] = summarize(replace(results, tasks=(task,), runs=runs), prices)
    # Eksik veya dışarıda kalan koşu yapılınca bant değişebilir, tamamlanmadan söylenmez.
    complete = arm.valid == arm.planned
    band = band_of(arm.successes) if complete else None
    return {
        "task": task,
        "success": pass_at_1(arm),
        "band": band and asdict(band),
        "notes": [clean(note) for note in _notes(arm, excluded(runs))],
        "median": median(arm),
        "cost": total_cost(arm),
    }


def _notes(arm: ArmSummary, left_out: list[str]) -> list[str]:
    found = []
    if not arm.tested:
        found.append("Bu görevin başarı testi yok, bant hesaplanamaz.")
    if arm.waiting:
        found.append(f"{arm.waiting} koşu henüz yapılmadı.")
    if left_out:
        found.append(f"Dışarıda kalan koşu, devam edince yeniden denenir: {'; '.join(left_out)}")
    if arm.violations.part:
        found.append(f"Kural ihlali: {pair(arm.violations)} koşu.")
    return found
