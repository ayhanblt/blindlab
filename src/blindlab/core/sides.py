"""Bir teslimin kol kimliği ayıklanmış hali. AI hakemi, Jev ve insan hakemi aynısını görür."""

from __future__ import annotations

from blindlab.core.experiment import Arm, Experiment, Task
from blindlab.core.records import read_record
from blindlab.core.traces import locate
from blindlab.runner.files import Bundle
from blindlab.runner.materials import Side


def blind_side(
    experiment: Experiment, task: Task, arm: Arm, run: dict, media: tuple[str, ...] = ()
) -> tuple[Side, list[str]]:
    """Kolu ele veren dosyaları ayıklar. İkinci değer, hakemin görmeyecekleridir."""
    attempt, steps = locate(experiment.results, run)
    changes = read_record(attempt)["changes"]
    touched = {*changes["changed"], *changes["deleted"]}
    start = Bundle(task.start).manifest
    own = Bundle(arm.files).manifest
    hidden = frozenset(name for name in own if name not in start)
    side = Side(
        delivery=attempt / "delivery.tar",
        hidden=hidden,
        restored={n: task.start / n for n in own if n in start and n not in touched},
        evidence=tuple(steps),
        media=media,
    )
    unseen = [f"{name} (kolun kendi dosyası)" for name in sorted(hidden & set(changes["changed"]))]
    unseen += [f"{path.name}: {info['detail']}" for path, info in steps.items() if info["detail"]]
    collected = {path.name for path in steps}
    planned = [step.id for step in task.tests.evidence] if task.tests else []
    unseen += [f"{step}: kanıt üretilemedi" for step in planned if step not in collected]
    for path, names in side.unreadable().items():
        names = {*names, *steps[path]["skipped"]}
        unseen += [f"evidence/{path.name}/files/{name}" for name in sorted(names)]
    return side, unseen
