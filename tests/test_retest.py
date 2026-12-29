"""`blindlab retest`: saklanan teslim yeniden test edilir; ajan, hakem ve Jev çalışmaz."""

import json

import pytest

from blindlab.cli import main
from blindlab.core.audits import AuditState
from blindlab.core.comparisons import State
from blindlab.core.engine import run_experiment
from blindlab.core.experiment import load_experiment
from blindlab.core.results import load_results
from blindlab.errors import DockerError
from blindlab.runner import jobs, tester
from fake_jev import KEY, nouls, serving
from fake_judge import BY_ARM, JUDGE, LONGER, asks, setup
from fake_runner import outcome


@pytest.fixture
def ready(folder, runner, monkeypatch):
    """İki görev koşuldu, ikisi de testi geçti. Ajanın girişi artık yok."""
    folder.experiment()
    folder.agent("true", extra='[credentials]\nSAHTE_ANAHTAR = ""\n')
    for task in ("g1", "g2"):
        folder.task(task)
        folder.hidden_tests(task, cevap="eski")
    _verdicts(monkeypatch, eski=True)
    monkeypatch.setattr(tester, "require_programs", lambda *args: None)
    monkeypatch.setenv("SAHTE_ANAHTAR", "deneme-anahtari")
    run_experiment(load_experiment(folder.root), lambda progress: None)
    monkeypatch.delenv("SAHTE_ANAHTAR")

    def forbidden(*args):
        raise AssertionError("ajan programı sorulmamalı")

    monkeypatch.setattr(jobs, "program_version", forbidden)
    return folder


def _verdicts(monkeypatch, **by_script):
    """Test betiğinin içeriği → kararı. Çalışan testlerin görevini de sırayla yazar."""
    ran = []

    def run_check(check, bench, place):
        ran.append(bench.tests.parent.name)
        found = by_script[(bench.tests / f"{check.id}.sh").read_text()]
        if found is KeyboardInterrupt:
            raise found
        return tester.Verdict(found, "" if found else "yeni test kaldı")

    monkeypatch.setattr(tester, "run_check", run_check)
    return ran


def _passed(folder):
    return [run.passed for run in load_results(folder.results).runs]


def _saved(folder):
    return (folder.results / "current.json").read_bytes()


def test_changed_test_reaches_the_report_without_running_the_agent(
    ready, runner, monkeypatch, capsys
):
    calls, before = runner.calls, ready.attempts() + ready.attempts("g2")
    old = {path: path.read_bytes() for path in ready.results.glob("g*/**/record.json")}
    assert main(["report", str(ready.root)]) == 0
    before_page = (ready.results / "report.html").read_text()
    ran = _verdicts(monkeypatch, eski=True, yeni=False)
    ready.hidden_tests("g1", cevap="yeni")
    assert main(["retest", str(ready.root)]) == 0
    assert "yeni test kaldı" in capsys.readouterr().out
    assert before_page != (page := (ready.results / "report.html").read_text())
    assert "%50.0" in page and "%100.0" in before_page

    assert runner.calls == calls and ready.attempts() + ready.attempts("g2") == before
    assert ran == ["g1"], "testi değişmeyen görev yeniden test edilmez"
    assert _passed(ready) == [False, True]
    assert all(path.read_bytes() == text for path, text in old.items())
    assert len(list(ready.attempts()[0].glob("tests-*"))) == 2

    # `run` aynı klasörleri bulur: ne ajan ne test yeniden çalışır.
    monkeypatch.setenv("SAHTE_ANAHTAR", "deneme-anahtari")
    monkeypatch.setattr(jobs, "program_version", lambda *args: "sahte 1")
    saved = json.loads(_saved(ready))
    run_experiment(load_experiment(ready.root), lambda progress: None)
    assert json.loads(_saved(ready)) == saved and runner.calls == calls and ran == ["g1"]


def test_edited_experiment_still_retests_the_stored_deliveries(ready, runner, monkeypatch):
    """İstem ve kollar değişse de raporda duran koşular kaybolmaz, yenileri de başlatılmaz."""
    _verdicts(monkeypatch, eski=True, yeni=False)
    ready.task("g1", prompt="bambaşka istem")
    ready.experiment('[[arms]]\nid = "baska"\nagent = "sahte"\n', repeats=3)
    ready.hidden_tests("g1", cevap="yeni")
    calls = runner.calls
    assert main(["retest", str(ready.root)]) == 0
    assert runner.calls == calls and _passed(ready) == [False, True]


def test_unfinished_run_is_left_alone(ready, runner, monkeypatch):
    ready.task("g2", prompt="yeni istem")
    monkeypatch.setenv("SAHTE_ANAHTAR", "deneme-anahtari")
    monkeypatch.setattr(jobs, "program_version", lambda *args: "sahte 1")
    runner.steps = [DockerError("disk")] * 3
    run_experiment(load_experiment(ready.root), lambda progress: None)
    calls, ran = runner.calls, _verdicts(monkeypatch, yeni=True)
    for task in ("g1", "g2"):
        ready.hidden_tests(task, cevap="yeni")
    assert main(["retest", str(ready.root)]) == 0
    assert ran == ["g1"] and runner.calls == calls
    first, second = load_results(ready.results).runs
    assert first.passed is True and second.failure["class"] == "infra"


