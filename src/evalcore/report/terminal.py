"""Sayıları terminalde kolları yan yana gösteren tabloya çevirir. Hesap yapmaz."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from fractions import Fraction

from evalcore.core.failures import Failure
from evalcore.core.results import Result, Results
from evalcore.report.prices import Prices, run_cost
from evalcore.report.summary import ArmSummary, Ratio, summarize

_ESTIMATE = "API karşılığı tahmin"


def render(name: str, results: Results, prices: Prices) -> str:
    arms = summarize(results, prices)
    k = results.repeats
    parts = [
        f"{name}: {len(results.tasks)} görev × {len(arms)} kol × {k} tekrar",
        _table(arms, k),
        _details("Dışarıda kalan koşular", _excluded(results.runs)),
        _details("İhlaller", _rules(results.runs, lambda run: run.violations)),
        _details("Denetlenemeyen kurallar", _rules(results.runs, lambda run: run.unchecked)),
        _notes(arms, results),
    ]
    return "\n\n".join(part for part in parts if part)


def describe_run(result: Result, prices: Prices) -> str:
    """Koşu biter bitmez yazılan tek satır."""
    if failure := result.failure:
        status = f"{failure['class']}: {_clean(failure['detail'])}"
    elif result.passed:
        status = "geçti"
    else:
        status = "bitti, başarı testi yok" if not result.tests else "test edilmedi"
    if not result.failure:
        status += f", {sum(map(len, result.record['changes'].values()))} dosya değişti"
    if result.violations:
        status += f", ihlal: {', '.join(rule for rule, _ in result.violations)}"
    record = result.record
    seconds = f"{record['agent_seconds']:.1f} sn" if "agent_seconds" in record else "süre yok"
    tokens, cost = record.get("tokens"), run_cost(record, prices)
    count = f"{tokens['input'] + tokens['output']} token" if tokens else "token bilinmiyor"
    price = "maliyet bilinmiyor" if cost is None else f"{_dollars(cost)} ({_ESTIMATE})"
    return f"{status}, {seconds}, {count}, {price}"


def _table(arms: list[ArmSummary], k: int) -> str:
    rows: list[tuple[str, Callable[[ArmSummary], str]]] = [
        ("", lambda arm: arm.arm),
        ("Başarı (pass@1)", _pass_at_1),
    ]
    if k > 1:
        rows.append((f"Tutarlılık (pass^{k})", _pass_at_k))
    rows += [
        ("Kural ve güvenlik ihlali", _violations),
        ("Başarı başına maliyet", _cost),
        ("Ortanca süre", _median),
        ("Geçerli koşu", lambda arm: f"{arm.valid}/{arm.planned}"),
        ("Başarısız", lambda arm: _count(arm, counts=True)),
        ("Dışarıda kalan", lambda arm: _count(arm, counts=False)),
    ]
    if any(arm.waiting for arm in arms):
        rows.append(("Henüz yapılmadı", lambda arm: str(arm.waiting)))
    if tasks := arms[0].tasks:
        rows += [("", lambda arm: ""), ("Görev: başarılı/geçerli", lambda arm: "")]
        rows += [(f"  {task}", lambda arm, task=task: _pair(arm.tasks[task])) for task in tasks]
    cells = [[title, *map(cell, arms)] for title, cell in rows]
    widths = [max(map(len, column)) for column in zip(*cells, strict=True)]
    lines = ("  ".join(text.ljust(w) for text, w in zip(row, widths, strict=True)) for row in cells)
    return "\n".join(line.rstrip() for line in lines)


def _pass_at_1(arm: ArmSummary) -> str:
    if not arm.tested:
        return "ölçülmedi"
    return _share(arm.pass_at_1, f"{_pair(arm.successes)} koşu")


def _pass_at_k(arm: ArmSummary) -> str:
    if not arm.tested:
        return "ölçülmedi"
    return _share(arm.pass_at_k.value, f"{_pair(arm.pass_at_k)} görev")


def _violations(arm: ArmSummary) -> str:
    if not arm.audited:
        return "denetlenmedi"
    return _share(arm.violations.value, f"{_pair(arm.violations)} koşu")


def _cost(arm: ArmSummary) -> str:
    known, successes = arm.cost.known, arm.successes.part
    if not arm.tested:
        return "ölçülmedi"
    if not successes:
        return "hesaplanamaz (başarı yok)"
    if arm.cost.total is None:
        return f"bilinmiyor ({_pair(known)} koşuda biliniyor)"
    return f"{_dollars(arm.cost.per_success)} ({_dollars(arm.cost.total)} / {successes})"


def _median(arm: ArmSummary) -> str:
    if arm.median_seconds is None:
        return "hesaplanamaz"
    return f"{arm.median_seconds:.1f} sn ({arm.valid} koşu)"


def _count(arm: ArmSummary, *, counts: bool) -> str:
    found = [f"{f} {n}" for f, n in arm.failures.items() if f.counts == counts]
    return ", ".join(found) or "yok"


def _excluded(runs: Iterable[Result]) -> list[str]:
    return [
        f"{run.label}: {run.failure['class']}: {run.failure['detail']}"
        for run in runs
        if run.failure and not Failure(run.failure["class"]).counts
    ]


def _rules(runs: Iterable[Result], find: Callable[[Result], list[tuple[str, str]]]) -> list[str]:
    # Hiç denetlenmemiş koşu burada tek tek sayılmaz, tablonun paydası onu gösterir.
    checked = (run for run in runs if run.verdicts is not None)
    return [f"{run.label}: {rule}: {detail}" for run in checked for rule, detail in find(run)]


def _details(title: str, lines: list[str]) -> str:
    return "\n".join([f"{title}:", *(f"  {_clean(line)}" for line in lines)]) if lines else ""


def _clean(text: str) -> str:
    """Açıklamayı ajan etkileyebilir: tek satıra iner, terminali değiştiren karakterler atılır."""
    return "".join(c for c in " ".join(text.split()) if c.isprintable())


def _notes(arms: list[ArmSummary], results: Results) -> str:
    notes = []
    if len(arms[0].tasks) > 1:
        notes.append("pass@1, görevlerin başarı oranlarının ortalamasıdır.")
    if any(arm.cost.known.part for arm in arms):
        notes.append(f"Maliyet: {_ESTIMATE}. Ajan bildirmediyse fiyat listesinden hesaplanır.")
    if untested := [task for task in results.tasks if task not in arms[0].tasks]:
        notes.append(f"Başarı testi olmayan görev: {', '.join(untested)}.")
    return "\n".join(notes)


def _share(value: Fraction | None, counts: str) -> str:
    return "hesaplanamaz" if value is None else f"%{float(value * 100):.1f} ({counts})"


def _pair(ratio: Ratio) -> str:
    return f"{ratio.part}/{ratio.whole}"


def _dollars(value: float) -> str:
    return f"${value:.4f}"
