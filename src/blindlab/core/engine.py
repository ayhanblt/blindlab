"""Deneyi baştan sona yürütür: planı çıkarır, koşuları sırayla yaptırır, kayıtları yazar."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from blindlab import PRODUCT_NAME, __version__
from blindlab.core import jev, judging
from blindlab.core.access import JUDGE, Access, resolve_access
from blindlab.core.audits import Audit
from blindlab.core.comparisons import Comparison
from blindlab.core.entries import input_digest, run_entry, run_job, tests_entry
from blindlab.core.experiment import Experiment, Task
from blindlab.core.patience import Wait, patiently
from blindlab.core.plan import Run, Step, plan_runs
from blindlab.core.records import (
    Attempts,
    read_current,
    read_record,
    results_lock,
    write_current,
)
from blindlab.core.results import Result, load_result
from blindlab.core.running import Call, run_call
from blindlab.core.testing import examine
from blindlab.core.traces import fingerprint
from blindlab.errors import EvalError
from blindlab.runner import docker, jobs, network, tester
from blindlab.runner.files import changes

_JUDGE_IMAGE_HELP = (
    "Hakemin programı deneyin imajında yoksa [judge] bölümüne onun bulunduğu imajı yaz"
    ' (image = "..."), veya dosyanın başına `judge = false` yaz.'
)


@dataclass(frozen=True)
class Progress:
    """Biten veya önceden bitmiş bulunan bir koşu, kıyas ya da denetim. Arayüze verilir."""

    index: int
    total: int
    result: Result | Comparison | Audit
    reused: bool


@dataclass(frozen=True)
class _Setup:
    image: str
    image_id: str
    versions: dict[str, str]
    access: dict[str, Access]
    owner: str
    judge: judging.Setup | None
    jev_key: str | None = field(repr=False)


def run_experiment(
    experiment: Experiment,
    report: Callable[[Progress], None],
    starting: Callable[[Step], None] = lambda step: None,
    wait: Wait | None = None,
) -> list[dict]:
    """Eksik koşuları ve testleri yapar. Her koşunun son ajan kaydını döndürür.

    `starting`, sırası gelen koşuyu veya kıyası başlamadan önce haber verir. `wait` verilirse kota
    dolunca çağrılır, dönünce aynı iş yeniden denenir. Verilmezse deney kota dolunca durur.
    """
    with results_lock(experiment.results):
        setup = _prepare(experiment)
        runs = plan_runs(experiment)
        current = {
            "schema": 1,
            "repeats": experiment.repeats,
            "tasks": [task.id for task in experiment.tasks],
            "arms": [arm.id for arm in experiment.arms],
            "runs": [run_entry(experiment, run, _job(experiment, run, setup)) for run in runs],
            "judge": judging.describe(experiment),
            "jev": jev.describe(experiment),
        }
        current["comparisons"] = judging.entries(experiment, setup.judge, current["runs"])
        current["audits"] = jev.entries(experiment, current["runs"])
        write_current(experiment.results, current)

        records = []
        for index, run in enumerate(runs):
            starting(Step(run.task.id, (run.arm.id,), run.repeat))
            work = partial(_run_agent, experiment, run, setup, current, index)
            attempt, reused = patiently(work, wait)
            entry = current["runs"][index]
            if run.task.tests and Attempts(experiment.results / entry["folder"]).finished():
                _examine(experiment, run.task, entry, attempt, setup.image_id, setup.owner)
            records.append(read_record(attempt))
            result = load_result(experiment.results, entry)
            report(Progress(index + 1, len(runs), result, reused))

        # Teslimler belli oldu, neyin kıyaslanıp denetleneceği şimdi kesinleşir.
        current["comparisons"] = judging.entries(experiment, setup.judge, current["runs"])
        current["audits"] = jev.entries(experiment, current["runs"])
        write_current(experiment.results, current)
        for step in judging.compare(experiment, setup.judge, current, starting, wait):
            report(Progress(*step))
        for step in jev.audit(experiment, setup.jev_key, current, starting):
            report(Progress(*step))
        return records


def retest_experiment(experiment: Experiment, report: Callable[[Progress], None]) -> list[Result]:
    """Son deneyin bitmiş koşularını şimdiki gizli testlerle sınar. Ajan, hakem ve Jev çalışmaz.

    Koşular current.json'dan, imajları kendi kayıtlarından okunur: giriş gerekmez, istem veya kol
    sonradan değiştiyse de eski teslimler test edilir. current.json en son yazılır, yarıda kesilirse
    rapor eski haliyle kalır.
    """
    with results_lock(experiment.results):
        current = read_current(experiment.results)
        tasks = {task.id: task for task in experiment.tasks}
        before, after = current["runs"], []
        waiting: list[tuple[dict, Path, str]] = []
        for entry in before:
            folder = Attempts(experiment.results / entry["folder"])
            latest = folder.latest()
            if task := tasks.get(entry["task"]):  # silinen görevin eski sonucu kalır
                image_id = read_record(latest)["image"]["id"] if latest else ""
                tests = tests_entry(task.tests, image_id, experiment.timeout_seconds)
                entry = entry | {"tests": tests}
                if tests and (finished := folder.finished()):
                    waiting.append((entry, finished, image_id))
            after.append(entry)
        if not waiting:
            raise EvalError(
                "Yeniden test edilecek koşu yok: bitmiş koşu veya gizli test bulunamadı"
            )

        owner = docker.owner_label(experiment.results)
        docker.remove_leftovers(owner)
        for image_id in dict.fromkeys(image_id for *_, image_id in waiting):
            docker.resolve_image(image_id)
            names = {entry["task"] for entry, _, used in waiting if used == image_id}
            commands = [argv for name in names for argv in tasks[name].tests.commands]
            tester.require_programs(image_id, commands, owner)
        seen = _fingerprints(experiment, before)
        results = []
        for index, (entry, attempt, image_id) in enumerate(waiting, start=1):
            task = tasks[entry["task"]]
            tested = _examine(experiment, task, entry, attempt, image_id, owner)
            results.append(load_result(experiment.results, entry))
            report(Progress(index, len(waiting), results[-1], not tested))

        # Kanıtı değişen teslimin eski hakem ve Jev yanıtı artık geçersizdir. `run` yeniden sorar.
        now = _fingerprints(experiment, after)
        changed = {place for place in now if now[place] != seen[place]}
        for entry in current.get("comparisons", []):
            if any((entry["task"], arm, entry["repeat"]) in changed for arm in entry["arms"]):
                entry["folders"] = None
        for entry in current.get("audits", []):
            if (entry["task"], entry["arm"], entry["repeat"]) in changed:
                entry["folder"] = None
        write_current(experiment.results, current | {"runs": after})
        return results


def _fingerprints(experiment: Experiment, runs: list[dict]) -> dict[tuple, dict]:
    """Bitmiş her koşuda hakemin göreceklerinin özeti."""
    return {
        (run["task"], run["arm"], run["repeat"]): fingerprint(experiment.results, run)
        for run in runs
        if Attempts(experiment.results / run["folder"]).finished()
    }


def _examine(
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


def _run_agent(
    experiment: Experiment, run: Run, setup: _Setup, current: dict, index: int
) -> tuple[Path, bool]:
    """Koşunun denemesi ve önceden bitmiş olup olmadığı."""
    # Dosyalar deney sürerken değişmiş olabilir, özet koşudan hemen önce yeniden alınır.
    job = _job(experiment, run, setup)
    entry = run_entry(experiment, run, job)
    if entry != current["runs"][index]:
        current["runs"][index] = entry
        write_current(experiment.results, current)
    attempts = Attempts(experiment.results / entry["folder"])
    if finished := attempts.finished():
        return finished, True
    return run_call(_call(run, job, setup), attempts), False


def _prepare(experiment: Experiment) -> _Setup:
    """Eksik imaj, giriş, ajan veya test programı hiçbir koşu başlamadan söylenir."""
    jev_key = jev.resolve_key(experiment)
    image_id = docker.resolve_image(experiment.image)
    owner = docker.owner_label(experiment.results)
    docker.remove_leftovers(owner)
    access = resolve_access(experiment)
    commands = [argv for task in experiment.tasks if task.tests for argv in task.tests.commands]
    tester.require_programs(image_id, commands, owner)
    agents = {arm.agent.name: arm.agent for arm in experiment.arms}
    versions = {
        name: jobs.program_version(image_id, agent.version, owner) for name, agent in agents.items()
    }
    used = list(agents.values())
    judge = None
    if chosen := experiment.judge:
        judge_image = docker.resolve_image(chosen.image)
        try:
            version = jobs.program_version(judge_image, chosen.agent.version, owner)
        except EvalError as exc:
            raise EvalError(f"Hakem: {exc}\n{_JUDGE_IMAGE_HELP}") from exc
        judge = judging.Setup(judge_image, version, access[JUDGE], owner)
        used.append(chosen.agent)
    if any(agent.network for agent in used):
        network.prepare()
    return _Setup(experiment.image, image_id, versions, access, owner, judge, jev_key)


def _job(experiment: Experiment, run: Run, setup: _Setup) -> jobs.Job:
    return run_job(experiment, run, setup.image_id, setup.access[run.arm.id])


def _call(run: Run, job: jobs.Job, setup: _Setup) -> Call:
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
