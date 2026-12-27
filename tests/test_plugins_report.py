"""Jev ve insan hakemi raporda: sayılar elle hesaplandı, diğer sütunları değiştirmezler."""

import re
from dataclasses import replace

from evalcore.core.audits import Audit, AuditState
from evalcore.core.comparisons import State
from evalcore.core.records import write_record
from evalcore.core.results import Results
from evalcore.core.reviews import Review, load_reviews
from evalcore.report import page, terminal
from fake_runs import JUDGE, ask, compare, run

QUESTIONS = [{"id": "m1", "question": "Bir mi?"}, {"id": "m2", "question": "İki mi?"}]
JEV = {"model": "jm", "host": "jev.example", "key": "K", "planned": 4, "items": {"g1": QUESTIONS}}


def _audit(arm, repeat, one, two, cost=0.001):
    answers = {
        name: p if p is None else {"yes": p >= 0.5, "probability": p}
        for name, p in (("m1", one), ("m2", two))
    }
    record = {"answers": answers, "failure": None, "unseen": [], "cost_usd": cost}
    return Audit("g1", arm, repeat, ("m1", "m2"), AuditState.DECIDED, record, (record,))


def _review(repeat, choice, shown=("a", "b"), note=""):
    record = {"choice": choice, "note": note}
    return Review("g1", repeat, ("a", "b"), State.DECIDED, "x", shown, record)


def _results():
    runs = tuple(run("g1", r, arm=arm, cost=0.1) for r in (1, 2) for arm in "ab")
    failed = {"answers": {}, "failure": {"class": "provider", "detail": "yoğun"}, "unseen": ["f"]}
    audits = (
        _audit("a", 1, 0.9, 0.5),
        _audit("a", 2, 0.8, 0.1),
        _audit("b", 1, 0.2, None),
        Audit("g1", "b", 2, ("m1", "m2"), AuditState.UNDECIDED, failed),
    )
    reviews = (
        _review(1, "A", note="tablo <b>daha</b> düzenli"),
        _review(2, "A", shown=("b", "a")),  # A bu kez b kolu
        _review(3, "tie"),
        _review(4, "B", shown=("b", "a")),
        Review("g1", 5, ("a", "b"), State.WAITING, "y", ("a", "b")),
        Review("g1", 6, ("a", "b"), State.FAILED),
    )
    asked = (compare(1, ask("A", 0.1), ask("B", 0.1)),)
    base = Results(2, ("g1",), ("a", "b"), runs, JUDGE, asked)
    return base, replace(base, jev=JEV, audits=audits, reviews=reviews)


EXPECTED = {
    # a: evet 0,9, 0,5, 0,8. hayır 0,1. b: hayır 0,2, yanıtsız madde ve hatalı çağrı sayılmaz.
    "Jev: sağlanan madde": ["%75.0 (3/4 madde)", "%0.0 (0/1 madde)"],
    # a: 1. ve 4. çifti kazandı, 2. çifti kaybetti, 3. berabere: (2 + 0,5) / 4
    "İnsan: kazanma oranı": ["%62.5 (2.5/4 kıyas)", "%37.5 (1.5/4 kıyas)"],
    "İnsan: kazanma/beraberlik/kaybetme": ["2/1/1", "1/1/2"],
}


def _lines(text):
    found = (re.split(r" {2,}", line) for line in text.splitlines())
    return {title: cells for title, *cells in found if title}


def test_plugin_numbers_match_the_hand_calculation_and_change_nothing_else(tmp_path):
    base, full = _results()
    before, after = (_lines(terminal.render("d", r, {})) for r in (base, full))
    html = page.render("d", full, {}, tmp_path)
    for title, cells in EXPECTED.items():
        assert after[title] == cells and title not in before
        shown = [cell.replace(" (", " <small>(") for cell in cells]
        start = html.index(f">{title}</th>")
        assert all(cell in html[start : start + 700] for cell in shown)
    for title in ("Başarı (pass@1)", "Hakem: kazanma oranı", "Toplam maliyet"):
        assert after[title] == before[title]


def test_both_reports_list_the_same_details(tmp_path):
    _, full = _results()
    text = terminal.render("d", full, {})
    html = page.render("d", full, {}, tmp_path)
    for expected in (
        "Jev maliyeti: $0.003000, 3 çağrı",
        "g1 / a / 2: m2: hayır (evet olasılığı %10.0)",
        "g1 / b / 1: m2: yanıt yok",
        "g1 / b / 2: provider: yoğun",
        "g1 / b / 2: f",
        "kıyaslandı: 4",
        "henüz kıyaslanmadı: 1",
        "testten geçmediği için kıyaslanmadı: 1",
        "g1 / 2 / a - b",
    ):
        assert expected in text and expected in html
    assert "tablo &lt;b&gt;daha&lt;/b&gt; düzenli" in html and "<script" not in html


def test_unused_plugins_leave_no_trace_in_the_reports(tmp_path):
    base, _ = _results()
    waiting = replace(base, reviews=(Review("g1", 1, ("a", "b"), State.WAITING, "x"),))
    for results in (base, waiting):
        shown = terminal.render("d", results, {}) + page.render("d", results, {}, tmp_path)
        assert "Jev" not in shown and "İnsan" not in shown


def test_a_and_b_are_shuffled_but_stay_the_same_for_a_pair(tmp_path):
    runs, entries = [], []
    for repeat in range(1, 21):
        for arm in "ab":
            result, folder = run("g1", repeat, arm=arm), f"g1/{arm}/r{repeat}"
            (tmp_path / folder / "attempt-1").mkdir(parents=True)
            write_record(tmp_path / folder / "attempt-1", result.record)
            runs.append(result)
            entries.append(
                {"task": "g1", "arm": arm, "repeat": repeat, "folder": folder, "tests": None}
            )
    current = {"repeats": 20, "tasks": ["g1"], "arms": ["a", "b"], "runs": entries}
    reviews = load_reviews(tmp_path, current, tuple(runs))
    first = [review.shown[0] for review in reviews]
    assert 4 <= first.count("a") <= 16  # kayıtlar sabit olduğu için sonuç da sabittir
    assert load_reviews(tmp_path, current, tuple(runs)) == reviews
    assert len({review.id for review in reviews}) == 20
