"""Paylaşılabilen tek dosyalık HTML raporu. Sayıları terminalle aynı yerden alır, hesap yapmaz.

Betik, dış dosya ve bağlantı içermez. Sayfaya giren her metin `text` süzgecinden geçer.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from html import escape
from pathlib import Path

from evalcore.core.comparisons import Comparison
from evalcore.core.failures import Failure
from evalcore.core.results import Results
from evalcore.report import chart, content, judge
from evalcore.report.pareto import pareto
from evalcore.report.prices import Prices
from evalcore.report.privacy import Redactor
from evalcore.report.summary import ArmSummary, summarize
from evalcore.report.text import clean

FILE = "report.html"
_STYLE = Path(__file__).with_name("page.css")
# Tarayıcı, sayfaya sızmış bir betiği veya dış adresi bu kural yüzünden çalıştırmaz.
_POLICY = "default-src 'none'; style-src 'unsafe-inline'"
_MEANINGS = {
    Failure.TASK: "Ajan işi bitirdi ama test geçmedi",
    Failure.TIMEOUT: "Süre sınırı aşıldı",
    Failure.TOOL: "Kolun ajan programı, hook'u veya aracı bozuldu",
    Failure.PROVIDER: "Kota, hız sınırı, sunucu hatası veya giriş sorunu",
    Failure.INFRA: "Docker, disk veya motorun kendi hatası",
}


def save(folder: Path, name: str, results: Results, prices: Prices) -> Path:
    """Raporu kayıtların yanına yazar. Yazma yarıda kesilirse eski rapor bozulmaz."""
    path = folder / FILE
    partial = path.with_name(f"{FILE}.partial")
    partial.write_text(render(name, results, prices, folder.parent), encoding="utf-8")
    return partial.replace(path)


def render(name: str, results: Results, prices: Prices, root: Path) -> str:
    redact = Redactor(root, Path.home())

    def text(value: str) -> str:
        return escape(redact(clean(value)))

    arms = summarize(results, prices)
    body = [
        f"<header><h1>{text(name)}</h1><p>{text(content.heading(results))}</p></header>",
        _warnings(arms, results, text),
        _summary(arms, results, text),
        _pareto(arms, text) if len(arms) > 1 else "",
        _judge(results, prices, text) if results.judge else "",
        _failures(arms, results, text),
        _tasks(arms, text),
        _section("Notlar", _items(map(text, content.notes(arms, results)))),
    ]
    return (
        '<!DOCTYPE html>\n<html lang="tr"><head><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{_POLICY}">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{text(name)}: deney raporu</title>"
        f"<style>{_STYLE.read_text(encoding='utf-8')}</style></head>\n"
        f"<body><main>\n{'\n'.join(part for part in body if part)}\n</main></body></html>\n"
    )


Text = Callable[[str], str]


def _warnings(arms: list[ArmSummary], results: Results, text: Text) -> str:
    found = judge.bias(results.judge) if results.judge else []
    if waiting := sum(arm.waiting for arm in arms):
        found.insert(0, f"Deney tamamlanmadı: {waiting} koşu henüz yapılmadı. Sayılar değişebilir.")
    return "".join(f'<p class="warning" role="note">{text(line)}</p>' for line in found)


def _summary(arms: list[ArmSummary], results: Results, text: Text) -> str:
    rows, width = [], len(arms) + 1
    for group in content.groups(arms, results):
        rows.append(f'<tr class="group"><th colspan="{width}">{text(group.title)}</th></tr>')
        rows += [_row(title, cells, text) for title, cells in group.rows]
    return _section("Sonuç", _table(["", *(arm.arm for arm in arms)], rows, text))


def _pareto(arms: list[ArmSummary], text: Text) -> str:
    points = pareto(arms)
    parts = []
    if points:
        legend = (
            '<p class="legend"><span class="key ahead"></span>Önde'
            '<span class="key behind"></span>Geride'
            '<span class="key front"></span>Öndekilerin sınırı</p>'
        )
        parts.append(f'<div class="scroll">{chart.draw(list(points.values()), text)}</div>{legend}')
        parts.append(
            "<p>Geride: başka bir kol iki eksende de en az onun kadar iyi, birinde daha iyi.</p>"
        )
        behind = [p for p in points.values() if p.ahead]
        parts.append(_items(text(f"{p.arm} geride, önünde: {', '.join(p.ahead)}") for p in behind))
    else:
        parts.append("<p>Grafiğe girebilen kol yok.</p>")
    if absent := [arm for arm in arms if arm.arm not in points]:
        lines = (text(f"{arm.arm}: toplam maliyet {content.total_cost(arm)}") for arm in absent)
        parts.append("<h3>Maliyeti veya başarısı bilinmediği için grafiğe girmeyen kollar</h3>")
        parts.append(_items(lines))
    return _section("Pareto görünümü", "".join(parts))


def _judge(results: Results, prices: Prices, text: Text) -> str:
    answered = [c for c in results.comparisons if c.answers and not c.problems]
    parts = [
        _items(map(text, judge.overview(results, prices))),
        _details("Çift çift", list(map(text, judge.pairs(results)))),
        _details("Gerekçeler", [_verdict(c, text) for c in answered]),
        _details("Hakem karar veremedi", [_verdict(c, text) for c in judge.undecided(results)]),
        _details("Hakem görmedi", list(map(text, judge.unseen(results)))),
    ]
    return _section("Kör AI hakemi", "".join(parts))


def _verdict(comparison: Comparison, text: Text) -> str:
    status, reasons = judge.outcome(comparison)
    lines = "".join(f"<p>{text(reason)}</p>" for reason in reasons)
    return f"{text(comparison.label)}: <strong>{text(status)}</strong>{lines}"


def _failures(arms: list[ArmSummary], results: Results, text: Text) -> str:
    rows = []
    for failure, meaning in _MEANINGS.items():
        place = "Başarısız sayılır" if failure.counts else "Dışarıda kalır"
        counts = [str(arm.failures.get(failure, 0)) for arm in arms]
        rows.append(_row(f"{failure} ({meaning})", [place, *counts], text))
    table = _table(["Sınıf", "Hesaba etkisi", *(arm.arm for arm in arms)], rows, text)
    lists = (_details(title, list(map(text, lines))) for title, lines in content.run_lists(results))
    return _section("Hatalar ve dışarıda kalanlar", table + "".join(lists))


def _tasks(arms: list[ArmSummary], text: Text) -> str:
    group = content.task_rows(arms)
    if not group.rows:
        return ""
    rows = [_row(task, cells, text) for task, cells in group.rows]
    return _section(group.title, _table(["Görev", *(arm.arm for arm in arms)], rows, text))


def _row(title: str, cells: list[str], text: Text) -> str:
    shown = "".join(f"<td>{_cell(cell, text)}</td>" for cell in cells)
    return f'<tr><th scope="row">{_cell(title, text)}</th>{shown}</tr>'


def _cell(value: str, text: Text) -> str:
    """ "değer (dayanağı)" biçimindeki hücrenin dayanağını ikinci satıra koyar."""
    main, found, basis = value.partition(" (")
    return f"{text(main)} <small>({text(basis)}</small>" if found else text(main)


def _table(head: list[str], rows: Iterable[str], text: Text) -> str:
    titles = "".join(f'<th scope="col">{text(title)}</th>' for title in head)
    return (
        f'<div class="scroll"><table><thead><tr>{titles}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _section(title: str, body: str) -> str:
    return f"<section><h2>{title}</h2>{body}</section>" if body else ""


def _items(items: Iterable[str]) -> str:
    shown = "".join(f"<li>{item}</li>" for item in items)
    return f"<ul>{shown}</ul>" if shown else ""


def _details(title: str, items: list[str]) -> str:
    if not items:
        return ""
    return f"<details open><summary>{title} ({len(items)})</summary>{_items(items)}</details>"
