"""Studio'dan ayrı bir süreçte yürüyen işler: deney, V0 pilotu, altın çözüm, ortam kurulumu, sohbet.

Durdurma, terminaldeki Ctrl+C ile aynı yoldan geçer.

Olaylar: ("step", Step), ("progress", Progress), ("held", Held), ("end", durum, açıklama). Kota
beklemesi başlarken ("pause", Pause), bitince ("pause", None). Altın çözüm denetimi ("validated",
Validation), sohbet ("answered", Answer) gönderir. Hepsini sürecin ana iş parçacığı yazar.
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

from blindlab.core import assistant, environment, golden
from blindlab.core.engine import run_experiment
from blindlab.core.experiment import Experiment, load_experiment
from blindlab.core.patience import wait_for_quota
from blindlab.core.pilot import pilot_of
from blindlab.core.proposals import File
from blindlab.core.results import load_results
from blindlab.errors import EvalError, Halted, QuotaReached
from blindlab.report import page
from blindlab.report.prices import load_prices

DONE, STOPPED, FAILED = "done", "stopped", "failed"


def run(events: Connection, root: Path, auto_wait: bool, parallel: int = 1) -> None:
    def job() -> None:
        experiment = load_experiment(root)
        prices = load_prices(root)  # bozuk liste koşulardan önce söylensin
        _follow(events, experiment, auto_wait, parallel)
        page.save(experiment.results, root.name, load_results(experiment.results), prices)

    _work(events, job)


def pilot(events: Connection, root: Path, auto_wait: bool, repeats: int) -> None:
    def job() -> None:
        load_prices(root)
        _follow(events, pilot_of(load_experiment(root), repeats), auto_wait)

    _work(events, job)


def validate(events: Connection, root: Path, task: str) -> None:
    _work(events, lambda: events.send(("validated", golden.validate(root, task))))


def install(events: Connection) -> None:
    _work(events, environment.prepare)


def converse(
    events: Connection,
    root: Path,
    program: str,
    messages: tuple[assistant.Message, ...],
    waiting: tuple[File, ...],
) -> None:
    def job() -> None:
        answer = assistant.ask(root, program, messages, waiting, sorted(load_prices(root)))
        events.send(("answered", answer))

    _work(events, job)


def _follow(events: Connection, experiment: Experiment, auto_wait: bool, parallel: int = 1) -> None:
    def wait_and_tell(stop: QuotaReached) -> None:
        wait_for_quota(stop, lambda pause: events.send(("pause", pause)))
        events.send(("pause", None))

    run_experiment(
        experiment,
        lambda progress: events.send(("progress", progress)),
        lambda step: events.send(("step", step)),
        wait_and_tell if auto_wait else None,
        parallel,
        lambda held: events.send(("held", held)),
    )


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
    except Halted as exc:  # kendi metni terminaldeki komutu anlatır
        end = (FAILED, exc.guide('"Devam et" düğmesiyle'))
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
