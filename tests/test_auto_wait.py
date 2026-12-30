"""Kota dolunca bekleme: `run --auto-wait`. Docker'ın ve saatin yerine geçen parçalarla."""

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from blindlab import cli
from blindlab.agents.limits import claude_limit, codex_reset
from blindlab.agents.outputs import Problem, read_output
from blindlab.core import patience
from blindlab.core.engine import run_experiment
from blindlab.core.experiment import load_experiment
from blindlab.core.results import load_results
from blindlab.errors import QuotaReached
from blindlab.studio import worker
from blindlab.studio.background import Background
from blindlab.studio.sessions import Session
from fake_runner import failed_turn, outcome

NOW = datetime(2026, 12, 29, 21, 30, tzinfo=UTC)
QUOTA = "You’ve hit your usage limit. Upgrade to Pro (https://x), visit https://y"


@pytest.fixture
def clock(monkeypatch):
    """Beklemeyi anında geçirir. `slept`, beklenen saniyelerin listesidir."""

    class Clock(datetime):
        current, slept = NOW, []

        @classmethod
        def now(cls, tz=None):
            return cls.current.astimezone(tz)

    def sleep(seconds):
        Clock.slept.append(seconds)
        Clock.current += timedelta(seconds=seconds)

    Clock.current, Clock.slept = NOW, []
    monkeypatch.setattr(patience, "datetime", Clock)
    monkeypatch.setattr(patience.time, "sleep", sleep)
    monkeypatch.setattr(cli, "datetime", Clock)
    monkeypatch.setattr("blindlab.agents.outputs.datetime", Clock)
    monkeypatch.setattr("blindlab.errors.datetime", Clock)
    return Clock


@pytest.fixture
def ready(folder):
    folder.experiment()
    folder.task()
    folder.task("g2")
    folder.agent("true", extra='output = "codex"\n')
    return folder


def _start(folder, *options):
    return cli.main(["run", *options, str(folder.root)])


def test_waits_until_the_reset_and_continues_with_the_same_run(ready, runner, clock, capsys):
    runner.steps = [outcome(), failed_turn(f"{QUOTA} or try again at 11:05 PM.")]
    assert _start(ready, "--auto-wait") == 0
    assert clock.current == datetime(2026, 12, 29, 23, 6, tzinfo=UTC)
    assert max(clock.slept) <= 30, "bilgisayar uyursa saat sık sık okunmalı"
    said = capsys.readouterr().out
    local = clock.current.astimezone()
    assert (
        f"{local:%d.%m.%Y %H:%M} (yaklaşık 1 saat 36 dakika)" in said and "hit your usage" in said
    )

    assert runner.calls == 3 and len(ready.attempts("g1")) == 1
    limited, finished = (
        json.loads((path / "record.json").read_text())["failure"] for path in ready.attempts("g2")
    )
    assert limited["class"] == "provider" and finished is None


def test_waiting_does_not_change_the_score(ready, runner, clock, capsys):
    runner.steps = [failed_turn(QUOTA), failed_turn(QUOTA)]
    assert _start(ready, "--auto-wait") == 0
    results = load_results(ready.results)
    assert [(run.valid, run.failure) for run in results.runs] == [(True, None)] * 2
    table = dict(
        line.split("  ", 1) for line in capsys.readouterr().out.splitlines() if "  " in line
    )
    assert table["Geçerli koşu"].strip() == "2/2" and table["Dışarıda kalan"].strip() == "yok"


def test_unknown_or_past_reset_is_tried_again_at_intervals(ready, runner, clock, capsys):
    runner.steps = [failed_turn(QUOTA), failed_turn(f"{QUOTA} or try again at 1:00 PM.")]
    assert _start(ready, "--auto-wait") == 0
    assert clock.current - NOW == timedelta(minutes=30)
    assert capsys.readouterr().out.count("bilinmiyor, 15 dakika aralıkla deneniyor") == 2


def test_without_the_option_the_experiment_stops_and_names_it(ready, runner, clock, capsys):
    runner.steps = [failed_turn(QUOTA)]
    assert _start(ready) == 2
    error = capsys.readouterr().err
    assert "Deney durdu" in error and "--auto-wait" in error and "aynı komutla" in error
    assert runner.calls == 1 and clock.slept == []


@pytest.mark.parametrize(
    "message",
    [
        "unexpected status 401 Unauthorized: x",
        "To use Codex with your ChatGPT plan, upgrade to Plus: https://chatgpt.com/explore/plus.",
    ],
)
def test_account_problem_stops_at_once_even_when_waiting(ready, runner, clock, capsys, message):
    runner.steps = [failed_turn(message)]
    assert _start(ready, "--auto-wait") == 2
    assert runner.calls == 1 and clock.slept == []
    assert "Deney durdu" in capsys.readouterr().err


def test_ctrl_c_while_waiting_stops_and_the_same_command_resumes(
    ready, runner, clock, capsys, monkeypatch
):
    def interrupted(seconds):
        raise KeyboardInterrupt

    runner.steps = [outcome(), failed_turn(QUOTA)]
    with monkeypatch.context() as patch:
        patch.setattr(patience.time, "sleep", interrupted)
        assert _start(ready, "--auto-wait") == 130
    assert "devam eder" in capsys.readouterr().err
    assert _start(ready, "--auto-wait") == 0
    assert runner.calls == 3 and len(ready.attempts("g1")) == 1


