"""İnsan hakeminin kararları. AI hakemine, Jev'e ve test sonucuna karışmaz.

results/_human/<görev>/<birinci kol>/<ikinci kol>/r01-<özet>/record.json

Özette iki teslimin kaydı ve kanıtları vardır: biri değişirse çift yeniden sorulur. A'nın hangi
kol olduğu özetten çıkar. Böylece her çiftte rastgeledir ama yarıda bırakılınca değişmez.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path
from typing import TYPE_CHECKING

from blindlab import PRODUCT_NAME, __version__
from blindlab.core.comparisons import TIE, State, eligible
from blindlab.core.records import read_record, replace_record
from blindlab.core.traces import fingerprint
from blindlab.errors import EvalError

if TYPE_CHECKING:
    from blindlab.core.results import Result

FOLDER = "_human"
CHOICES = ("A", "B", TIE)
_writing = threading.Lock()


@dataclass(frozen=True)
class Review:
    task: str
    repeat: int
    arms: tuple[str, str]
    state: State
    folder: str = ""  # kararın yeri. Sorulmayacak çiftte boştur
    shown: tuple[str, str] | None = None  # A ve B olarak gösterilen kollar
    record: dict | None = None

    @property
    def label(self) -> str:
        return f"{self.task} / {self.repeat} / {self.arms[0]} - {self.arms[1]}"

    @property
    def id(self) -> str:
        """Tarayıcının bildiği ad. Kolu söylemez."""
        return self.folder[-12:]

    @property
    def winner(self) -> str | None:
        """Kazanan kol, beraberlikte None."""
        return self.record and dict(zip("AB", self.shown, strict=True)).get(self.record["choice"])

    @property
    def note(self) -> str:
        return self.record["note"] if self.record else ""

    @property
    def decided_at(self) -> str | None:
        """Kararın sürümü yerine geçer, her yazılışta değişir."""
        return self.record["decided_at"] if self.record else None


def load_reviews(results: Path, current: dict, runs: tuple[Result, ...]) -> tuple[Review, ...]:
    """Bütün çiftler. Hangilerinin sorulacağı AI hakemindekiyle aynı kurala bağlıdır."""
    judge = current.get("judge")
    compare_failed = bool(judge and judge["compare_failed"])
    entries = {(run["task"], run["arm"], run["repeat"]): run for run in current["runs"]}
    by_run = {(run.task, run.arm, run.repeat): run for run in runs}
    prints: dict[tuple, dict] = {}

    def seen(place: tuple) -> dict:
        if place not in prints:
            prints[place] = fingerprint(results, entries[place])
        return prints[place]

    found = []
    for repeat in range(1, current["repeats"] + 1):
        for task in current["tasks"]:
            for arms in combinations(current["arms"], 2):
                places = [(task, arm, repeat) for arm in arms]
                state = eligible(*(by_run[place] for place in places), compare_failed)
                if state:
                    found.append(Review(task, repeat, arms, state))
                    continue
                sides = json.dumps([places, [seen(place) for place in places]], sort_keys=True)
                digest = hashlib.sha256(sides.encode()).hexdigest()
                folder = f"{FOLDER}/{task}/{'/'.join(arms)}/r{repeat:02d}-{digest[:12]}"
                shown = arms if int(digest[-1], 16) % 2 else arms[::-1]
                record = read_record(results / folder)
                state = State.DECIDED if record else State.WAITING
                found.append(Review(task, repeat, arms, state, folder, shown, record))
    return tuple(found)


def decide(results: Path, review: Review, choice: str, note: str, seen: str | None) -> None:
    """Kararı yazar veya düzeltir. `seen`, ekranda görünen kararın `decided_at` değeridir.

    Kayıt o arada değiştiyse (çift tıklama, ikinci sekme) üstüne yazılmaz.
    """
    if choice not in CHOICES or not review.folder:
        raise EvalError("Bu çift için geçerli bir karar gelmedi")
    folder = results / review.folder
    record = {
        "schema": 1,
        "engine": {"name": PRODUCT_NAME, "version": __version__},
        "task": review.task,
        "repeat": review.repeat,
        "shown": dict(zip("AB", review.shown, strict=True)),
        "choice": choice,
        "note": " ".join(note.split()),
        "decided_at": datetime.now(UTC).isoformat(),
    }
    with _writing:
        saved = read_record(folder)
        if (saved and saved["decided_at"]) != seen:
            raise EvalError("Bu çiftin kararı başka bir yerde değişmiş, sayfayı yenile")
        replace_record(folder, record)
