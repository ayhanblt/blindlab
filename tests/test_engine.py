"""Kayıt ve yeniden deneme kuralları. Docker'ın yerine geçen koşucuyla."""

import json

import pytest

from blindlab.core.engine import run_experiment
from blindlab.core.experiment import load_experiment
from blindlab.core.records import results_lock, write_record
from blindlab.core.results import load_results
from blindlab.errors import DeliveryTooLarge, DockerError, DockerUnavailable, EvalError
from blindlab.runner import docker, jobs, tester
from fake_runner import failed_turn, outcome


def _run(folder):
    return run_experiment(load_experiment(folder.root), lambda progress: None)


@pytest.fixture
def ready(folder):
    folder.experiment()
    folder.task(ad="x")
    folder.agent("true")
    return folder


def test_infra_error_is_retried_and_its_record_stays(ready, runner):
    runner.steps = [DockerError("disk")]
    [record] = _run(ready)
    assert record["failure"] is None and record["attempt"] == 2
    first = json.loads((ready.attempts()[0] / "record.json").read_text())
    assert first["failure"] == {"class": "infra", "detail": "disk"}


def test_lasting_infra_error_is_excluded_and_tried_again_next_time(ready, runner):
    runner.steps = [DockerError("disk")] * 3
    [record] = _run(ready)
    assert record["failure"]["class"] == "infra" and runner.calls == 3
    [record] = _run(ready)
    assert record["failure"] is None and record["attempt"] == 4


@pytest.mark.parametrize(
    "error", [OSError(28, "No space left on device"), DeliveryTooLarge("No space left: 2 GB")]
)
def test_lasting_file_problem_is_recorded_once_and_the_next_task_runs(ready, runner, error):
    ready.task("g2")
    runner.steps = [error]
    first, second = _run(ready)
    assert first["failure"]["class"] == "infra" and "No space left" in first["failure"]["detail"]
    assert second["failure"] is None
    assert runner.calls == 2


def test_docker_shutdown_stops_the_experiment(ready, runner, monkeypatch):
    def run_job(*args):
        def closed(image):
            raise DockerUnavailable("kapalı")

        monkeypatch.setattr(docker, "resolve_image", closed)
        raise DockerError("bağlantı koptu")

    monkeypatch.setattr(jobs, "run_job", run_job)
    with pytest.raises(DockerUnavailable):
        _run(ready)
    assert len(ready.attempts()) == 1


@pytest.mark.parametrize(
    ("ended", "expected"),
    [(outcome(exit_code=1), "tool"), (outcome(exit_code=137, timed_out=True), "timeout")],
)
def test_agent_failures_are_not_retried(ready, runner, ended, expected):
    runner.steps = [ended]
    assert _run(ready)[0]["failure"]["class"] == expected
    assert _run(ready)[0]["failure"]["class"] == expected
    assert runner.calls == 1


@pytest.fixture
def codex_like(ready):
    ready.agent("true", extra='output = "codex"\n')
    return ready


def test_temporary_provider_error_is_retried_and_leaves_the_denominator(codex_like, runner):
    runner.steps = [failed_turn("exceeded retry limit, last status: 429 Too Many Requests")] * 3
    [record] = _run(codex_like)
    assert record["failure"]["class"] == "provider" and runner.calls == 3
    [record] = _run(codex_like)
    assert record["failure"] is None and record["attempt"] == 4


@pytest.mark.parametrize(
    "message", ["Quota exceeded. Check your plan.", "unexpected status 401 Unauthorized: x"]
)
def test_quota_and_login_problems_stop_the_experiment(codex_like, runner, message):
    codex_like.task("g2")
    runner.steps = [failed_turn(message)]
    with pytest.raises(EvalError, match="Deney durdu"):
        _run(codex_like)
    [attempt] = codex_like.attempts()
    failure = json.loads((attempt / "record.json").read_text())["failure"]
    assert failure["class"] == "provider" and message in failure["detail"]
    assert runner.calls == 1
    assert all(record["failure"] is None for record in _run(codex_like))


def test_time_lost_to_the_provider_is_not_the_agents_failure(codex_like, runner):
    slow = outcome(exit_code=137, timed_out=True)
    stuck = json.dumps({"type": "error", "message": "Reconnecting... 2/5 (status 503)"})
    recovered = json.dumps({"type": "item.completed", "item": {"type": "agent_message"}})
    runner.steps = [(stuck, slow)]
    [record] = _run(codex_like)
    assert record["failure"] is None and record["attempt"] == 2
    first = json.loads((codex_like.attempts()[0] / "record.json").read_text())
    assert first["failure"]["class"] == "provider" and "sınırı aşıldı" in first["failure"]["detail"]

    codex_like.task("g2")
    runner.steps = [(f"{stuck}\n{recovered}", slow)]
    assert _run(codex_like)[1]["failure"]["class"] == "timeout"


