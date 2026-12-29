"""Studio'nun başlattığı deneyler ve ortam kurulumu."""

from __future__ import annotations

import threading
from pathlib import Path

from blindlab.core.audits import Audit
from blindlab.core.comparisons import Comparison
from blindlab.core.engine import Progress
from blindlab.core.plan import Step
from blindlab.errors import EvalError
from blindlab.studio import worker
from blindlab.studio.background import RUNNING, Background


class Session(Background):
    """Bir deneyin çalıştırılması."""

    def __init__(self, root: Path) -> None:
        self.step: Step | None = None
        self.judged: tuple[int, int] | None = None  # biten kıyas, toplam kıyas
        self.audited: tuple[int, int] | None = None  # biten Jev denetimi, toplamı
        super().__init__(worker.run, root)

    @property
    def planned(self) -> bool:
        """Motor planını yazdı mı? Yazmadıysa current.json bir önceki çalıştırmaya aittir."""
        return self.step is not None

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
    """Her deneyin son çalıştırması ve son ortam kurulumu."""

    def __init__(self) -> None:
        self.installation: Background | None = None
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

    def install(self) -> None:
        """Eksik imajları arkada kurar. Sürüyorsa ikincisi başlamaz."""
        with self._lock:
            if self.installation is None or not self.installation.active:
                self.installation = Background(worker.install)

    def close(self) -> int:
        """Açık işleri durdurup bitmelerini bekler. Durdurulan deney sayısını verir."""
        active = [session for session in self._found.values() if session.active]
        jobs = [*active, self.installation] if self.installation else active
        for job in jobs:
            job.stop()
        for job in jobs:
            job.join()
        return len(active)
