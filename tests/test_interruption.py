"""Yarıda kesilme: biten kayıt kaybolmaz, açık kap kalmaz, deney kaldığı yerden sürer."""

import json
import os
import shutil
import signal
import subprocess
import sys
import time

import pytest

pytestmark = pytest.mark.docker

CLI = [sys.executable, "-m", "blindlab"]


def _wait(condition, seconds=30):
    limit = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < limit, "beklenen durum oluşmadı"
        time.sleep(0.1)


@pytest.fixture
def slow_second_task(folder):
    folder.experiment()
    folder.task("g1", prompt="hizli")
    folder.task("g2", prompt="yavas")
    folder.agent('if [ "$(cat)" = yavas ]; then sleep 3; fi; echo bitti > sonuc')
    return folder


def _start_until_second_task(folder):
    process = subprocess.Popen(
        [*CLI, "run", str(folder.root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    _wait(lambda: folder.attempts("g2") and folder.containers())
    return process


def test_sudden_death_loses_nothing_and_resumes(slow_second_task):
    folder = slow_second_task
    process = _start_until_second_task(folder)
    first = folder.attempts("g1")[0] / "record.json"
    before = (first.read_bytes(), first.stat().st_mtime_ns)
    process.send_signal(signal.SIGKILL)
    process.communicate()
    assert folder.containers(), "test, geride kap kaldığı durumu sınamalı"

    done = subprocess.run([*CLI, "run", str(folder.root)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "önceden yapılmış" in done.stdout
    assert (first.read_bytes(), first.stat().st_mtime_ns) == before
    interrupted, finished = folder.attempts("g2")
    assert not (interrupted / "record.json").exists()
    assert json.loads((finished / "record.json").read_text())["failure"] is None
    assert folder.containers() == []


@pytest.mark.parametrize("sent", [signal.SIGINT, signal.SIGTERM])
def test_stopping_removes_the_open_container(slow_second_task, sent):
    process = _start_until_second_task(slow_second_task)
    os.kill(process.pid, sent)
    _, error = process.communicate(timeout=30)
    assert process.returncode == 130
    assert "devam eder" in error.decode()
    assert slow_second_task.containers() == []
    assert not (slow_second_task.attempts("g2")[0] / "record.json").exists()


def test_stopping_while_a_container_is_being_created_leaves_nothing(folder, tmp_path):
    """Docker, komutu yarıda kesilse de kabı kurar. Araya giren betik o anı uzatır."""
    folder.experiment()
    folder.task()
    folder.agent("true")
    created, shim = tmp_path / "kuruldu", tmp_path / "ara" / "docker"
    shim.parent.mkdir()
    shim.write_text(
        f'#!/bin/sh\n[ "$1" = create ] || exec "{shutil.which("docker")}" "$@"\n'
        f'id=$("{shutil.which("docker")}" "$@") && touch "{created}" && sleep 1 && echo "$id"\n'
    )
    shim.chmod(0o755)
    process = subprocess.Popen(
        [*CLI, "run", str(folder.root)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=os.environ | {"PATH": f"{shim.parent}:{os.environ['PATH']}"},
    )
    _wait(created.exists)
    assert folder.containers(), "test, kabın kurulduğu anı sınamalı"
    process.send_signal(signal.SIGINT)
    process.communicate(timeout=30)
    assert process.returncode == 130 and folder.containers() == []


def test_stopping_while_waiting_for_the_quota_leaves_nothing_open(folder):
    folder.experiment()
    folder.task()
    failed = '{"type":"turn.failed","error":{"message":"Quota exceeded."}}'
    folder.agent(f"cat > /dev/null; echo '{failed}'; exit 1", extra='output = "codex"\n')
    process = subprocess.Popen(
        [*CLI, "run", "--auto-wait", str(folder.root)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    while "Ctrl+C" not in (line := process.stdout.readline()):
        assert line, "deney beklemeden bitti"
    assert folder.containers() == []
    process.send_signal(signal.SIGINT)
    _, error = process.communicate(timeout=30)
    assert process.returncode == 130 and "devam eder" in error
    [attempt] = folder.attempts()
    assert json.loads((attempt / "record.json").read_text())["failure"]["class"] == "provider"
