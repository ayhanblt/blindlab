"""Studio'nun canlı sayıları ve raporun özet kartları. Beklenen değerler elle hesaplandı."""

from blindlab.core.results import Result, Results
from blindlab.report import live
from blindlab.report.headline import cards
from blindlab.report.summary import summarize
from fake_runs import JUDGE, WRONG, ask, compare, run

WAITING = Result("g1", "b", 2, None, ("test",))


def _results(*runs, judge=None, comparisons=()):
    return Results(2, ("g1",), ("a", "b"), runs, judge, comparisons)


def _cards(results):
    return cards(summarize(results, {}), results)


def test_every_state_is_told_apart():
    failures = ("timeout", "tool", "provider", "infra")
    runs = [run("g1", 1), run("g1", 1, test=WRONG), WAITING]
    runs += [run("g1", 1, failure=failure) for failure in failures]
    states = [found["state"] for found in live.states(_results(*runs))]
    assert states == ["passed", "task", "waiting", *failures]
    untested = Result("g1", "a", 1, run("g1", 1).record)
    assert live.states(_results(untested))[0]["state"] == "finished"


def test_totals_never_count_an_unknown_cost_as_zero():
    runs = (run("g1", 1, cost=0.25, seconds=2), run("g1", 2, test=WRONG, seconds=3), WAITING)
    totals = dict(live.totals(_results(*runs), {}))
    assert totals["Biten koşu"] == "2/3" and totals["Testi geçen"] == "1"
    assert totals["Ajanların toplam süresi"] == "5.0 sn"
    cost = next(value for name, value in totals.items() if name.startswith("Biten koşuların"))
    assert cost == "en az $0.2500 (1/2 koşuda biliniyor)"


def test_run_stopped_by_the_provider_is_not_finished():
    """Kota beklenirken ve kotada durunca o koşu baştan yapılacak."""
    limited = run("g1", 2, failure="provider", cost=0.5, seconds=7)
    totals = dict(live.totals(_results(run("g1", 1, cost=0.25, seconds=2), limited, WAITING), {}))
    assert totals["Biten koşu"] == "1/3" and totals["Ajanların toplam süresi"] == "2.0 sn"
    assert "$0.2500" in totals.values()


def test_cards_name_the_leader_of_each_measure():
    runs = (
        run("g1", 1, cost=0.30),
        run("g1", 2, cost=0.30),
        run("g1", 1, arm="b", cost=0.10),
        run("g1", 2, arm="b", cost=0.10, test=WRONG),
    )
    asked = (compare(1, ask("B", 0.1), ask("A", 0.1)), compare(2, ask("A", 0.1), ask("A", 0.1)))
    success, judge, cheap = _cards(_results(*runs, judge=JUDGE, comparisons=asked))
    assert (success.holder, success.figure, success.aside) == ("a", "%100.0", "2/2 koşu")
    # b: bir kazanma, bir beraberlik: 1.5/2
    assert (judge.holder, judge.figure) == ("b", "%75.0")
    # a: 0,60 / 2 = 0,30. b: 0,20 / 1 = 0,20
    assert (cheap.holder, cheap.figure) == ("b", "$0.2000")


def test_cards_do_not_invent_a_leader():
    tie = _cards(_results(run("g1", 1), run("g1", 1, arm="b", cost=0.1)))
    assert tie[0].holder == "Berabere" and tie[1].holder == "Hakem kapalı"
    assert tie[2].holder == "b" and "Maliyeti bilinmeyen: a" in tie[2].aside
    excluded = _cards(
        _results(run("g1", 1, failure="infra"), run("g1", 1, arm="b", failure="infra"))
    )
    assert (excluded[0].holder, excluded[0].aside) == ("Belli değil", "Geçerli koşu yok")
