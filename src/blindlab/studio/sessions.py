"""Studio'nun başlattığı deneyler, pilotlar, altın çözüm denetimleri ve ortam kurulumu."""

from __future__ import annotations

import threading
from pathlib import Path

from blindlab.core.audits import Audit
from blindlab.core.comparisons import Comparison
from blindlab.core.engine import Progress
from blindlab.core.golden import Validation
from blindlab.core.patience import Pause
from blindlab.core.plan import Step
from blindlab.errors import EvalError
from blindlab.studio import worker
from blindlab.studio.background import RUNNING, WAITING, Background


class Session(Background):
    """Bir deneyin veya V0 pilotunun çalıştırılması."""

    def __init__(self, root: Path, auto_wait: bool, pilot_repeats: int | None = None) -> None:
        self.auto_wait = auto_wait
        self.pilot_repeats = pilot_repeats  # pilot değilse None
        self.pause: Pause | None = None  # kota bekleniyorsa ne zamana kadar
        self.step: Step | None = None
        self.judged: tuple[int, int] | None = None  # biten kıyas, toplam kıyas
        self.audited: tuple[int, int] | None = None  # biten Jev denetimi, toplamı
        if pilot_repeats is None:
            super().__init__(worker.run, root, auto_wait)
        else:
            super().__init__(worker.pilot, root, auto_wait, pilot_repeats)

    @property
    def planned(self) -> bool:
        """Motor planını yazdı mı? Yazmadıysa current.json bir önceki çalıştırmaya aittir."""
        return self.step is not None

    def _follow(self, event: Step | Progress | Pause | None) -> None:
        if event is None or isinstance(event, Pause):
            self.pause = event
        elif isinstance(event, Step):
            self.step = event
        elif isinstance(event.result, Comparison):
            self.judged = (event.index, event.total)
        elif isinstance(event.result, Audit):
            self.audited = (event.index, event.total)
        if not self._stopping:
            self.state = WAITING if self.pause else RUNNING


class Check(Background):
    """Bir görevin altın çözümle denetimi. Sonucu Studio kapanana kadar durur."""

    def __init__(self, root: Path, task: str) -> None:
        self.validation: Validation | None = None
        super().__init__(worker.validate, root, task)

    def _follow(self, event: Validation) -> None:
        self.validation = event


class Sessions:
    """Her deneyin son çalıştırması, son pilotu, görevlerinin son denetimi ve son ortam kurulumu."""

    def __init__(self) -> None:
        self.installation: Background | None = None
        self._found: dict[Path, Session] = {}
        self._pilots: dict[Path, Session] = {}
        self._checks: dict[tuple[Path, str], Check] = {}
        self._lock = threading.Lock()

    def get(self, root: Path) -> Session | None:
        return self._found.get(root)

    def start(self, root: Path, auto_wait: bool = False) -> None:
        with self._lock:
            self._require_idle(root)
            self._found[root] = Session(root, auto_wait)

    def stop(self, root: Path) -> None:
        if session := self.get(root):
            session.stop()

    def pilot(self, root: Path) -> Session | None:
        return self._pilots.get(root)

    def start_pilot(self, root: Path, auto_wait: bool, repeats: int) -> None:
        with self._lock:
            self._require_idle(root)
            self._pilots[root] = Session(root, auto_wait, repeats)

    def stop_pilot(self, root: Path) -> None:
        if session := self.pilot(root):
            session.stop()

    def _require_idle(self, root: Path) -> None:
        """Deneyin koşuları sırayla yürür, pilot ile asıl deney de aynı anda çalışmaz."""
        if (session := self.get(root)) and session.active:
            raise EvalError("Bu deney zaten çalışıyor")
        if (pilot := self.pilot(root)) and pilot.active:
            raise EvalError("Bu deneyin pilotu çalışıyor. Bitmesini bekle veya durdur.")

    def check(self, root: Path, task: str) -> Check | None:
        return self._checks.get((root, task))

    def start_check(self, root: Path, task: str) -> None:
        with self._lock:
            if (check := self.check(root, task)) and check.active:
                raise EvalError(f"'{task}' görevinin testleri zaten deneniyor")
            self._checks[root, task] = Check(root, task)

    def stop_check(self, root: Path, task: str) -> None:
        if check := self.check(root, task):
            check.stop()

    def install(self) -> None:
        """Eksik imajları arkada kurar. Sürüyorsa ikincisi başlamaz."""
        with self._lock:
            if self.installation is None or not self.installation.active:
                self.installation = Background(worker.install)

    def close(self) -> int:
        """Açık işleri durdurup bitmelerini bekler. Durdurulan deney sayısını verir."""
        sessions = [*self._found.values(), *self._pilots.values()]
        active = [session for session in sessions if session.active]
        jobs = [*active, *self._checks.values()]
        jobs += [self.installation] if self.installation else []
        for job in jobs:
            job.stop()
        for job in jobs:
            job.join()
        return len(active)
