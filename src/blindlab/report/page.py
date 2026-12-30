"""Paylaşılabilen HTML raporu. Sayıları terminalle aynı yerden alır, hesap yapmaz.

Betik, dış adres ve bağlantı içermez, tek dosyadır. Deney sahibi video eklediyse onları yanındaki
`kanit` klasöründen açar (`core/clips.py`). Sayfaya giren her metin `text` süzgecinden geçer.
Studio'nun "Sonuç ve Paylaş" ekranı aynı gövdeyi (`article`) gösterir.
"""

from __future__ import annotations

from collections.abc import Iterable
from html import escape
from pathlib import Path

from blindlab.core.clips import Clip
from blindlab.core.results import Results
from blindlab.core.storage import replace_text
from blindlab.report import content, sections, theme
from blindlab.report.html import Text
from blindlab.report.prices import Prices
from blindlab.report.privacy import Redactor
from blindlab.report.summary import summarize
from blindlab.report.text import clean

FILE = "report.html"


def save(folder: Path, name: str, results: Results, prices: Prices) -> Path:
    """Raporu kayıtların yanına yazar. Yazma yarıda kesilirse eski rapor bozulmaz."""
    return replace_text(folder / FILE, render(name, results, prices, folder.parent))


def render(name: str, results: Results, prices: Prices, root: Path) -> str:
    title = f"{text_filter(root)(name)}: deney raporu"
    return document(title, article(name, results, prices, root), results.clips)


def document(title: str, body: str, clips: Iterable[Clip] = ()) -> str:
    """Sayfanın iskeleti. `title` ve `body` süzgeçten geçmiş hazır HTML'dir."""
    return (
        '<!DOCTYPE html>\n<html lang="tr"><head><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{_policy(clips)}">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{title}</title><style>{theme.stylesheet()}</style></head>\n"
        '<body><main class="paper"><div class="masthead">'
        f'<span class="brand">{theme.brand()}</span>'
        f"{theme.SWITCH}</div>\n{body}\n"
        "</main></body></html>\n"
    )


def article(
    name: str,
    results: Results,
    prices: Prices,
    root: Path,
    attach: sections.Attach = lambda comparison: "",
) -> str:
    """Raporun gövdesi. `root`, deneyin klasörüdür, yolu metinlerden silinir."""
    text = text_filter(root)
    arms = summarize(results, prices)
    body = [
        f"<header><h1>{text(name)}</h1><p>{text(content.heading(results))}</p></header>",
        sections.compared(results, text),
        sections.warnings(arms, results, text),
        sections.cards(arms, results, text),
        sections.pareto_view(arms, text),
        sections.comparison_table(arms, results, text),
        sections.clips_view(results, text),
        sections.judge_view(results, prices, text, attach),
        sections.human_view(results, text),
        sections.jev_view(results, prices, text),
        sections.tasks(arms, results, text),
        sections.failures(arms, results, text),
        sections.notes(arms, results, text),
    ]
    return f'<article class="report">\n{"\n".join(part for part in body if part)}\n</article>'


def _policy(clips: Iterable[Clip]) -> str:
    """Sayfaya sızmış bir betik veya dış adres bu kural yüzünden çalışmaz.

    Yanındaki dosyaları açma izni yalnızca gereken türe, yalnızca video varken verilir.
    """
    clips = tuple(clips)
    rules = ["default-src 'none'", "style-src 'unsafe-inline'"]
    if clips:
        rules.append("media-src 'self'")
    if any(clip.poster for clip in clips):
        rules.append("img-src 'self'")
    return "; ".join(rules)


def text_filter(root: Path) -> Text:
    redact = Redactor(root, Path.home())
    return lambda value: escape(redact(clean(value)))
