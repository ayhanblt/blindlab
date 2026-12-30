"""V0 pilotu: yalnızca ilk kol, ayrı kayıtlar ve görevin bandı. Docker'ın yerine geçen koşucuyla."""

import json
import re

import pytest

from blindlab.cli import main
from blindlab.core.engine import run_experiment
from blindlab.core.experiment import load_experiment
from blindlab.core.pilot import agent_runs_left, pilot_of
from blindlab.core.results import Results, load_results
from blindlab.errors import EvalError
from blindlab.report import pilot as report
from blindlab.report.prices import Price
from blindlab.report.summary import Ratio
from blindlab.studio.calibration import pilot_view
from fake_runner import failed_turn
from fake_runs import WRONG, run

ARMS = '[[arms]]\nid = "v0"\nagent = "sahte"\n[[arms]]\nid = "v1"\nagent = "sahte"\n'


@pytest.fixture
def ready(folder):
    """Hakem ve Jev açık, üç tekrarlı deney."""
    judge = '[judge]\nagent = "sahte"\n[jev]\n'
    folder.experiment(ARMS + judge, repeats=3)
    folder.task()
    folder.task("g2")
    folder.write("tasks/g1/checklist.toml", '[[items]]\nid = "m"\nquestion = "Doğru mu?"\n')
    folder.agent("true", extra='output = "codex"\n')
    return folder


def _pilot(folder, repeats=2):
    pilot = pilot_of(load_experiment(folder.root), repeats)
    return pilot, run_experiment(pilot, lambda progress: None)


def _files(root):
    return {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


def test_only_the_first_arm_runs_and_nothing_enters_the_main_results(ready, runner, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)  # Jev kapalı, anahtar aranmaz
    pilot, records = _pilot(ready)
    assert [(r["task"], r["arm"], r["repeat"]) for r in records] == [
        ("g1", "v0", 1),
        ("g2", "v0", 1),
        ("g1", "v0", 2),
        ("g2", "v0", 2),
    ]
    assert runner.calls == 4 and pilot.results == ready.results / "_pilot"
    assert [path.name for path in ready.results.iterdir()] == ["_pilot"]
    with pytest.raises(EvalError, match="raporlanacak koşu yok"):
        load_results(ready.results)
    assert main(["report", str(ready.root)]) == 2


def test_main_run_repeats_the_same_work_and_leaves_the_pilot_as_it_was(ready, runner):
    ready.experiment(f"{ARMS}", repeats=1, judge=False)
    pilot, _ = _pilot(ready, 1)
    before = _files(pilot.results)
    assert runner.calls == 2 and agent_runs_left(pilot) == 0

    experiment = load_experiment(ready.root)
    run_experiment(experiment, lambda progress: None)
    assert runner.calls == 6, "asıl deney pilotun koşusunu kendi koşusu saymamalı"
    assert _files(pilot.results) == before
    assert "_pilot" not in (ready.results / "current.json").read_text()
    main_files = {p: c for p, c in _files(ready.results).items() if "_pilot" not in p.parts}
    assert len(load_results(ready.results).runs) == 4

    # Sonradan yapılan pilot da asıl kayıtlara dokunmaz. Biten koşusu yeniden yapılmaz.
    assert agent_runs_left(pilot_of(experiment, 2)) == 2
    _pilot(ready, 2)
    assert runner.calls == 8
    after = {p: c for p, c in _files(ready.results).items() if "_pilot" not in p.parts}
    assert after == main_files


@pytest.mark.parametrize("repeats", [0, 3, True, "2", None])
def test_pilot_is_repeated_once_or_twice(ready, repeats):
    with pytest.raises(EvalError, match="1 veya 2"):
        pilot_of(load_experiment(ready.root), repeats)


@pytest.mark.parametrize(
    ("part", "whole", "label"),
    [(2, 2, "Tavan"), (1, 1, "Tavan"), (0, 2, "Taban"), (0, 1, "Taban"), (1, 2, "Orta bant")],
)
def test_band_of_a_task(part, whole, label):
    assert report.band_of(Ratio(part, whole)).label == label


def test_no_valid_run_has_no_band():
    assert report.band_of(Ratio(0, 0)) is None


def _rows(*runs, tasks=("g1",), prices=None):
    return report.rows(Results(2, tasks, ("a",), runs), prices or {})


def test_each_task_shows_its_own_counts_time_and_cost():
    tokens = {"input": 1_000_000, "cached_input": 0, "output": 100_000}
    listed = [run("g3", 1, seconds=4), run("g3", 2, seconds=6, test=WRONG)]
    for found in listed:
        found.record.update(tokens=tokens, requested_model="m", models=None)
    rows = _rows(
        run("g1", 1, cost=0.25, seconds=2),
        run("g1", 2, cost=0.5, seconds=4),
        run("g2", 1, test=WRONG),
        run("g2", 2, failure="timeout"),
        *listed,
        tasks=("g1", "g2", "g3"),
        prices={"m": Price(2.0, 0.2, 10.0)},
    )
    shown = [(r["success"], r["band"]["label"], r["median"], r["cost"], r["notes"]) for r in rows]
    assert shown == [
        ("%100.0 (2/2 koşu)", "Tavan", "3.0 sn (2 koşu)", "$0.7500 (2 koşu)", []),
        ("%0.0 (0/2 koşu)", "Taban", "30.5 sn (2 koşu)", "bilinmiyor (0/2 koşuda biliniyor)", []),
        ("%50.0 (1/2 koşu)", "Orta bant", "5.0 sn (2 koşu)", "$6.0000 (2 koşu)", []),
    ]


def test_band_waits_until_every_planned_run_counts():
    [row] = _rows(run("g1", 1), run("g1", 2, failure="provider"))
    assert row["success"] == "%100.0 (1/1 koşu)" and row["band"] is None
    assert "Dışarıda kalan koşu" in row["notes"][0] and "neden" in row["notes"][0]


def test_view_tells_how_many_runs_will_spend_quota(ready, runner):
    ready.agent("true", extra='network = true\noutput = "codex"\n')
    before = pilot_view(ready.root, None, None)
    assert (before["arm"], before["repeats"], before["started"]) == ("v0", 2, False)
    assert "kota harcar (4 koşu, ajan: sahte)" in before["warning"]
    assert "kota harcar (2 koşu" in pilot_view(ready.root, None, 1)["warning"]
    assert not ready.results.exists(), "bakmak kayıt oluşturmamalı"

    ready.agent("true", extra='output = "codex"\n')
    runner.steps = [failed_turn("Quota exceeded. Check your plan.")]
    with pytest.raises(EvalError, match="Deney durdu"):
        _pilot(ready, 1)
    stopped = pilot_view(ready.root, None, None)
    assert stopped["repeats"] == 1 and stopped["started"] and stopped["unfinished"]
    assert re.search(r"kota harcamaz \(2 koşu\)", stopped["warning"])
    _pilot(ready, 1)
    done = pilot_view(ready.root, None, None)
    assert not done["unfinished"] and "yeni model çağrısı yapılmaz" in done["warning"]
    assert "0 koşu" not in done["warning"]
    assert json.dumps(done)  # tarayıcıya olduğu gibi gider
    assert all("başarı testi yok" in row["notes"][0] and not row["band"] for row in done["rows"])
