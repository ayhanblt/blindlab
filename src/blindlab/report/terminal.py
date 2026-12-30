"""Raporu terminalde kolları yan yana gösteren tabloya çevirir. Hesap yapmaz."""

from __future__ import annotations

from blindlab.core.results import Result, Results
from blindlab.report import content, human, jev, judge
from blindlab.report.prices import Prices, run_cost
from blindlab.report.summary import ArmSummary, summarize
from blindlab.report.text import ESTIMATE, clean, details, dollars


def render(name: str, results: Results, prices: Prices) -> str:
    arms = summarize(results, prices)
    parts = [
        f"{name}: {content.heading(results)}",
        _compared(results),
        _table(arms, results),
        *(details(title, lines) for title, lines in content.run_lists(results)),
        _judge(results, prices),
        _human(results),
        _jev(results, prices),
        "\n".join(content.notes(arms, results)),
    ]
    return "\n\n".join(part for part in parts if part)


def describe_run(result: Result, prices: Prices) -> str:
    """Koşu biter bitmez yazılan tek satır."""
    if failure := result.failure:
        status = f"{failure['class']}: {clean(failure['detail'])}"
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
    price = "maliyet bilinmiyor" if cost is None else f"{dollars(cost)} ({ESTIMATE})"
    return f"{status}, {seconds}, {count}, {price}"


def _compared(results: Results) -> str:
    lines = [f"  {arm}: {clean(about)}" for arm, about in content.compared(results)]
    return "\n".join(["Ne kıyaslandı?", *lines]) if lines else ""


def _table(arms: list[ArmSummary], results: Results) -> str:
    empty = [""] * len(arms)
    cells = [["", *(arm.arm for arm in arms)]]
    cells += [[title, *row] for group in content.groups(arms, results) for title, row in group.rows]
    tasks = content.task_rows(arms)
    if tasks.rows:
        cells += [["", *empty], [tasks.title, *empty]]
        cells += [[f"  {task}", *row] for task, row in tasks.rows]
    widths = [max(map(len, column)) for column in zip(*cells, strict=True)]
    lines = ("  ".join(text.ljust(w) for text, w in zip(row, widths, strict=True)) for row in cells)
    return "\n".join(line.rstrip() for line in lines)


def _judge(results: Results, prices: Prices) -> str:
    if not results.judge:
        return ""
    first, *rest = judge.overview(results, prices)
    head = [first, *(f"  {line}" for line in rest), *judge.bias(results.judge)]
    lists = [
        ("Hakem, çift çift", judge.pairs(results)),
        ("Hakem gerekçeleri", [judge.describe(c) for c in results.comparisons if c.answers]),
        ("Hakem karar veremedi", [judge.describe(c) for c in judge.undecided(results)]),
        ("Hakem görmedi", judge.unseen(results)),
    ]
    return _block(head, lists)


def _human(results: Results) -> str:
    if not human.shown(results):
        return ""
    first, *rest = human.overview(results)
    lists = [
        ("İnsan hakemi, çift çift", human.pairs(results)),
        ("İnsan hakeminin kararları", list(map(human.describe, human.decisions(results)))),
    ]
    return _block([first, *(f"  {line}" for line in rest)], lists)


def _jev(results: Results, prices: Prices) -> str:
    if not results.jev:
        return ""
    first, *rest = jev.overview(results, prices)
    items = [
        f"{title}: " + ", ".join(f"{a} {c}" for a, c in zip(results.arms, cells, strict=True))
        for title, cells in jev.item_rows(results)
    ]
    lists = [
        ("Jev, madde madde", items),
        ("Jev'e göre sağlanmayan maddeler", jev.missed(results)),
        ("Jev karar veremedi", jev.undecided(results)),
        ("Jev görmedi", jev.unseen(results)),
    ]
    return _block([first, *(f"  {line}" for line in rest)], lists)


def _block(head: list[str], lists: list[tuple[str, list[str]]]) -> str:
    parts = ["\n".join(head), *(details(title, lines) for title, lines in lists)]
    return "\n\n".join(part for part in parts if part)
