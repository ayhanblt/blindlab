"""Çalışan deneyin anlık görünümü: her koşunun durumu, toplamlar ve tek koşunun ayrıntısı."""

from __future__ import annotations

import math

from blindlab.core.failures import Failure
from blindlab.core.results import Result, Results
from blindlab.report import jev, judge
from blindlab.report.marks import MARKS, PASSED, mark_of
from blindlab.report.prices import Prices, run_cost
from blindlab.report.text import ESTIMATE, clean, dollars

Fact = tuple[str, str]  # adı, değeri


def states(results: Results) -> list[dict]:
    """Görev × kol × tekrar matrisi."""
    return [
        {"task": run.task, "arm": run.arm, "repeat": run.repeat, "state": mark_of(run)}
        for run in results.runs
    ]


def totals(results: Results, prices: Prices) -> list[Fact]:
    # Sağlayıcı hatasına (ör. kota) takılan koşu bitmedi, devam edilince baştan yapılır.
    done = [run for run in results.runs if run.done and mark_of(run) != Failure.PROVIDER]
    found = [("Biten koşu", f"{len(done)}/{len(results.runs)}")]
    if any(run.tests for run in results.runs):
        found.append(("Testi geçen", str(sum(mark_of(run) == PASSED for run in done))))
    seconds = math.fsum(run.record.get("agent_seconds", 0) for run in done)
    found.append(("Ajanların toplam süresi", f"{seconds:.1f} sn"))
    found.append((f"Biten koşuların maliyeti ({ESTIMATE})", _spent(done, prices)))
    if results.judge:
        found.append(("Hakem maliyeti", judge.cost(results.comparisons, prices)))
    if results.jev:
        found.append(("Jev maliyeti", jev.cost(results.audits, prices)))
    return found


def facts(run: Result, prices: Prices) -> list[Fact]:
    """Seçili koşunun özeti."""
    mark = MARKS[mark_of(run)]
    found = [("Durum", f"{mark.label}. {mark.meaning}")]
    if not (record := run.record):
        return found
    if run.failure:
        found.append(("Neden", clean(run.failure["detail"])))
    found += [("İhlal", clean(f"{rule}: {detail}")) for rule, detail in run.violations]
    if "agent_seconds" in record:
        found.append(("Süre", f"{record['agent_seconds']:.1f} sn"))
    if tokens := record.get("tokens"):
        found.append(("Token", f"{tokens['input']} girdi, {tokens['output']} çıktı"))
    cost = run_cost(record, prices)
    found.append(("Maliyet", "bilinmiyor" if cost is None else f"{dollars(cost)} ({ESTIMATE})"))
    if models := record.get("models") or [record["requested_model"]]:
        found.append(("Model", ", ".join(model for model in models if model) or "bilinmiyor"))
    found.append(("Ajan", f"{record['agent']['name']} ({clean(record['agent']['version'])})"))
    if changes := record.get("changes"):
        names = [name for group in changes.values() for name in group]
        found.append(("Değişen dosyalar", clean(", ".join(names)) or "yok"))
    return found


def _spent(done: list[Result], prices: Prices) -> str:
    """Bilinmeyen maliyet sıfır sayılmaz, bilinenlerin toplamı alt sınır olarak yazılır."""
    costs = [run_cost(run.record, prices) for run in done]
    known = [cost for cost in costs if cost is not None]
    if not costs:
        return "henüz yok"
    if not known:
        return "bilinmiyor"
    total = dollars(math.fsum(known))
    if len(known) == len(costs):
        return total
    return f"en az {total} ({len(known)}/{len(costs)} koşuda biliniyor)"
