"""Hangi koşunun hangi sırayla yapılacağını belirler."""

from __future__ import annotations

from dataclasses import dataclass

from blindlab.core.experiment import Arm, Experiment, Task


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
    """Sırası gelen iş. `audit` ise Jev denetimidir, değilse tek kol koşu, iki kol kıyastır."""

    task: str
    arms: tuple[str, ...]
    repeat: int
    audit: bool = False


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
