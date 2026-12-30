"""Vitrindeki örnek rapor sayfası: iki sekme, betiksiz.

Bölümleri motorun rapor kodu yazar. Sekmeler, temsili uyarısı, ana sayfa bağlantısı ve paylaşım
etiketleri yalnızca bu örnekte vardır, kullanıcının kendi raporunda bulunmaz.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

import example_report as example
from blindlab.core.results import Results
from blindlab.report import content, human, judge, page, sections, theme
from blindlab.report.html import Text, mark, raw_row, row, section, table
from blindlab.report.marks import PASSED
from blindlab.report.summary import summarize

ADDRESS = "https://blindlab.dev/"
FILE = "ornek-rapor.html"
NOTICE = (
    '<p class="warning" role="note"><strong>Temsili örnek.</strong> Bu sayfa Blindlab\'in sonucu'
    " nasıl gösterdiğini anlatır. Videolar, sayılar ve kararlar elle hazırlandı, gerçek bir model"
    " sıralaması değildir.</p>"
)
TITLE = "Örnek rapor: Blindlab sonucu nasıl gösterir"
DESCRIPTION = (
    "İki çıktıyı videoda yan yana gör, kör hakemin kararını oku, başarı ile maliyeti tek grafikte"
    " kıyasla. Temsili örnek."
)
PICTURE = "Blindlab: modelleri ve yöntemleri tarafsızca kıyasla."
HOME = '<a class="home" href="./">← blindlab.dev</a>'
# Kısa özet tabloda kalan satırlar. Tam tablo gerçek raporda bulunur.
ROWS = (
    "Başarı (pass@1)",
    "Hakem: kazanma oranı",
    "Koşu başına ortalama maliyet",
    "Ortanca süre",
)
TABS = (
    '<fieldset class="tabs"><legend>Örnek görev</legend>'
    '<label><input type="radio" name="gorev" id="sekme-video" autocomplete="off" checked>'
    "Video kanıtlı görev</label>"
    '<label><input type="radio" name="gorev" id="sekme-kod" autocomplete="off">'
    "Kod görevi</label></fieldset>"
)
# Sekmeyi yalnızca stil açıp kapatır. Kâğıda iki sekme de basılır.
STYLE = """<style>
.home { margin-left: auto; color: var(--accent); font-weight: 500; text-underline-offset: 0.2em; }
.paper > .warning { margin-bottom: 1.5rem; }
.tabs { display: flex; gap: 0.25rem; min-width: 0; margin: 0 0 2rem; padding: 0; border: 0; border-bottom: 1px solid var(--line); }
.tabs legend { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.tabs label { position: relative; display: flex; align-items: center; min-height: 2.75rem; margin-bottom: -1px; padding: 0 1rem; border-bottom: 3px solid transparent; color: var(--soft); font-weight: 600; cursor: pointer; }
.tabs label:hover { color: var(--ink); }
.tabs label:has(:checked) { border-color: var(--accent); color: var(--accent); }
.tabs label:has(:focus-visible) { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 3px; }
.tabs input { position: absolute; inset: 0; margin: 0; opacity: 0; cursor: pointer; }
@media screen {
  .paper:has(#sekme-video:checked) #kod, .paper:has(#sekme-kod:checked) #video { display: none; }
}
.checks { margin-bottom: 1rem; }
.checks td { min-width: 6rem; }
.report > p { margin: 1.5rem 0 0; color: var(--soft); }
@media (max-width: 40rem) { .tabs label { flex: 1; justify-content: center; padding: 0 0.5rem; text-align: center; } }
@media print { .home, .tabs { display: none; } }
</style>"""  # noqa: E501


def render(site: Path) -> str:
    text = page.text_filter(site)
    video = example.video_results()
    panels = f"{_video(video, text)}\n{_code(example.code_results(), text)}"
    html = page.document(escape(TITLE), f"{NOTICE}\n{TABS}\n{panels}", video.clips)
    for place, new in (
        (f"<title>{escape(TITLE)}</title>", _head()),
        ("</head>", f"{STYLE}</head>"),
        (theme.SWITCH, HOME + theme.SWITCH),
    ):
        if html.count(place) != 1:
            raise SystemExit(f"Rapor şablonu değişmiş, örnek rapora eklenemedi: {place[:60]}")
        html = html.replace(place, new)
    return html


def _video(results: Results, text: Text) -> str:
    checks = [
        raw_row(text(test), [mark(PASSED, text(output)) for output in results.arms])
        for test in example.SEARCH_TESTS
    ]
    made = "; ".join(
        f"{output}: {arm} ({example.DESCRIPTIONS[arm].partition(':')[0]})"
        for output, arm in example.MADE_BY.items()
    )
    review = results.reviews[0]
    decision = _decision(review.arms, human.outcome(review), review.note, text)
    body = [
        _header(
            example.SEARCH, 'Aynı işin iki çıktısı. İkisinde de yanlışlıkla "bardka" yazılıyor.'
        ),
        section("Video kanıtı", sections.clips(results.clips, text), card=True),
        section(
            "Otomatik kontrol",
            f'<div class="checks">{table(["Kontrol", *results.arms], checks, text)}</div>'
            "<p>İki çıktı da kontrolleri geçti, bu yüzden hangisinin daha iyi olduğuna hakem"
            " baktı.</p>",
            card=True,
        ),
        section(
            "Kör AI hakemi",
            "<p>Kimin yaptığını, süreyi ve maliyeti görmeden seçti. Yerleri değiştirilip bir daha"
            f" soruldu, kararı değişmedi.</p>{_verdict(results, text)}",
        ),
        section(
            "İnsan hakemi",
            f"<p>Aynı iki videoyu, kimin yaptığını görmeden kıyasladı.</p>{decision}",
        ),
        section("Kararlardan sonra açıldı", f"<p>{text(made)}.</p>"),
    ]
    return _panel("video", body)


def _code(results: Results, text: Text) -> str:
    arms = summarize(results, {})
    found = dict(line for group in content.groups(arms, results) for line in group.rows)
    rows = [row(name, found[name], text) for name in ROWS]
    body = [
        _header(example.EXPORT, content.heading(results)),
        sections.compared(results, text),
        sections.cards(arms, results, text),
        sections.pareto_view(arms, text),
        section("Kısa özet", table(["", *results.arms], rows, text), card=True),
        section("Kör AI hakemi", _verdict(results, text)),
        "<p>Bu sekme kısaltıldı. Gerçek rapor bütün kıyasları, kalan kontrolleri ve sayılmayan"
        " denemeleri de nedenleriyle listeler.</p>",
    ]
    return _panel("kod", body)


def _header(title: str, line: str) -> str:
    return f"<header><h1>{escape(title)}</h1><p>{escape(line)}</p></header>"


def _panel(name: str, body: list[str]) -> str:
    return f'<article class="report" id="{name}">\n{"\n".join(body)}\n</article>'


def _verdict(results: Results, text: Text) -> str:
    """İlk kıyas, tek gerekçesiyle."""
    comparison = results.comparisons[0]
    reason = comparison.answers[0][1]
    return _decision(comparison.arms, judge.outcome(comparison)[0], reason, text)


def _decision(arms: tuple[str, str], status: str, why: str, text: Text) -> str:
    """Gerekçe tıklamadan da görünür."""
    card = sections.card(text(" - ".join(arms)), text(status), f"<p>{text(why)}</p>")
    return card.replace("<details ", "<details open ", 1)


def _head() -> str:
    """Örnek raporun başlığı ve paylaşım etiketleri. Ana sayfanınkiler `index.html` içindedir."""
    title, description = escape(TITLE), escape(DESCRIPTION)
    address = ADDRESS + FILE
    named = {
        "description": description,
        "twitter:card": "summary_large_image",
        "twitter:title": title,
        "twitter:description": description,
        "twitter:image": f"{ADDRESS}og-image.png",
    }
    shared = {
        "og:type": "article",
        "og:site_name": "Blindlab",
        "og:locale": "tr_TR",
        "og:url": address,
        "og:title": title,
        "og:description": description,
        "og:image": f"{ADDRESS}og-image.png",
        "og:image:width": "1200",
        "og:image:height": "630",
        "og:image:alt": PICTURE,
    }
    lines = [f"<title>{title}</title>", f'<link rel="canonical" href="{address}">']
    lines += [f'<meta name="{name}" content="{value}">' for name, value in named.items()]
    lines += [f'<meta property="{name}" content="{value}">' for name, value in shared.items()]
    return "\n".join(lines) + "\n"