@pytest.mark.parametrize(
    "cut",
    [
        ("", outcome(output_cut=True)),
        ('{"type":"turn.started"}\n{"type":"tu', outcome()),
        ('{"type":"error","message":"quota exceeded"}', outcome(output_cut=True)),
    ],
)
def test_cut_output_is_an_infra_error_and_retried(codex_like, runner, cut):
    runner.steps = [cut]
    [record] = _run(codex_like)
    assert record["failure"] is None and record["attempt"] == 2
    first = json.loads((codex_like.attempts()[0] / "record.json").read_text())
    assert first["failure"]["class"] == "infra"


def test_unknown_usage_is_null_and_reported_usage_is_recorded(codex_like, runner):
    codex_like.experiment(repeats=2)
    usage = {"input_tokens": 100, "cached_input_tokens": 30, "output_tokens": 7}
    runner.steps = [(json.dumps({"type": "turn.completed", "usage": usage}), outcome())]
    known, unknown = _run(codex_like)
    assert known["tokens"] == {"input": 100, "cached_input": 30, "output": 7}
    assert unknown["tokens"] is None
    assert known["cost_usd"] is None and known["models"] is None


def test_missing_credential_is_told_before_any_run(ready, runner, monkeypatch):
    monkeypatch.delenv("SAHTE_ANAHTAR", raising=False)
    ready.agent("true", extra='[credentials]\nSAHTE_ANAHTAR = "deneme anahtarı"\n')
    with pytest.raises(EvalError, match="SAHTE_ANAHTAR ortam değişkenini ayarla"):
        _run(ready)
    assert runner.calls == 0 and ready.attempts() == []


def test_changing_the_credential_does_not_repeat_finished_runs(ready, runner, monkeypatch):
    ready.agent("true", extra='[credentials]\nSAHTE_ANAHTAR = ""\n')
    for value in ("birinci-anahtar", "ikinci-anahtar"):
        monkeypatch.setenv("SAHTE_ANAHTAR", value)
        [record] = _run(ready)
    assert runner.calls == 1 and record["access"] == "SAHTE_ANAHTAR"


def test_only_changed_inputs_run_again(ready, runner, monkeypatch):
    monkeypatch.setattr(tester, "require_programs", lambda *args: None)
    monkeypatch.setattr(tester, "run_check", lambda *args: tester.Verdict(True))
    _run(ready)
    ready.hidden_tests(gizli="gizli test ajanın girdisi değildir")
    ready.experiment(repeats=2)
    _run(ready)
    assert runner.calls == 2
    ready.write("tasks/g1/start/ad", "y")
    _run(ready)
    assert runner.calls == 4
    assert len(ready.attempts()) == 4


def test_interrupted_testing_resumes_without_running_the_agent_again(ready, runner, monkeypatch):
    monkeypatch.setattr(tester, "require_programs", lambda *args: None)
    ready.hidden_tests(gizli="")

    def stopped(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(tester, "run_check", stopped)
    with pytest.raises(KeyboardInterrupt):
        _run(ready)
    [result] = load_results(ready.results).runs
    assert not result.done and result.passed is None

    monkeypatch.setattr(tester, "run_check", lambda *args: tester.Verdict(True))
    _run(ready)
    [result] = load_results(ready.results).runs
    assert result.passed is True and runner.calls == 1


def test_environment_values_are_not_recorded(ready, runner):
    ready.experiment('[[arms]]\nid = "a"\nagent = "sahte"\nenv = { ANAHTAR = "cok-gizli" }\n')
    _run(ready)
    text = "".join(p.read_text() for p in ready.results.rglob("record.json"))
    assert "ANAHTAR" in text and "cok-gizli" not in text


def test_finished_record_cannot_be_overwritten(tmp_path):
    write_record(tmp_path, {"a": 1})
    with pytest.raises(FileExistsError):
        write_record(tmp_path, {"a": 2})
    assert json.loads((tmp_path / "record.json").read_text()) == {"a": 1}


def test_same_experiment_cannot_run_twice_at_once(tmp_path):
    with results_lock(tmp_path), pytest.raises(EvalError, match="başka bir pencerede"):
        with results_lock(tmp_path):
            pass
