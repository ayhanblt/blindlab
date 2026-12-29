"""Gizli testleri ajanın kabından ayrı, ağa kapalı kaplarda çalıştırır.

Bir test en çok iki kap açar:
1. `run`: teslim edilen kod burada çalışır. Yanında yalnızca testin girdileri vardır (`/input`).
2. `check`: beklenen cevaplar buradadır (`/tests`). Teslimi ve ilk kabın çıktısını veri olarak okur.
"""

from __future__ import annotations

import tarfile
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from blindlab.errors import DockerError, EvalError
from blindlab.runner import docker, jobs
from blindlab.runner.deliveries import add_delivery
from blindlab.runner.files import (
    AGENT_UID,
    ROOT_UID,
    WORKSPACE,
    Bundle,
    add_folder,
    add_home,
    add_path,
)

INPUT = "input"
TESTS = "tests"
EVIDENCE = "evidence"
OUTPUT = "output"
FILES = "files.tar"
LOGS = ("stdout.log", "stderr.log")  # ajanın ekran çıktısı
_FIND_MISSING = 'for name; do command -v "$name" >/dev/null || echo "$name"; done'


@dataclass(frozen=True)
class Check:
    id: str
    check: tuple[str, ...]
    run: tuple[str, ...] | None = None
    rule: bool = False  # başarı testi değil, kural ve güvenlik denetimi


@dataclass(frozen=True)
class Evidence:
    """Hakeme gidecek kanıtı üreten adım. Kararı yoktur, başarıyı etkilemez."""

    id: str
    run: tuple[str, ...]


@dataclass(frozen=True)
class Bench:
    """Bir teslimin bütün testlerinde ortak olanlar."""

    image_id: str
    owner: str
    timeout_seconds: int
    tests: Path  # gizli testlerin klasörü
    attempt: Path  # teslimin ve ajan çıktısının klasörü


@dataclass(frozen=True)
class Verdict:
    passed: bool | None  # None: test karar veremedi
    detail: str = ""


@dataclass(frozen=True)
class _Package:
    fill: Callable[[tarfile.TarFile], None]

    def write(self, stream: IO[bytes]) -> None:
        with tarfile.open(fileobj=stream, mode="w|") as tar:
            add_home(tar)
            self.fill(tar)


def require_programs(image_id: str, commands: list[tuple[str, ...]], owner: str) -> None:
    """Test komutunun adı yanlışsa bunu, ajan çalışıp kota harcamadan önce söyler."""
    names = tuple(sorted({command[0] for command in commands if "/" not in command[0]}))
    if not names:
        return
    package = _Package(lambda tar: add_folder(tar, WORKSPACE, ROOT_UID))
    job = jobs.Job(image_id, ("sh", "-c", _FIND_MISSING, "sh", *names), None, package, 60, False)
    with tempfile.TemporaryFile() as out:
        if _execute(job, owner, out, out) != 0:
            raise EvalError("Test komutları imajda aranamadı, imajda 'sh' olmalı")
        out.seek(0)
        if missing := out.read().decode().split():
            raise EvalError(f"Test komutu imajda yok: {', '.join(missing)}")


def run_check(check: Check, bench: Bench, folder: Path) -> Verdict:
    """Testi çalıştırır, çıktılarını `folder` içine yazar."""
    folder.mkdir()
    evidence = {f"agent-{name}": bench.attempt / name for name in LOGS}
    limit = f"{bench.timeout_seconds} saniyede bitmedi"
    if check.run:
        code = _run_delivered_code(check.run, bench, folder)
        if code is None:  # kod takıldı: başarı testi kaldı, kural ise denetlenemedi
            return Verdict(None if check.rule else False, f"teslim edilen kod {limit}")
        (folder / "exit-code").write_text(f"{code}\n")
        evidence |= {f"run-{name}": folder / name for name in (*LOGS, "exit-code")}

    def fill(tar: tarfile.TarFile) -> None:
        add_delivery(tar, bench.attempt / "delivery.tar", read_only=True)
        Bundle(bench.tests).add_to(tar, TESTS, ROOT_UID)
        add_folder(tar, EVIDENCE, ROOT_UID)
        for name, path in evidence.items():
            add_path(tar, f"{EVIDENCE}/{name}", path, ROOT_UID)

    # Çalışma klasörü teslim değil: yoksa Python gibi araçlar ajanın dosyasını kod diye yükler.
    job = _job(bench, check.check, _Package(fill), TESTS)
    log = folder / "check.log"
    with log.open("wb") as out:
        code = _execute(job, bench.owner, out, out)
    if code is None:
        return Verdict(None, f"test {limit}")
    if code in (0, 1):
        return Verdict(code == 0, "" if code == 0 else _last_line(log))
    return Verdict(None, f"test hata verdi (kod {code}): {_last_line(log)}")


def collect_evidence(evidence: Evidence, bench: Bench, folder: Path) -> dict:
    """Ekran çıktısını ve kodun `/output` içine yazdığı dosyaları `folder` içinde saklar."""
    folder.mkdir()
    files: dict[str, str] = {}
    skipped: list[str] = []

    def keep(container: str) -> None:
        kept, left_out = jobs.collect(container, OUTPUT, folder / FILES)
        files.update(kept)
        skipped.extend(left_out)

    code = _run_delivered_code(evidence.run, bench, folder, keep)
    detail = ""
    if code is None:
        detail = f"teslim edilen kod {bench.timeout_seconds} saniyede bitmedi"
    elif code and not files:
        detail = f"dosya üretilmedi (kod {code})"
    return {"files": files, "skipped": skipped, "detail": detail}


def _run_delivered_code(
    argv: tuple[str, ...], bench: Bench, folder: Path, keep: Callable[[str], None] | None = None
) -> int | None:
    def fill(tar: tarfile.TarFile) -> None:
        add_delivery(tar, bench.attempt / "delivery.tar", read_only=False)
        inputs = bench.tests / INPUT
        Bundle(inputs if inputs.is_dir() else None).add_to(tar, INPUT, ROOT_UID)
        if keep:
            add_folder(tar, OUTPUT, AGENT_UID)

    job = _job(bench, argv, _Package(fill), WORKSPACE)
    with (folder / "stdout.log").open("wb") as out, (folder / "stderr.log").open("wb") as err:
        return _execute(job, bench.owner, out, err, keep)


def _job(bench: Bench, argv: tuple[str, ...], package: _Package, workdir: str) -> jobs.Job:
    return jobs.Job(
        image_id=bench.image_id,
        argv=argv,
        stdin=None,
        bundle=package,
        timeout_seconds=bench.timeout_seconds,
        network=False,
        workdir=workdir,
    )


def _execute(
    job: jobs.Job,
    owner: str,
    out: IO[bytes],
    err: IO[bytes],
    keep: Callable[[str], None] | None = None,
) -> int | None:
    """Çıkış kodu, süre dolduysa None. `keep`, silinmeden önce kaptan dosya alır."""
    with jobs.container_for(job, owner) as container:
        timed_out, client_code = jobs.start(container, job, out, err)
        code = docker.state(container)["ExitCode"]
        if keep:
            keep(container)
    if timed_out:
        return None
    if client_code != code:
        raise DockerError("Testin ekran çıktısı yarıda koptu")
    return code


def _last_line(log: Path) -> str:
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    return next((line.strip() for line in reversed(lines) if line.strip()), "açıklama yok")[:300]
