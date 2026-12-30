"""Ajanın kaydı ile gizli testlerin kararını birleştirir: koşu geçti mi, kaldı mı, sayılır mı?

Yalnızca kayıtları okur. Aynı kayıttan her zaman aynı sonuç çıkar.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

from blindlab.core.audits import Audit, load_audit
from blindlab.core.clips import Clip, find_clips
from blindlab.core.comparisons import Comparison, eligible, judged_state
from blindlab.core.descriptions import read_descriptions
from blindlab.core.failures import Failure
from blindlab.core.records import Attempts, read_current, read_record
from blindlab.core.reviews import FOLDER as REVIEWS
from blindlab.core.reviews import Review, load_reviews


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
    judge: dict | None = None  # None: hakem kapalı
    comparisons: tuple[Comparison, ...] = ()
    jev: dict | None = None  # None: Jev kapalı
    audits: tuple[Audit, ...] = ()
    reviews: tuple[Review, ...] = ()  # insan hakemi hiç karar vermediyse boş
    descriptions: dict[str, str] = field(default_factory=dict)  # yazılmışsa kol → açıklaması
    clips: tuple[Clip, ...] = ()  # rapora eklenen videolar


def load_results(folder: Path) -> Results:
    """Son başlatılan deneyin sonuçları, rapora eklenen açıklama ve videolarla."""
    results = read_results(folder, read_current(folder))
    return replace(
        results,
        descriptions=read_descriptions(folder.parent),
        clips=find_clips(folder, results.tasks, results.arms),
    )


def read_results(folder: Path, current: dict) -> Results:
    """`current`, current.json biçiminde bir plandır."""
    runs = tuple(load_result(folder, entry) for entry in current["runs"])
    judge = current.get("judge")
    entries = current.get("comparisons", [])
    return Results(
        repeats=current["repeats"],
        tasks=tuple(current["tasks"]),
        arms=tuple(current["arms"]),
        runs=runs,
        judge=judge,
        comparisons=tuple(load_comparison(folder, entry, judge, runs) for entry in entries),
        jev=current.get("jev"),
        audits=tuple(load_audit(folder, entry, runs) for entry in current.get("audits", [])),
        reviews=load_reviews(folder, current, runs) if (folder / REVIEWS).is_dir() else (),
    )


def load_comparison(folder: Path, entry: dict, judge: dict, runs: tuple[Result, ...]) -> Comparison:
    """`entry`, current.json içindeki bir kıyastır."""
    task, repeat, arms = entry["task"], entry["repeat"], tuple(entry["arms"])
    found = {run.arm: run for run in runs if (run.task, run.repeat) == (task, repeat)}
    state = eligible(found[arms[0]], found[arms[1]], judge["compare_failed"])
    if state:
        return Comparison(task, repeat, arms, state)
    if not entry["folders"]:
        return Comparison(task, repeat, arms, judged_state((None, None)))
    attempts = [Attempts(folder / path, failures_final=False) for path in entry["folders"]]
    asks = tuple((path := found.latest()) and read_record(path) for found in attempts)
    records = [
        record for found in attempts for path in found.all() if (record := read_record(path))
    ]
    calls = tuple(r for r in records if not r["failure"] or Failure(r["failure"]["class"]).counts)
    return Comparison(task, repeat, arms, judged_state(asks), asks, calls)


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
