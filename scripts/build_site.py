"""Vitrini `dist/site` içine derler. Renk, logo ve tema düğmesi motorun kendi dosyalarından gelir.

`--report`, örnek raporu `example_report.py` içindeki temsili kayıtlardan yeniden yazar.
Videoları üretmez, onlar için `scripts/example_videos.sh`.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import example_page
from blindlab.core.clips import FOLDER as CLIPS
from blindlab.report import theme

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
REPORT = SITE / example_page.FILE
THEME_SCRIPT = ROOT / "src/blindlab/studio/static/js/theme.js"
OWN = ("hero.css", "hero.js", "site.css", "site.js", "og-image.png", "CNAME")


def build(target: Path) -> Path:
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    home = (SITE / "index.html").read_text(encoding="utf-8")
    home = home.replace("<!-- brand -->", theme.brand()).replace("<!-- theme -->", theme.SWITCH)
    (target / "index.html").write_text(home, encoding="utf-8")
    (target / "theme.css").write_text(theme.stylesheet(), encoding="utf-8")
    for file in (theme.LOGO, THEME_SCRIPT, REPORT, *(SITE / name for name in OWN)):
        shutil.copy(file, target / file.name)
    shutil.copytree(SITE / CLIPS, target / CLIPS)
    return target


def example_report() -> str:
    return example_page.render(SITE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true", help="örnek raporu yeniden yazar")
    if parser.parse_args().report:
        REPORT.write_text(example_report(), encoding="utf-8")
        print(f"Örnek rapor: {REPORT}")
    print(f"Vitrin: {build(ROOT / 'dist' / 'site')}")
