"""Deneyin ajan koşuları: ajanı çalıştırır, teslimini gizli testlerden geçirir."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from blindlab import PRODUCT_NAME, __version__
from blindlab.core import judging
from blindlab.core.access import Access
from blindlab.core.entries import input_digest, run_entry, run_job
from blindlab.core.experiment import Experiment, Task
from blindlab.core.plan import Run, Step
from blindlab.core.progress import Held, Progress
from blindlab.core.records import Attempts, read_record, write_current
from blindlab.core.results import load_result
from blindlab.core.running import Call, run_call
from blindlab.core.testing import examine
from blindlab.errors import Halted
from blindlab.runner import jobs, tester
from blindlab.runner.files import changes


@dataclass(frozen=True)
class Setup:
    """Hiçbir koşu başlamadan bulunup denetlenenler."""

    image: str
    image_id: str
    versions: dict[str, str]
    access: dict[str, Access]
    owner: str
    judge: judging.Setup | None
    jev_key: str | None = field(repr=False)


@dataclass(frozen=True)
class Listeners:
    report: Callable[[Progress], None]
    starting: Callable[[Step], None]
    holding: Callable[[Held], None]


class AgentRuns:
    """`core/crew.py` bunları sırayla veya aynı anda yürütür."""

    def __init__(
        self,
        experiment: Experiment,
        runs: list[Run],
        setup: Setup,
        current: dict,
        listeners: Listeners,
    ) -> None:
        self._experiment, self._runs, self._setup = experiment, runs, setup
        self._current, self._tell = current, listeners
        self._attempts: dict[int, Path] = {}  # biten koşular

    @property
    def records(self) -> list[dict]:
        return [read_record(self._attempts[index]) for index in range(len(self._runs))]

    def starting(self, index: int) -> None:
        self._tell.starting(self._step(index))

    def begin(self, index: int) -> Callable[[], tuple[Path, bool]]:
        """Koşuyu hazırlar. Dönen iş, denemeyi ve önceden bitmiş olup olmadığını verir."""
        experiment, run, setup = self._experiment, self._runs[index], self._setup
        # Dosyalar deney sürerken değişmiş olabilir, özet koşudan hemen önce yeniden alınır.
        job = agent_job(experiment, run, setup)
        entry = run_entry(experiment, run, job)
        if entry != self._current["runs"][index]:
            self._current["runs"][index] = entry
            write_current(experiment.results, self._current)
        attempts = Attempts(experiment.results / entry["folder"])

        def work() -> tuple[Path, bool]:
            finished = attempts.finished()
            attempt = finished or run_call(_call(run, job, setup), attempts)
            if run.task.tests and attempts.finished():
                examine_delivery(experiment, run.task, entry, attempt, setup.image_id, setup.owner)
            return attempt, finished is not None

        return work

    def end(self, index: int, result: tuple[Path, bool]) -> None:
        self._attempts[index], reused = result
        found = load_result(self._experiment.results, self._current["runs"][index])
        self._tell.report(Progress(len(self._attempts), len(self._runs), found, reused))

    def held(self, index: int, problem: Exception, running: int) -> None:
        reason = problem.reason if isinstance(problem, Halted) else str(problem)
        self._tell.holding(Held(self._step(index), reason, running))

    def _step(self, index: int) -> Step:
        run = self._runs[index]
        return Step(run.task.id, (run.arm.id,), run.repeat)


def agent_job(experiment: Experiment, run: Run, setup: Setup) -> jobs.Job:
    return run_job(experiment, run, setup.image_id, setup.access[run.arm.id])


def examine_delivery(
    experiment: Experiment, task: Task, entry: dict, attempt: Path, image_id: str, owner: str
) -> bool:
    bench = tester.Bench(
        image_id=image_id,
        owner=owner,
        timeout_seconds=experiment.timeout_seconds,
        tests=task.tests.folder,
        attempt=attempt,
    )
    return examine(task.tests, entry["tests"]["folder"], bench)


def _call(run: Run, job: jobs.Job, setup: Setup) -> Call:
    agent = run.arm.agent
    head = {
        "schema": 1,
        "engine": {"name": PRODUCT_NAME, "version": __version__},
        "task": run.task.id,
        "arm": run.arm.id,
        "repeat": run.repeat,
        "input_digest": input_digest(job),
        "agent": {"name": agent.name, "version": setup.versions[agent.name]},
        "access": setup.access[run.arm.id].source,
        "requested_model": run.arm.model,
        "image": {"name": setup.image, "id": setup.image_id},
        "timeout_seconds": job.timeout_seconds,
        "network": job.network,
        "env_names": sorted(job.env),  # değerler gizli olabilir, kayda girmez
    }

    def finish(record: dict, outcome: jobs.Outcome, text: str) -> dict:
        return {
            "changes": changes(job.bundle.manifest, outcome.delivery),
            "skipped_entries": outcome.skipped,
        }

    return Call(job, run.label, setup.owner, agent.output, head, finish)
