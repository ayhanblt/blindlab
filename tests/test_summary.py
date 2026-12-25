"""Sonucu önceden bilinen koşular. Beklenen sayılar elle hesaplandı."""

from fractions import Fraction

import pytest

from evalcore.core.results import Result, Results
from evalcore.errors import EvalError
from evalcore.report.prices import Price, load_prices, run_cost
from evalcore.report.summary import Ratio, summarize
from evalcore.report.terminal import render

LIMIT = 60
OK, WRONG, BROKEN = (
    {"passed": True, "detail": ""},
    {"passed": False, "detail": "yanlış"},
    {"passed": None, "detail": "test hata verdi"},
)


def _run(task, repeat, *, arm="a", failure=None, test=OK, rule=OK, seconds=1.0, cost=None):
    record = {
        "failure": failure and {"class": failure, "detail": "neden"},
        "agent_seconds": seconds,
        "timeout_seconds": LIMIT,
        "cost_usd": cost,
    }
    excluded = failure in ("infra", "provider")
    verdicts = None if excluded else {"kural": rule} | ({} if failure else {"test": test})
    return Result(task, arm, repeat, record, ("test",), ("kural",), verdicts)


def _summary(*runs, repeats=2):
    tasks = tuple(dict.fromkeys(run.task for run in runs))
    [arm] = summarize(Results(repeats, tasks, ("a",), runs), {})
    return arm


def test_every_number_matches_the_hand_calculation():
    arm = _summary(
        _run("g1", 1, seconds=10, cost=0.10, rule=WRONG),
        _run("g1", 2, seconds=70, cost=0.20),
        _run("g2", 1, seconds=80, cost=0.30, rule=BROKEN),
        _run("g2", 2, seconds=90, cost=0.40, test=WRONG),
        _run("g3", 1, failure="timeout", seconds=75, cost=0.50),
        _run("g3", 2, failure="provider", seconds=500, cost=99.0),
    )
    # Görevler 2/2, 1/2 ve 0/1. Ortalama (1 + 0,5 + 0) / 3. Koşuların düz oranı (3/5) değildir.
    assert arm.tasks == {"g1": Ratio(2, 2), "g2": Ratio(1, 2), "g3": Ratio(0, 1)}
    assert arm.pass_at_1 == Fraction(1, 2)
    # g3'ün iki geçerli tekrarı yok, paydaya girmez.
    assert arm.pass_at_k == Ratio(1, 2)
    # Beş koşu denetlendi, birinde kural karar veremedi.
    assert arm.violations == Ratio(1, 4)
    # (0,10 + 0,20 + 0,30 + 0,40 + 0,50) / 3 başarı
    assert arm.cost.total == pytest.approx(1.50) and arm.cost.per_success == pytest.approx(0.50)
    # 10, 60 (sınır, 75 değil), 70, 80, 90
    assert arm.median_seconds == 70
    assert (arm.valid, arm.planned, arm.waiting) == (5, 6, 0)
    assert arm.failures == {"task": 1, "timeout": 1, "provider": 1}


@pytest.mark.parametrize(
    ("run", "valid", "passed"),
    [
        ({}, True, True),
        ({"test": WRONG}, True, False),
        ({"failure": "tool"}, True, False),
        ({"failure": "timeout"}, True, False),
        ({"failure": "provider"}, False, None),
        ({"failure": "infra"}, False, None),
        ({"test": BROKEN}, False, None),
    ],
)
def test_each_failure_class_enters_the_right_denominator(run, valid, passed):
    result = _run("g1", 1, **run)
    assert (result.valid, result.passed) == (valid, passed)
    assert _summary(result).successes == Ratio(int(passed is True), int(valid))


def test_undecided_test_is_infra_unless_another_test_already_failed():
    def result(**verdicts):
        return Result("g", "a", 1, {"failure": None}, ("bir", "iki"), (), verdicts)

    assert result(bir=OK, iki=BROKEN).failure["class"] == "infra"
    assert result(bir=BROKEN, iki=WRONG).failure == {"class": "task", "detail": "iki: yanlış"}
    assert result(bir=OK).failure["class"] == "infra"


