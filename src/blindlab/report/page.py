"""Paylaşılabilen tek dosyalık HTML raporu. Sayıları terminalle aynı yerden alır, hesap yapmaz.

Betik, dış dosya ve bağlantı içermez. Sayfaya giren her metin `text` süzgecinden geçer.
Studio'nun "Sonuç ve Paylaş" ekranı aynı gövdeyi (`article`) gösterir.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

from blindlab.core.results import Results
from blindlab.core.storage import replace_text
from blindlab.report import content, sections, theme
from blindlab.report.html import Text
from blindlab.report.prices import Prices
from blindlab.report.privacy import Redactor
from blindlab.report.summary import summarize
from blindlab.report.text import clean

FILE = "report.html"
# Tarayıcı, sayfaya sızmış bir betiği veya dış adresi bu kural yüzünden çalıştırmaz.
_POLICY = "default-src 'none'; style-src 'unsafe-inline'"


def save(folder: Path, name: str, results: Results, prices: Prices) -> Path:
    """Raporu kayıtların yanına yazar. Yazma yarıda kesilirse eski rapor bozulmaz."""
    return replace_text(folder / FILE, render(name, results, prices, folder.parent))


def render(name: str, results: Results, prices: Prices, root: Path) -> str:
    title = _filter(root)(name)
    return (
        '<!DOCTYPE html>\n<html lang="tr"><head><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{_POLICY}">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{title}: deney raporu</title><style>{theme.stylesheet()}</style></head>\n"
        '<body><main class="paper"><div class="masthead">'
        f'<span class="brand">{theme.brand()}</span>'
        f"{theme.SWITCH}</div>\n{article(name, results, prices, root)}\n"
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
    text = _filter(root)
    arms = summarize(results, prices)
    body = [
        f"<header><h1>{text(name)}</h1><p>{text(content.heading(results))}</p></header>",
        sections.warnings(arms, results, text),
        sections.cards(arms, results, text),
        sections.pareto_view(arms, text),
        sections.comparison_table(arms, results, text),
        sections.judge_view(results, prices, text, attach),
        sections.human_view(results, text),
        sections.jev_view(results, prices, text),
        sections.tasks(arms, results, text),
        sections.failures(arms, results, text),
        sections.notes(arms, results, text),
    ]
    return f'<article class="report">\n{"\n".join(part for part in body if part)}\n</article>'


def _filter(root: Path) -> Text:
    redact = Redactor(root, Path.home())
    return lambda value: escape(redact(clean(value)))
