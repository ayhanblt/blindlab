"""Studio'dan çalıştırma, gerçek kapla: izleme, durdurma, devam etme, sonuç ve görsel kanıt."""

import json
import time

import pytest

from blindlab.cli import main
from blindlab.core.engine import run_experiment
from blindlab.core.experiment import load_experiment
from fake_judge import ALWAYS_FIRST, setup
from studio_client import opened

pytestmark = pytest.mark.docker


@pytest.fixture
def studio(folder):
    with opened(folder.root.parent) as client:
        yield client


def _open(client, folder):
    return f"experiments/{client.post('experiments/open', path=str(folder.root))[1]['id']}"


def _until(client, address, condition, seconds=30):
    limit = time.monotonic() + seconds
    while not condition(status := client.get(f"{address}/run")[1]):
        assert time.monotonic() < limit, f"beklenen durum oluşmadı: {status}"
        time.sleep(0.05)
    return status


def _states(status):
    return {(run["task"], run["arm"], run["repeat"]): run["state"] for run in status["runs"]}


def test_stopped_experiment_leaves_no_container_and_continues(studio, folder):
    folder.experiment()
    folder.task("g1", prompt="hizli")
    folder.task("g2", prompt="yavas")
    folder.agent('if [ "$(cat)" = yavas ]; then sleep 3; fi; echo bitti > sonuc; echo merhaba')
    address = _open(studio, folder)
    assert studio.post(f"{address}/run/start")[0] == 200
    second = {"task": "g2", "arms": ["a"], "repeat": 1}
    status = _until(
        studio, address, lambda s: s["session"]["steps"] == [second] and folder.containers()
    )
    assert _states(status) == {("g1", "a", 1): "finished", ("g2", "a", 1): "waiting"}
    assert studio.post(f"{address}/run/start")[0] == 400  # aynı deney iki kez başlamaz
    studio.post(f"{address}/run/stop")
    status = _until(studio, address, lambda s: not s["session"]["active"])
    assert status["session"]["state"] == "stopped" and folder.containers() == []

    first = folder.attempts("g1")
    studio.post(f"{address}/run/start")
    status = _until(studio, address, lambda s: not s["session"]["active"])
    assert status["session"]["state"] == "done" and folder.attempts("g1") == first
    assert set(_states(status).values()) == {"finished"}
    detail = studio.get(f"{address}/run/detail", task="g1", arm="a", repeat=1)[1]
    assert detail["output"] == "merhaba" and "a" in dict(detail["facts"])["Durum"]

    # İstem değişince yalnızca o koşu yeniden beklemeye geçer, eski sonuç eski diye gösterilir.
    folder.task("g2", prompt="baska")
    states = _states(studio.get(f"{address}/run")[1])
    assert states == {("g1", "a", 1): "finished", ("g2", "a", 1): "waiting"}
    assert studio.get(f"{address}/results")[1]["outdated"] is True


def test_waiting_for_the_quota_is_shown_and_stops_at_once(studio, folder):
    folder.experiment()
    folder.task()
    said = "You’ve hit your usage limit, try again at Jan 3rd, 2099 3:05 PM."
    failed = json.dumps({"type": "turn.failed", "error": {"message": said}}, ensure_ascii=False)
    folder.agent(f"cat > /dev/null; echo '{failed}'; exit 1", extra='output = "codex"\n')
    address = _open(studio, folder)
    studio.post(f"{address}/run/start", auto_wait=True)
    status = _until(studio, address, lambda s: s["session"]["state"] == "waiting")
    until, reason = status["session"]["pause"]
    assert "yenilenmesi bekleniyor" in until and ".01.2099" in until and "usage limit" in reason
    assert status["session"]["auto_wait"] and folder.containers() == []
    assert dict(status["totals"])["Biten koşu"] == "0/1"

    started = time.monotonic()
    studio.post(f"{address}/run/stop")
    status = _until(studio, address, lambda s: not s["session"]["active"])
    assert time.monotonic() - started < 5, "bekleme adımı 30 saniyedir, sonu beklenmemeli"
    assert status["session"]["state"] == "stopped" and status["session"]["pause"] is None

    # Kilit bırakıldı, yeniden başlar. Seçenek yazılmazsa kota dolunca durur.
    studio.post(f"{address}/run/start")
    status = _until(studio, address, lambda s: not s["session"]["active"])
    assert status["session"]["state"] == "failed" and "Deney durdu" in status["session"]["message"]
    assert len(folder.attempts()) == 2 and folder.containers() == []


def test_failed_start_says_why(studio, folder):
    folder.experiment(image="blindlab-boyle-bir-imaj-yok:1")
    folder.task()
    folder.agent("true")
    address = _open(studio, folder)
    studio.post(f"{address}/run/start")
    status = _until(studio, address, lambda s: not s["session"]["active"], 60)
    assert status["session"]["state"] == "failed" and status["session"]["message"]


def test_closing_the_studio_stops_its_experiments(folder):
    folder.experiment()
    folder.task()
    folder.agent("sleep 30")
    with opened(folder.root.parent) as client:
        address = _open(client, folder)
        client.post(f"{address}/run/start")
        _until(client, address, lambda s: folder.containers())
    assert folder.containers() == []


def test_results_match_the_shared_file_and_pictures_stay_local(studio, folder):
    setup(folder, ALWAYS_FIRST)
    folder.write("tasks/g1/tests/var.sh", "[ -e /workspace/cevap ]")
    folder.write(
        "tasks/g1/tests/tests.toml",
        '[[tests]]\nid = "var"\ncheck = ["sh", "var.sh"]\n[[evidence]]\nid = "ekran"\n'
        'run = ["sh", "-c", "echo resim > /output/e.png; echo betik > /output/e.svg"]\n',
    )
    seen = []
    run_experiment(load_experiment(folder.root), lambda progress: None, seen.append)
    assert [len(step.arms) for step in seen] == [1, 1, 2]  # iki koşu, bir kıyas
    assert main(["report", str(folder.root)]) == 0

    address = _open(studio, folder)
    view = studio.get(f"{address}/results")[1]
    assert view["outdated"] is False and view["html"].count("<img") == 2
    assert "e.svg" not in view["html"]
    place = {"task": "g1", "arm": "gizlikol-bir", "repeat": 1, "step": "ekran"}
    query = "&".join(f"{key}={value}" for key, value in place.items())
    status, headers, content = studio.raw("GET", f"/api/{address}/picture?{query}&name=e.png")
    assert (status, headers["Content-Type"], content) == (200, "image/png", b"resim\n")
    for name in ("e.svg", "../../record.json"):
        assert studio.get(f"{address}/picture", **place, name=name)[0] == 400

    status, headers, shared = studio.raw("GET", f"/api/{address}/report.html")
    assert status == 200 and headers["Content-Disposition"].startswith("attachment")
    assert shared == (folder.results / "report.html").read_bytes()
    assert b"<img" not in shared and b"<script" not in shared
    assert str(folder.root).encode() not in shared
