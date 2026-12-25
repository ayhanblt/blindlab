"""Program çalıştıran tek dosya. Her koşu için temiz bir kap açar ve iz bırakmadan siler.

Kaba bilgisayardan hiçbir klasör bağlanmaz. Dosyalar paket olarak girer ve çıkar.
"""

from __future__ import annotations

import json
import subprocess
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from evalcore import PRODUCT_NAME
from evalcore.errors import DockerError, DockerUnavailable, EvalError
from evalcore.runner.files import AGENT_UID, HOME, WORKSPACE, Bundle, Manifest, store_delivery

_VERSION_TIMEOUT_SECONDS = 60


@dataclass(frozen=True)
class Job:
    image_id: str
    argv: tuple[str, ...]
    stdin: str | None
    bundle: Bundle
    timeout_seconds: int
    network: bool = True
    env: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Outcome:
    exit_code: int
    timed_out: bool
    out_of_memory: bool
    started_at: str
    finished_at: str
    seconds: float
    delivery: Manifest
    skipped: list[str]


def owner_label(results: Path) -> str:
    """Kabın hangi deneye ait olduğunu gösteren etiket."""
    return f"{PRODUCT_NAME}.results={results}"


def resolve_image(image: str) -> str:
    """İmajın değişmez kimliğini döndürür. İmaj bilgisayarda yoksa indirir."""
    _docker("version", "--format", "{{.Server.Version}}", error=DockerUnavailable)
    inspect = ("image", "inspect", "--format", "{{.Id}}", image)
    try:
        return _docker(*inspect)
    except DockerError:
        try:
            _docker("pull", "--quiet", image)
        except DockerError as exc:
            raise EvalError(f"Docker imajı bulunamadı: {image}\n{exc}") from None
        return _docker(*inspect)


def remove_leftovers(owner: str) -> int:
    """Motor önceki sefer aniden kapandıysa kalan kapları siler."""
    found = _docker("ps", "--all", "--quiet", "--filter", f"label={owner}").split()
    for container in found:
        _remove(container)
    return len(found)


def program_version(image_id: str, argv: tuple[str, ...], owner: str) -> str:
    """Ajanın imajda gerçekten çalıştığını, deney başlamadan, ağa kapalı bir kapta dener."""
    job = Job(image_id, argv, None, Bundle(), _VERSION_TIMEOUT_SECONDS, network=False)
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        with _container(job, owner) as container:
            timed_out = _start(container, job, out, err)
            state = _state(container)
        out.seek(0)
        err.seek(0)
        text = out.read().decode(errors="replace").strip()
        if timed_out or state["ExitCode"] != 0:
            detail = err.read().decode(errors="replace").strip() or text or "çıktı yok"
            raise EvalError(f"Ajan imajda çalışmıyor: {' '.join(argv)}\n{detail}")
    return text.splitlines()[0] if text else "bilinmiyor"


def run_job(job: Job, folder: Path, owner: str) -> Outcome:
    """Ajanı çalıştırır, çıktısını ve teslimini `folder` içine yazar, kabı siler."""
    with _container(job, owner) as container:
        with (folder / "stdout.log").open("wb") as out, (folder / "stderr.log").open("wb") as err:
            timed_out = _start(container, job, out, err)
        state = _state(container)
        target = folder / "delivery.tar"
        try:
            delivery, skipped = _collect(container, target)
        except BaseException:
            target.unlink(missing_ok=True)  # yarım teslim kalmasın, dolu diskte de yer açılsın
            raise
    started, finished = _time(state["StartedAt"]), _time(state["FinishedAt"])
    return Outcome(
        exit_code=state["ExitCode"],
        timed_out=timed_out,
        out_of_memory=state["OOMKilled"],
        started_at=started.isoformat(),
        finished_at=finished.isoformat(),
        seconds=round((finished - started).total_seconds(), 3),
        delivery=delivery,
        skipped=skipped,
    )


