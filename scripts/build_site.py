"""Vitrini `dist/site` içine derler. Renk, logo ve tema düğmesi motorun kendi dosyalarından gelir.

`--report`, örnek raporu `example_report.py` içindeki temsili kayıtlardan yeniden yazar.
"""

from __future__ import annotations

import argparse
import shutil
from html import escape
from pathlib import Path

import example_report as example
from blindlab.report import page, theme

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
REPORT = SITE / "ornek-rapor.html"
THEME_SCRIPT = ROOT / "src/blindlab/studio/static/js/theme.js"
ADDRESS = "https://blindlab.dev/"
NOTICE = (
    '<p class="warning" role="note">Bu sayfa Blindlab\'in rapor bölümlerini göstermek için'
    " hazırlanmış temsili bir örnektir; gerçek bir model sıralaması değildir.</p>"
)
TITLE = "Örnek rapor: Blindlab sonucu nasıl gösterir"
DESCRIPTION = (
    "Başarı, kör hakem kararları, maliyet ve süre tek sayfada."
    " Blindlab raporunun bütün bölümlerini gösteren temsili örnek."
)
# Yalnızca vitrindeki örnekte bulunur, kullanıcının kendi raporu bağlantı içermez.
HOME = '<a class="home" href="./">← blindlab.dev</a>'
STYLE = (
    "<style>.home { margin-left: auto; color: var(--accent); font-weight: 500;"
    " text-underline-offset: 0.2em; } .paper > .warning { margin-bottom: 2rem; }"
    " @media print { .home { display: none; } }</style>"
)


def build(target: Path) -> Path:
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    home = (SITE / "index.html").read_text(encoding="utf-8")
    home = home.replace("<!-- brand -->", theme.brand()).replace("<!-- theme -->", theme.SWITCH)
    (target / "index.html").write_text(home, encoding="utf-8")
    (target / "theme.css").write_text(theme.stylesheet(), encoding="utf-8")
    own = (SITE / name for name in ("site.css", "site.js", "og-image.png", "CNAME"))
    for file in (theme.LOGO, THEME_SCRIPT, REPORT, *own):
        shutil.copy(file, target / file.name)
    return target


def example_report() -> str:
    """Motorun yazdığı rapor. Uyarı, ana sayfa bağlantısı ve paylaşım etiketleri burada eklenir."""
    html = page.render(example.NAME, example.results(), {}, SITE)
    own_title = f"<title>{example.NAME}: deney raporu</title>"
    for place, new in (
        (own_title, _head()),
        ("</head>", f"{STYLE}</head>"),
        (theme.SWITCH, HOME + theme.SWITCH),
        ('<article class="report">', f'{NOTICE}\n<article class="report">'),
    ):
        if html.count(place) != 1:
            raise SystemExit(f"Rapor şablonu değişmiş, örnek rapora eklenemedi: {place[:60]}")
        html = html.replace(place, new)
    # Hakemin gerekçesi tıklamadan da görünsün diye ilk kıyas açık gelir.
    return html.replace('<details class="verdict">', '<details class="verdict" open>', 1)


def _head() -> str:
    """Örnek raporun başlığı ve paylaşım etiketleri. Ana sayfanınkiler `index.html` içindedir."""
    title, description = escape(TITLE), escape(DESCRIPTION)
    picture = (
        "Blindlab: aynı işi farklı yapay zeka ayarlarına ver, hangisi daha iyi tarafsızca gör."
    )
    address = ADDRESS + REPORT.name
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
        "og:image:alt": picture,
    }
    lines = [f"<title>{title}</title>", f'<link rel="canonical" href="{address}">']
    lines += [f'<meta name="{name}" content="{value}">' for name, value in named.items()]
    lines += [f'<meta property="{name}" content="{value}">' for name, value in shared.items()]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true", help="örnek raporu yeniden yazar")
    if parser.parse_args().report:
        REPORT.write_text(example_report(), encoding="utf-8")
        print(f"Örnek rapor: {REPORT}")
    print(f"Vitrin: {build(ROOT / 'dist' / 'site')}")
