"""Paylaşılan HTML raporu: sayılar elle hesaplandı, sayfa dışarı bir şey sızdırmaz."""

import re
from html.parser import HTMLParser
from pathlib import Path

from blindlab.core.comparisons import Comparison, State
from blindlab.core.results import Result, Results
from blindlab.report import page, terminal
from fake_runs import BROKEN, JUDGE, WRONG, ask, compare, run

ROOT = Path("/srv/Gizli Müşteri/deney")


class _Page(HTMLParser):
    """Tabloları satır satır, bütün yazıyı ve kullanılan etiketleri toplar."""

    def __init__(self, html):
        super().__init__()
        self.rows, self.tags, self.attributes, self.text = [], set(), [], ""
        self._skip = False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self.attributes += attrs
        self._skip = tag == "style"
        if tag == "tr":
            self.rows.append([])
        if tag in ("th", "td"):
            self.rows[-1].append("")

    def handle_endtag(self, tag):
        self._skip = False
        if tag == "table":
            self.rows.append([""])

    def handle_data(self, data):
        if not self._skip:
            self.text += data
            if self.rows and self.rows[-1] and not self.text.endswith("\n"):
                self.rows[-1][-1] += data

    @property
    def cells(self):
        return {row[0]: row[1:] for row in self.rows if len(row) > 1}


def _known():
    """a: 3 başarı, 0,60 dolar. b: 1 başarı, bir koşunun maliyeti bilinmiyor. c: a'nın gerisinde."""
    runs = (
        run("g1", 1, arm="a", cost=0.10, seconds=10),
        run("g1", 2, arm="a", cost=0.20, seconds=20),
        run("g2", 1, arm="a", cost=0.10, seconds=30),
        run("g2", 2, arm="a", cost=0.20, seconds=40, test=WRONG),
        run("g1", 1, arm="b", cost=0.50, rule=WRONG),
        run("g1", 2, arm="b", failure="provider", cost=9.0),
        run("g2", 1, arm="b", failure="tool"),
        run("g2", 2, arm="b", test=BROKEN, cost=9.0),
        run("g1", 1, arm="c", cost=0.30),
        run("g1", 2, arm="c", failure="timeout", cost=0.30),
        run("g2", 1, arm="c", cost=0.30),
        run("g2", 2, arm="c", test=WRONG, cost=0.30, rule=BROKEN),
    )
    comparisons = (
        compare(1, ask("A", 0.01, "a daha sade", unseen=["film.mp4"]), ask("B", 0.02)),
        compare(2, ask("A", 0.03, "ilk neden"), ask("A", 0.04, "ikinci neden")),
        compare(3, ask("A", 0.05), ask(None, None, failure="tool"), State.UNDECIDED),
        Comparison("g2", 1, ("a", "b"), State.FAILED),
    )
    return Results(2, ("g1", "g2"), ("a", "b", "c"), runs, JUDGE, comparisons)


def _render(results, name="deney"):
    return page.render(name, results, {}, ROOT)


EXPECTED = {
    "Başarı (pass@1)": ["%75.0 (3/4 koşu)", "%50.0 (1/2 koşu)", "%50.0 (2/4 koşu)"],
    # b: hiçbir görevin iki geçerli tekrarı yok
    "Tutarlılık (pass^2)": ["%50.0 (1/2 görev)", "hesaplanamaz", "%0.0 (0/2 görev)"],
    "Kural ve güvenlik ihlali": ["%0.0 (0/4 koşu)", "%33.3 (1/3 koşu)", "%0.0 (0/3 koşu)"],
    # a: bir kazanma, bir çelişki. Karar verilemeyen ve testten geçmeyen çift orana girmez.
    "Hakem: kazanma oranı": ["%75.0 (1.5/2 kıyas)", "%25.0 (0.5/2 kıyas)", "hesaplanamaz"],
    "Hakem: kazanma/beraberlik/kaybetme": ["1/1/0", "0/1/1", "0/0/0"],
    "Toplam maliyet": [
        "$0.6000 (4 koşu)",
        "bilinmiyor (bilinen 1/2 koşu: en az $0.5000)",
        "$1.2000 (4 koşu)",
    ],
    "Koşu başına ortalama maliyet": [
        "$0.1500 ($0.6000 / 4)",
        "bilinmiyor (1/2 koşuda biliniyor)",
        "$0.3000 ($1.2000 / 4)",
    ],
    "Başarı başına maliyet": [
        "$0.2000 ($0.6000 / 3)",
        "bilinmiyor (1/2 koşuda biliniyor)",
        "$0.6000 ($1.2000 / 2)",
    ],
    "Pareto": ["önde", "grafikte yok", "geride (önünde: a)"],
    # c: 1, 1, 1 ve sınırda sayılan 60
    "Ortanca süre": ["25.0 sn (4 koşu)", "1.0 sn (2 koşu)", "1.0 sn (4 koşu)"],
    "Geçerli koşu": ["4/4", "2/4", "4/4"],
    "Başarısız": ["task 1", "tool 1", "timeout 1, task 1"],
    "Dışarıda kalan": ["yok", "infra 1, provider 1", "yok"],
}


