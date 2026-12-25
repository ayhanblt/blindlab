"""Deneyi baştan sona yürütür: planı çıkarır, koşuları sırayla yaptırır, kayıtları yazar."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from evalcore import PRODUCT_NAME, __version__
from evalcore.core.experiment import Experiment
from evalcore.core.failures import Failure
from evalcore.core.plan import Run, plan_runs
from evalcore.core.records import RunFolder, results_lock, write_record
from evalcore.errors import DockerError
from evalcore.runner import docker
from evalcore.runner.files import Bundle, changes

INFRA_RETRIES = 2


@dataclass(frozen=True)
class Progress:
    """Bir koşu bittiğinde veya önceden bitmiş bulunduğunda arayüze verilen bilgi."""

    index: int
    total: int
    run: Run
    record: dict
    reused: bool


@dataclass(frozen=True)
class _Setup:
    image: str
    image_id: str
    versions: dict[str, str]
    owner: str


def run_experiment(experiment: Experiment, report: Callable[[Progress], None]) -> list[dict]:
    """Eksik koşuları yapar, bitmiş olanları kayıttan alır. Her koşunun son kaydını döndürür."""
    with results_lock(experiment.results):
        image_id = docker.resolve_image(experiment.image)
        owner = docker.owner_label(experiment.results)
        docker.remove_leftovers(owner)
        agents = {arm.agent.name: arm.agent for arm in experiment.arms}
        versions = {
            name: docker.program_version(image_id, agent.version, owner)
            for name, agent in agents.items()
        }
        setup = _Setup(experiment.image, image_id, versions, owner)

        records = []
        runs = plan_runs(experiment)
        for index, run in enumerate(runs, start=1):
            job = _job(experiment, run, image_id)
            digest = _input_digest(job)
            folder = RunFolder(experiment.results, run, digest)
            record = folder.valid_record()
            reused = record is not None
            if record is None:
                record = _run_with_retries(run, job, digest, folder, setup)
            records.append(record)
            report(Progress(index, len(runs), run, record, reused))
        return records


def _job(experiment: Experiment, run: Run, image_id: str) -> docker.Job:
    argv, stdin = run.arm.agent.invocation(run.arm.prompt_for(run.task), run.arm.model)
    return docker.Job(
        image_id=image_id,
        argv=argv,
        stdin=stdin,
        bundle=Bundle(run.task.start, run.arm.files),
        timeout_seconds=experiment.timeout_seconds,
        network=run.arm.agent.network,
        env=run.arm.env,
    )


def _input_digest(job: docker.Job) -> str:
    """Koşunun sonucunu etkileyen her girdinin özeti."""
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


def _run_with_retries(
    run: Run, job: docker.Job, digest: str, folder: RunFolder, setup: _Setup
) -> dict:
    """Yalnızca Docker hatasını yeniden dener. Her denemenin kaydı kalır.

    Bilgisayardaki dosya hatası (ör. dolu disk) kendiliğinden geçmez, ajanı boşuna
    çalıştırmamak için yeniden denenmez.
    """
    for left in range(INFRA_RETRIES, -1, -1):
        attempt = folder.new_attempt()
        record = _describe(run, job, digest, attempt, setup)
        try:
            outcome = docker.run_job(job, attempt, setup.owner)
        except DockerError as exc:
            record["failure"] = {"class": Failure.INFRA, "detail": str(exc)}
            write_record(attempt, record)
            if left:
                docker.resolve_image(job.image_id)  # Docker kapandıysa burada durur
            continue
        except OSError as exc:
            record["failure"] = {"class": Failure.INFRA, "detail": f"Dosya hatası: {exc}"}
            write_record(attempt, record)
            break
        record |= _observe(job, outcome)
        write_record(attempt, record)
        break
    return record


def _describe(run: Run, job: docker.Job, digest: str, attempt: Path, setup: _Setup) -> dict:
    agent = run.arm.agent
    return {
        "schema": 1,
        "engine": {"name": PRODUCT_NAME, "version": __version__},
        "task": run.task.id,
        "arm": run.arm.id,
        "repeat": run.repeat,
        "attempt": int(attempt.name.removeprefix("attempt-")),
        "input_digest": digest,
        "agent": {"name": agent.name, "version": setup.versions[agent.name]},
        "requested_model": run.arm.model,
        "image": {"name": setup.image, "id": setup.image_id},
        "timeout_seconds": job.timeout_seconds,
        "network": job.network,
        "env_names": sorted(job.env),  # değerler gizli olabilir, kayda girmez
        "failure": None,
    }


def _observe(job: docker.Job, outcome: docker.Outcome) -> dict:
    return {
        "started_at": outcome.started_at,
        "finished_at": outcome.finished_at,
        "agent_seconds": outcome.seconds,
        "exit_code": outcome.exit_code,
        "failure": _failure(job, outcome),
        "changes": changes(job.bundle.manifest, outcome.delivery),
        "skipped_entries": outcome.skipped,
    }


def _failure(job: docker.Job, outcome: docker.Outcome) -> dict | None:
    if outcome.timed_out:
        return {"class": Failure.TIMEOUT, "detail": f"{job.timeout_seconds} saniye sınırı aşıldı"}
    if outcome.exit_code != 0:
        reason = "bellek bitti" if outcome.out_of_memory else "ajan hata koduyla kapandı"
        return {"class": Failure.TOOL, "detail": f"{reason} ({outcome.exit_code})"}
    return None
