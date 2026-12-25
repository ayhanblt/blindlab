"""Saklanan teslimi test kaplarına koyar. Paket bilgisayarda açılmaz, girdi girdi aktarılır.

Teslimi ajan hazırladığı için içindeki bağlantılara güvenilmez. Kapta teslimin dışına yazan veya
beklenen cevabı kendi cevabı gibi gösteren bağlantı kaba girmez.
"""

from __future__ import annotations

import os
import tarfile
from pathlib import Path

from evalcore.runner.files import AGENT_UID, ROOT_UID, WORKSPACE, add_folder

_MAX_LINKS = 40  # Linux'un tek yolda izlediği en çok bağlantı


def add_delivery(tar: tarfile.TarFile, delivery: Path, *, read_only: bool) -> None:
    """Kopyayı ekler. `read_only` ise dosyalar root'undur, dışarı çıkan bağlantılar atlanır."""
    with tarfile.open(delivery, mode="r:") as stored:
        members = stored.getmembers()
        links = {entry.name: entry.linkname for entry in members if entry.issym()}
        # Saklanan pakette kök klasörün kendi girdisi yoktur.
        add_folder(tar, WORKSPACE, ROOT_UID if read_only else AGENT_UID)
        folders, files = {WORKSPACE}, set()
        for entry in members:
            parent = entry.name.rpartition("/")[0]
            if entry.name in folders or entry.name in files:
                continue
            # Üst klasörü gerçek bir klasör olmayan girdi, bağlantı üzerinden başka yere yazar.
            if parent not in folders:
                continue
            if entry.islnk() and entry.linkname not in files:
                continue
            if read_only and entry.issym() and not _stays_inside(entry.name, links):
                continue
            (folders if entry.isdir() else files).add(entry.name)
            content = stored.extractfile(entry) if entry.isreg() else None
            tar.addfile(_copy(entry, read_only), content)


def _copy(entry: tarfile.TarInfo, read_only: bool) -> tarfile.TarInfo:
    copy = tarfile.TarInfo(entry.name)
    copy.type, copy.linkname, copy.size = entry.type, entry.linkname, entry.size
    copy.mtime, copy.mode = entry.mtime, entry.mode
    if read_only:
        copy.mode = 0o755 if entry.isdir() or entry.mode & 0o100 else 0o644
    else:
        copy.uid, copy.gid = entry.uid, entry.gid
    return copy


def _stays_inside(name: str, links: dict[str, str]) -> bool:
    """Bağlantıyı Linux gibi izler. Yol teslimin içinde kalıyorsa doğrudur."""
    place = name.split("/")[:-1]
    waiting = _parts(links[name])
    if os.path.isabs(links[name]):
        place = []
    followed = 1
    while waiting:
        part = waiting.pop(0)
        if part == "..":
            place = place[:-1]
        else:
            place = [*place, part]
        if place and place[0] != WORKSPACE:
            return False
        if not place and not waiting:
            return False
        target = links.get("/".join(place))
        if target is not None:
            followed += 1
            if followed > _MAX_LINKS:
                return False
            place = [] if os.path.isabs(target) else place[:-1]
            waiting = _parts(target) + waiting
    return bool(place)


def _parts(path: str) -> list[str]:
    return [part for part in path.split("/") if part not in ("", ".")]
