"""Vitrin dışarıdan hiçbir şey yüklemez, örnek raporu etiketli ve günceldir."""

import re
from html.parser import HTMLParser

import pytest

import build_site
from blindlab.report import theme

LINKS = ("https://github.com/ayhanblt/blindlab", "https://docs.astral.sh/uv/")


class _Loads(HTMLParser):
    """Sayfanın yüklediği dosyalar ve tıklanınca gidilen adresler ayrı toplanır."""

    def __init__(self, html):
        super().__init__()
        self.loads, self.links, self.ids = [], [], set()
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name == "id":
                self.ids.add(value)
            if name in ("src", "href"):
                (self.links if tag == "a" else self.loads).append(value)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return build_site.build(tmp_path_factory.mktemp("vitrin") / "site")


def test_every_link_works_and_nothing_loads_from_outside(built):
    html = (built / "index.html").read_text(encoding="utf-8")
    page = _Loads(html)
    assert page.loads and all((built / name).is_file() for name in page.loads)
    for link in page.links:
        inside = link.removeprefix("#") in page.ids or (built / link).is_file()
        assert inside or link.startswith(LINKS)
    assert "default-src 'none'" in html and "<!-- brand -->" not in html and 'id="theme"' in html
    for file in built.glob("*.css"):
        style = file.read_text(encoding="utf-8")
        assert not re.search(r"url\(|@import|@font-face", style)
    assert "http" not in (built / "site.js").read_text(encoding="utf-8")


def test_site_is_published_and_shared_under_its_own_address(built):
    address = f"https://{(built / 'CNAME').read_text(encoding='utf-8').strip()}/"
    html = (built / "index.html").read_text(encoding="utf-8")
    shared = dict(re.findall(r'<meta property="og:(\w+)" content="([^"]+)">', html))
    assert address == shared["url"] == "https://blindlab.dev/" and shared["type"] == "website"
    assert shared["title"] and shared["description"]
    picture = (built / shared["image"].removeprefix(address)).read_bytes()
    size = [int.from_bytes(picture[at : at + 4]) for at in (16, 20)]
    assert picture.startswith(b"\x89PNG") and size == [1200, 630]


def test_example_report_is_labelled_and_has_the_current_look(built):
    """Görünüm değişince `scripts/build_site.py --report` ile yeniden yazılır."""
    html = (built / "ornek-rapor.html").read_text(encoding="utf-8")
    assert "<h1>merhaba (sahte ajanla)</h1>" in html and build_site.NOTICE in html
    assert theme.stylesheet() in html and theme.brand() in html and theme.SWITCH in html
    assert not re.search(r"<script|https?://|/Users/|/home/", html)


def test_logo_carries_the_colors_of_both_themes():
    """Sekme simgesi tokens.css dosyasını göremez, renkleri oradakilerle aynı kalmalı."""
    light, dark = (theme.FOLDER / "tokens.css").read_text(encoding="utf-8").split("@media screen")
    alone, drawing = theme.LOGO.read_text(encoding="utf-8").split("</style>")
    for colors, tokens in ((drawing, light), (alone, dark)):
        named = {re.search(rf"--{name}: (#\w+)", tokens)[1] for name in ("accent", "sheet", "ink")}
        assert set(re.findall(r"#[0-9a-f]{6}", colors)) == named
    assert "http" not in theme.brand() and "<style" not in theme.brand()
