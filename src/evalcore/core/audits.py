"""Jev'in bir teslim için verdiği yanıtlar. Yalnızca kayıtları okur."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING

from evalcore.core.failures import Failure
from evalcore.core.records import Attempts, read_record

if TYPE_CHECKING:
    from evalcore.core.results import Result


class AuditState(Enum):
    DECIDED = "denetlendi"
    EXCLUDED = "koşusu dışarıda kaldığı için denetlenmedi"
    UNDECIDED = "Jev yanıt veremedi"
    WAITING = "henüz denetlenmedi"


@dataclass(frozen=True)
class Audit:
    task: str
    arm: str
    repeat: int
    items: tuple[str, ...]  # maddelerin kimlikleri
    state: AuditState
    record: dict | None = None
    # Yanıt alınan bütün çağrılar, okunamayıp yeniden sorulanlar dahil.
    calls: tuple[dict, ...] = ()

    @property
    def label(self) -> str:
        return f"{self.task} / {self.arm} / {self.repeat}"

    def passed(self, item: str) -> bool | None:
        """Madde sağlanıyor mu? None: Jev bu madde için karar vermedi."""
        answer = self._answers.get(item)
        return answer and answer["yes"]

    def probability(self, item: str) -> float | None:
        """Jev'in "evet" için verdiği olasılık."""
        answer = self._answers.get(item)
        return answer and answer["probability"]

    @property
    def problem(self) -> str:
        failure = self.state is AuditState.UNDECIDED and self.record["failure"]
        return f"{failure['class']}: {failure['detail']}" if failure else ""

    @property
    def unseen(self) -> list[str]:
        return self.record["unseen"] if self.record else []

    @property
    def _answers(self) -> dict[str, dict | None]:
        return self.record["answers"] if self.state is AuditState.DECIDED else {}


def load_audit(results: Path, entry: dict, runs: tuple[Result, ...]) -> Audit:
    """`entry`, current.json içindeki bir denetimdir."""
    place = entry["task"], entry["arm"], entry["repeat"]
    head = (*place, tuple(entry["items"]))
    run = next(run for run in runs if (run.task, run.arm, run.repeat) == place)
    if run.done and not run.valid:
        return Audit(*head, AuditState.EXCLUDED)
    if not run.done or not entry["folder"]:
        return Audit(*head, AuditState.WAITING)
    attempts = Attempts(results / entry["folder"], failures_final=False)
    if not (latest := attempts.latest()):
        return Audit(*head, AuditState.WAITING)
    record = read_record(latest)
    records = [found for path in attempts.all() if (found := read_record(path))]
    calls = tuple(r for r in records if not r["failure"] or Failure(r["failure"]["class"]).counts)
    state = AuditState.UNDECIDED if record["failure"] else AuditState.DECIDED
    return Audit(*head, state, record, calls)
