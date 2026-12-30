"""Rapora eklenen videolar. Deney sahibi seçip koyar, motor kendiliğinden eklemez.

results/kanit/<görev>/<kol>.mp4    video, .webm de olur
results/kanit/<görev>/<kol>.png    isteğe bağlı kapak resmi, .webp de olur

Rapor dosyası videoyu içine almaz, yanındaki `kanit` klasöründen açar.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

FOLDER = "kanit"
VIDEOS = {".mp4": "video/mp4", ".webm": "video/webm"}
POSTERS = {".png": "image/png", ".webp": "image/webp"}


@dataclass(frozen=True)
class Clip:
    task: str
    arm: str
    video: str  # sayfaya göre adresi
    poster: str = ""


def find_clips(results: Path, tasks: Iterable[str], arms: Iterable[str]) -> tuple[Clip, ...]:
    """Yalnızca raporda bulunan görev ve kolların dosyaları."""
    arms = tuple(arms)
    found = []
    for task in tasks:
        for arm in arms:
            if video := _pick(results, task, arm, VIDEOS):
                found.append(Clip(task, arm, video, _pick(results, task, arm, POSTERS)))
    return tuple(found)


def read_clip(results: Path, clip: Clip, *, poster: bool) -> tuple[str, bytes]:
    """Videonun veya kapağının türü ve içeriği. `clip`, `find_clips` sonucundan gelir."""
    file = results / (clip.poster if poster else clip.video)
    return (VIDEOS | POSTERS)[file.suffix], file.read_bytes()


def _pick(results: Path, task: str, arm: str, kinds: Iterable[str]) -> str:
    """Bağlantı (symlink) izlenmez, klasörün dışındaki bir dosya rapora giremez."""
    folder = results / FOLDER / task
    if folder.is_symlink() or folder.parent.is_symlink():
        return ""
    for suffix in kinds:
        file = folder / f"{arm}{suffix}"
        if file.is_file() and not file.is_symlink():
            return file.relative_to(results).as_posix()
    return ""