def test_interrupted_retest_keeps_the_old_report_and_resumes(ready, monkeypatch, capsys):
    saved = _saved(ready)
    for task in ("g1", "g2"):
        ready.hidden_tests(task, cevap=f"yeni-{task}")
    _verdicts(monkeypatch, **{"yeni-g1": False, "yeni-g2": KeyboardInterrupt})
    assert main(["retest", str(ready.root)]) == 130
    assert _saved(ready) == saved and _passed(ready) == [True, True]

    ran = _verdicts(monkeypatch, **{"yeni-g1": False, "yeni-g2": True})
    assert main(["retest", str(ready.root)]) == 0
    assert ran == ["g2"] and _passed(ready) == [False, True]
    assert "(önceden yapılmış)" in capsys.readouterr().out


def test_undecided_test_is_said_with_the_exit_code(ready, monkeypatch):
    _verdicts(monkeypatch, eski=True, yeni=None)
    ready.hidden_tests("g1", cevap="yeni")
    assert main(["retest", str(ready.root)]) == 1
    assert _passed(ready) == [None, True]


def test_nothing_to_retest_is_an_error(folder, runner, capsys):
    folder.experiment()
    folder.task()
    folder.agent("true")
    assert main(["retest", str(folder.root)]) == 2
    assert "raporlanacak koşu yok" in capsys.readouterr().err
    runner.steps = [outcome()]
    run_experiment(load_experiment(folder.root), lambda progress: None)
    saved = _saved(folder)
    assert main(["retest", str(folder.root)]) == 2
    assert "Yeniden test edilecek koşu yok" in capsys.readouterr().err
    assert _saved(folder) == saved and runner.calls == 1


@pytest.mark.docker
def test_judge_and_jev_answers_stay_unless_their_evidence_changed(folder, monkeypatch):
    monkeypatch.setenv("SAHTE_JEV", KEY)
    with serving(lambda request: nouls(dolu=1)) as fake:
        setup(folder, LONGER, BY_ARM, section=JUDGE + fake.section())
        folder.write("tasks/g1/checklist.toml", '[[items]]\nid = "dolu"\nquestion = "Dolu mu?"\n')
        _tests(folder, check="true", evidence="echo bir")
        assert main(["run", str(folder.root)]) == 0
        asked, requests = asks(folder), len(fake.requests)
        assert (len(asked), requests) == (2, 2) and _states(folder) == _DECIDED

        monkeypatch.delenv("SAHTE_JEV")
        started = []
        monkeypatch.setattr(jobs, "run_job", lambda *args: started.append(args))
        long = "[ $(wc -l < /workspace/cevap) = 2 ] || exit 1"
        for check, evidence, passed, states in (
            ("true # aynı", "echo bir", [True, True], _DECIDED),
            ("true", "echo iki", [True, True], (State.WAITING, {AuditState.WAITING})),
            (long, "echo iki", [True, False], (State.FAILED, {AuditState.WAITING})),
        ):
            _tests(folder, check, evidence)
            assert main(["retest", str(folder.root)]) == 0
            assert _passed(folder) == passed and _states(folder) == states
        assert started == [] and asks(folder) == asked and len(fake.requests) == requests
    assert folder.containers() == []


_DECIDED = State.DECIDED, {AuditState.DECIDED}


def _tests(folder, check, evidence):
    folder.write(
        "tasks/g1/tests/tests.toml",
        f"[[tests]]\nid = 'cevap'\ncheck = ['sh', '-c', '{check}']\n"
        f"[[evidence]]\nid = 'ekran'\nrun = ['sh', '-c', '{evidence}']\n",
    )


def _states(folder):
    results = load_results(folder.results)
    return results.comparisons[0].state, {audit.state for audit in results.audits}


@pytest.mark.docker
def test_missing_image_is_said_before_testing(folder, capsys):
    folder.experiment()
    folder.task()
    folder.agent("true")
    folder.hidden_tests(cevap="exit 0")
    assert main(["run", str(folder.root)]) == 0
    folder.hidden_tests(cevap="exit 1")
    saved = _saved(folder)
    [attempt] = folder.attempts()
    record = json.loads((attempt / "record.json").read_text())
    gone = "sha256:" + "0" * 64
    record["image"]["id"] = gone
    (attempt / "record.json").write_text(json.dumps(record))
    assert main(["retest", str(folder.root)]) == 2
    assert "Docker imajı bulunamadı" in capsys.readouterr().err
    assert _saved(folder) == saved and len(list(attempt.glob("tests-*"))) == 1
