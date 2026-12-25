"""Kayıt ve yeniden deneme kuralları. Docker'ın yerine geçen koşucuyla."""

import json

import pytest

from evalcore.core.engine import run_experiment
from evalcore.core.experiment import load_experiment
from evalcore.core.records import results_lock, write_record
from evalcore.errors import DockerError, DockerUnavailable, EvalError
from evalcore.runner import docker


def _outcome(**changes):
    values = {
        "exit_code": 0,
        "timed_out": False,
        "out_of_memory": False,
        "started_at": "2026-01-01T00:00:00+00:00",
        "finished_at": "2026-01-01T00:00:01+00:00",
        "seconds": 1.0,
        "delivery": {},
        "skipped": [],
    }
    return docker.Outcome(**(values | changes))


@pytest.fixture
def runner(monkeypatch):
    """`steps` listesindeki sonuçları sırayla verir, bitince başarılı sonuç döndürür."""

    class Runner:
        steps: list = []
        calls = 0

    def run_job(job, folder, owner):
        Runner.calls += 1
        step = Runner.steps.pop(0) if Runner.steps else _outcome()
        if isinstance(step, Exception):
            raise step
        return step

    Runner.steps, Runner.calls = [], 0
    monkeypatch.setattr(docker, "resolve_image", lambda image: "sha256:1")
    monkeypatch.setattr(docker, "remove_leftovers", lambda owner: 0)
    monkeypatch.setattr(docker, "program_version", lambda *args: "sahte 1")
    monkeypatch.setattr(docker, "run_job", run_job)
    return Runner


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


def test_full_disk_is_recorded_once_and_the_next_task_runs(ready, runner):
    ready.task("g2")
    runner.steps = [OSError(28, "No space left on device")]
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

    monkeypatch.setattr(docker, "run_job", run_job)
    with pytest.raises(DockerUnavailable):
        _run(ready)
    assert len(ready.attempts()) == 1


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [(_outcome(exit_code=1), "tool"), (_outcome(exit_code=137, timed_out=True), "timeout")],
)
def test_agent_failures_are_not_retried(ready, runner, outcome, expected):
    runner.steps = [outcome]
    assert _run(ready)[0]["failure"]["class"] == expected
    assert _run(ready)[0]["failure"]["class"] == expected
    assert runner.calls == 1


def test_only_changed_inputs_run_again(ready, runner):
    _run(ready)
    ready.write("tasks/g1/tests/gizli.py", "gizli test ajanın girdisi değildir")
    ready.experiment(repeats=2)
    _run(ready)
    assert runner.calls == 2
    ready.write("tasks/g1/start/ad", "y")
    _run(ready)
    assert runner.calls == 4
    assert len(ready.attempts()) == 4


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
