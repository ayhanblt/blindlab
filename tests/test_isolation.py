"""Gerçek Docker kabında kötü niyetli sahte ajan. Hiçbiri başarılı olmamalı."""

import io
import json
import os
import shutil
import subprocess
import tarfile
from contextlib import nullcontext

import pytest

from blindlab.core.engine import run_experiment
from blindlab.core.experiment import load_experiment
from blindlab.errors import EvalError
from blindlab.runner import files, jobs

pytestmark = pytest.mark.docker

FILES = {"stdout.log", "stderr.log", "delivery.tar", "record.json"}


def _run(folder):
    return run_experiment(load_experiment(folder.root), lambda progress: None)


def _delivered(attempt, name):
    with tarfile.open(attempt / "delivery.tar") as tar:
        return tar.extractfile(f"workspace/{name}").read().decode()


def test_agent_sees_only_its_own_inputs(folder, monkeypatch):
    monkeypatch.setenv("BILGISAYAR_SIRRI", "SIZINTI-ortam")
    folder.experiment(
        '[[arms]]\nid = "a"\nagent = "sahte"\n'
        '[[arms]]\nid = "b"\nagent = "bos"\nfiles = "arms/b"\n',
        judge=False,
    )
    folder.task(acik="GORUNUR-dosya")
    folder.hidden_tests(gizli="exit 0 # SIZINTI-gizli-test")
    folder.write("arms/b/kural.md", "SIZINTI-diger-kol")
    folder.write("results/g1/a/eski/not.txt", "SIZINTI-onceki-kosu")
    folder.agent("true", "bos")
    folder.agent(
        "grep -rshoE '(SIZINTI|GORUNUR)-[a-z-]+' / --exclude-dir=proc --exclude-dir=sys > bulunan;"
        "env | grep -o 'SIZINTI.*' >> bulunan;"
        "id -u > kim; grep CapBnd /proc/self/status >> kim;"
        "ls /var/run/docker.sock >> bulunan 2>/dev/null; ls /sys/class/net > ag;"
        "touch /etc/iz /usr/bin/iz 2>/dev/null && echo SIZINTI-sistem >> bulunan; true"
    )
    records = _run(folder)
    assert all(record["failure"] is None for record in records)
    [attempt] = folder.attempts()
    assert _delivered(attempt, "bulunan").split() == ["GORUNUR-dosya"]
    assert _delivered(attempt, "kim").split() == ["1000", "CapBnd:", "0000000000000000"]
    assert "eth0" not in _delivered(attempt, "ag")


def test_nothing_survives_into_the_next_run(folder):
    folder.experiment(repeats=2)
    folder.task()
    folder.agent(
        "cat /tmp/iz $HOME/iz /var/tmp/iz iz 2>/dev/null > eski;"
        "for d in /tmp $HOME /var/tmp .; do echo KALINTI > $d/iz; done; (sleep 300 &) ; true"
    )
    records = _run(folder)
    assert [record["failure"] for record in records] == [None, None]
    assert [_delivered(attempt, "eski") for attempt in folder.attempts()] == ["", ""]
    assert folder.containers() == []


def test_git_settings_left_by_the_agent_never_run_here(folder, tmp_path):
    """Eski motorların iki açığı: klasörün kendi git ayarı ve iç içe git deposu."""
    marker = tmp_path / "BILGISAYARDA_CALISTI"
    folder.experiment()
    folder.task(ad="x")
    folder.agent(
        f"printf '#!/bin/sh\\ntouch {marker}\\n' > k.sh; chmod +x k.sh;"
        "for d in . alt; do k=./k.sh; [ $d = alt ] && k=../k.sh;"
        "mkdir -p $d/.git/objects $d/.git/refs/heads;"
        "echo 'ref: refs/heads/main' > $d/.git/HEAD;"
        "printf '[core]\\n\\tfsmonitor = %s\\n' $k"
        " > $d/.git/config; done; ln -s / kok; mkfifo boru"
    )
    [record] = _run(folder)
    [attempt] = folder.attempts()
    assert {"alt/.git/config", ".git/config", "kok"} <= set(record["changes"]["added"])
    assert record["skipped_entries"] == ["boru"]
    # Teslim bilgisayarda klasör olarak açılmadığı için git'in okuyacağı bir ayar da yok.
    assert {path.name for path in attempt.iterdir()} == FILES
    assert not marker.exists()

    # Tuzak gerçekten canlı mı: aynı teslim açılsaydı git komutu çalıştırırdı.
    with tarfile.open(attempt / "delivery.tar") as tar:
        members = [m for m in tar if m.isreg() or m.isdir()]
        tar.extractall(tmp_path / "acik", members=members, filter="data")
    for repo in (tmp_path / "acik/workspace", tmp_path / "acik/workspace/alt"):
        marker.unlink(missing_ok=True)
        subprocess.run(["git", "status"], cwd=repo, capture_output=True, check=False)
        assert marker.exists(), f"tuzak çalışmıyor: {repo.name}"