def test_every_number_matches_the_hand_calculation_and_the_terminal():
    results = _known()
    shown = _Page(_render(results))
    text = terminal.render("deney", results, {})
    lines = {line.split("  ")[0]: line for line in text.splitlines()}
    for title, cells in EXPECTED.items():
        assert shown.cells[title] == cells
        assert [cell.strip() for cell in re.split(r" {2,}", lines[title])[1:]] == cells
    assert (shown.cells["g1"], shown.cells["g2"]) == (["2/2", "1/1", "1/2"], ["1/2", "0/1", "1/2"])
    counts = {title.split(" ")[0]: cells for title, cells in shown.cells.items()}
    assert counts["task"] == ["Başarısız sayılır", "1", "0", "1"]
    assert counts["timeout"] == ["Başarısız sayılır", "0", "0", "1"]
    assert counts["tool"] == ["Başarısız sayılır", "0", "1", "0"]
    assert counts["provider"] == ["Dışarıda kalır", "0", "1", "0"]
    assert counts["infra"] == ["Dışarıda kalır", "0", "1", "0"]


def test_page_tells_everything_the_terminal_lists():
    page_ = _Page(_render(_known()))
    shown = page_.text
    # Grafiğe giremeyen kol, bilinen koşularının alt sınırıyla grafiğin altında durur.
    assert page_.cells["b"] == [
        "%50.0 (1/2 koşu)",
        "bilinmiyor (bilinen 1/2 koşu: en az $0.5000)",
    ]
    for expected in (
        "Hakem maliyeti: bilinmiyor (5/6 çağrıda biliniyor)",
        "aynı model ailesinden (F): a.",
        "a daha sade",
        "(A: a, B: b) ilk neden",
        "(A: b, B: a) ikinci neden",
        "hakem karar veremedi",
        "testten geçmediği için kıyaslanmadı: 1",
        "g1 / a / 1: film.mp4",
        "g1 / b / 2: provider: neden",
        "g1 / b / 1: kural: yanlış",
        "c geride, önünde: a",
        "API karşılığı tahmin",
    ):
        assert expected in shown
    assert "Deney tamamlanmadı" not in shown


def test_unfinished_experiment_says_so():
    waiting = Result("g1", "a", 2, None, ("test",))
    shown = _Page(_render(Results(2, ("g1",), ("a",), (run("g1", 1), waiting))))
    assert "Deney tamamlanmadı: 1 koşu" in shown.text
    # Tek kolun kıyası ve önde olanı yoktur.
    assert "Pareto" not in shown.text and "En yüksek başarı" not in shown.text


def test_page_without_any_known_cost_has_no_chart():
    runs = (run("g", 1, arm="x", failure="infra", cost=1.0), run("g", 1, arm="y"))
    html = _render(Results(1, ("g",), ("x", "y"), runs))
    assert 'class="pareto"' not in html and "Grafiğe girebilen kol yok" in html


def test_page_is_self_contained_and_agent_text_stays_text():
    trap = '<script src="https://kotu.example/x.js">alert(1)</script><img src=x onerror=alert(1)>'
    runs = (run("g1", 1, rule={"passed": False, "detail": trap}), run("g1", 1, arm="b"))
    asked = compare(1, ask("A", 0.1, trap), ask("B", 0.1))
    html = _render(Results(1, ("g1",), ("a", "b"), runs, JUDGE | {"model": trap}, (asked,)), trap)
    shown = _Page(html)
    assert not shown.tags & {"script", "img", "link", "iframe", "a", "object", "form"}
    assert not {name for name, _ in shown.attributes} & {"src", "href", "onerror", "style"}
    assert trap in shown.text and "default-src 'none'" in html
    assert "url(" not in html and "@import" not in html


def test_saved_page_replaces_the_old_one(tmp_path):
    results = Results(1, ("g1",), ("a",), (run("g1", 1),))
    (tmp_path / page.FILE).write_text("eski")
    path = page.save(tmp_path, "deney", results, {})
    assert path.read_text(encoding="utf-8") == page.render("deney", results, {}, tmp_path.parent)
    assert [file.name for file in tmp_path.iterdir()] == [page.FILE]
