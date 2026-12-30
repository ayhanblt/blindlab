"""Vitrin dışarıdan hiçbir şey yüklemez, örnek raporu etiketli ve günceldir."""

import re
from html.parser import HTMLParser

import pytest

import build_site
import example_page
import example_report
from blindlab.report import page, theme
from blindlab.report.summary import summarize

LINKS = ("https://github.com/ayhanblt/blindlab",)
HEADLINE = "Modelleri ve yöntemleri tarafsızca kıyasla."
JARGON = r"\b(hook|docker|api|yaml|json|cli|r01)\b|--parallel"


class _Loads(HTMLParser):
    """Sayfanın yüklediği dosyalar ve tıklanınca gidilen adresler ayrı toplanır."""

    def __init__(self, html):
        super().__init__()
        self.loads, self.links, self.ids = [], [], set()
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if ("rel", "canonical") in attrs:  # yalnızca adres bildirir, bir şey yüklemez
            return
        for name, value in attrs:
            if name == "id":
                self.ids.add(value)
            if name in ("src", "href", "poster"):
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
    for script in ("site.js", "hero.js"):
        assert "http" not in (built / script).read_text(encoding="utf-8")


@pytest.mark.parametrize("name, path", [("index.html", ""), ("ornek-rapor.html", None)])
def test_both_pages_are_shared_under_the_site_address(built, name, path):
    site = f"https://{(built / 'CNAME').read_text(encoding='utf-8').strip()}/"
    address = site + (name if path is None else path)
    html = (built / name).read_text(encoding="utf-8")
    tags = re.findall(r'<meta (?:name|property)="([\w:]+)" content="([^"]+)">', html)
    meta = dict(tags)
    assert site == "https://blindlab.dev/" and len(meta) == len(tags)
    assert (
        len(re.findall(r"<title>[^<]+</title>", html.split("</head>")[0])) == 1
        and meta["description"]
    )
    assert re.findall(r'<link rel="canonical" href="([^"]+)">', html) == [address]
    assert meta["og:url"] == address and meta["og:type"] in ("website", "article")
    assert (meta["og:site_name"], meta["og:locale"]) == ("Blindlab", "tr_TR")
    assert meta["og:title"] and meta["og:description"] and meta["og:image:alt"]
    assert meta["og:image"] == meta["twitter:image"] == f"{site}og-image.png"
    assert (meta["og:image:width"], meta["og:image:height"]) == ("1200", "630")
    assert meta["twitter:card"] == "summary_large_image"
    assert meta["twitter:title"] and meta["twitter:description"]


def test_share_picture_has_the_announced_size(built):
    picture = (built / "og-image.png").read_bytes()
    size = [int.from_bytes(picture[at : at + 4]) for at in (16, 20)]
    assert picture.startswith(b"\x89PNG") and size == [1200, 630]


def test_example_report_is_current_labelled_and_complete(built):
    """Görünüm veya temsili kayıt değişince `scripts/build_site.py --report` ile yeniden yazılır."""
    html = (built / "ornek-rapor.html").read_text(encoding="utf-8")
    assert html == build_site.example_report()
    assert "Temsili" in example_page.NOTICE
    assert html.index(example_page.NOTICE) < html.index("<h1>")
    video, code = html.split('<article class="report"')[1:]
    for title in ("Video kanıtı", "Otomatik kontrol", "Kör AI hakemi", "İnsan hakemi"):
        assert f"<h2>{title}</h2>" in video
    assert [code.count(part) for part in ("<h2>Ne kıyaslandı?", 'class="pareto"')] == [1, 1]
    assert code.count('<p class="holder">') == 3 and code.count("<details open") == 1
    assert all(text in code for text in example_report.DESCRIPTIONS.values())
    assert not re.search(r"<script|/Users/|/home/", html)


def test_example_videos_are_small_and_play_without_script(built):
    html = (built / "ornek-rapor.html").read_text(encoding="utf-8")
    loads = _Loads(html).loads
    assert len(loads) == 4 and all((built / name).is_file() for name in loads)
    assert "media-src 'self'" in html and html.count("<video controls") == 2
    assert sum(file.stat().st_size for file in (built / "kanit").iterdir()) < 1 << 20
    # Sekmeler onay kutusu gibi çalışır, ilk açılan video sekmesidir.
    assert re.findall(r'type="radio"[^>]*id="([\w-]+)"[^>]* checked', html) == ["sekme-video"]


def test_home_page_repeats_the_numbers_of_the_example_report(built):
    html = (built / "index.html").read_text(encoding="utf-8")
    dots = [dict(re.findall(r'data-(\w+)="([^"]*)"', dot)) for dot in _dots(html)]
    results = example_report.code_results()
    for dot, arm in zip(dots, summarize(results, {}), strict=True):
        runs = arm.successes
        assert dot["name"] == arm.arm and dot["about"] == results.descriptions[arm.arm]
        assert dot["rate"] == f"%{arm.pass_at_1 * 100} ({runs.whole} denemede {runs.part})"
        assert (
            dot["cost"] == f"${arm.cost.mean:.2f}" and dot["time"] == f"{arm.median_seconds:g} sn"
        )


def _dots(html):
    return re.findall(r'<g class="dot"[^>]*>', html)


def test_home_page_says_the_headline_without_jargon(built):
    html = (built / "index.html").read_text(encoding="utf-8")
    heading = re.search(r"<h1.*?</h1>", html)[0]
    assert " ".join(re.sub(r"<[^>]+>", "", heading).split()) == HEADLINE
    assert html.count(f'content="{HEADLINE}"') == 2  # paylaşım başlıkları
    shown = re.sub(r"<[^>]+>", " ", html.split("<body>")[1])
    assert not re.search(JARGON, shown, re.IGNORECASE)
    # Betik kapalıyken Pilot sahnesi görünür.
    assert re.findall(r'value="(\w+)"[^>]* checked', html) == ["pilot"]


def test_only_the_example_report_links_to_the_home_page(built):
    """Kullanıcının kendi raporu bağlantısız ve bağımsız kalır."""
    example = (built / "ornek-rapor.html").read_text(encoding="utf-8")
    assert re.findall(r'<a [^>]*href="([^"]+)"', example) == ["./"] and "← blindlab.dev" in example
    own = page.render("deney", example_report.code_results(), {}, build_site.SITE)
    assert not re.search(r"<a |<link|https?://|og:", own)


def test_logo_carries_the_colors_of_both_themes():
    """Sekme simgesi tokens.css dosyasını göremez, renkleri oradakilerle aynı kalmalı."""
    light, dark = (theme.FOLDER / "tokens.css").read_text(encoding="utf-8").split("@media screen")
    alone, drawing = theme.LOGO.read_text(encoding="utf-8").split("</style>")
    for colors, tokens in ((drawing, light), (alone, dark)):
        named = {re.search(rf"--{name}: (#\w+)", tokens)[1] for name in ("accent", "sheet", "ink")}
        assert set(re.findall(r"#[0-9a-f]{6}", colors)) == named
    assert "http" not in theme.brand() and "<style" not in theme.brand()
