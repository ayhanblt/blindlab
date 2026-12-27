"""Hangi koşunun hangi sırayla yapılacağını belirler."""

from __future__ import annotations

from dataclasses import dataclass

from evalcore.core.experiment import Arm, Experiment, Task


@dataclass(frozen=True)
class Run:
    task: Task
    arm: Arm
    repeat: int

    @property
    def label(self) -> str:
        return f"{self.task.id} / {self.arm.id} / {self.repeat}"


@dataclass(frozen=True)
class Step:
    """Sırası gelen iş. Tek kol varsa koşudur, iki kol varsa hakemin kıyasıdır."""

    task: str
    arms: tuple[str, ...]
    repeat: int


def plan_runs(experiment: Experiment) -> list[Run]:
    """Kolları iç içe sıralar ve her görevde başlayan kolu değiştirir.

    Sağlayıcı gün içinde yavaşlarsa bu, bütün kolları benzer biçimde etkiler.
    """
    runs = []
    for repeat in range(1, experiment.repeats + 1):
        for index, task in enumerate(experiment.tasks):
            shift = (index + repeat - 1) % len(experiment.arms)
            order = experiment.arms[shift:] + experiment.arms[:shift]
            runs.extend(Run(task, arm, repeat) for arm in order)
    return runs
