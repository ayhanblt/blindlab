"""Paralel koşu, gerçek kaplarla: ayrı ağ kapıları, durdurma ve Studio."""

import signal
import subprocess
import sys
import time

import pytest

from blindlab.core.results import load_results
from blindlab.runner.docker import owner_label
from conftest import IMAGE
from studio_client import opened

pytestmark = pytest.mark.docker

ARMS = '[[arms]]\nid = "a"\nagent = "sahte"\n[[arms]]\nid = "b"\nagent = "sahte"\n'


def _wait(condition, seconds=20):
    limit = time.monotonic() + seconds
    while not (found := condition()):
        assert time.monotonic() < limit, "beklenen durum oluşmadı"
        time.sleep(0.1)
    return found


def _docker(*args):
    return subprocess.check_output(["docker", *args], text=True).split()


def _open_agents(folder, count):
    """Aynı anda çalışan ajan kapları. Dosyaları gelene kadar bitmedikleri için sayı kesindir."""
    label = f"label={owner_label(folder.results)}"
    found = _docker("ps", "--quiet", "--filter", label, "--filter", f"ancestor={IMAGE}")
    return found if len(found) == count else None


@pytest.fixture
def waiting(folder):
    """Ajan, kabında `/tmp/devam` dosyası oluşana kadar bitmez. İnternete açıktır."""
    folder.experiment(ARMS, judge=False)
    folder.task()
    folder.hidden_tests(var='[ "$(cat /workspace/sonuc)" = bitti ] || exit 1')
    script = "while [ ! -e /tmp/devam ]; do sleep 0.1; done; echo bitti > sonuc"
    folder.agent(script, extra="network = true\n")
    return folder


def _start(folder, *options):
    return subprocess.Popen(
        [sys.executable, "-m", "blindlab", "run", "--parallel", "2", *options, str(folder.root)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_two_agents_run_at_once_behind_their_own_gates(waiting):
    process = _start(waiting)
    agents = _wait(lambda: _open_agents(waiting, 2))
    form = "{{.HostConfig.NetworkMode}}"
    gates = _docker("inspect", "--format", form, *agents)
    assert len(set(gates)) == 2 and all(gate.startswith("container:") for gate in gates)
    assert len(waiting.containers()) == 4
    for agent in agents:
        subprocess.run(["docker", "exec", agent, "touch", "/tmp/devam"], check=True)
    said, error = process.communicate(timeout=60)
    assert process.returncode == 0, error
    assert "2 koşu, aynı anda en çok 2" in said and waiting.containers() == []
    assert [run.passed for run in load_results(waiting.results).runs] == [True, True]


@pytest.mark.parametrize("signals", [[signal.SIGINT], [signal.SIGTERM], [signal.SIGINT] * 2])
def test_stopping_removes_every_open_container(waiting, signals):
    process = _start(waiting)
    _wait(lambda: _open_agents(waiting, 2))
    for sent in signals:
        process.send_signal(sent)
        time.sleep(0.1)  # ikinci Ctrl+C, kaplar silinirken gelsin
    _, error = process.communicate(timeout=40)
    assert process.returncode == 130 and "devam eder" in error
    assert waiting.containers() == []
    assert not any((a / "record.json").exists() for arm in "ab" for a in waiting.attempts(arm=arm))


def test_studio_shows_both_runs_and_stops_them(waiting):
    with opened(waiting.root.parent) as client:
        key = client.post("experiments/open", path=str(waiting.root))[1]["id"]
        address = f"experiments/{key}/run"
        assert client.get(address)[1]["parallel"]["choices"] == [1, 2, 3, 4]
        assert "en çok 4" in client.post(f"{address}/start", parallel=9)[1]["error"]
        assert client.post(f"{address}/start", parallel=2)[0] == 200
        _wait(lambda: _open_agents(waiting, 2))
        session = client.get(address)[1]["session"]
        assert [step["arms"] for step in session["steps"]] == [["a"], ["b"]]
        assert session["parallel"] == 2
        client.post(f"{address}/stop")
        _wait(lambda: not client.get(address)[1]["session"]["active"])
        assert client.get(address)[1]["session"]["state"] == "stopped"
    assert waiting.containers() == []
