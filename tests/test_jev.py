"""Jev'in ayarı, isteği ve yanıtı. Gerçek servis çağrılmaz."""

import json

import pytest

from evalcore.core.experiment import load_experiment
from evalcore.core.jev import read_answers, resolve_key
from evalcore.errors import EvalError
from evalcore.runner import decisions
from evalcore.runner.decisions import DecisionError, request_decisions
from fake_jev import KEY, nouls, serving

LIST = '[[items]]\nid = "x"\nquestion = "Doğru mu?"\n'


def _experiment(folder, section="\n[jev]\n", checklist=LIST):
    folder.experiment('[[arms]]\nid = "a"\nagent = "sahte"\n' + section)
    folder.agent("true")
    folder.task()
    if checklist:
        folder.write("tasks/g1/checklist.toml", checklist)
    return folder.root


def test_jev_is_off_unless_written_and_works_with_one_arm(folder):
    assert load_experiment(_experiment(folder, "")).jev is None
    jev = load_experiment(_experiment(folder)).jev
    assert (jev.model, jev.host, jev.key) == (
        "typesafe/jev-1.14",
        "openrouter.ai",
        "OPENROUTER_API_KEY",
    )


@pytest.mark.parametrize(
    ("section", "checklist", "problem"),
    [
        ("\n[jev]\n", "", "checklist.toml"),
        ("\n[jev]\n", "[[items]]\n", "madde kimliği"),
        ("\n[jev]\n", LIST + LIST, "birden çok"),
        ("\n[jev]\n", '[[items]]\nid = "x"\nquestion = " "\n', "question"),
        ("\n[jev]\nmodl = 'x'\n", LIST, "modl"),
        ('\n[jev]\nendpoint = "http://kotu.example/v1"\n', LIST, "https"),
        ('\n[jev]\nendpoint = "https://ad:sifre@x.example/v1"\n', LIST, "https"),
        ('\n[jev]\nendpoint = "https://x.example/v1?key=1"\n', LIST, "https"),
    ],
)
def test_wrong_jev_settings_are_said_before_the_experiment(folder, section, checklist, problem):
    with pytest.raises(EvalError, match=problem):
        load_experiment(_experiment(folder, section, checklist))


def test_key_written_into_the_file_is_refused_without_repeating_it(folder):
    written = "sk-or-" + "deneme-" * 3  # uydurma değer
    with pytest.raises(EvalError) as found:
        load_experiment(_experiment(folder, f'\n[jev]\nkey = "{written}"\n'))
    assert "değişkeninin adı" in str(found.value) and "sk-or" not in str(found.value)


def test_missing_or_broken_key_is_explained_without_showing_it(folder, monkeypatch):
    experiment = load_experiment(_experiment(folder))
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(EvalError, match="OPENROUTER_API_KEY"):
        resolve_key(experiment)
    monkeypatch.setenv("OPENROUTER_API_KEY", "iki\nsatir")
    with pytest.raises(EvalError) as found:
        resolve_key(experiment)
    assert "satir" not in str(found.value)


def test_answers_are_read_and_what_is_missing_stays_unknown():
    text = json.dumps(nouls(0.25, bir=0.5, iki=0.49, dort=1.2) | {"answers": {
        "bir": {"type": "noul", "noul": 0.5},
        "iki": {"type": "noul", "noul": 0.49},
        "dort": {"type": "noul", "noul": 1.2},
        "bes": {"type": "refusal"},
    }})  # fmt: skip
    found = read_answers(text, ["bir", "iki", "uc", "dort", "bes"])
    assert found["answers"] == {
        "bir": {"yes": True, "probability": 0.5},
        "iki": {"yes": False, "probability": 0.49},
        "uc": None,
        "dort": None,
        "bes": None,
    }
    assert found["cost_usd"] == 0.25 and found["tokens"]["input"] == 100
    assert found["failure"] is None


@pytest.mark.parametrize("text", ["", "[]", "olmadı", '{"answers": {}}', '{"answers": [1]}'])
def test_unreadable_answer_is_a_failure_not_a_no(text):
    found = read_answers(text, ["x"])
    assert found["failure"]["class"] == "tool" and found["answers"] == {"x": None}
    assert found["cost_usd"] is None and found["tokens"] is None


def test_key_travels_only_in_the_header_and_never_to_another_address():
    with serving(lambda request: nouls(x=1)) as other:
        with serving(lambda request: (307, other.endpoint)) as fake:
            with pytest.raises(DecisionError):
                request_decisions(fake.endpoint, KEY, {"a": 1})
        assert other.requests == []
    assert fake.headers[0]["Authorization"] == f"Bearer {KEY}" and KEY not in str(fake.requests)
    # Bu başlık olmadan TypeSafe büyük teslimi reddeder.
    sent = {name.lower(): value for name, value in fake.headers[0].items()}
    assert sent["typesafe-danger-zone-long-context"] == "true"


@pytest.mark.parametrize(
    ("status", "temporary", "account"),
    [(400, False, False), (401, False, True), (402, False, True), (429, True, False)],
)
def test_service_errors_are_sorted_and_the_key_is_masked(status, temporary, account):
    with serving(lambda request: (status, f"olmaz: {KEY}")) as fake:
        with pytest.raises(DecisionError) as found:
            request_decisions(fake.endpoint, KEY, {})
    assert (found.value.temporary, found.value.account) == (temporary, account)
    assert "olmaz: ***" in str(found.value) and KEY not in str(found.value)


def test_timeout_is_not_sent_again_and_unreachable_service_is_temporary(monkeypatch):
    monkeypatch.setattr(decisions, "TIMEOUT_SECONDS", 0.1)

    def slow(request):
        import time

        time.sleep(0.4)
        return {}

    with serving(slow) as fake, pytest.raises(DecisionError) as found:
        request_decisions(fake.endpoint, KEY, {})
    assert not found.value.temporary
    with pytest.raises(DecisionError) as found:
        request_decisions(fake.endpoint, KEY, {})  # servis kapandı
    assert found.value.temporary
