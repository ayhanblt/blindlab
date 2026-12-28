"""Deneyin şu anki tanımına göre hangi koşular bitmiş, hangileri yapılacak? Koşu başlatmaz.

Motorun kullandığı klasör adlarını aynı yerden hesaplar. İstem veya kol değişince o koşu burada da
"yapılmadı" görünür. Docker'a sormaz: imajın kimliğini son koşuların kaydından alır.
"""

from __future__ import annotations

from blindlab.core.access import Access
from blindlab.core.entries import run_entry, run_job
from blindlab.core.experiment import Experiment
from blindlab.core.jev import describe as describe_jev
from blindlab.core.judging import describe
from blindlab.core.plan import plan_runs
from blindlab.core.records import CURRENT, Attempts, read_current, read_record


def outlook(experiment: Experiment) -> dict:
    """current.json biçiminde plan."""
    results = experiment.results
    last = read_current(results) if (results / CURRENT).is_file() else {"runs": []}
    image_id = _known_image(experiment, last)
    runs = [
        run_entry(experiment, run, run_job(experiment, run, image_id, Access()))
        for run in plan_runs(experiment)
    ]
    same = runs == last["runs"]
    judge, jev = describe(experiment), describe_jev(experiment)
    return {
        "repeats": experiment.repeats,
        "tasks": [task.id for task in experiment.tasks],
        "arms": [arm.id for arm in experiment.arms],
        "runs": runs,
        "judge": judge,
        # Koşular değiştiyse eski kıyaslar bu planın sonucu değildir.
        "comparisons": last.get("comparisons", []) if same and judge == last.get("judge") else [],
        "jev": jev,
        "audits": last.get("audits", []) if same and jev == last.get("jev") else [],
    }


def _known_image(experiment: Experiment, last: dict) -> str:
    for entry in last["runs"]:
        attempt = Attempts(experiment.results / entry["folder"]).latest()
        image = read_record(attempt)["image"] if attempt else None
        if image and image["name"] == experiment.image:
            return image["id"]
    return ""
