"""Deneyi baştan sona yürütür: planı çıkarır, koşuları sırayla yaptırır, kayıtları yazar."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from evalcore import PRODUCT_NAME, __version__
from evalcore.agents.outputs import Problem, Report, read_output
from evalcore.core.access import Access, resolve_access
from evalcore.core.experiment import Experiment
from evalcore.core.failures import RETRIES, Failure
from evalcore.core.plan import Run, plan_runs
from evalcore.core.records import (
    Attempts,
    read_record,
    results_lock,
    write_current,
    write_record,
)
from evalcore.core.results import Result, load_result
from evalcore.core.testing import examine, tests_folder
from evalcore.errors import DockerError, EvalError
from evalcore.runner import docker, jobs, network, tester
from evalcore.runner.files import Bundle, changes
from evalcore.runner.masking import mask_text


@dataclass(frozen=True)
class Progress:
    """Bir koşu bittiğinde veya önceden bitmiş bulunduğunda arayüze verilen bilgi."""

    index: int
    total: int
    result: Result
    reused: bool


@dataclass(frozen=True)
class _Setup:
    image: str
    image_id: str
    versions: dict[str, str]
    access: dict[str, Access]
    owner: str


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
        }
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
                attempt = _run_with_retries(run, job, attempts, setup)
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
        return records


def _prepare(experiment: Experiment) -> _Setup:
    """Eksik imaj, giriş, ajan veya test programı hiçbir koşu başlamadan söylenir."""
    image_id = docker.resolve_image(experiment.image)
    owner = docker.owner_label(experiment.results)
    docker.remove_leftovers(owner)
    access = resolve_access(experiment)
    checks = [check for task in experiment.tasks if task.tests for check in task.tests.checks]
    tester.require_programs(image_id, checks, owner)
    agents = {arm.agent.name: arm.agent for arm in experiment.arms}
    versions = {
        name: jobs.program_version(image_id, agent.version, owner) for name, agent in agents.items()
    }
    if any(agent.network for agent in agents.values()):
        network.prepare()
    return _Setup(experiment.image, image_id, versions, access, owner)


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


def _run_with_retries(run: Run, job: jobs.Job, attempts: Attempts, setup: _Setup) -> Path:
    """Yalnızca Docker'ın ve sağlayıcının geçici hatasını yeniden dener. Her kayıt kalır.

    Bilgisayardaki dosya hatası (ör. dolu disk) kendiliğinden geçmez, ajanı boşuna
    çalıştırmamak için yeniden denenmez. Kota ve giriş sorunu bütün deneyi durdurur.
    """
    for left in range(RETRIES, -1, -1):
        attempt = attempts.new_attempt()
        record = _describe(run, job, attempt, setup)
        try:
            outcome = jobs.run_job(job, attempt, setup.owner)
            report = _read_report(run, attempt, outcome.errors_last)
        except DockerError as exc:
            record["failure"] = {"class": Failure.INFRA, "detail": mask_text(str(exc), job.secrets)}
            write_record(attempt, record)
            if left:
                docker.resolve_image(job.image_id)  # Docker kapandıysa burada durur
            continue
        except OSError as exc:
            record["failure"] = {"class": Failure.INFRA, "detail": f"Dosya hatası: {exc}"}
            write_record(attempt, record)
            break
        record |= _observe(job, outcome, report)
        write_record(attempt, record)
        failure = record["failure"]
        if failure is None or Failure(failure["class"]).counts:
            break
        stops = (report.problem or report.waiting) in (Problem.LOGIN, Problem.QUOTA)
        if stops and failure["class"] == Failure.PROVIDER:
            raise EvalError(
                f"{run.label}: {failure['detail']}\n"
                "Deney durdu. Sorun çözülünce aynı komutla kaldığı yerden devam eder."
            )
    return attempt


def _read_report(run: Run, attempt: Path, errors_last: bool) -> Report:
    errors = (attempt / "stderr.log").read_text(errors="replace") if errors_last else ""
    with (attempt / "stdout.log").open(encoding="utf-8", errors="replace") as lines:
        return read_output(run.arm.agent.output, lines, errors)


def _describe(run: Run, job: jobs.Job, attempt: Path, setup: _Setup) -> dict:
    agent = run.arm.agent
    return {
        "schema": 1,
        "engine": {"name": PRODUCT_NAME, "version": __version__},
        "task": run.task.id,
        "arm": run.arm.id,
        "repeat": run.repeat,
        "attempt": int(attempt.name.removeprefix("attempt-")),
        "input_digest": _input_digest(job),
        "agent": {"name": agent.name, "version": setup.versions[agent.name]},
        "access": setup.access[run.arm.id].source,
        "requested_model": run.arm.model,
        "image": {"name": setup.image, "id": setup.image_id},
        "timeout_seconds": job.timeout_seconds,
        "network": job.network,
        "env_names": sorted(job.env),  # değerler gizli olabilir, kayda girmez
        "failure": None,
    }


def _observe(job: jobs.Job, outcome: jobs.Outcome, report: Report) -> dict:
    return {
        "started_at": outcome.started_at,
        "finished_at": outcome.finished_at,
        "agent_seconds": outcome.seconds,
        "exit_code": outcome.exit_code,
        # Ajanın kendi bildirdiği değerler. Bilinmiyorsa null, sıfır değil.
        "models": list(report.models) or None,
        "tokens": asdict(report.tokens) if report.tokens else None,
        "cost_usd": report.cost_usd,
        "failure": _failure(job, outcome, report),
        "changes": changes(job.bundle.manifest, outcome.delivery),
        "skipped_entries": outcome.skipped,
    }


def _failure(job: jobs.Job, outcome: jobs.Outcome, report: Report) -> dict | None:
    if outcome.timed_out:
        limit = f"{job.timeout_seconds} saniye sınırı aşıldı"
        if problem := report.problem or report.waiting:
            detail = f"{problem.value}, {limit}: {report.detail}"
            return {"class": Failure.PROVIDER, "detail": detail}
        return {"class": Failure.TIMEOUT, "detail": limit}
    if outcome.output_cut or (report.cut and outcome.exit_code == 0):
        return {"class": Failure.INFRA, "detail": "Ajanın ekran çıktısı yarıda koptu"}
    if report.problem:
        return {"class": Failure.PROVIDER, "detail": f"{report.problem.value}: {report.detail}"}
    if outcome.exit_code != 0:
        reason = "bellek bitti" if outcome.out_of_memory else "ajan hata koduyla kapandı"
        said = f": {report.detail}" if report.detail else ""
        return {"class": Failure.TOOL, "detail": f"{reason} ({outcome.exit_code}){said}"}
    return None
