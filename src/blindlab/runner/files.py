"""Dosyaları kaba paket (tar) olarak sokar ve çıkarır.

Ajanın bıraktığı klasör bilgisayarda hiç açılmaz. İçindeki git ayarı, bağlantı veya program
böylece yalnızca veri olarak kalır.
"""

from __future__ import annotations

import hashlib
import io
import os
import tarfile
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import IO

from blindlab.errors import DeliveryTooLarge
from blindlab.runner.masking import MaskingReader, mask_text

WORKSPACE = "workspace"
HOME = "home/agent"
AGENT_UID = 1000
ROOT_UID = 0  # ajanın ve testin değiştiremeyeceği dosyaların sahibi
_MTIME = 1_600_000_000

# Teslim ve kanıt paketinin üst sınırı. Bağımlılık klasörü (ör. node_modules) sığsın diye geniştir.
MAX_DELIVERY_BYTES = 2 * 1024**3
MAX_DELIVERY_ENTRIES = 200_000
_TOO_LARGE = "Teslim veya kanıt paketi çok büyük"

# Yol → içeriğin özeti
Manifest = dict[str, str]


class Bundle:
    """Bir koşunun başlangıç dosyaları. Sonra eklenen klasör aynı adlı dosyanın yerini alır."""

    def __init__(self, *folders: Path | None) -> None:
        self._entries: dict[str, Path] = {}
        for folder in folders:
            if folder is not None:
                self._add(folder)
        self.manifest: Manifest = {
            name: _digest(path) for name, path in self._entries.items() if not _is_dir(path)
        }

    def _add(self, folder: Path) -> None:
        for base, dirs, files in os.walk(folder, followlinks=False):
            dirs.sort()
            for name in sorted(dirs + files):
                path = Path(base) / name
                if name == ".DS_Store" or not (path.is_symlink() or path.exists()):
                    continue
                key = path.relative_to(folder).as_posix()
                if not _is_dir(path):  # klasörün yerine dosya geldiyse eski içeriği kalmasın
                    for old in [k for k in self._entries if k.startswith(f"{key}/")]:
                        del self._entries[old]
                self._entries[key] = path

    def write(self, stream: IO[bytes]) -> None:
        with tarfile.open(fileobj=stream, mode="w|") as tar:
            add_home(tar)
            self.add_to(tar, WORKSPACE, AGENT_UID)

    def add_to(self, tar: tarfile.TarFile, root: str, uid: int) -> None:
        add_folder(tar, root, uid)
        for name, path in sorted(self._entries.items()):
            add_path(tar, f"{root}/{name}", path, uid)


def add_home(tar: tarfile.TarFile) -> None:
    add_folder(tar, HOME, AGENT_UID, 0o700)


def add_folder(tar: tarfile.TarFile, name: str, uid: int, mode: int = 0o755) -> None:
    tar.addfile(_header(name, tarfile.DIRTYPE, mode, uid))


def add_path(tar: tarfile.TarFile, name: str, path: Path, uid: int) -> None:
    if path.is_symlink():
        entry = _header(name, tarfile.SYMTYPE, 0o777, uid)
        entry.linkname = os.readlink(path)
        tar.addfile(entry)
    elif path.is_dir():
        add_folder(tar, name, uid)
    else:
        data = path.read_bytes()
        entry = _header(name, tarfile.REGTYPE, 0o755 if _executable(path) else 0o644, uid)
        entry.size = len(data)
        tar.addfile(entry, io.BytesIO(data))


def add_text(tar: tarfile.TarFile, name: str, text: str, uid: int) -> None:
    data = text.encode(errors="replace")
    entry = _header(name, tarfile.REGTYPE, 0o644, uid)
    entry.size = len(data)
    tar.addfile(entry, io.BytesIO(data))


