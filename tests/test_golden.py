"""Altın çözümle doğrulama, gerçek kapla: gizli testler doğru çözümde ve başlangıç halinde."""

import time

import pytest

from blindlab.core import golden
from blindlab.core.engine import run_experiment
from blindlab.core.experiment import load_experiment
from blindlab.errors import EvalError
from blindlab.studio.calibration import describe
from studio_client import opened

pytestmark = pytest.mark.docker

ANSWER = '[ "$(cat /workspace/cevap 2>/dev/null)" = 42 ] || { echo "cevap 42 degil"; exit 1; }'


def _tree(root):
    return {
        path.relative_to(root): (path.stat().st_mtime_ns, path.is_file() and path.read_bytes())
        for path in root.rglob("*")
    }


@pytest.fixture
def ready(folder):
    folder.experiment()
    folder.task(veri="ilk", cevap="0")
    folder.agent("echo ajan > ajan-calisti")
    folder.hidden_tests(cevap=ANSWER, kural_veri='[ "$(cat /workspace/veri)" = ilk ]')
    return folder


def test_right_solution_passes_and_nothing_in_the_experiment_changes(ready):
    run_experiment(load_experiment(ready.root), lambda progress: None)
    ready.write("tasks/g1/solution/cevap", "42")
    before = _tree(ready.root)
    found = golden.validate(ready.root, "g1")
    assert _tree(ready.root) == before, "start/ ve results/ olduğu gibi kalmalı"
    assert {name: v["passed"] for name, v in found.solution.items()} == {
        "cevap": True,
        "kural_veri": True,
    }
    assert found.start["cevap"] == {"passed": False, "detail": "cevap 42 degil"}
    shown = describe(found)
    assert shown["headline"] == "Altın çözüm geçti: 1/1 test, 1/1 kural"
    assert shown["start"] == "Başlangıç hali: 0/1 test, 1/1 kural" and shown["warnings"] == []

    assert golden.is_current(ready.root, "g1", found)
    ready.write("tasks/g1/solution/cevap", "43")
    assert not golden.is_current(ready.root, "g1", found)


def test_wrong_solution_fails_and_broken_rule_is_told_apart(ready):
    ready.write("tasks/g1/solution/cevap", "41")
    ready.write("tasks/g1/solution/veri", "bozuk")
    shown = describe(golden.validate(ready.root, "g1"))
    assert shown["passed"] is False
    assert shown["headline"] == "Altın çözüm kaldı: 0/1 test, 0/1 kural"
    assert ["Doğru çözüm testten kalıyor" in shown["warnings"][0], len(shown["warnings"])] == [
        True,
        2,
    ]


def test_test_that_cannot_tell_the_start_apart_is_reported(ready):
    ready.write("tasks/g1/solution/yeni", "x")
    ready.hidden_tests(kolay="[ -e /workspace/cevap ] || exit 1", hatali="cat /workspace/yeni")
    shown = describe(golden.validate(ready.root, "g1"))
    assert shown["passed"] and shown["start"] == "Başlangıç hali: 1/2 test"
    ready.hidden_tests(kolay="exit 0", hatali="[ -e /workspace/yeni ] || exit 2")
    shown = describe(golden.validate(ready.root, "g1"))
    [warning] = shown["warnings"]
    assert "Karar veremeyen test: hatali" in warning
    ready.hidden_tests(kolay="exit 0")
    [warning] = describe(golden.validate(ready.root, "g1"))["warnings"]
    assert "ayırt etmiyor olabilir" in warning


def test_solution_runs_only_in_a_closed_container(ready, tmp_path):
    """Çözümün programı ağa, beklenen cevaba ve bilgisayara ulaşamaz."""
    trace = tmp_path / "bilgisayarda-calisti"
    ready.write(
        "tasks/g1/solution/program.sh",
        f"touch {trace}; ls -d /tests 2>/dev/null; ls /sys/class/net | grep eth; echo temiz",
    )
    ready.write("tasks/g1/tests/bak.sh", '[ "$(cat /evidence/run-stdout.log)" = temiz ] || exit 1')
    ready.write(
        "tasks/g1/tests/tests.toml",
        '[[tests]]\nid = "t"\nrun = ["sh", "program.sh"]\ncheck = ["sh", "bak.sh"]\n',
    )
    found = golden.validate(ready.root, "g1")
    assert found.solution["t"]["passed"] is True and found.start["t"]["passed"] is False
    assert not trace.exists() and not ready.results.exists()


def test_missing_solution_or_tests_are_told_before_anything_runs(ready):
    with pytest.raises(EvalError, match="önce altın çözümün"):
        golden.validate(ready.root, "g1")
    ready.task("g2")
    ready.write("tasks/g2/solution/cevap", "42")
    with pytest.raises(EvalError, match="gizli test yok"):
        golden.validate(ready.root, "g2")


def _until_idle(client, address):
    limit = time.monotonic() + 40
    while (check := client.get(address, task="g1")[1]["check"])["active"]:
        assert time.monotonic() < limit, check
        time.sleep(0.05)
    return check


def test_studio_runs_the_check_and_the_pilot(ready):
    ready.write("tasks/g1/solution/cevap", "42")
    with opened(ready.root.parent) as client:
        key = client.post("experiments/open", path=str(ready.root))[1]["id"]
        one = f"experiments/{key}"
        assert client.get(f"{one}/golden", task="g1")[1] == {"check": None}
        assert client.post(f"{one}/golden/start", task="g1")[0] == 200
        assert client.post(f"{one}/golden/start", task="g1")[0] == 400  # ikincisi başlamaz
        check = _until_idle(client, f"{one}/golden")
        assert check["state"] == "done" and check["result"]["current"]
        assert check["result"]["passed"] is True and not ready.results.exists()

        ready.agent("sleep 30")
        assert client.post(f"{one}/pilot/start", repeats=1)[0] == 200
        assert "pilotu çalışıyor" in client.post(f"{one}/run/start")[1]["error"]
        limit = time.monotonic() + 30
        while not (client.get(f"{one}/pilot")[1]["session"]["steps"]):
            assert time.monotonic() < limit
            time.sleep(0.05)
        client.post(f"{one}/pilot/stop")
        while (view := client.get(f"{one}/pilot")[1])["session"]["active"]:
            assert time.monotonic() < limit
            time.sleep(0.05)
        assert view["session"]["state"] == "stopped"

        ready.agent("printf 42 > cevap")
        assert client.post(f"{one}/pilot/start", repeats=1)[0] == 200
        while (view := client.get(f"{one}/pilot")[1])["session"]["active"]:
            assert time.monotonic() < limit
            time.sleep(0.05)
        [row] = view["rows"]
        assert (view["session"]["state"], row["band"]["label"]) == ("done", "Tavan")
        assert row["success"] == "%100.0 (1/1 koşu)"
        assert client.get(f"{one}/results")[1]["html"] == ""
        assert [path.name for path in ready.results.iterdir()] == ["_pilot"]
        assert not (ready.results / "_pilot/report.html").exists()
