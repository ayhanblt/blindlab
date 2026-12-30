"""Aynı anda süren işlerin durdurulması.

Ctrl+C yalnızca ana iş parçacığına ulaşır. Paralel koşuda kapları işçiler bekler, bu yüzden ana iş
parçacığı durdurmayı onlara `Stop` ile iletir: bekledikleri Docker komutu kesilir ve işçi, sıralı
koşudaki gibi `KeyboardInterrupt` alır. Kabı silen kod böylece iki durumda da aynıdır.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Protocol


class _Process(Protocol):
    def kill(self) -> None: ...


class Stop:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._asked = False
        self._watched: set[_Process] = set()

    def ask(self) -> None:
        with self._lock:
            self._asked = True
            for process in self._watched:
                process.kill()

    def check(self) -> None:
        if self._asked:
            raise KeyboardInterrupt

    @contextmanager
    def watching(self, process: _Process) -> Iterator[None]:
        """Durdurma gelirse süreci keser. Kesilen sürecin sonucu veya hatası sonuç sayılmaz."""
        with self._lock:
            self._watched.add(process)
            if self._asked:
                process.kill()
        try:
            yield
        finally:
            with self._lock:
                self._watched.discard(process)
            self.check()


_current: ContextVar[Stop] = ContextVar("stop")

use = _current.set  # işçi, başlarken `Stop` nesnesini bununla alır


def current() -> Stop:
    """İşçi olmayan iş parçacığına Ctrl+C doğrudan gelir, onun nesnesini kimse durdurmaz."""
    return _current.get(None) or Stop()
