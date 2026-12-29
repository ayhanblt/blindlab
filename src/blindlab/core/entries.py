"""Koşunun kimliği: hangi girdilerle çalışır, kaydı hangi klasörde durur?

Klasör adı girdilerin özetidir. Girdi değişince koşu başka klasöre düşer, yani yeniden yapılır.
"""

from __future__ import annotations

import hashlib
import json

from blindlab.core.access import Access
from blindlab.core.experiment import Experiment
from blindlab.core.hidden_tests import HiddenTests
from blindlab.core.plan import Run
from blindlab.core.testing import tests_folder
from blindlab.runner import jobs
from blindlab.runner.files import Bundle


def run_job(experiment: Experiment, run: Run, image_id: str, access: Access) -> jobs.Job:
    argv, stdin = run.arm.agent.invocation(run.arm.prompt_for(run.task), run.arm.model)
    return jobs.Job(
        image_id=image_id,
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


def run_entry(experiment: Experiment, run: Run, job: jobs.Job) -> dict:
    """Koşunun current.json içindeki yeri: sonucu hangi klasörde, hangi testlerle ölçülüyor."""
    return {
        "task": run.task.id,
        "arm": run.arm.id,
        "repeat": run.repeat,
        "folder": f"{run.task.id}/{run.arm.id}/r{run.repeat:02d}-{input_digest(job)[:12]}",
        "tests": tests_entry(run.task.tests, job.image_id, experiment.timeout_seconds),
    }


def tests_entry(tests: HiddenTests | None, image_id: str, timeout_seconds: int) -> dict | None:
    """Koşunun hangi testlerle ölçüldüğü ve test kaydının klasörü."""
    return tests and {
        "folder": tests_folder(tests, image_id, timeout_seconds),
        "tests": tests.ids(rule=False),
        "rules": tests.ids(rule=True),
    }


def input_digest(job: jobs.Job) -> str:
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
