"""Saklanan teslimi test ve hakem kaplarına koyar. Paket bilgisayarda açılmaz, aktarılır.

Teslimi ajan hazırladığı için içindeki bağlantılara güvenilmez. Kapta teslimin dışına yazan veya
başka bir dosyayı kendi cevabı gibi gösteren bağlantı kaba girmez.
"""

from __future__ import annotations

import os
import tarfile
from collections.abc import Set
from pathlib import Path

from blindlab.runner.files import (
    AGENT_UID,
    ROOT_UID,
    WORKSPACE,
    Bundle,
    add_folder,
    within_limits,
)

_MAX_LINKS = 40  # Linux'un tek yolda izlediği en çok bağlantı


def add_delivery(
    tar: tarfile.TarFile,
    delivery: Path,
    *,
    read_only: bool,
    root: str = WORKSPACE,
    skip: Set[str] = frozenset(),
    mtime: int | None = None,
) -> None:
    """Kopyayı `root` klasörüne ekler.

    `read_only` ise dosyalar root'undur, dışarı çıkan bağlantılar atlanır. `skip` içindeki yollar
    girmez. `mtime` verilirse bütün dosyalar aynı tarihi taşır.
    """
    with tarfile.open(delivery, mode="r:") as stored:
        members = list(within_limits(stored))
        links = {entry.name: entry.linkname for entry in members if entry.issym()}
        # Saklanan pakette kök klasörün kendi girdisi yoktur.
        add_folder(tar, root, ROOT_UID if read_only else AGENT_UID)
        folders, files = {WORKSPACE}, set()
        for entry in members:
            parent = entry.name.rpartition("/")[0]
            if entry.name in folders or entry.name in files:
                continue
            # Üst klasörü gerçek bir klasör olmayan girdi, bağlantı üzerinden başka yere yazar.
            if parent not in folders or entry.name.removeprefix(f"{WORKSPACE}/") in skip:
                continue
            if entry.islnk() and entry.linkname not in files:
                continue
            if read_only and entry.issym() and not _stays_inside(entry.name, links, root):
                continue
            (folders if entry.isdir() else files).add(entry.name)
            content = stored.extractfile(entry) if entry.isreg() else None
            tar.addfile(_copy(entry, read_only, root, mtime), content)


def pack_delivery(target: Path, *folders: Path | None) -> None:
    """Ajan çalışmadan, bilgisayardaki dosyalardan teslim kurar. Sonraki klasör öncekini ezer."""
    with tarfile.open(target, mode="w") as tar:
        Bundle(*folders).add_to(tar, WORKSPACE, AGENT_UID)


def delivered_names(delivery: Path) -> dict[str, bool]:
    """Teslimdeki yollar → klasör mü?"""
    with tarfile.open(delivery, mode="r:") as stored:
        entries = within_limits(stored)
        return {entry.name.removeprefix(f"{WORKSPACE}/"): entry.isdir() for entry in entries}


def _copy(entry: tarfile.TarInfo, read_only: bool, root: str, mtime: int | None) -> tarfile.TarInfo:
    copy = tarfile.TarInfo(root + entry.name.removeprefix(WORKSPACE))
    copy.type, copy.linkname, copy.size = entry.type, entry.linkname, entry.size
    if entry.islnk():
        copy.linkname = root + entry.linkname.removeprefix(WORKSPACE)
    elif entry.issym() and root != WORKSPACE and os.path.isabs(entry.linkname):
        copy.linkname = "/".join(["", root, *_parts(entry.linkname)[1:]])
    copy.mtime, copy.mode = entry.mtime if mtime is None else mtime, entry.mode
    if read_only:
        copy.mode = 0o755 if entry.isdir() or entry.mode & 0o100 else 0o644
    else:
        copy.uid, copy.gid = entry.uid, entry.gid
    return copy


def _stays_inside(name: str, links: dict[str, str], root: str) -> bool:
    """Bağlantıyı Linux gibi izler. Yol teslimin içinde kalıyorsa doğrudur."""
    place = name.split("/")[:-1]
    waiting = _parts(links[name])
    if os.path.isabs(links[name]):
        place = []
    followed = 1
    while waiting:
        part = waiting.pop(0)
        if part == "..":
            # Dışarı çıkıp geri dönen yol, hakem kabında rakibin dosyasına varabilir.
            if root != WORKSPACE and len(place) < 2:
                return False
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
