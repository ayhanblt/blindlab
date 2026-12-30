"""Paralel koşu: `run --parallel`. Docker'ın yerine geçen, koşuları birbirini bekleten koşucuyla."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from blindlab.core.engine import run_experiment
from blindlab.core.experiment import load_experiment
from blindlab.core.records import Attempts
from blindlab.core.results import load_results
from blindlab.errors import DockerError, EvalError, Halted, QuotaReached
from blindlab.runner import stopping, tester
from fake_runner import failed_turn

QUOTA = "You’ve hit your usage limit, try again at Jan {day}, 2099 3:05 PM."
LIMIT = 10  # saniye. Koşular gerçekten birlikte sürmüyorsa test burada kalır


def _run(folder, parallel, report=lambda progress: None, **options):
    return run_experiment(load_experiment(folder.root), report, parallel=parallel, **options)


def _failures(folder, task, arm):
    records = [json.loads((a / "record.json").read_text()) for a in folder.attempts(task, arm)]
    return [record["failure"] and record["failure"]["class"] for record in records]


@pytest.mark.parametrize("parallel", [2, 3])
def test_runs_overlap_and_every_record_is_kept(six_runs, crew, monkeypatch, parallel):
    monkeypatch.setattr(tester, "require_programs", lambda *args: None)
    monkeypatch.setattr(tester, "run_check", lambda *args: tester.Verdict(True))
    six_runs.hidden_tests("g1", gizli="")
    six_runs.hidden_tests("g2", gizli="")
    together = threading.Barrier(parallel)
    found = crew(lambda name: together.wait(LIMIT) and None)
    heard, threads = [], set()

    def starting(step):
        threads.add(threading.get_ident())
        if step.task == "g2":  # dosya deney sürerken değişir, current.json o sırada yazılır
            six_runs.task("g2", ad="yeni")

    def report(progress):
        threads.add(threading.get_ident())
        json.loads((six_runs.results / "current.json").read_text())
        heard.append((progress.index, progress.total))

    records = _run(six_runs, parallel, report, starting=starting)
    assert found.peak == parallel and len(found.started) == 6
    assert heard == [(index, 6) for index in range(1, 7)]
    assert threads == {threading.get_ident()}, "haberler tek iş parçacığından gelmeli"
    current = (six_runs.results / "current.json").read_bytes()
    entries = json.loads(current)["runs"]
    expected = [(e["task"], e["arm"], e["repeat"]) for e in entries]
    assert [(r["task"], r["arm"], r["repeat"]) for r in records] == expected
    assert len(set(expected)) == 6
    assert all(run.passed for run in load_results(six_runs.results).runs)

    # Sıralı motor hepsini bitmiş bulur ve aynı dosyayı yazar.
    reused = []
    _run(six_runs, 1, lambda progress: reused.append(progress.reused))
    assert reused == [True] * 6 and len(found.started) == 6
    assert (six_runs.results / "current.json").read_bytes() == current


def test_full_quota_starts_nothing_new_and_keeps_the_open_run(six_runs, crew):
    both, told = threading.Barrier(2), threading.Event()

    def act(name):
        both.wait(LIMIT)
        if name == "g1/a":
            return failed_turn(QUOTA.format(day="3rd"))
        assert told.wait(LIMIT), "kota haberi, süren koşu bitmeden gelmeli"

    found, held = crew(act), []

    def holding(event):
        held.append((event.step.arms, event.running, "usage limit" in event.reason))
        told.set()

    with pytest.raises(QuotaReached):
        _run(six_runs, 2, holding=holding)
    assert sorted(found.started) == ["g1/a", "g1/b"] and held == [(("a",), 1, True)]
    assert (_failures(six_runs, "g1", "a"), _failures(six_runs, "g1", "b")) == (
        ["provider"],
        [None],
    )
    assert found.open == 0

    crew(lambda name: None)
    _run(six_runs, 2)
    assert found.started.count("g1/b") == 1 and len(found.started) == 7
    assert all(run.valid for run in load_results(six_runs.results).runs)


def test_runs_that_hit_the_same_quota_wait_once_together(six_runs, crew):
    first_three, both_held = threading.Barrier(3), threading.Event()
    days, waited, held = {"g1/a": "3rd", "g1/b": "5th"}, [], []

    def act(name):
        if not waited:
            first_three.wait(LIMIT)
            if day := days.get(name):
                return failed_turn(QUOTA.format(day=day))
            assert both_held.wait(LIMIT)  # g1/c kotadan sonra da sürer ve biter

    found = crew(act)

    def wait(stop):
        waited.append((stop.resets_at.day, found.open, len(found.started)))

    def holding(event):
        held.append(event.running)
        if len(held) == 2:
            both_held.set()

    _run(six_runs, 3, wait=wait, holding=holding)
    assert held[-1] == 1 and len(six_runs.attempts("g1", "c")) == 1
    assert waited == [(5, 0, 3)], "bir kez, en geç yenilenen için, açık koşu yokken beklenmeli"
    assert _failures(six_runs, "g1", "a") == _failures(six_runs, "g1", "b") == ["provider", None]
    assert len(found.started) == 8 and found.peak == 3
    assert all(run.valid for run in load_results(six_runs.results).runs)


def test_problem_that_waiting_cannot_solve_stops_even_if_the_quota_is_full(six_runs, crew):
    both = threading.Barrier(2)

    def act(name):
        both.wait(LIMIT)
        login = "unexpected status 401 Unauthorized: x"
        return failed_turn(QUOTA.format(day="3rd") if name == "g1/a" else login)

    found = crew(act)
    with pytest.raises(Halted, match="401"):
        _run(six_runs, 2, wait=lambda stop: pytest.fail("beklenmemeli"))
    assert len(found.started) == 2


def test_temporary_docker_error_repeats_only_its_own_run(six_runs, crew):
    both, failed = threading.Barrier(2), []

    def act(name):
        if name in ("g1/a", "g1/b") and not failed:
            both.wait(LIMIT)
        if name == "g1/b" and not failed:
            failed.append(name)
            raise DockerError("bağlantı koptu")

    found = crew(act)
    _run(six_runs, 2)
    assert _failures(six_runs, "g1", "b") == ["infra", None] and len(found.started) == 7


def test_stopping_closes_every_open_run_and_resumes(six_runs, crew):
    all_open, closed = threading.Barrier(3), []

    class Client:
        """Kabı bekleyen Docker komutunun yerine geçer."""

        def __init__(self):
            self.killed = threading.Event()

        def kill(self):
            self.killed.set()

    def act(name):
        all_open.wait(LIMIT)
        if name == "g1/a":
            return
        client = Client()
        with stopping.current().watching(client):
            if client.killed.wait(LIMIT):  # durdurma işçiye ulaştı
                closed.append(name)

    found = crew(act)

    def stop(progress):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        _run(six_runs, 3, stop)
    assert sorted(closed) == ["g1/b", "g1/c"] and found.open == 0
    assert not any(
        (a / "record.json").exists() for arm in "bc" for a in six_runs.attempts("g1", arm)
    )
    crew(lambda name: None)
    _run(six_runs, 3)
    assert found.started.count("g1/a") == 1
    assert all(run.valid for run in load_results(six_runs.results).runs)


def test_attempts_asked_at_the_same_time_get_different_folders(tmp_path):
    attempts, start = Attempts(tmp_path / "kosu"), threading.Barrier(8)

    def ask(_):
        start.wait(LIMIT)
        return [attempts.new_attempt() for _ in range(5)]

    with ThreadPoolExecutor(8) as pool:
        given = [path for paths in pool.map(ask, range(8)) for path in paths]
    assert len(set(given)) == 40 and attempts.all() == sorted(given, key=lambda p: int(p.name[8:]))


@pytest.mark.parametrize("parallel", [0, 5, True, "2", None])
def test_parallel_has_an_upper_limit(six_runs, crew, parallel):
    found = crew(lambda name: None)
    with pytest.raises(EvalError, match="en az 1, en çok 4"):
        _run(six_runs, parallel)
    assert found.started == [] and not six_runs.results.exists()
