"""Studio'nun başlattığı deneyler. Motoru `worker` süreci çalıştırır, burası olayları izler."""

from __future__ import annotations

import multiprocessing
import threading
import time
from multiprocessing.connection import Connection
from pathlib import Path

from blindlab.core.audits import Audit
from blindlab.core.comparisons import Comparison
from blindlab.core.engine import Progress
from blindlab.core.plan import Step
from blindlab.errors import EvalError
from blindlab.studio.worker import FAILED, STOPPED, work

PREPARING, RUNNING, STOPPING = "preparing", "running", "stopping"
_CLOSING_SECONDS = 30


class Session:
    def __init__(self, root: Path) -> None:
        self.state, self.message = PREPARING, ""
        self.step: Step | None = None
        self.judged: tuple[int, int] | None = None  # biten kıyas, toplam kıyas
        self.audited: tuple[int, int] | None = None  # biten Jev denetimi, toplamı
        self._stopping = False
        self._started, self._ended = time.monotonic(), None
        context = multiprocessing.get_context("spawn")
        events, writer = context.Pipe(duplex=False)
        self._process = context.Process(target=work, args=(root, writer), daemon=True)
        self._process.start()
        writer.close()  # yazan uç yalnızca süreçte kalsın ki kapanınca burada görülsün
        self._reader = threading.Thread(target=self._listen, args=(events,), daemon=True)
        self._reader.start()

    @property
    def active(self) -> bool:
        return self._ended is None

    @property
    def planned(self) -> bool:
        """Motor planını yazdı mı? Yazmadıysa current.json bir önceki çalıştırmaya aittir."""
        return self.step is not None

    @property
    def seconds(self) -> float:
        return (self._ended or time.monotonic()) - self._started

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

    def _follow(self, event: Step | Progress) -> None:
        if isinstance(event, Step):
            self.step = event
        elif isinstance(event.result, Comparison):
            self.judged = (event.index, event.total)
        elif isinstance(event.result, Audit):
            self.audited = (event.index, event.total)
        if not self._stopping:
            self.state = RUNNING


class Sessions:
    """Her deneyin son çalıştırması."""

    def __init__(self) -> None:
        self._found: dict[Path, Session] = {}
        self._lock = threading.Lock()

    def get(self, root: Path) -> Session | None:
        return self._found.get(root)

    def start(self, root: Path) -> None:
        with self._lock:
            if (session := self.get(root)) and session.active:
                raise EvalError("Bu deney zaten çalışıyor")
            self._found[root] = Session(root)

    def stop(self, root: Path) -> None:
        if session := self.get(root):
            session.stop()

    def close(self) -> int:
        """Açık deneyleri durdurup kaplarının silinmesini bekler."""
        active = [session for session in self._found.values() if session.active]
        for session in active:
            session.stop()
        for session in active:
            session.join()
        return len(active)
