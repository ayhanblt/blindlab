"""Tek bir koşunun yakından görünümü: ajanın son mesajı, ham çıktının sonu ve görsel kanıtlar.

Yalnızca kayıtları okur. Görseller paketten açılmadan, veri olarak alınır.
"""

from __future__ import annotations

import tarfile
from collections import deque
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from blindlab.agents.outputs import read_output
from blindlab.core.records import Attempts, read_record
from blindlab.errors import EvalError
from blindlab.runner.files import WORKSPACE
from blindlab.runner.tester import FILES

_LINES = 200
_LENGTH = 20_000
# Tarayıcının betik çalıştırmadan gösterdiği biçimler. SVG betik taşıyabildiği için yoktur.
PICTURES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


@dataclass(frozen=True)
class Transcript:
    message: str  # ajanın son mesajı. Çıktı biçimi bilinmiyorsa boştur
    output: str  # ekran çıktısının sonu
    errors: str
    attempts: int


@dataclass(frozen=True)
class Picture:
    step: str  # kanıt adımı
    name: str  # paketteki yolu


def read_transcript(results: Path, entry: dict, output: str | None) -> Transcript | None:
    """`entry`, plandaki bir koşudur. `output`, ajanın çıktı biçimidir."""
    attempts = Attempts(results / entry["folder"])
    if not (attempt := attempts.latest()):
        return None
    out, err = attempt / "stdout.log", attempt / "stderr.log"
    message = ""
    if output and out.is_file():
        with out.open(encoding="utf-8", errors="replace") as lines:
            message = read_output(output, lines).text
    return Transcript(message, _tail(out), _tail(err), len(attempts.all()))


def pictures(results: Path, entry: dict) -> list[Picture]:
    found = []
    for step, package in _packages(results, entry).items():
        with tarfile.open(package, mode="r:") as stored:
            names = [item.name for item in stored if item.isreg() and _kind(item.name)]
        found += [Picture(step, name.removeprefix(f"{WORKSPACE}/")) for name in sorted(names)]
    return found


def read_picture(results: Path, entry: dict, picture: Picture) -> tuple[str, bytes]:
    """Görselin türü ve içeriği."""
    if picture not in pictures(results, entry):
        raise EvalError(f"Görsel bulunamadı: {picture.name}")
    with tarfile.open(_packages(results, entry)[picture.step], mode="r:") as stored:
        content = stored.extractfile(f"{WORKSPACE}/{picture.name}")
        return _kind(picture.name), content.read()


def _packages(results: Path, entry: dict) -> dict[str, Path]:
    """Kanıt adımı → ürettiği dosyaların paketi."""
    attempt = Attempts(results / entry["folder"]).latest()
    if not attempt or not entry["tests"]:
        return {}
    tested = Attempts(attempt / entry["tests"]["folder"]).latest()
    steps = read_record(tested).get("evidence", {}) if tested else {}
    return {step: path for step in steps if (path := tested / step / FILES).is_file()}


def _kind(name: str) -> str | None:
    return PICTURES.get(PurePosixPath(name).suffix.lower())


def _tail(log: Path) -> str:
    if not log.is_file():
        return ""
    with log.open(encoding="utf-8", errors="replace") as lines:
        return "".join(deque(lines, _LINES))[-_LENGTH:].strip()