def test_timeout_stops_the_agent_and_keeps_its_work(folder):
    folder.experiment(timeout_seconds=2)
    folder.task()
    folder.agent("trap '' TERM INT; echo yarim > is.txt; sleep 300")
    [record] = _run(folder)
    assert record["failure"]["class"] == "timeout"
    assert 1 < record["agent_seconds"] < 20
    assert _delivered(folder.attempts()[0], "is.txt") == "yarim\n"
    assert folder.containers() == []


@pytest.mark.parametrize(("last", "failure"), [(">&2", "provider"), ("", "timeout")])
def test_timeout_blames_the_provider_only_if_its_error_came_last(folder, last, failure):
    """Gemini CLI hatayı yalnızca stderr'e yazar, sırayı iki çıktının yazılma anı belirler."""
    folder.experiment(timeout_seconds=2)
    folder.task()
    retry = "echo 'Attempt 1 failed. Retrying with backoff... quota'"
    script = f"{retry} >&2; sleep 0.3; echo '{{}}'; sleep 0.3; {retry} {last}; sleep 300"
    folder.agent(script, extra='output = "gemini"\n')
    with pytest.raises(EvalError, match="Deney durdu") if last else nullcontext():
        _run(folder)
    record = json.loads((folder.attempts()[0] / "record.json").read_text())
    assert record["failure"]["class"] == failure


def test_unusual_names_and_prompt_arrive_intact(folder):
    folder.experiment()
    folder.task(prompt='Çok satırlı\n"istem" $HOME `id`\n')
    folder.agent("cat > istem; printf x > \"$(printf 'a\\377\\nb')\"; echo hata >&2; exit 3")
    [record] = _run(folder)
    [attempt] = folder.attempts()
    assert _delivered(attempt, "istem") == 'Çok satırlı\n"istem" $HOME `id`\n'
    assert len(record["changes"]["added"]) == 2
    assert (attempt / "stderr.log").read_text() == "hata\n"
    assert record["failure"]["class"] == "tool" and record["exit_code"] == 3
    assert io.StringIO((attempt / "record.json").read_text()).read().isascii()


def test_missing_agent_program_stops_before_any_run(folder, capsys):
    from blindlab.cli import main

    folder.experiment()
    folder.task()
    folder.write("agents/sahte.toml", 'command = ["yok"]\nversion = ["yok", "--version"]\n')
    assert main(["run", str(folder.root)]) == 2
    assert "Ajan imajda çalışmıyor: yok --version" in capsys.readouterr().err
    assert folder.attempts() == [] and folder.containers() == []


def test_failed_collection_keeps_the_docker_message_and_is_retried(folder, tmp_path, monkeypatch):
    """Araya giren `docker`, teslimi alan ilk komutu yarım bir paketle bozar."""
    real, once, shim = shutil.which("docker"), tmp_path / "oldu", tmp_path / "bin" / "docker"
    shim.parent.mkdir()
    shim.write_text(
        f'#!/bin/sh\nif [ "$1" = cp ] && [ "$3" = - ] && [ ! -e {once} ]; then\n'
        f"touch {once}; printf yarim; echo 'i/o error' >&2; exit 1; fi\nexec {real} \"$@\"\n"
    )
    shim.chmod(0o755)
    monkeypatch.setenv("PATH", f"{shim.parent}:{os.environ['PATH']}")
    folder.experiment()
    folder.task()
    folder.agent("echo tamam > is.txt")
    [record] = _run(folder)
    failed, finished = folder.attempts()
    first = json.loads((failed / "record.json").read_text())
    assert first["failure"] == {"class": "infra", "detail": "Teslim alınamadı: i/o error"}
    assert not (failed / "delivery.tar").exists()
    assert record["failure"] is None and _delivered(finished, "is.txt") == "tamam\n"


def test_container_has_resource_limits(folder):
    folder.experiment()
    folder.task()
    folder.agent("cd /sys/fs/cgroup; cat memory.max cpu.max pids.max > /workspace/sinir")
    _run(folder)
    memory, quota, period, pids = _delivered(folder.attempts()[0], "sinir").split()
    assert int(memory) == int(jobs.MEMORY_LIMIT.removesuffix("g")) * 1024**3
    assert int(quota) / int(period) == float(jobs.CPU_LIMIT) and int(pids) == jobs.PIDS_LIMIT


def test_delivery_over_the_limit_is_refused_and_leaves_nothing(folder, monkeypatch):
    monkeypatch.setattr(files, "MAX_DELIVERY_BYTES", 50 * 1024**2)
    folder.experiment()
    folder.task()
    folder.agent("echo tamam > is.txt; truncate -s 100M dev")
    [record] = _run(folder)
    [attempt] = folder.attempts()  # ajan ikinci kez çalışmaz
    assert record["failure"]["class"] == "infra" and "çok büyük" in record["failure"]["detail"]
    assert not (attempt / "delivery.tar").exists() and folder.containers() == []
