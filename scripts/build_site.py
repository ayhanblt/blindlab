"""Vitrini `dist/site` içine derler. Renk, logo ve tema düğmesi motorun kendi dosyalarından gelir.

`--report`, örnek raporu `examples/merhaba` kayıtlarından yeniden yazar. Koşu başlatmaz.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from blindlab.core.results import load_results
from blindlab.report import page, theme
from blindlab.report.prices import load_prices

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
EXAMPLE = ROOT / "examples" / "merhaba"
REPORT = SITE / "ornek-rapor.html"
THEME_SCRIPT = ROOT / "src/blindlab/studio/static/js/theme.js"
NOTICE = (
    '<p class="warning" role="note">Bu örnek rapor sahte ajanla üretildi. Ajan ve hakem küçük birer'
    " kabuk betiğidir, sayılar hiçbir modelin başarısını göstermez.</p>"
)


def build(target: Path) -> Path:
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    home = (SITE / "index.html").read_text(encoding="utf-8")
    home = home.replace("<!-- brand -->", theme.brand()).replace("<!-- theme -->", theme.SWITCH)
    (target / "index.html").write_text(home, encoding="utf-8")
    (target / "theme.css").write_text(theme.stylesheet(), encoding="utf-8")
    own = (SITE / name for name in ("site.css", "site.js", "paylasim.png", "CNAME"))
    for file in (theme.LOGO, THEME_SCRIPT, REPORT, *own):
        shutil.copy(file, target / file.name)
    return target


def example_report() -> str:
    results = load_results(EXAMPLE / "results")
    html = page.render("merhaba (sahte ajanla)", results, load_prices(EXAMPLE), EXAMPLE)
    return html.replace("</header>", f"</header>\n{NOTICE}", 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true", help="örnek raporu yeniden yazar")
    if parser.parse_args().report:
        REPORT.write_text(example_report(), encoding="utf-8")
        print(f"Örnek rapor: {REPORT}")
    print(f"Vitrin: {build(ROOT / 'dist' / 'site')}")