@contextmanager
def _container(job: Job, owner: str) -> Iterator[str]:
    options = [
        "--init",
        f"--label={owner}",
        f"--user={AGENT_UID}:{AGENT_UID}",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        f"--workdir=/{WORKSPACE}",
        f"--env=HOME=/{HOME}",
        *(f"--env={key}={value}" for key, value in job.env.items()),
        f"--entrypoint={job.argv[0]}",
    ]
    if not job.network:
        options.append("--network=none")
    if job.stdin is not None:
        options.append("--interactive")
    container = _docker("create", *options, job.image_id, *job.argv[1:])
    try:
        with tempfile.TemporaryFile() as package:
            job.bundle.write(package)
            package.seek(0)
            _docker("cp", "-", f"{container}:/", stdin=package)
        yield container
    finally:
        _remove(container)


def _start(container: str, job: Job, out, err) -> bool:
    """Kabı başlatıp bitmesini bekler. Süre dolduysa durdurur ve True döndürür."""
    args = ["docker", "start", "--attach", container]
    with tempfile.TemporaryFile() as prompt:
        if job.stdin is not None:
            args.insert(2, "--interactive")
            prompt.write(job.stdin.encode())
            prompt.seek(0)
        # Yeni oturum: Ctrl+C önce motora gelsin, kabı motor silsin.
        with subprocess.Popen(
            args, stdin=prompt, stdout=out, stderr=err, start_new_session=True
        ) as process:
            try:
                process.wait(timeout=job.timeout_seconds)
                return False
            except subprocess.TimeoutExpired:
                # Tam o anda kendiliğinden bittiyse durdurma komutu hata verir, süre aşılmamıştır.
                stopped = _run("kill", container).returncode == 0
                process.wait()
                return stopped
            except BaseException:
                process.kill()
                raise


def _state(container: str) -> dict:
    state = json.loads(_docker("inspect", "--format", "{{json .State}}", container))
    if state["Status"] != "exited" or state["Error"]:
        raise DockerError(f"Kap düzgün bitmedi: {state['Status']} {state['Error']}".strip())
    return state


def _collect(container: str, target: Path) -> tuple[Manifest, list[str]]:
    unreadable = None
    with tempfile.TemporaryFile() as errors, target.open("wb") as stored:
        with subprocess.Popen(
            ["docker", "cp", f"{container}:/{WORKSPACE}", "-"],
            stdout=subprocess.PIPE,
            stderr=errors,
            start_new_session=True,
        ) as process:
            try:
                result = store_delivery(process.stdout, stored)
            except tarfile.TarError as exc:  # paket yarım geldi, asıl nedeni Docker söyler
                unreadable = exc
            while process.stdout.read(1 << 20):
                pass
        if process.returncode != 0:
            errors.seek(0)
            raise DockerError(f"Teslim alınamadı: {errors.read().decode(errors='replace').strip()}")
    if unreadable is not None:
        raise DockerError(f"Teslim paketi okunamadı: {unreadable}")
    return result


def _remove(container: str) -> None:
    result = _run("rm", "--force", "--volumes", container)
    if result.returncode != 0:
        raise DockerError(f"Kap silinemedi: {container}: {result.stderr.strip()}")


def _run(*args: str, stdin=subprocess.DEVNULL) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["docker", *args],
            stdin=stdin,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            start_new_session=True,
        )
    except FileNotFoundError:
        raise DockerUnavailable("Docker kurulu değil") from None


def _docker(*args: str, stdin=subprocess.DEVNULL, error: type[DockerError] = DockerError) -> str:
    result = _run(*args, stdin=stdin)
    if result.returncode != 0:
        message = result.stderr.strip() or f"docker {args[0]} başarısız"
        if error is DockerUnavailable:
            message = f"Docker çalışmıyor. Docker'ı açıp yeniden dene.\n{message}"
        raise error(message)
    return result.stdout.strip()


def _time(value: str) -> datetime:
    # Docker nanosaniye yazıyor, Python mikrosaniyeye kadar okur ve fazlasını atar.
    return datetime.fromisoformat(value)
