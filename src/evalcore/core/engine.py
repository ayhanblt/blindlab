"""Deneyi baştan sona yürütür: planı çıkarır, koşuları sırayla yaptırır, kayıtları yazar."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass

from evalcore import PRODUCT_NAME, __version__
from evalcore.core import judging
from evalcore.core.access import JUDGE, Access, resolve_access
from evalcore.core.comparisons import Comparison
from evalcore.core.experiment import Experiment
from evalcore.core.plan import Run, plan_runs
from evalcore.core.records import Attempts, read_record, results_lock, write_current
from evalcore.core.results import Result, load_result
from evalcore.core.running import Call, run_call
from evalcore.core.testing import examine, tests_folder
from evalcore.errors import EvalError
from evalcore.runner import docker, jobs, network, tester
from evalcore.runner.files import Bundle, changes

_JUDGE_IMAGE_HELP = (
    "Hakemin programı deneyin imajında yoksa [judge] bölümüne onun bulunduğu imajı yaz"
    ' (image = "..."), veya dosyanın başına `judge = false` yaz.'
)


@dataclass(frozen=True)
class Progress:
    """Bir koşu veya kıyas bittiğinde ya da önceden bitmiş bulunduğunda arayüze verilen bilgi."""

    index: int
    total: int
    result: Result | Comparison
    reused: bool


@dataclass(frozen=True)
class _Setup:
    image: str
    image_id: str
    versions: dict[str, str]
    access: dict[str, Access]
    owner: str
    judge: judging.Setup | None


def run_experiment(experiment: Experiment, report: Callable[[Progress], None]) -> list[dict]:
    """Eksik koşuları ve testleri yapar. Her koşunun son ajan kaydını döndürür."""
    with results_lock(experiment.results):
        setup = _prepare(experiment)
        runs = plan_runs(experiment)
        current = {
            "schema": 1,
            "repeats": experiment.repeats,
            "tasks": [task.id for task in experiment.tasks],
            "arms": [arm.id for arm in experiment.arms],
            "runs": [_entry(experiment, run, setup, _job(experiment, run, setup)) for run in runs],
            "judge": judging.describe(experiment),
        }
        current["comparisons"] = judging.entries(experiment, setup.judge, current["runs"])
        write_current(experiment.results, current)

        records = []
        for index, run in enumerate(runs):
            # Dosyalar deney sürerken değişmiş olabilir, özet koşudan hemen önce yeniden alınır.
            job = _job(experiment, run, setup)
            entry = _entry(experiment, run, setup, job)
            if entry != current["runs"][index]:
                current["runs"][index] = entry
                write_current(experiment.results, current)
            attempts = Attempts(experiment.results / entry["folder"])
            attempt = attempts.finished()
            reused = attempt is not None
            if attempt is None:
                attempt = run_call(_call(run, job, setup), attempts)
            if run.task.tests and attempts.finished():
                bench = tester.Bench(
                    image_id=setup.image_id,
                    owner=setup.owner,
                    timeout_seconds=experiment.timeout_seconds,
                    tests=run.task.tests.folder,
                    attempt=attempt,
                )
                examine(run.task.tests, entry["tests"]["folder"], bench)
            records.append(read_record(attempt))
            result = load_result(experiment.results, entry)
            report(Progress(index + 1, len(runs), result, reused))

        # Teslimler belli oldu, hangi çiftin kıyaslanacağı şimdi kesinleşir.
        current["comparisons"] = judging.entries(experiment, setup.judge, current["runs"])
        write_current(experiment.results, current)
        for step in judging.compare(experiment, setup.judge, current):
            report(Progress(*step))
        return records


def _prepare(experiment: Experiment) -> _Setup:
    """Eksik imaj, giriş, ajan veya test programı hiçbir koşu başlamadan söylenir."""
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
    return _Setup(experiment.image, image_id, versions, access, owner, judge)


def _entry(experiment: Experiment, run: Run, setup: _Setup, job: jobs.Job) -> dict:
    """Koşunun current.json içindeki yeri: sonucu hangi klasörde, hangi testlerle ölçülüyor."""
    tests = run.task.tests
    return {
        "task": run.task.id,
        "arm": run.arm.id,
        "repeat": run.repeat,
        "folder": f"{run.task.id}/{run.arm.id}/r{run.repeat:02d}-{_input_digest(job)[:12]}",
        "tests": tests
        and {
            "folder": tests_folder(tests, setup.image_id, experiment.timeout_seconds),
            "tests": tests.ids(rule=False),
            "rules": tests.ids(rule=True),
        },
    }


def _job(experiment: Experiment, run: Run, setup: _Setup) -> jobs.Job:
    access = setup.access[run.arm.id]
    argv, stdin = run.arm.agent.invocation(run.arm.prompt_for(run.task), run.arm.model)
    return jobs.Job(
        image_id=setup.image_id,
        argv=argv,
        stdin=stdin,
        bundle=Bundle(run.task.start, run.arm.files),
        timeout_seconds=experiment.timeout_seconds,
        network=run.arm.agent.network,
        env={k: v for k, v in run.arm.env.items() if k not in run.arm.agent.credentials},
        credentials=access.credentials,
        home=access.home,
        secrets=access.secrets,
    )


def _input_digest(job: jobs.Job) -> str:
    """Koşunun sonucunu etkileyen her girdinin özeti. Giriş bilgisi buna dahil değildir."""
    inputs = {
        "image_id": job.image_id,
        "argv": job.argv,
        "stdin": job.stdin,
        "files": job.bundle.manifest,
        "timeout_seconds": job.timeout_seconds,
        "network": job.network,
        "env": job.env,
    }
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def _call(run: Run, job: jobs.Job, setup: _Setup) -> Call:
    agent = run.arm.agent
    head = {
        "schema": 1,
        "engine": {"name": PRODUCT_NAME, "version": __version__},
        "task": run.task.id,
        "arm": run.arm.id,
        "repeat": run.repeat,
        "input_digest": _input_digest(job),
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