def test_studio_shows_the_pause_and_then_the_run_again(ready, runner, clock, monkeypatch):
    runner.steps = [failed_turn(f"{QUOTA} or try again at 11:05 PM.")]
    monkeypatch.setattr(worker, "_work", lambda events, job: job())  # aynı süreçte yürüsün
    monkeypatch.setattr(Background, "__init__", lambda self, *args: vars(self).update(_stopping=0))
    session, seen = Session(ready.root, True), []

    class Events:
        def send(self, event):
            session._follow(event[1])
            seen.append((event[0], session.state, session.pause and session.pause.known))

    worker.run(Events(), ready.root, True)
    assert seen[:4] == [
        ("step", "running", None),
        ("pause", "waiting", True),
        ("pause", "running", None),
        ("progress", "running", None),
    ]
    assert clock.current == datetime(2026, 12, 29, 23, 6, tzinfo=UTC)


def test_studio_names_its_own_button_when_the_provider_stops_it(
    ready, runner, clock, monkeypatch, capsys
):
    runner.steps = [failed_turn(QUOTA)]
    monkeypatch.setattr(worker.signal, "signal", lambda *args: None)
    monkeypatch.setattr(worker, "_stop_with_parent", lambda: None)
    sent = []
    worker.run(SimpleNamespace(send=sent.append), ready.root, False)
    kind, state, message = sent[-1]
    assert (kind, state) == ("end", "failed") and "hit your usage limit" in message
    assert '"Devam et"' in message and "komut" not in message and "auto-wait" not in message

    runner.steps = [failed_turn("unexpected status 401 Unauthorized: x")]
    worker.run(SimpleNamespace(send=sent.append), ready.root, False)
    message = sent[-1][2]
    assert "401" in message and message.endswith(
        'Sorun çözülünce "Devam et" düğmesiyle kaldığı yerden devam eder.'
    )
    runner.steps = [failed_turn("unexpected status 401 Unauthorized: x")]
    assert _start(ready) == 2  # terminal kendi komutunu söylemeye devam eder
    assert capsys.readouterr().err.endswith(
        "Deney durdu. Sorun çözülünce aynı komutla kaldığı yerden devam eder.\n"
    )


def test_quota_renewed_while_other_runs_were_finishing_is_not_waited_for(clock):
    stop = QuotaReached("doldu", NOW + timedelta(minutes=10))
    clock.current += timedelta(minutes=20)
    patience.wait_for_quota(stop, lambda pause: None)
    assert clock.slept == []


def test_files_changed_while_waiting_are_used(ready, runner):
    runner.steps = [failed_turn(QUOTA)]
    ready.task("g1", ad="eski")

    def wait(stop):
        assert isinstance(stop, QuotaReached)
        ready.task("g1", ad="yeni")

    run_experiment(load_experiment(ready.root), lambda progress: None, wait=wait)
    first, second = ready.attempts("g1")
    assert first.parent != second.parent, "yeni dosyayla yapılan koşu eskisinin kaydına yazılmamalı"


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("x or try again at 11:05 PM.", datetime(2026, 12, 29, 23, 5, tzinfo=UTC)),
        ("x Try again at 12:10 AM.", datetime(2026, 12, 29, 0, 10, tzinfo=UTC)),
        ("x or try again at Jan 3rd, 2027 3:05 PM.", datetime(2027, 1, 3, 15, 5, tzinfo=UTC)),
        ("x or try again at Feb 31st, 2027 3:05 PM.", None),
        ("x or try again later.", None),
        (None, None),
    ],
)
def test_codex_reset_time(message, expected):
    assert codex_reset(message, NOW) == expected


def test_claude_reset_time():
    def event(**info):
        return {"type": "rate_limit_event", "rate_limit_info": info}

    allowed = event(status="allowed", resetsAt=1798486800)
    rejected = event(status="rejected", resetsAt=1798486800)
    moment = datetime(2026, 12, 28, 19, 40, tzinfo=UTC)
    assert datetime.fromtimestamp(1798486800, UTC) == moment
    assert claude_limit([allowed, rejected]) == (True, moment)
    assert claude_limit([rejected, allowed]) == (False, None)
    for broken in (event(status="rejected"), event(status="rejected", resetsAt="x")):
        assert claude_limit([broken]) == (True, None)
    assert claude_limit([{"type": "rate_limit_event"}]) == claude_limit([]) == (False, None)


def test_unfinished_output_reads_the_reset_time_in_its_own_format():
    limit = {"status": "rejected", "resetsAt": 1798486800}
    events = [
        {"type": "rate_limit_event", "rate_limit_info": limit},
        {"type": "error", "message": "x or try again at Jan 3rd, 2027 3:05 PM."},
    ]
    lines = [json.dumps(event) for event in events]
    expected = {
        "claude": datetime(2026, 12, 28, 19, 40, tzinfo=UTC),
        "codex": datetime(2027, 1, 3, 15, 5, tzinfo=UTC),
        "gemini": None,
        "agy": None,
    }
    assert {name: read_output(name, lines).resets_at for name in expected} == expected


@pytest.mark.parametrize(
    ("limit", "status", "waiting"),
    [
        ("rejected", 429, Problem.QUOTA),
        ("rejected", 500, Problem.TEMPORARY),
        ("allowed", 429, Problem.TEMPORARY),
    ],
)
def test_unfinished_claude_waits_for_the_quota_only_when_it_was_rejected(limit, status, waiting):
    info = {"status": limit, "resetsAt": 1798486800}
    retry = {"type": "system", "subtype": "api_retry", "error": "rate_limit"}
    events = [
        {"type": "rate_limit_event", "rate_limit_info": info},
        retry | {"error_status": status},
    ]
    report = read_output("claude", [json.dumps(event) for event in events])
    moment = datetime(2026, 12, 28, 19, 40, tzinfo=UTC) if limit == "rejected" else None
    assert (report.waiting, report.resets_at) == (waiting, moment)
