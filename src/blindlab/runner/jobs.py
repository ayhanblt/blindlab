"""Bir koşunun ömrü: temiz kap açılır, ajan çalışır, teslim alınır, kap iz bırakmadan silinir.

Kaba bilgisayardan hiçbir klasör bağlanmaz. Dosyalar paket olarak girer ve çıkar.
"""

from __future__ import annotations

import os
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import IO, Protocol

from blindlab.errors import DockerError, EvalError
from blindlab.runner import docker, network
from blindlab.runner.files import AGENT_UID, HOME, WORKSPACE, Bundle, Manifest, store_delivery
from blindlab.runner.masking import copy_masked

_VERSION_TIMEOUT_SECONDS = 60

# Her kabın kaynak üst sınırı. Yer ayırmaz, takılan veya çığırından çıkan bir kabın bilgisayarı ve
# yanındaki koşuları kilitlemesini önler.
MEMORY_LIMIT = "4g"  # CLI ajanı ile Chrome'a birlikte yeter
CPU_LIMIT = "2"  # Docker'ın gördüğü çekirdekten fazlası yazılırsa kap açılmaz
PIDS_LIMIT = 1024  # işlem ve iş parçacığı birlikte sayılır, Chrome yüzlercesini açar


class Package(Protocol):
    """Kap başlamadan içine konacak dosyalar."""

    def write(self, stream: IO[bytes]) -> None: ...


@dataclass(frozen=True)
class Job:
    image_id: str
    argv: tuple[str, ...]
    stdin: str | None
    bundle: Package
    timeout_seconds: int
    network: bool = True
    workdir: str = WORKSPACE
    keep_delivery: bool = True
    env: dict[str, str] = field(default_factory=dict)
    # Giriş bilgisi. Sonucu değiştirmediği için girdi özetine girmez, kayıtlardan silinir.
    credentials: dict[str, str] = field(default_factory=dict, repr=False)
    home: bytes | None = field(default=None, repr=False)
    secrets: tuple[bytes, ...] = field(default=(), repr=False)

    @property
    def full_env(self) -> dict[str, str]:
        return {"HOME": f"/{HOME}"} | self.env | self.credentials


@dataclass(frozen=True)
class Outcome:
    exit_code: int
    timed_out: bool
    out_of_memory: bool
    output_cut: bool
    errors_last: bool  # ajan en son stderr'e yazdı
    started_at: str
    finished_at: str
    seconds: float
    delivery: Manifest
    skipped: list[str]


def program_version(image_id: str, argv: tuple[str, ...], owner: str) -> str:
    """Ajanın imajda gerçekten çalıştığını, deney başlamadan, ağa kapalı bir kapta dener."""
    job = Job(image_id, argv, None, Bundle(), _VERSION_TIMEOUT_SECONDS, network=False)
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        with container_for(job, owner) as container:
            timed_out, _ = start(container, job, out, err)
            state = docker.state(container)
        out.seek(0)
        err.seek(0)
        text = out.read().decode(errors="replace").strip()
        if timed_out or state["ExitCode"] != 0:
            detail = err.read().decode(errors="replace").strip() or text or "çıktı yok"
            raise EvalError(f"Ajan imajda çalışmıyor: {' '.join(argv)}\n{detail}")
    return text.splitlines()[0] if text else "bilinmiyor"


