"""Gizli testler doğru mu? Aynı testleri altın çözümde ve başlangıç dosyalarında dener.

Doğru çözüm testleri geçmeli, hiçbir şey yapılmamış hali geçmemeli. Ajan, hakem ve Jev çalışmaz.
Teslim paketi geçici klasörde kurulur: görevin dosyaları ve `results/` değişmez.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from blindlab.core.experiment import Experiment, Task, load_experiment
from blindlab.core.task_files import solution_folder
from blindlab.errors import EvalError
from blindlab.runner import docker, tester
from blindlab.runner.deliveries import pack_delivery
from blindlab.runner.files import Bundle

Verdicts = dict[str, dict]  # test kimliği → {"passed": true | false | null, "detail": metin}


@dataclass(frozen=True)
class Validation:
    tests: tuple[str, ...]
    rules: tuple[str, ...]
    solution: Verdicts  # altın çözüm, başlangıç dosyalarının üstüne konmuş haliyle
    start: Verdicts  # ajan hiçbir şey yapmasaydı
    digest: str  # denetlenen dosyaların özeti


def validate(root: Path, task_id: str) -> Validation:
    experiment, task, solution = _load(root, task_id)
    digest = _digest(experiment, task, solution)  # denetim sürerken değişen dosya da fark edilsin
    image_id = docker.resolve_image(experiment.image)
    # Deneyin kendi etiketi değil: o sırada başlayan deney, etiketini taşıyan kapları siler.
    owner = docker.owner_label(task.tests.folder)
    docker.remove_leftovers(owner)
    programs = [argv for check in task.tests.checks for argv in (check.run, check.check) if argv]
    tester.require_programs(image_id, programs, owner)

    def examine(*folders: Path | None) -> Verdicts:
        with tempfile.TemporaryDirectory(prefix="blindlab-altin-") as place:
            attempt = Path(place)
            pack_delivery(attempt / "delivery.tar", *folders)
            for log in tester.LOGS:  # ajan çalışmadı, ekran çıktısı boş
                (attempt / log).touch()
            (attempt / "tests").mkdir()
            bench = tester.Bench(
                image_id, owner, experiment.timeout_seconds, task.tests.folder, attempt
            )
            return {
                check.id: asdict(tester.run_check(check, bench, attempt / "tests" / check.id))
                for check in task.tests.checks
            }

    return Validation(
        tests=tuple(task.tests.ids(rule=False)),
        rules=tuple(task.tests.ids(rule=True)),
        solution=examine(task.start, solution),
        start=examine(task.start),
        digest=digest,
    )


def is_current(root: Path, task_id: str, validation: Validation) -> bool:
    """Testler, çözüm ve başlangıç dosyaları o denetimden beri aynı mı?"""
    try:
        return _digest(*_load(root, task_id)) == validation.digest
    except (EvalError, OSError):
        return False


def _load(root: Path, task_id: str) -> tuple[Experiment, Task, Path]:
    solution = solution_folder(root, task_id)
    experiment = load_experiment(root)
    task = next(task for task in experiment.tasks if task.id == task_id)
    if not (task.tests and task.tests.checks):
        raise EvalError(f"Görev '{task_id}': denenecek gizli test yok")
    return experiment, task, solution


def _digest(experiment: Experiment, task: Task, solution: Path) -> str:
    inputs = {
        "image": experiment.image,
        "timeout_seconds": experiment.timeout_seconds,
        "tests": task.tests.manifest,
        "delivery": Bundle(task.start, solution).manifest,
        "start": Bundle(task.start).manifest,
    }
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
