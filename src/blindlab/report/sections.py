"""Raporun bölümleri. Sayıları yanındaki modüller verir, burada hesap yapılmaz."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from html import escape

from blindlab.core.clips import Clip
from blindlab.core.comparisons import Comparison
from blindlab.core.failures import Failure
from blindlab.core.results import Results
from blindlab.report import chart, content, headline, human, jev, judge
from blindlab.report.html import (
    Text,
    cell,
    details,
    items,
    legend,
    mark,
    raw_row,
    row,
    section,
    table,
    titled,
)
from blindlab.report.marks import MARKS, mark_of
from blindlab.report.pareto import pareto
from blindlab.report.prices import Prices
from blindlab.report.summary import ArmSummary
from blindlab.report.text import pair

_FAILURES = (Failure.TASK, Failure.TIMEOUT, Failure.TOOL, Failure.PROVIDER, Failure.INFRA)

# Kıyas kartının altına eklenecek hazır HTML. Paylaşılan raporda boştur.
Attach = Callable[[Comparison], str]


def compared(results: Results, text: Text) -> str:
    shown = "".join(
        f"<div><dt>{text(arm)}</dt><dd>{text(about)}</dd></div>"
        for arm, about in content.compared(results)
    )
    if not shown:
        return ""
    return f'<section class="compared"><h2>Ne kıyaslandı?</h2><dl>{shown}</dl></section>'


def warnings(arms: list[ArmSummary], results: Results, text: Text) -> str:
    found = judge.bias(results.judge) if results.judge else []
    if waiting := sum(arm.waiting for arm in arms):
        found.insert(0, f"Deney tamamlanmadı: {waiting} koşu henüz yapılmadı. Sayılar değişebilir.")
    return "".join(f'<p class="warning" role="note">{text(line)}</p>' for line in found)


def cards(arms: list[ArmSummary], results: Results, text: Text) -> str:
    shown = "".join(
        f'<div class="card"><h2>{text(card.title)}</h2>'
        f'<p class="holder">{text(card.holder)}</p>'
        + (f'<p class="figure">{text(card.figure)}</p>' if card.figure else "")
        + (f'<p class="aside">{text(card.aside)}</p>' if card.aside else "")
        + "</div>"
        for card in headline.cards(arms, results)
    )
    return f'<section class="headline" aria-label="Özet">{shown}</section>' if shown else ""


def comparison_table(arms: list[ArmSummary], results: Results, text: Text) -> str:
    rows, width = [], len(arms) + 1
    for group in content.groups(arms, results):
        title = f'<th colspan="{width}" scope="colgroup">{text(group.title)}</th>'
        rows.append(f'<tr class="group">{title}</tr>')
        rows += [row(name, cells, text) for name, cells in group.rows]
    return section("Karşılaştırma", table(["", *(arm.arm for arm in arms)], rows, text), card=True)


def pareto_view(arms: list[ArmSummary], text: Text) -> str:
    if len(arms) < 2:
        return ""
    points = pareto(arms)
    if points:
        body = (
            f'<div class="scroll">{chart.draw(list(points.values()), text)}</div>'
            '<ul class="legend"><li><span class="key ahead"></span>Önde</li>'
            '<li><span class="key behind"></span>Geride</li>'
            '<li><span class="key front"></span>Öndekilerin sınırı</li></ul>'
            '<p class="explain">Geride: başka bir kol iki eksende de en az onun kadar iyi,'
            " birinde daha iyi.</p>"
        )
        behind = [point for point in points.values() if point.ahead]
        body += items(text(f"{p.arm} geride, önünde: {', '.join(p.ahead)}") for p in behind)
    else:
        body = (
            "<p>Grafiğe girebilen kol yok. Grafik, bir kolun bütün geçerli koşularının maliyeti"
            " ve başarısı bilinince çizilir.</p>"
        )
    if absent := [arm for arm in arms if arm.arm not in points]:
        rows = [row(a.arm, [content.pass_at_1(a), content.total_cost(a)], text) for a in absent]
        body += "<h3>Maliyeti veya başarısı bilinmediği için grafiğe girmeyen kollar</h3>"
        body += table(["Kol", "Başarı (pass@1)", "Toplam maliyet"], rows, text)
    return section("Başarı ve maliyet (Pareto)", body, card=True)


def clips_view(results: Results, text: Text) -> str:
    body = ""
    for task in results.tasks:
        if found := [clip for clip in results.clips if clip.task == task]:
            body += f"<h3>{text(task)}</h3>{clips(found, text)}"
    return section("Video kanıtı", body, card=True)


def clips(found: Iterable[Clip], text: Text) -> str:
    """Yan yana videolar. Adresler motorun kurduğu yollardır, metin süzgecinden geçmez."""

    def shown(clip: Clip) -> str:
        poster = f' poster="{escape(clip.poster)}"' if clip.poster else ""
        note = f"<p>{text(clip.note)}</p>" if clip.note else ""
        return (
            f"<figure><figcaption>{text(clip.arm)}</figcaption>"
            f'<video controls playsinline preload="metadata"{poster} src="{escape(clip.video)}"'
            f' aria-label="{text(f"{clip.task}: {clip.arm}")}"></video>{note}</figure>'
        )

    return f'<div class="clips">{"".join(map(shown, found))}</div>'


def judge_view(results: Results, prices: Prices, text: Text, attach: Attach) -> str:
    if not results.judge:
        return ""

    def verdicts(title: str, comparisons: list[Comparison]) -> str:
        cards = "".join(_verdict(comparison, text, attach) for comparison in comparisons)
        return f"<h3>{title} ({len(comparisons)})</h3>{cards}" if cards else ""

    body = [
        items(map(text, judge.overview(results, prices)), "facts"),
        details("Çift çift", list(map(text, judge.pairs(results)))),
        verdicts("Gerekçeler", [c for c in results.comparisons if c.answers and not c.problems]),
        verdicts("Hakem karar veremedi", judge.undecided(results)),
        details("Hakem görmedi", list(map(text, judge.unseen(results)))),
    ]
    return section("Kör AI hakemi", "".join(body))


def _verdict(comparison: Comparison, text: Text, attach: Attach) -> str:
    status, reasons = judge.outcome(comparison)
    lines = "".join(f"<p>{text(reason)}</p>" for reason in reasons)
    return card(text(comparison.label), text(status), lines + attach(comparison))


def card(label: str, status: str, body: str) -> str:
    return (
        f'<details class="verdict"><summary>{label}<strong>{status}</strong></summary>'
        f'<div class="body">{body}</div></details>'
    )


def human_view(results: Results, text: Text) -> str:
    if not human.shown(results):
        return ""
    found = human.decisions(results)
    cards = (
        card(
            text(review.label),
            text(human.outcome(review)),
            f"<p>{text(review.note or 'Not yazılmadı.')}</p>",
        )
        for review in found
    )
    body = [
        items(map(text, human.overview(results)), "facts"),
        details("Çift çift", list(map(text, human.pairs(results)))),
        f"<h3>Kararlar ({len(found)})</h3>{''.join(cards)}",
    ]
    return section("İnsan hakemi", "".join(body))


def jev_view(results: Results, prices: Prices, text: Text) -> str:
    if not results.jev:
        return ""
    rows = [row(title, cells, text) for title, cells in jev.item_rows(results)]
    lists = [
        ("Sağlanmayan maddeler", jev.missed(results)),
        ("Jev karar veremedi", jev.undecided(results)),
        ("Jev görmedi", jev.unseen(results)),
    ]
    body = [
        items(map(text, jev.overview(results, prices)), "facts"),
        f"<h3>Madde madde</h3>{table(['Madde', *results.arms], rows, text)}",
        *(details(title, list(map(text, lines))) for title, lines in lists),
    ]
    return section("Jev kontrol listesi", "".join(body), card=True)


def failures(arms: list[ArmSummary], results: Results, text: Text) -> str:
    rows = []
    for failure in _FAILURES:
        place = "Başarısız sayılır" if failure.counts else "Dışarıda kalır"
        counts = [str(arm.failures.get(failure, 0)) for arm in arms]
        title = f'<span class="class">{mark(failure)}<span>'
        title += f"{titled(f'{failure} ({MARKS[failure].meaning})', text)}</span></span>"
        rows.append(raw_row(title, (cell(value, text) for value in (place, *counts))))
    body = table(["Sınıf", "Hesaba etkisi", *(arm.arm for arm in arms)], rows, text)
    lists = (details(title, list(map(text, lines))) for title, lines in content.run_lists(results))
    return section("Hatalar ve dışarıda kalanlar", body + "".join(lists), card=True)


def tasks(arms: list[ArmSummary], results: Results, text: Text) -> str:
    """Her görevde kolun bütün tekrarları yan yana."""

    def shown(task: str, arm: ArmSummary) -> str:
        count = pair(arm.tasks[task]) if task in arm.tasks else "test yok"
        runs = [run for run in results.runs if (run.task, run.arm) == (task, arm.arm)]
        marks = "".join(mark(mark_of(run), text(f"{run.repeat}. tekrar")) for run in runs)
        return f'<span class="counted">{count}</span><span class="marks">{marks}</span>'

    rows = [raw_row(text(task), [shown(task, arm) for arm in arms]) for task in results.tasks]
    used = {mark_of(run) for run in results.runs}
    body = table(["Görev", *(arm.arm for arm in arms)], rows, text)
    body += legend(name for name in MARKS if name in used)
    return section("Görev görev: başarılı/geçerli", body, card=True)


def notes(arms: list[ArmSummary], results: Results, text: Text) -> str:
    return section("Notlar", items(map(text, content.notes(arms, results))))