def run_job(job: Job, folder: Path, owner: str) -> Outcome:
    """Ajanı çalıştırır, çıktısını ve teslimini `folder` içine yazar, kabı siler."""
    with container_for(job, owner) as container:
        with _masked_log(folder / "stdout.log", job) as out:
            with _masked_log(folder / "stderr.log", job) as err:
                timed_out, client_code = start(container, job, out, err)
                errors_last = _written_at(err) > _written_at(out)
        state = docker.state(container)
        delivery, skipped = {}, []
        if job.keep_delivery:
            delivery, skipped = collect(container, WORKSPACE, folder / "delivery.tar", job.secrets)
    started, finished = _time(state["StartedAt"]), _time(state["FinishedAt"])
    return Outcome(
        exit_code=state["ExitCode"],
        timed_out=timed_out,
        out_of_memory=state["OOMKilled"],
        # Docker kabın kodunu aynen iletir. Farklıysa bağlantı, dolayısıyla çıktı yarıda kopmuştur.
        output_cut=not timed_out and client_code != state["ExitCode"],
        errors_last=errors_last,
        started_at=started.isoformat(),
        finished_at=finished.isoformat(),
        seconds=round((finished - started).total_seconds(), 3),
        delivery=delivery,
        skipped=skipped,
    )


def base_options(job: Job, label: str, net: str) -> list[str]:
    """Ajanın çalıştığı her kabın ortak sınırları."""
    return [
        "--init",
        f"--label={label}",
        f"--user={AGENT_UID}:{AGENT_UID}",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        f"--memory={MEMORY_LIMIT}",
        f"--cpus={CPU_LIMIT}",
        f"--pids-limit={PIDS_LIMIT}",
        f"--workdir=/{job.workdir}",
        f"--network={net}",
        f"--entrypoint={job.argv[0]}",
    ]


def fill(container: str, job: Job) -> None:
    """Başlangıç dosyalarını ve varsa giriş yapılmış ev klasörünü kaba koyar."""
    with tempfile.TemporaryFile() as package:
        job.bundle.write(package)
        package.seek(0)
        docker.call("cp", "-", f"{container}:/", stdin=package)
    if job.home is not None:
        docker.call("cp", "-", f"{container}:/{PurePosixPath(HOME).parent}", data=job.home)


@contextmanager
def container_for(job: Job, owner: str) -> Iterator[str]:
    with network.guarded(owner) if job.network else nullcontext("none") as net:
        options = base_options(job, owner, net)
        if job.stdin is not None:
            options.append("--interactive")
        container = docker.create(options, job.image_id, job.argv[1:], job.full_env)
        try:
            fill(container, job)
            yield container
        finally:
            docker.remove(container)


def start(container: str, job: Job, out: IO[bytes], err: IO[bytes]) -> tuple[bool, int]:
    if job.stdin is None:
        return docker.attach(container, None, out, err, job.timeout_seconds)
    with tempfile.TemporaryFile() as prompt:
        prompt.write(job.stdin.encode())
        prompt.seek(0)
        return docker.attach(container, prompt, out, err, job.timeout_seconds)


@contextmanager
def _masked_log(path: Path, job: Job) -> Iterator[IO[bytes]]:
    """Ham çıktı adı olmayan geçici dosyada kalır, klasöre yalnızca temizlenmiş hali yazılır."""
    with tempfile.TemporaryFile() as raw:
        try:
            yield raw
        finally:
            raw.seek(0)
            with path.open("wb") as log:
                copy_masked(raw, log, job.secrets)


def collect(
    container: str, root: str, target: Path, secrets: tuple[bytes, ...] = ()
) -> tuple[Manifest, list[str]]:
    """Kaptaki `root` klasörünü bilgisayarda açmadan paket olarak saklar."""

    def receive(stream: IO[bytes]) -> tuple[Manifest, list[str]]:
        try:
            return store_delivery(stream, stored, secrets, root)
        except tarfile.TarError as exc:
            raise DockerError(f"Teslim paketi okunamadı: {exc}") from None

    try:
        with target.open("wb") as stored:
            return docker.copy_out(container, f"/{root}", receive)
    except BaseException:
        target.unlink(missing_ok=True)  # yarım teslim kalmasın, dolu diskte de yer açılsın
        raise


def _written_at(log: IO[bytes]) -> int:
    return os.fstat(log.fileno()).st_mtime_ns


def _time(value: str) -> datetime:
    # Docker nanosaniye yazıyor, Python mikrosaniyeye kadar okur ve fazlasını atar.
    return datetime.fromisoformat(value)
