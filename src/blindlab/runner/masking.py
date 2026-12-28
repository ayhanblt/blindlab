"""Giriş bilgisini kaydedilen her şeyden siler.

Aynı uzunlukta yıldız yazılır ki dosya boyutları ve paket bozulmasın. Yalnızca olduğu gibi yazılmış
değer bulunur, sıkıştırılmış veya dönüştürülmüş hali bulunamaz.
"""

from __future__ import annotations

import io
import re
import tarfile
from collections.abc import Iterable
from typing import IO

_CHUNK = 1 << 16
_LONG = re.compile(rb"[A-Za-z0-9._~+/=|-]{40,}")


def mask_text(text: str, secrets: Iterable[bytes]) -> str:
    """Dosya adı ve hata mesajı gibi kısa metinler için."""
    raw = text.encode(errors="surrogateescape")
    return MaskingReader(io.BytesIO(raw), secrets).read().decode(errors="surrogateescape")


class MaskingReader:
    def __init__(self, source: IO[bytes], secrets: Iterable[bytes]) -> None:
        ordered = sorted({s for s in secrets if s}, key=len, reverse=True)
        self._pattern = re.compile(b"|".join(map(re.escape, ordered))) if ordered else None
        # Parçanın sonuna denk gelen değer kaçmasın diye bu kadar bayt hep önden okunur.
        self._ahead = len(ordered[0]) - 1 if ordered else 0
        self._source = source
        self._buffer = b""
        self._ended = False

    def read(self, size: int = -1) -> bytes:
        if self._pattern is None:
            return self._source.read(size)
        wanted = float("inf") if size < 0 else size + self._ahead
        while not self._ended and len(self._buffer) < wanted:
            data = self._source.read(_CHUNK)
            self._ended = not data
            self._buffer += data
        masked = self._pattern.sub(lambda found: b"*" * len(found[0]), self._buffer)
        cut = len(masked) if size < 0 else size
        self._buffer = masked[cut:]
        return masked[:cut]


def copy_masked(source: IO[bytes], target: IO[bytes], secrets: Iterable[bytes]) -> None:
    reader = MaskingReader(source, secrets)
    while data := reader.read(_CHUNK):
        target.write(data)


def secrets_in_home(package: bytes) -> tuple[bytes, ...]:
    """Resmî girişin bıraktığı dosyalardaki uzun anahtarlar. Dosyaların biçimi ajana özeldir."""
    found = set()
    with tarfile.open(fileobj=io.BytesIO(package)) as tar:
        for entry in tar:
            if entry.isreg() and entry.size <= _CHUNK:
                found.update(_LONG.findall(tar.extractfile(entry).read()))
    return tuple(sorted(value for value in found if _looks_random(value)))


def _looks_random(value: bytes) -> bool:
    """Çizgi, adres ve klasör yolu anahtar değildir, silinirse teslimdeki aynı yazılar bozulur."""
    digits = sum(48 <= byte <= 57 for byte in value)
    return digits >= 3 and not value.startswith(b"//") and value.upper() != value.lower()
