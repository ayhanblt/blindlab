"""Docker komutlarını argüman listesi olarak çalıştırır. Kapları açan ve silen tek dosya."""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import IO

from blindlab import PACKAGE_NAME
from blindlab.errors import DockerError, DockerUnavailable, EvalError
from blindlab.runner import stopping


def owner_label(results: Path) -> str:
    """Kabın hangi deneye ait olduğunu gösteren etiket."""
    return f"{PACKAGE_NAME}.results={results}"


def check(timeout: int | None = None) -> None:
    """Docker'a ulaşılamıyorsa nedenini söyler. `timeout` saniyede yanıt gelmezse de hata verir."""
    call("version", "--format", "{{.Server.Version}}", error=DockerUnavailable, timeout=timeout)


def resolve_image(image: str) -> str:
    """İmajın değişmez kimliğini döndürür. İmaj bilgisayarda yoksa indirir."""
    check()
    if found := image_id(image):
        return found
    try:
        call("pull", "--quiet", image)
    except DockerError as exc:
        raise EvalError(f"Docker imajı bulunamadı: {image}\n{exc}") from None
    return call("image", "inspect", "--format", "{{.Id}}", image)


def image_id(image: str) -> str | None:
    result = _run("image", "inspect", "--format", "{{.Id}}", image)
    return result.stdout.decode().strip() if result.returncode == 0 else None


def remove_leftovers(owner: str) -> int:
    """Motor önceki sefer aniden kapandıysa kalan kapları siler."""
    found = call("ps", "--all", "--quiet", "--filter", f"label={owner}").split()
    for container in found:
        remove(container)
    return len(found)


def create(options: list[str], image: str, args: tuple[str, ...], env: dict[str, str]) -> str:
    """Kabı kurar. Ortam değerleri komut satırına yazılmaz, işlem listesinde görünmez."""
    # Docker'ın dosya biçimi satır satırdır. Sığmayan değer yalnızca adıyla verilir,
    # değerini Docker kendi ortamından okur.
    direct = {k: v for k, v in env.items() if "\n" in v or "\r" in v or len(v) > 30_000}
    lines = "".join(f"{key}={value}\n" for key, value in env.items() if key not in direct)
    names = [f"--env={key}" for key in direct]
    command = ("create", "--env-file=/dev/stdin", *names, *options, image, *args)
    return open_container(*command, data=lines.encode(), env=os.environ | direct)


def open_container(*args: str, **options: object) -> str:
    """Kap kuran komutu çalıştırır, kabın kimliğini döndürür.

    Komut yarıda kesilirse Docker kabı yine de kurar ve kimse silmez. Bu yüzden komut ayrı bir iş
    parçacığında sonuna kadar gider, bu sırada durdurma gelirse kurulan kap hemen silinir.
    """
    stop = stopping.current()
    stop.check()
    with ThreadPoolExecutor(1) as pool:
        opening = pool.submit(call, *args, **options)
        try:
            container = opening.result()
            stop.check()
            return container
        except KeyboardInterrupt:
            if opening.exception() is None:
                remove(opening.result())
            raise


def attach(
    container: str, stdin: IO[bytes] | None, out: IO[bytes], err: IO[bytes], timeout: int
) -> tuple[bool, int]:
    """Kabı başlatıp bitmesini bekler. Süre doldu mu bilgisini ve Docker'ın çıkış kodunu verir."""
    args = ["docker", "start", "--attach", container]
    if stdin is not None:
        args.insert(2, "--interactive")
    # Yeni oturum: Ctrl+C önce motora gelsin, kabı motor silsin.
    client = subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL if stdin is None else stdin,
        stdout=out,
        stderr=err,
        start_new_session=True,
    )
    with client as process, stopping.current().watching(process):
        try:
            return False, process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            # Tam o anda kendiliğinden bittiyse durdurma komutu hata verir, süre aşılmamıştır.
            stopped = _run("kill", container).returncode == 0
            return stopped, process.wait()
        except BaseException:
            process.kill()
            raise


def attach_terminal(container: str) -> int:
    """Kabı kullanıcının terminaline bağlar. Yazılanları motor görmez."""
    return subprocess.run(
        ["docker", "start", "--attach", "--interactive", container], check=False
    ).returncode


def copy_out[T](container: str, path: str, receive: Callable[[IO[bytes]], T]) -> T:
    """Kaptaki yolu paket (tar) akışı olarak `receive` işlevine verir."""
    broken = None
    client = subprocess.Popen(
        ["docker", "cp", f"{container}:{path}", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    with client as process, stopping.current().watching(process):
        try:
            result = receive(process.stdout)
        except DockerError as exc:  # paket yarım geldi, asıl nedeni Docker söyler
            broken = exc
        while process.stdout.read(1 << 20):
            pass
        message = process.stderr.read().decode(errors="replace").strip()
    if process.returncode != 0:
        raise DockerError(f"Teslim alınamadı: {message}")
    if broken is not None:
        raise broken
    return result


def state(container: str) -> dict:
    found = json.loads(call("inspect", "--format", "{{json .State}}", container))
    if found["Status"] != "exited" or found["Error"]:
        raise DockerError(f"Kap düzgün bitmedi: {found['Status']} {found['Error']}".strip())
    return found


def remove(container: str) -> None:
    with ThreadPoolExecutor(1) as pool:  # durdurma gelse de silme yarıda kalmaz
        result = pool.submit(_run, "rm", "--force", "--volumes", container).result()
    if result.returncode != 0:
        raise DockerError(f"Kap silinemedi: {container}: {_message(result)}")


def call(
    *args: str,
    stdin: IO[bytes] | None = None,
    data: bytes | None = None,
    env: dict[str, str] | None = None,
    error: type[DockerError] = DockerError,
    timeout: int | None = None,
) -> str:
    result = _run(*args, stdin=stdin, data=data, env=env, timeout=timeout)
    if result.returncode != 0:
        message = _message(result) or f"docker {args[0]} başarısız"
        if error is DockerUnavailable:
            message = f"Docker çalışmıyor. Docker'ı açıp yeniden dene.\n{message}"
        raise error(message)
    return result.stdout.decode(errors="replace").strip()


def _run(
    *args: str,
    stdin: IO[bytes] | None = None,
    data: bytes | None = None,
    env: dict[str, str] | None = None,
    timeout: int | None = None,
) -> subprocess.CompletedProcess[bytes]:
    source = {"input": data} if data is not None else {"stdin": stdin or subprocess.DEVNULL}
    try:
        return subprocess.run(
            ["docker", *args],
            **source,
            env=env,
            capture_output=True,
            check=False,
            start_new_session=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        raise DockerUnavailable("Docker kurulu değil") from None
    except subprocess.TimeoutExpired:
        raise DockerUnavailable(
            f"Docker {timeout} saniyede yanıt vermedi. Açılıyorsa biraz bekleyip yeniden dene."
        ) from None


def _message(result: subprocess.CompletedProcess[bytes]) -> str:
    return result.stderr.decode(errors="replace").strip()
