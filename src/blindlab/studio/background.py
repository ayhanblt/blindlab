"""Studio'nun ayrı bir süreçte yürüttüğü iş. Süreç `worker` içindedir, burası olaylarını izler."""

from __future__ import annotations

import multiprocessing
import threading
import time
from collections.abc import Callable
from multiprocessing.connection import Connection

from blindlab.studio.worker import FAILED, STOPPED

PREPARING, RUNNING, WAITING, STOPPING = "preparing", "running", "waiting", "stopping"
_CLOSING_SECONDS = 30


class Background:
    def __init__(self, target: Callable[..., None], *args: object) -> None:
        """`target`, ilk argüman olarak olayları yazacağı ucu alır."""
        self.state, self.message = PREPARING, ""
        self._stopping = False
        self._started, self._ended = time.monotonic(), None
        context = multiprocessing.get_context("spawn")
        events, writer = context.Pipe(duplex=False)
        self._process = context.Process(target=target, args=(writer, *args), daemon=True)
        self._process.start()
        writer.close()  # yazan uç yalnızca süreçte kalsın ki kapanınca burada görülsün
        self._reader = threading.Thread(target=self._listen, args=(events,), daemon=True)
        self._reader.start()

    @property
    def active(self) -> bool:
        return self._ended is None

    @property
    def seconds(self) -> float:
        return (self._ended or time.monotonic()) - self._started

    def view(self) -> dict:
        """Tarayıcıya giden hali."""
        return {
            "active": self.active,
            "state": self.state,
            "message": self.message,
            "seconds": round(self.seconds),
        }

    def stop(self) -> None:
        if self.active and not self._stopping:
            self._stopping, self.state = True, STOPPING
            self._process.terminate()

    def join(self) -> None:
        self._reader.join(_CLOSING_SECONDS)

    def _listen(self, events: Connection) -> None:
        end = None
        while end is None:
            try:
                kind, *content = events.recv()
            except Exception:  # süreç kapandı veya mesajı yarıda kesildi
                break
            if kind == "end":
                end = content
            else:
                self._follow(content[0])
        self._process.join()
        unexpected = "Motor beklenmedik biçimde kapandı. Ayrıntısı Studio'nun terminalinde."
        self.state, self.message = end or (
            (STOPPED, "") if self._stopping else (FAILED, unexpected)
        )
        self._ended = time.monotonic()

    def _follow(self, event: object) -> None:
        """Bitişten önceki olaylar. Olay göndermeyen iş için gerekmez."""
