"""Hakemin göreceği dosyalar: başlangıç, A ve B. Kimin yaptığını söyleyen her şey ayıklanır.

/workspace/start                başlangıç dosyaları
/workspace/A/delivery           teslim (B için aynısı)
/workspace/A/evidence/<adım>    deneyin ürettiği kanıt: stdout.log, stderr.log, files/
"""

from __future__ import annotations

import tarfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import IO

from evalcore.runner.deliveries import add_delivery, delivered_names
from evalcore.runner.files import ROOT_UID, WORKSPACE, Bundle, add_folder, add_home, add_path
from evalcore.runner.tester import EVIDENCE, FILES

SIDES = ("A", "B")
_MTIME = 1_600_000_000  # dosya tarihi ajanın ne kadar çalıştığını gösterir, hepsi aynı yapılır
_LOGS = ("stdout.log", "stderr.log")


@dataclass(frozen=True)
class Side:
    delivery: Path  # delivery.tar
    hidden: frozenset[str] = frozenset()  # kolun kendi dosyaları
    # Kolun değiştirdiği ama ajanın dokunmadığı başlangıç dosyaları: hakem aslını görür.
    restored: dict[str, Path] = field(default_factory=dict)
    evidence: tuple[Path, ...] = ()  # kanıt adımlarının klasörleri
    media: tuple[str, ...] = ()  # hakemin metin dışında açabildiği uzantılar

    def unreadable(self) -> dict[Path, set[str]]:
        return {step: _unreadable(step / FILES, self.media) for step in self.evidence}

    def shown_evidence(self) -> set[str]:
        """Kap içinde bu tarafın klasörüne göre kanıt dosyaları."""
        shown = set()
        for step, skipped in self.unreadable().items():
            base = f"{EVIDENCE}/{step.name}"
            shown |= {f"{base}/{log}" for log in _LOGS if (step / log).stat().st_size}
            names = delivered_names(step / FILES).items()
            shown |= {f"{base}/files/{n}" for n, folder in names if not folder and n not in skipped}
        return shown


@dataclass(frozen=True)
class Material:
    start: Path | None
    sides: tuple[Side, Side]

    def write(self, stream: IO[bytes]) -> None:
        with tarfile.open(fileobj=stream, mode="w|") as tar:
            add_home(tar)
            add_folder(tar, WORKSPACE, ROOT_UID)
            Bundle(self.start).add_to(tar, f"{WORKSPACE}/start", ROOT_UID)
            for letter, side in zip(SIDES, self.sides, strict=True):
                _add_side(tar, f"{WORKSPACE}/{letter}", side)


def _add_side(tar: tarfile.TarFile, root: str, side: Side) -> None:
    add_folder(tar, root, ROOT_UID)
    skip = _hidden_names(delivered_names(side.delivery), side.hidden)
    _add(tar, side.delivery, f"{root}/delivery", skip | side.restored.keys())
    for name, path in side.restored.items():
        add_path(tar, f"{root}/delivery/{name}", path, ROOT_UID)
    if side.evidence:
        add_folder(tar, f"{root}/{EVIDENCE}", ROOT_UID)
    for step, unreadable in side.unreadable().items():
        base = f"{root}/{EVIDENCE}/{step.name}"
        add_folder(tar, base, ROOT_UID)
        for log in _LOGS:
            if (step / log).stat().st_size:
                add_path(tar, f"{base}/{log}", step / log, ROOT_UID)
        _add(tar, step / FILES, f"{base}/files", unreadable)


def _add(tar: tarfile.TarFile, package: Path, root: str, skip: set[str]) -> None:
    add_delivery(tar, package, read_only=True, root=root, skip=skip, mtime=_MTIME)


def _hidden_names(names: dict[str, bool], hidden: frozenset[str]) -> set[str]:
    """Kolun dosyaları, yalnızca onlar yüzünden var olan klasörler ve git geçmişi.

    Git geçmişinde ajanın adı ve çalışma saatleri yazar.
    """
    skip = {n for n in names if n in hidden or ".git" in PurePosixPath(n).parts}
    kept = {
        str(parent)
        for name, folder in names.items()
        if name not in skip and not folder
        for parent in PurePosixPath(name).parents
    }
    parents = {str(parent) for name in hidden for parent in PurePosixPath(name).parents}
    return skip | {name for name in names if names[name] and name in parents - kept}


def _unreadable(package: Path, media: tuple[str, ...]) -> set[str]:
    """Bağlantı da açılamaz sayılır: gösterdiği yer hakemin kabında yoktur veya başka dosyadır."""
    found: set[str] = set()
    with tarfile.open(package, mode="r:") as stored:
        for entry in stored:
            name = entry.name.removeprefix(f"{WORKSPACE}/")
            if entry.isreg():
                known = PurePosixPath(name).suffix.lower().lstrip(".") in media
                closed = not known and not _is_text(stored.extractfile(entry))
            else:
                target = entry.linkname.removeprefix(f"{WORKSPACE}/")
                closed = entry.issym() or (entry.islnk() and target in found)
            if closed:
                found.add(name)
    return found


def _is_text(content: IO[bytes]) -> bool:
    data = content.read()
    try:
        return b"\0" not in data and data.decode() is not None
    except UnicodeDecodeError:
        return False
