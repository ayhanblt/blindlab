"""Koşu kayıtlarının tek yazıldığı yer.

results/<görev>/<kol>/r01-<girdi özeti>/attempt-1/
    stdout.log, stderr.log   ajanın ham çıktısı
    delivery.tar             teslim. Bilerek açılmadan saklanır
    record.json              en son yazılır. Yoksa deneme yarıda kalmıştır

Girdi özeti klasör adındadır: istem, dosyalar, ajan veya imaj değişince koşu yeniden yapılır,
eski kayıt yerinde kalır. Tekrar, kol veya görev eklemek bitmiş koşuları geçersiz kılmaz.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from evalcore.core.failures import Failure
from evalcore.core.plan import Run
from evalcore.errors import EvalError

_ATTEMPT = re.compile(r"attempt-(\d+)")


@contextmanager
def results_lock(results: Path) -> Iterator[None]:
    """Aynı deneyi iki motorun birden çalıştırmasını önler."""
    results.mkdir(exist_ok=True)
    with (results / ".lock").open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise EvalError("Bu deney şu anda başka bir pencerede çalışıyor") from None
        yield


class RunFolder:
    def __init__(self, results: Path, run: Run, input_digest: str) -> None:
        name = f"r{run.repeat:02d}-{input_digest[:12]}"
        self.path = results / run.task.id / run.arm.id / name

    def attempts(self) -> list[Path]:
        if not self.path.is_dir():
            return []
        found = [(int(m[1]), p) for p in self.path.iterdir() if (m := _ATTEMPT.fullmatch(p.name))]
        return [path for _, path in sorted(found)]

    def valid_record(self) -> dict | None:
        """Paydaya giren kayıt. Dışarıda kalan veya yarıda kesilen deneme koşuyu bitirmez."""
        for attempt in self.attempts():
            path = attempt / "record.json"
            if path.is_file():
                record = json.loads(path.read_text(encoding="utf-8"))
                failure = record["failure"]
                if failure is None or Failure(failure["class"]).counts:
                    return record
        return None

    def new_attempt(self) -> Path:
        numbers = [int(p.name.removeprefix("attempt-")) for p in self.attempts()]
        path = self.path / f"attempt-{max(numbers, default=0) + 1}"
        path.mkdir(parents=True)
        return path


def write_record(attempt: Path, record: dict) -> None:
    """Kaydı bir kerede yazar. Yarım kayıt oluşmaz, var olan kaydın üstüne yazılmaz."""
    partial = attempt / "record.json.partial"
    with partial.open("w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.link(partial, attempt / "record.json")
    partial.unlink()