def test_unknown_is_never_zero():
    arm = _summary(_run("g1", 1, cost=0.10), _run("g1", 2))
    assert arm.cost.total is None and arm.cost.per_success is None
    assert arm.cost.known == Ratio(1, 2)

    failed = _summary(_run("g1", 1, test=WRONG, cost=0.10))
    assert failed.cost.total == 0.10 and failed.cost.per_success is None

    empty = _summary(_run("g1", 1, failure="infra"))
    assert empty.pass_at_1 is None and empty.pass_at_k.value is None
    assert empty.median_seconds is None and empty.violations.value is None


def test_single_repeat_has_no_consistency():
    assert _summary(_run("g1", 1), repeats=1).pass_at_k is None


def test_task_without_tests_stays_out_of_success_and_its_cost():
    untested = Result("g2", "a", 1, _run("g2", 1, cost=5.0).record)
    arm = _summary(_run("g1", 1, cost=0.10), untested, repeats=1)
    assert arm.pass_at_1 == 1 and arm.cost.per_success == 0.10
    assert arm.violations == Ratio(0, 1) and arm.valid == 2


def test_unfinished_runs_are_shown_as_waiting_not_failed():
    untested = Result("g1", "a", 2, _run("g1", 2).record, ("test",), ("kural",), None)
    arm = _summary(_run("g1", 1), untested, Result("g2", "a", 1, None, ("test",)))
    assert (arm.waiting, arm.valid, arm.failures) == (2, 1, {})
    assert arm.pass_at_1 == 1 and arm.median_seconds == 1.0


PRICES = {"m": Price(input=1.0, cached_input=0.1, output=10.0)}
USED = {"input": 1_000_000, "cached_input": 400_000, "output": 100_000}


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        # 0,6 milyon × 1 + 0,4 milyon × 0,1 + 0,1 milyon × 10
        ({"models": ["m"], "tokens": USED}, 1.64),
        ({"models": None, "requested_model": "m", "tokens": USED}, 1.64),
        ({"models": ["m-xhigh"], "tokens": USED}, 1.64),
        ({"models": ["m"], "tokens": USED, "cost_usd": 0.5}, 0.5),
        ({"models": ["m"], "tokens": USED, "cost_usd": 0}, 0),
        ({"models": ["listede-yok"], "requested_model": "m", "tokens": USED}, None),
        ({"models": ["m", "n"], "tokens": USED}, None),
        ({"models": ["m"], "tokens": None}, None),
        ({"models": None, "requested_model": None, "tokens": USED}, None),
    ],
)
def test_cost_comes_from_the_agent_then_the_list_or_stays_unknown(record, expected):
    assert run_cost(record, PRICES) == (expected and pytest.approx(expected))


def test_users_own_list_replaces_and_extends_the_builtin(tmp_path):
    builtin = load_prices(tmp_path)
    lines = ('"gpt-6-luna" = {}', '"yerel" = {}')
    price = "{ input = 1, cached_input = 0, output = 2.5 }"
    (tmp_path / "prices.toml").write_text("\n".join(line.format(price) for line in lines))
    own = load_prices(tmp_path)
    assert own["gpt-6-luna"] == own["yerel"] == Price(1, 0, 2.5) != builtin["gpt-6-luna"]
    assert own["gpt-6-sol"] == builtin["gpt-6-sol"]


@pytest.mark.parametrize(
    "text",
    [
        '"m" = 3',
        '"m" = { input = 1 }',
        "bozuk",
        '"m" = { input = -1, cached_input = 0, output = 0 }',
    ],
)
def test_wrong_price_list_is_rejected(tmp_path, text):
    (tmp_path / "prices.toml").write_text(text)
    with pytest.raises(EvalError, match="prices.toml"):
        load_prices(tmp_path)


def test_agent_text_cannot_control_the_terminal():
    trap = {"passed": False, "detail": "iyi\x1b[2J\nBaşarı %100"}
    text = render("deney", Results(1, ("g1",), ("a",), (_run("g1", 1, rule=trap),)), {})
    assert "\x1b" not in text and "g1 / a / 1: kural: iyi[2J Başarı %100" in text
