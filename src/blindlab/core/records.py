"""Koşu kayıtlarının tek yazıldığı yer.

results/<görev>/<kol>/r01-<girdi özeti>/attempt-1/
    stdout.log, stderr.log   ajanın ham çıktısı
    delivery.tar             teslim. Bilerek açılmadan saklanır
    record.json              en son yazılır. Yoksa deneme yarıda kalmıştır
    tests-<test özeti>/attempt-1/
        <test>/              testin çıktıları
        record.json          testlerin kararı
results/_judge/               hakemin yanıtları, düzeni `core/judging.py` içinde
results/_jev/                 Jev'in yanıtları, düzeni `core/jev.py` içinde
results/_human/               insan hakeminin kararları, düzeni `core/reviews.py` içinde
results/_pilot/               V0 pilotunun kayıtları, aynı düzende. Asıl deney bunları hiç okumaz
results/current.json         son başlatılan deneyin koşuları ve klasörleri, rapor buradan okur

Girdi özeti klasör adındadır: istem, dosyalar, ajan veya imaj değişince koşu yeniden yapılır,
eski kayıt yerinde kalır. Tekrar, kol veya görev eklemek bitmiş koşuları geçersiz kılmaz.
Gizli test değişince ajan yeniden çalışmaz, saklanan teslim yeniden test edilir.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from blindlab.core.failures import Failure
from blindlab.errors import EvalError

RECORD = "record.json"
CURRENT = "current.json"
_ATTEMPT = re.compile(r"attempt-(\d+)")


@contextmanager
def results_lock(results: Path) -> Iterator[None]:
    """Aynı deneyi iki motorun birden çalıştırmasını önler."""
    results.mkdir(parents=True, exist_ok=True)
    with (results / ".lock").open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise EvalError("Bu deney şu anda başka bir pencerede çalışıyor") from None
        yield


class Attempts:
    """Bir koşunun, bir teslimin testlerinin veya bir hakem sorusunun denemeleri.

    Kolun hatası onun sonucudur. Hakemin hatası sonuç değildir: `failures_final` False ise
    karar vermeyen deneme bitmiş sayılmaz, deney yeniden başlatılınca bir daha sorulur.
    """

    def __init__(self, path: Path, *, failures_final: bool = True) -> None:
        self.path = path
        self._failures_final = failures_final

    def all(self) -> list[Path]:
        if not self.path.is_dir():
            return []
        found = [(int(m[1]), p) for p in self.path.iterdir() if (m := _ATTEMPT.fullmatch(p.name))]
        return [path for _, path in sorted(found)]

    def finished(self) -> Path | None:
        """Paydaya giren deneme. Dışarıda kalan veya yarıda kesilen deneme koşuyu bitirmez."""
        for attempt in self.all():
            if record := read_record(attempt):
                failure = record["failure"]
                if failure is None:
                    return attempt
                if self._failures_final and Failure(failure["class"]).counts:
                    return attempt
        return None

    def latest(self) -> Path | None:
        """Biten deneme, yoksa kaydı olan son deneme."""
        recorded = [path for path in self.all() if (path / RECORD).is_file()]
        return self.finished() or (recorded[-1] if recorded else None)

    def new_attempt(self) -> Path:
        """Sıradaki boş klasör. Aynı anda isteyen iki iş aynı klasörü alamaz."""
        while True:
            numbers = [int(p.name.removeprefix("attempt-")) for p in self.all()]
            path = self.path / f"attempt-{max(numbers, default=0) + 1}"
            try:
                path.mkdir(parents=True)
            except FileExistsError:  # araya başka iş girdi
                continue
            return path


def read_record(attempt: Path) -> dict | None:
    path = attempt / RECORD
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def write_record(attempt: Path, record: dict) -> None:
    """Kaydı bir kerede yazar. Yarım kayıt oluşmaz, var olan kaydın üstüne yazılmaz."""
    partial = _write_partial(attempt / RECORD, record)
    os.link(partial, attempt / RECORD)
    partial.unlink()


def replace_record(folder: Path, record: dict) -> None:
    """Var olan kaydın yerine geçer. Yalnızca insanın kendi kararı için, koşu kaydı değişmez."""
    folder.mkdir(parents=True, exist_ok=True)
    _write_partial(folder / RECORD, record).replace(folder / RECORD)


def write_current(results: Path, current: dict) -> None:
    """Paralel koşuda da yalnızca ana iş parçacığı çağırır (`core/crew.py`)."""
    path = results / CURRENT
    _write_partial(path, current).replace(path)


def read_current(results: Path) -> dict:
    try:
        return json.loads((results / CURRENT).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise EvalError(f"Burada raporlanacak koşu yok: {results}") from None


def _write_partial(path: Path, data: dict) -> Path:
    partial = path.with_name(f"{path.name}.partial")
    with partial.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    return partial
