"""Hakem sütunu: sonucu önceden bilinen yanıtlar. Beklenen sayılar elle hesaplandı."""

from fractions import Fraction

import pytest

from evalcore.core.access import JUDGE, resolve_access
from evalcore.core.comparisons import Comparison, State, eligible, judged_state
from evalcore.core.experiment import load_experiment
from evalcore.core.judging import describe, read_answer
from evalcore.core.results import Result, Results
from evalcore.errors import EvalError
from evalcore.report.judge import announce
from evalcore.report.terminal import render
from evalcore.report.verdicts import count_states, judge_cost, score


def _ask(winner, cost=None, failure=None, unseen=None):
    return {
        "answer": winner and {"winner": winner, "reason": f"{winner} dedi"},
        "failure": failure and {"class": failure, "detail": "yanıt okunamadı"},
        "unseen": unseen or {"A": [], "B": []},
        "cost_usd": cost,
    }


def _pair(first, second, repeat=1, arms=("x", "y"), calls=()):
    asks = (first, second)
    return Comparison("g", repeat, arms, judged_state(asks), asks, tuple(calls) or asks)


# İlk soruda A = x, ikincisinde A = y.
X_WINS = _pair(_ask("A"), _ask("B"))
Y_WINS = _pair(_ask("B"), _ask("A"))


@pytest.mark.parametrize(
    ("first", "second", "winner", "contradictory"),
    [
        ("A", "B", "x", False),
        ("B", "A", "y", False),
        ("tie", "tie", None, False),
        ("A", "A", None, True),  # hep ilk gösterileni seçen hakem
        ("B", "B", None, True),
        ("A", "tie", None, True),
        ("tie", "A", None, True),
    ],
)
def test_two_orders_must_agree_or_it_is_a_tie(first, second, winner, contradictory):
    pair = _pair(_ask(first), _ask(second))
    assert (pair.winner, pair.contradictory) == (winner, contradictory)


def test_every_number_matches_the_hand_calculation():
    tie = _pair(_ask("A"), _ask("A"))
    undecided = _pair(_ask("A"), _ask(None, failure="tool"))
    failed = Comparison("g", 9, ("x", "y"), State.FAILED)
    comparisons = [X_WINS, X_WINS, Y_WINS, tie, undecided, failed]
    x, y = score(comparisons, "x"), score(comparisons, "y")
    # 4 geçerli kıyas. x: (2 + 0,5) / 4, y: (1 + 0,5) / 4
    assert (x.wins, x.ties, x.losses, x.rate) == (2, 1, 1, Fraction(5, 8))
    assert (y.wins, y.ties, y.losses, y.rate) == (1, 1, 2, Fraction(3, 8))
    assert count_states(comparisons) == {State.DECIDED: 4, State.UNDECIDED: 1, State.FAILED: 1}
    assert score([failed], "x").rate is None and score(comparisons, "z").whole == 0


def test_judge_cost_counts_every_answered_call_and_unknown_is_not_zero():
    retried = _pair(_ask("A"), _ask("B"), calls=[_ask(None, 0.4), _ask("A", 0.1), _ask("B", 0.2)])
    cost = judge_cost([retried, Comparison("g", 2, ("x", "y"), State.FAILED)], {})
    assert cost.total == pytest.approx(0.7) and cost.known.whole == 3
    unknown = judge_cost([_pair(_ask("A", 0.1), _ask("B"))], {})
    assert unknown.total is None and (unknown.known.part, unknown.known.whole) == (1, 2)


def _result(arm, passed=True, failure=None, done=True):
    record = {"failure": failure and {"class": failure, "detail": ""}}
    verdicts = None if failure else {"t": {"passed": passed, "detail": ""}}
    return Result("g", arm, 1, record if done else None, ("t",), (), verdicts)


@pytest.mark.parametrize(
    ("second", "normal", "with_failed"),
    [
        ({}, None, None),
        ({"passed": False}, State.FAILED, None),
        ({"failure": "timeout"}, State.FAILED, None),
        ({"failure": "provider"}, State.EXCLUDED, State.EXCLUDED),
        ({"passed": None}, State.EXCLUDED, State.EXCLUDED),
        ({"done": False}, State.WAITING, State.WAITING),
    ],
)
def test_which_pairs_go_to_the_judge(second, normal, with_failed):
    pair = _result("x"), _result("y", **second)
    assert eligible(*pair, False) is normal and eligible(*pair, True) is with_failed
    assert eligible(*pair[::-1], False) is normal


@pytest.mark.parametrize(
    ("text", "winner"),
    [
        ('{"winner": "A", "reason": "x"}', "A"),
        ('Önce {"winner": "A"} sandım.\n```json\n{"winner": "tie", "reason": "{y}"}\n```', "tie"),
        ('{"winner": "B", "reason": "x", "unseen": ["A/evidence/e/files/a.mp4"]} bitti', "B"),
        ('{"winner": "C"}', None),
        ('{"winner": ["A"]}', None),
        ("A daha iyi", None),
        ("", None),
    ],
)
def test_answer_is_read_from_the_last_valid_json(text, winner):
    answer = read_answer(text)
    assert (answer and answer["winner"]) == winner


