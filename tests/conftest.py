"""Testlerde kullanılan deney klasörünü kurar."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from blindlab.runner import docker, jobs
from blindlab.runner.docker import owner_label
from fake_runner import outcome

IMAGE = "ubuntu:24.04"
_THREE_ARMS = "".join(f'[[arms]]\nid = "{arm}"\nagent = "sahte"\n' for arm in "abc")


class Folder:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.results = self.root / "results"

    def write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def experiment(self, arms: str = '[[arms]]\nid = "a"\nagent = "sahte"\n', **settings) -> None:
        values = {"image": IMAGE, "repeats": 1, "timeout_seconds": 60} | settings
        head = "".join(f"{key} = {json.dumps(value)}\n" for key, value in values.items())
        self.write("experiment.toml", f"{head}\n{arms}")

    def task(self, name: str = "g1", prompt: str = "yap", **start: str) -> None:
        self.write(f"tasks/{name}/prompt.md", prompt)
        for file, text in start.items():
            self.write(f"tasks/{name}/start/{file}", text)

    def hidden_tests(self, task: str = "g1", **scripts: str) -> None:
        """Her betik bir testtir. Adı `kural` ile başlayan, kural denetimi olur."""
        parts = []
        for name, script in scripts.items():
            self.write(f"tasks/{task}/tests/{name}.sh", script)
            kind = "rules" if name.startswith("kural") else "tests"
            parts.append(f'[[{kind}]]\nid = "{name}"\ncheck = ["sh", "{name}.sh"]\n')
        self.write(f"tasks/{task}/tests/tests.toml", "\n".join(parts))

    def agent(self, script: str, name: str = "sahte", *args: str, extra: str = "") -> None:
        command = json.dumps(["sh", "-c", script, "sh", *args])
        version = json.dumps(["sh", "-c", "echo sahte 1"])
        network = "" if "network" in extra else "network = false\n"
        self.write(
            f"agents/{name}.toml", f"command = {command}\nversion = {version}\n{network}{extra}"
        )

    def attempts(self, task: str = "g1", arm: str = "a") -> list[Path]:
        return sorted((self.results / task / arm).glob("r*/attempt-*"))

    def containers(self) -> list[str]:
        label = owner_label(self.results)
        command = ["docker", "ps", "--all", "--quiet", "--filter", f"label={label}"]
        return subprocess.check_output(command, text=True).split()


@pytest.fixture
def docker_calls(tmp_path: Path, monkeypatch) -> Path:
    """Motorun başlattığı her Docker komutunun argümanlarını bir dosyaya yazar.

    Bilgisayardaki işlem listesi tam olarak bu argümanları gösterir.
    """
    real, log, shim = shutil.which("docker"), tmp_path / "komutlar", tmp_path / "ara" / "docker"
    shim.parent.mkdir()
    shim.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" >> "{log}"\nexec "{real}" "$@"\n')
    shim.chmod(0o755)
    monkeypatch.setenv("PATH", f"{shim.parent}:{os.environ['PATH']}")
    return log


@pytest.fixture
def folder(tmp_path: Path) -> Folder:
    return Folder(tmp_path / "deney")


@pytest.fixture
def runner(monkeypatch):
    """`steps` listesindeki sonuçları sırayla verir, bitince başarılı sonuç döndürür."""

    class Runner:
        steps: list = []
        calls = 0

    def run_job(job, folder, owner):
        Runner.calls += 1
        step = Runner.steps.pop(0) if Runner.steps else outcome()
        if isinstance(step, Exception):
            raise step
        said, ended = step if isinstance(step, tuple) else ("", step)
        (folder / "stdout.log").write_text(said)
        return ended

    Runner.steps, Runner.calls = [], 0
    monkeypatch.setattr(docker, "resolve_image", lambda image: "sha256:1")
    monkeypatch.setattr(docker, "remove_leftovers", lambda owner: 0)
    monkeypatch.setattr(jobs, "program_version", lambda *args: "sahte 1")
    monkeypatch.setattr(jobs, "run_job", run_job)
    return Runner


@pytest.fixture
def six_runs(folder):
    """Altı koşu: iki görev, üç kol."""
    folder.experiment(_THREE_ARMS, judge=False)
    folder.task("g1", ad="x")
    folder.task("g2", ad="x")
    folder.agent("true", extra='output = "codex"\n')
    return folder


@pytest.fixture
def crew(runner, monkeypatch):
    """`act(koşunun adı)` her koşuda çağrılır. `peak`, aynı anda süren koşuların en fazlasıdır."""

    class Crew:
        open = peak = 0
        started: list = []

    lock = threading.Lock()

    def install(act):
        def run_job(job, folder, owner):
            name = "/".join(folder.parts[-4:-2])
            with lock:
                Crew.open += 1
                Crew.peak = max(Crew.peak, Crew.open)
                Crew.started.append(name)
            try:
                said, ended = act(name) or ("", outcome())
                (folder / "stdout.log").write_text(said)
                return ended
            finally:
                with lock:
                    Crew.open -= 1

        monkeypatch.setattr(jobs, "run_job", run_job)
        return Crew

    Crew.open, Crew.peak, Crew.started = 0, 0, []
    return install
