"""Studio'daki "AI ile Hazırla" sohbeti için bu bilgisayardaki CLI'a tek soru sorar.

Kap dışında ajan programı çalıştıran tek yer burasıdır. CLI boş bir geçici klasörde, ajan
tanımındaki araçsız komutla çalışır ve yalnızca metin döndürür. Bu modül dosyaya bir şey yazmaz.
"""

from __future__ import annotations

import os
import selectors
import shutil
import signal
import subprocess
import tempfile
import time
from collections.abc import Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import IO

from blindlab.errors import EvalError
from blindlab.runner.masking import mask_text

_OUTPUT_LIMIT = 16 << 20
_CHUNK = 1 << 16
_LOOK_SECONDS = 0.5  # program bitti ama çocuğu çıktıyı açık tutuyorsa sonsuza dek beklenmesin
_CLOSING_SECONDS = 5  # nazikçe kapanması için tanınan süre


@dataclass(frozen=True)
class Reply:
    exit_code: int
    output: str
    errors: str


def ask(
    command: tuple[str, ...],
    question: str,
    env: Mapping[str, str],
    secrets: Iterable[bytes],
    timeout: int,
) -> Reply:
    """Süre veya boyut aşılırsa ya da durdurulursa program ve başlattığı işlemler kapatılır."""
    program = shutil.which(command[0], path=env.get("PATH"))
    if program is None:
        raise EvalError(f"'{command[0]}' bu bilgisayarda kurulu değil")
    with (
        tempfile.TemporaryDirectory(prefix="blindlab-sohbet-") as folder,
        tempfile.TemporaryFile() as stdin,
    ):
        stdin.write(question.encode(errors="replace"))
        stdin.seek(0)
        process = _open([program, *command[1:]], stdin, folder, env)
        try:
            output, errors = _read(process, command[0], time.monotonic() + timeout, timeout)
        finally:
            _close(process)
    known = tuple(secrets)
    return Reply(
        process.returncode,
        mask_text(output.decode(errors="replace"), known),
        mask_text(errors.decode(errors="replace"), known),
    )


def _open(
    args: list[str], stdin: IO[bytes], folder: str, env: Mapping[str, str]
) -> subprocess.Popen[bytes]:
    """Program ayrı iş parçacığında açılır: durdurma tam o anda gelse de sahipsiz kalmaz."""
    with ThreadPoolExecutor(1) as pool:
        opening = pool.submit(
            subprocess.Popen,
            args,
            stdin=stdin,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=folder,
            env=dict(env),
            start_new_session=True,  # çocuklarıyla birlikte kapatılabilsin
        )
        try:
            return opening.result()
        except KeyboardInterrupt:
            if opening.exception() is None:
                _close(opening.result())
            raise


def _read(
    process: subprocess.Popen[bytes], name: str, deadline: float, timeout: int
) -> tuple[bytes, bytes]:
    found = {process.stdout: bytearray(), process.stderr: bytearray()}
    with selectors.DefaultSelector() as selector:
        for stream in found:
            selector.register(stream, selectors.EVENT_READ)
        while selector.get_map():
            left = deadline - time.monotonic()
            if left <= 0:
                raise EvalError(f"'{name}' {timeout} saniyede yanıt vermedi, durduruldu")
            ended = process.poll() is not None  # önce bakılır ki son yazdığı okunmadan çıkılmasın
            ready = selector.select(min(left, _LOOK_SECONDS))
            if ended and not ready:
                break
            for key, _ in ready:
                data = os.read(key.fd, _CHUNK)
                if not data:
                    selector.unregister(key.fileobj)
                found[key.fileobj] += data
            if sum(map(len, found.values())) > _OUTPUT_LIMIT:
                size = _OUTPUT_LIMIT >> 20
                raise EvalError(f"'{name}' {size} MB'tan uzun yanıt verdi, durduruldu")
    try:
        process.wait(max(0.0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        raise EvalError(f"'{name}' {timeout} saniyede bitmedi, durduruldu") from None
    return bytes(found[process.stdout]), bytes(found[process.stderr])


def _close(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        _signal(process, signal.SIGTERM)
        try:
            process.wait(_CLOSING_SECONDS)
        except subprocess.TimeoutExpired:
            pass
    _signal(process, signal.SIGKILL)  # geride kalan çocukları da kapatır
    process.wait()
    process.stdout.close()
    process.stderr.close()


def _signal(process: subprocess.Popen[bytes], number: int) -> None:
    try:
        os.killpg(process.pid, number)
    except (ProcessLookupError, PermissionError):  # grupta kimse kalmamış
        pass
