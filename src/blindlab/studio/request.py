"""Studio adreslerine gelen istek ve JSON olmayan yanıt."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

from blindlab.studio.library import Library
from blindlab.studio.sessions import Session, Sessions


@dataclass(frozen=True)
class File:
    """JSON olmayan yanıt."""

    content: bytes
    kind: str
    download: str | None = None  # kaydedilecek dosyanın adı
    locked: bool = False  # ajanın yazdığı, içinde betik olabilen sayfa veya çizim

    @property
    def disposition(self) -> str | None:
        return self.download and f"attachment; filename*=UTF-8''{quote(self.download)}"


@dataclass(frozen=True)
class Studio:
    library: Library
    sessions: Sessions = field(default_factory=Sessions)


@dataclass(frozen=True)
class Request:
    studio: Studio
    key: str | None  # deneyin kimliği
    query: dict[str, str]
    body: dict

    @property
    def root(self) -> Path:
        return self.studio.library.root(self.key)

    @property
    def session(self) -> Session | None:
        return self.studio.sessions.get(self.root)
