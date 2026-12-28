"""Bir teslimin kol kimliği ayıklanmış dosyaları tek tek. Paket açılmaz, veri olarak okunur."""

from __future__ import annotations

import tarfile
from collections.abc import Iterable, Iterator
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

from blindlab.runner.deliveries import delivered_names
from blindlab.runner.files import WORKSPACE
from blindlab.runner.materials import LOGS, Side, hidden_names
from blindlab.runner.tester import FILES

DELIVERY = "delivery"  # teslim edilen dosyaların yeri. Kanıtın yeri "evidence/<adım>" olur


@dataclass(frozen=True)
class Piece:
    place: str
    name: str
    size: int


def pieces(side: Side) -> list[Piece]:
    """Teslimin ve kanıtların görülebilen dosyaları. Bağlantılar ve boş kayıtlar yoktur."""
    hidden = hidden_names(delivered_names(side.delivery), side.hidden) | side.restored.keys()
    found = [piece for piece in _packed(side.delivery, DELIVERY) if piece.name not in hidden]
    for step in side.evidence:
        place = f"evidence/{step.name}"
        sizes = {log: (step / log).stat().st_size for log in LOGS}
        found += [Piece(place, log, size) for log, size in sizes.items() if size]
        # Paketteki yol, adımın kendi kayıtlarıyla aynı adı taşıyabilir.
        found += [Piece(f"{place}/files", p.name, p.size) for p in _packed(step / FILES, place)]
    return found


def read_pieces(side: Side, wanted: Iterable[Piece]) -> Iterator[tuple[Piece, bytes]]:
    """İçerikleri istenen sırayla verir. `wanted`, `pieces` işlevinden gelmiş olmalı."""
    steps = {f"evidence/{step.name}": step for step in side.evidence}
    packages = {DELIVERY: side.delivery}
    packages |= {f"{place}/files": step / FILES for place, step in steps.items()}
    opened: dict[str, tuple[tarfile.TarFile, dict[str, tarfile.TarInfo]]] = {}
    with ExitStack() as closing:
        for piece in wanted:
            if piece.place not in packages:
                yield piece, (steps[piece.place] / piece.name).read_bytes()
                continue
            if piece.place not in opened:
                tar = closing.enter_context(tarfile.open(packages[piece.place], mode="r:"))
                opened[piece.place] = tar, {entry.name: entry for entry in tar if entry.isreg()}
            tar, members = opened[piece.place]
            yield piece, tar.extractfile(members[f"{WORKSPACE}/{piece.name}"]).read()


def _packed(package: Path, place: str) -> Iterator[Piece]:
    with tarfile.open(package, mode="r:") as stored:
        sizes = {entry.name: entry.size for entry in stored if entry.isreg()}
    for name in sorted(sizes):
        yield Piece(place, name.removeprefix(f"{WORKSPACE}/"), sizes[name])
