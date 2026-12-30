"""Paralel koşunun terminalde ve Studio'da görünüşü. Docker'ın yerine geçen koşucuyla."""

import threading

from blindlab import cli
from blindlab.core.engine import run_experiment
from blindlab.core.experiment import load_experiment
from blindlab.studio.background import Background
from blindlab.studio.monitor import session_view
from blindlab.studio.sessions import Session
from fake_runner import failed_turn

QUOTA = "You’ve hit your usage limit, try again at Jan 3rd, 2099 3:05 PM."
LIMIT = 10  # saniye


def test_command_line_option(six_runs, crew, capsys):
    both = threading.Barrier(2)
    found = crew(lambda name: both.wait(LIMIT) and None)
    assert cli.main(["run", "--parallel", "2", str(six_runs.root)]) == 0
    said = capsys.readouterr().out
    assert "6 koşu, aynı anda en çok 2" in said and "[6/6]" in said and found.peak == 2
    assert cli.main(["run", "--parallel", "5", str(six_runs.root)]) == 2
    assert "en çok 4" in capsys.readouterr().err


def test_studio_lists_every_open_run(six_runs, crew, monkeypatch):
    monkeypatch.setattr(Background, "__init__", lambda self, *args: vars(self).update(_stopping=0))
    monkeypatch.setattr(Background, "view", lambda self: {})
    monkeypatch.setattr(Background, "active", True)
    session, seen = Session(six_runs.root, True, parallel=2), []
    both, told = threading.Barrier(2), threading.Event()

    def act(name):
        if len(found.started) <= 2:
            both.wait(LIMIT)
            if name == "g1/a":
                return failed_turn(QUOTA)
            assert told.wait(LIMIT)

    found = crew(act)

    def follow(event):
        session._follow(event)
        view = session_view(session)
        seen.append(([step["arms"][0] for step in view["steps"]], view["held"] and view["held"][0]))
        if view["held"]:
            told.set()

    run_experiment(
        load_experiment(six_runs.root), follow, follow, lambda stop: follow(None), 2, follow
    )
    line = "Yeni koşu başlatılmıyor, süren 1 koşunun bitmesi bekleniyor."
    assert seen[:7] == [
        (["a"], None),
        (["a", "b"], None),
        (["b"], line),
        ([], line),  # süren koşu da bitti, şimdi beklenir
        ([], None),
        (["a"], None),  # kotaya takılan koşu önce
        (["a", "c"], None),
    ]
    assert seen[-1] == ([], None) and session_view(session)["parallel"] == 2
