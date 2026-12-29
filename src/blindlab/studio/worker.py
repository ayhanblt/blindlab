"""Studio'dan ayrı bir süreçte yürüyen işler: deney ve ortam kurulumu.

Durdurma, terminaldeki Ctrl+C ile aynı yoldan geçer.

Olaylar: ("step", Step), ("progress", Progress), ("end", durum, açıklama).
"""

from __future__ import annotations

import os
import signal
import threading
from collections.abc import Callable
from contextlib import suppress
from multiprocessing import parent_process
from multiprocessing.connection import Connection, wait
from pathlib import Path

from blindlab.core import environment
from blindlab.core.engine import run_experiment
from blindlab.core.experiment import load_experiment
from blindlab.core.results import load_results
from blindlab.errors import EvalError
from blindlab.report import page
from blindlab.report.prices import load_prices

DONE, STOPPED, FAILED = "done", "stopped", "failed"


def run(events: Connection, root: Path) -> None:
    def job() -> None:
        experiment = load_experiment(root)
        prices = load_prices(root)  # bozuk liste koşulardan önce söylensin
        run_experiment(
            experiment,
            lambda progress: events.send(("progress", progress)),
            lambda step: events.send(("step", step)),
        )
        page.save(experiment.results, root.name, load_results(experiment.results), prices)

    _work(events, job)


def install(events: Connection) -> None:
    _work(events, environment.prepare)


def _work(events: Connection, job: Callable[[], None]) -> None:
    # Terminaldeki Ctrl+C bu sürece de gelir. Durdurmayı Studio yapar, iki kez kesilirse
    # açık kap silinmeden kalabilir.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, _interrupt_once)
    threading.Thread(target=_stop_with_parent, daemon=True).start()
    try:
        job()
        end = (DONE, "")
    except KeyboardInterrupt:
        end = (STOPPED, "")
    except EvalError as exc:
        end = (FAILED, str(exc))
    except OSError as exc:
        end = (FAILED, f"Dosya işlemi yapılamadı: {exc}")
    with suppress(BrokenPipeError):  # Studio kapandıysa dinleyen kalmamıştır
        events.send(("end", *end))


def _interrupt_once(number: int, frame: object) -> None:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise KeyboardInterrupt


def _stop_with_parent() -> None:
    """Studio aniden kapanırsa iş arkada sahipsiz sürüp kota harcamasın."""
    wait([parent_process().sentinel])
    os.kill(os.getpid(), signal.SIGTERM)
