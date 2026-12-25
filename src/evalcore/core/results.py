"""Ajanın kaydı ile gizli testlerin kararını birleştirir: koşu geçti mi, kaldı mı, sayılır mı?

Yalnızca kayıtları okur. Aynı kayıttan her zaman aynı sonuç çıkar.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from evalcore.core.failures import Failure
from evalcore.core.records import Attempts, read_current, read_record


@dataclass(frozen=True)
class Result:
    task: str
    arm: str
    repeat: int
    record: dict | None  # None: koşu henüz yapılmadı
    tests: tuple[str, ...] = ()
    rules: tuple[str, ...] = ()
    # Test kimliği → {"passed": true | false | null, "detail": metin}. None: testler çalışmadı
    verdicts: dict[str, dict] | None = field(default=None)

    @property
    def label(self) -> str:
        return f"{self.task} / {self.arm} / {self.repeat}"

    @property
    def done(self) -> bool:
        """Koşu yapıldı ve gerekiyorsa testleri de çalıştı."""
        if self.record is None:
            return False
        return bool(self.record["failure"]) or not self.tests or self.verdicts is not None

    @property
    def failure(self) -> dict | None:
        """Ajanın hatası, yoksa testlerin söylediği. Karar veremeyen test motorun hatasıdır."""
        if not self.done or self.record["failure"] or not self.tests:
            return self.record and self.record["failure"]
        for passed, failure in ((False, Failure.TASK), (None, Failure.INFRA)):
            if found := self._find(self.tests, passed):
                return {"class": failure, "detail": "; ".join(f"{k}: {v}" for k, v in found)}
        return None

    @property
    def valid(self) -> bool:
        """Geçerli koşu: `infra` veya `provider` hatası yüzünden dışarıda kalmamış."""
        return self.done and (not self.failure or Failure(self.failure["class"]).counts)

    @property
    def passed(self) -> bool | None:
        """None: başarı testi yok veya koşu geçerli değil."""
        return not self.failure if self.valid and self.tests else None

    @property
    def violations(self) -> list[tuple[str, str]]:
        return self._find(self.rules, False)

    @property
    def violated(self) -> bool | None:
        """None: koşu denetlenmedi veya bir kural denetlenemedi."""
        if self.violations:
            return True
        return None if not self.rules or self.unchecked else False

    @property
    def unchecked(self) -> list[tuple[str, str]]:
        """Bu koşuda karar verilemeyen kurallar."""
        return self._find(self.rules, None)

    def _find(self, ids: tuple[str, ...], passed: bool | None) -> list[tuple[str, str]]:
        verdicts = self.verdicts or {}
        found = [(i, verdicts.get(i) or {"passed": None, "detail": "çalışmadı"}) for i in ids]
        return [(i, verdict["detail"]) for i, verdict in found if verdict["passed"] is passed]


@dataclass(frozen=True)
class Results:
    repeats: int
    tasks: tuple[str, ...]
    arms: tuple[str, ...]
    runs: tuple[Result, ...]


def load_results(folder: Path) -> Results:
    current = read_current(folder)
    return Results(
        repeats=current["repeats"],
        tasks=tuple(current["tasks"]),
        arms=tuple(current["arms"]),
        runs=tuple(load_result(folder, entry) for entry in current["runs"]),
    )


def load_result(folder: Path, entry: dict) -> Result:
    """`entry`, current.json içindeki bir koşudur."""
    attempt = Attempts(folder / entry["folder"]).latest()
    tests = entry["tests"] or {"folder": "", "tests": [], "rules": []}
    checked = Attempts(attempt / tests["folder"]).latest() if attempt and entry["tests"] else None
    return Result(
        task=entry["task"],
        arm=entry["arm"],
        repeat=entry["repeat"],
        record=read_record(attempt) if attempt else None,
        tests=tuple(tests["tests"]),
        rules=tuple(tests["rules"]),
        verdicts=read_record(checked)["verdicts"] if checked else None,
    )