def within_limits(entries: Iterable[tarfile.TarInfo]) -> Iterator[tarfile.TarInfo]:
    """Paketin girdilerini sayarak verir. Sınır aşılınca kesmez, hata verir."""
    size = 0
    for count, entry in enumerate(entries, start=1):
        size += entry.size
        if count > MAX_DELIVERY_ENTRIES:
            raise DeliveryTooLarge(f"{_TOO_LARGE}: {MAX_DELIVERY_ENTRIES} girdiden fazlası var")
        if size > MAX_DELIVERY_BYTES:
            limit = MAX_DELIVERY_BYTES // 1024**2
            raise DeliveryTooLarge(f"{_TOO_LARGE}: dosyaların toplamı {limit} MB sınırını aştı")
        yield entry


def store_delivery(
    source: IO[bytes], target: IO[bytes], secrets: tuple[bytes, ...] = (), root: str = WORKSPACE
) -> tuple[Manifest, list[str]]:
    """Kaptan gelen `root` klasörünü süzerek saklar. Paketteki adlar hep `workspace` ile başlar.

    Dosya özetlerini ve atlanan girdileri döndürür. Sınırı aşan paket saklanmaz.
    """
    manifest: Manifest = {}
    skipped: list[str] = []
    with (
        tarfile.open(fileobj=source, mode="r|") as incoming,
        tarfile.open(fileobj=target, mode="w|") as stored,
    ):
        for entry in within_limits(incoming):
            _mask_names(entry, secrets)
            if root != WORKSPACE:
                entry = entry.replace(
                    name=WORKSPACE + entry.name.removeprefix(root),
                    linkname=WORKSPACE + entry.linkname.removeprefix(root)
                    if entry.islnk()
                    else entry.linkname,
                )
                for key in ("path", "linkpath"):
                    entry.pax_headers.pop(key, None)
            name = entry.name.removeprefix(WORKSPACE).lstrip("/")
            if not name:
                continue
            if entry.isreg():
                reader = _HashingReader(MaskingReader(incoming.extractfile(entry), secrets))
                stored.addfile(entry, reader)
                manifest[name] = f"file:{bool(entry.mode & 0o100)}:{reader.hexdigest()}"
                continue
            if entry.isdir() or entry.issym() or entry.islnk():
                stored.addfile(entry)
                if entry.issym():
                    manifest[name] = f"link:{entry.linkname}"
                elif entry.islnk():
                    linked = entry.linkname.removeprefix(WORKSPACE).lstrip("/")
                    manifest[name] = manifest.get(linked, f"hardlink:{linked}")
            else:
                skipped.append(name)
    return manifest, skipped


def _mask_names(entry: tarfile.TarInfo, secrets: tuple[bytes, ...]) -> None:
    names = mask_text(entry.name, secrets), mask_text(entry.linkname, secrets)
    if names != (entry.name, entry.linkname):
        entry.name, entry.linkname = names
        # Uzun adların aslı burada da durur ve yazılırken öncelik alır.
        for key in ("path", "linkpath"):
            entry.pax_headers.pop(key, None)


def changes(before: Manifest, after: Manifest) -> dict[str, list[str]]:
    shared = before.keys() & after.keys()
    return {
        "added": sorted(after.keys() - before.keys()),
        "changed": sorted(name for name in shared if before[name] != after[name]),
        "deleted": sorted(before.keys() - after.keys()),
    }


class _HashingReader:
    def __init__(self, source: IO[bytes]) -> None:
        self._source = source
        self._hash = hashlib.sha256()

    def read(self, size: int = -1) -> bytes:
        data = self._source.read(size)
        self._hash.update(data)
        return data

    def hexdigest(self) -> str:
        return self._hash.hexdigest()


def _header(name: str, kind: bytes, mode: int, uid: int) -> tarfile.TarInfo:
    entry = tarfile.TarInfo(name)
    entry.type, entry.mode, entry.mtime = kind, mode, _MTIME
    entry.uid = entry.gid = uid
    return entry


def _is_dir(path: Path) -> bool:
    return path.is_dir() and not path.is_symlink()


def _executable(path: Path) -> bool:
    return bool(path.stat().st_mode & 0o100)


def _digest(path: Path) -> str:
    if path.is_symlink():
        return f"link:{os.readlink(path)}"
    return f"file:{_executable(path)}:{hashlib.sha256(path.read_bytes()).hexdigest()}"