def _four_arms(folder, section="", **settings):
    arms = "".join(
        f'[[arms]]\nid = "{name}"\nagent = "{agent}"\nmodel = "{model}"\n'
        for name, agent, model in (
            ("k1", "claude", "claude-haiku-5-5"),
            ("k2", "codex", "gpt-6-luna"),
            ("k3", "agy", "claude-sonnet-5-6"),
            ("k4", "agy", "gemini-3.8-flash"),
        )
    )
    folder.experiment(arms + section, repeats=2, **settings)
    folder.task()
    return load_experiment(folder.root)


def test_default_judge_is_opus_and_bias_follows_the_model_family(folder):
    found = describe(_four_arms(folder))
    assert (found["agent"], found["model"]) == ("claude", "claude-opus-5-6")
    assert found["related_arms"] == ["k1", "k3"]  # agy, Claude modeli de çalıştırabilir
    assert found["planned"] == 12  # 6 ikili × 2 tekrar
    text = announce(found)
    assert "12 kıyas, 24 hakem çağrısı" in text and "(Anthropic): k1, k3" in text
    assert "maliyetini artırır" not in text


def test_judge_is_changed_with_one_section(folder):
    judge = '[judge]\nagent = "agy"\nmodel = "gemini-3.8-flash"\ncompare_failed = true\n'
    found = describe(_four_arms(folder, judge))
    # k3 aynı ajanı kullanır ama modeli başka ailedendir.
    assert found["related_arms"] == ["k4"]
    assert "maliyetini artırır" in announce(found)


def test_own_agents_with_the_same_model_are_related_even_if_the_family_is_unknown(folder):
    arms = "".join(
        f'[[arms]]\nid = "{arm}"\nagent = "sahte"\nmodel = "{model}"\n'
        for arm, model in (("k1", "Llama-5-70b"), ("k2", "qwen-9"))
    )
    folder.experiment(arms + '[judge]\nagent = "hakem"\nmodel = "llama-5-70b"\n')
    for name in ("sahte", "hakem"):
        folder.agent("true", name, "{model}")
    folder.task()
    found = describe(load_experiment(folder.root))
    assert found["related_arms"] == ["k1"] and "taraflı" in announce(found)


def test_judge_can_be_turned_off_and_needs_four_arms(folder):
    assert _four_arms(folder, judge=False).judge is None
    folder.experiment(repeats=1)
    folder.agent("true")
    folder.task()
    assert load_experiment(folder.root).judge is None


@pytest.mark.parametrize(
    "judge",
    [
        '[judge]\nagnt = "claude"\n',
        '[judge]\nagent = "agy"\n',
        '[judge]\ncompare_failed = "evet"\n',
    ],
)
def test_wrong_judge_section_is_rejected(folder, judge):
    with pytest.raises(EvalError, match="judge"):
        _four_arms(folder, judge)


def test_report_shows_reasons_unseen_evidence_and_the_warning():
    seen = {"A": ["evidence/e/files/film.mp4"], "B": []}
    pairs = (
        _pair(_ask("A", 0.1, unseen=seen), _ask("B", 0.2, unseen={"A": [], "B": seen["A"]})),
        _pair(_ask("A", 0.1), _ask("A", 0.2), repeat=2),
        Comparison("g", 3, ("x", "y"), State.FAILED),
    )
    judge = {
        "agent": "h",
        "model": "m",
        "compare_failed": False,
        "family": "F",
        "related_arms": ["x"],
    }
    text = render("deney", Results(3, ("g",), ("x", "y"), (), judge, pairs), {})
    assert "testten geçmediği için kıyaslanmadı: 1" in text
    assert "g / 1 / x - y: x kazandı. (A: x, B: y) A dedi" in text
    assert "g / 2 / x - y: beraberlik, iki sırada farklı yanıt. (A: x, B: y) A dedi | (A: y" in text
    assert "Hakem görmedi:\n  g / x / 1: evidence/e/files/film.mp4" in text
    assert "Hakem maliyeti: $0.6000, 4 çağrı" in text and "(F): x." in text


def test_missing_judge_login_is_explained_before_the_experiment(folder, monkeypatch):
    for name in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    folder.experiment("".join(f'[[arms]]\nid = "{a}"\nagent = "sahte"\n' for a in "ab"))
    folder.agent("true")
    folder.task()
    with pytest.raises(EvalError, match="'claude' için giriş gerekli(.|\n)*judge = false"):
        resolve_access(load_experiment(folder.root))
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "uydurma-deger-1")
    found = resolve_access(load_experiment(folder.root))
    assert found[JUDGE].source == "CLAUDE_CODE_OAUTH_TOKEN" and not found["a"].credentials
