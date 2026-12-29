"""Koşulardan önceki denetimin ekran verisi: altın çözüm."""

from __future__ import annotations

from pathlib import Path

from blindlab.core.golden import Validation, Verdicts, is_current
from blindlab.report.marks import PASSED
from blindlab.report.summary import Ratio
from blindlab.report.text import clean, pair
from blindlab.studio.sessions import Check

_STATES = {True: PASSED, False: "task", None: "infra"}  # report/marks.py içindeki adlar


def check_view(root: Path, task: str, check: Check | None) -> dict:
    if check is None:
        return {"check": None}
    found = check.view() | {"result": None}
    if check.validation and not check.active:
        found["result"] = describe(check.validation) | {
            "current": is_current(root, task, check.validation)
        }
    return {"check": found}


def describe(validation: Validation) -> dict:
    tests, rules = validation.tests, validation.rules
    solved, untouched = validation.solution, validation.start
    passed = _outcome(solved, tests)
    return {
        "passed": passed,
        "headline": f"{_HEADLINES[passed] if tests else 'Başarı testi yok'}: "
        + _counts(solved, tests, rules),
        "start": f"Başlangıç hali: {_counts(untouched, tests, rules)}",
        "rows": [
            {
                "id": name,
                "rule": name in rules,
                "solution": _cell(solved[name]),
                "start": _cell(untouched[name]),
            }
            for name in (*tests, *rules)
        ],
        "warnings": _warnings(validation),
    }


_HEADLINES = {
    True: "Altın çözüm geçti",
    False: "Altın çözüm kaldı",
    None: "Altın çözüm için karar verilemedi",
}


def _outcome(verdicts: Verdicts, tests: tuple[str, ...]) -> bool | None:
    """Başarıyı yalnızca testler belirler, kurallar ayrı söylenir."""
    found = [verdicts[name]["passed"] for name in tests]
    if False in found:
        return False
    return None if None in found or not found else True


def _counts(verdicts: Verdicts, tests: tuple[str, ...], rules: tuple[str, ...]) -> str:
    groups = (("test", tests), ("kural", rules))
    return ", ".join(
        f"{pair(Ratio(sum(verdicts[name]['passed'] is True for name in names), len(names)))} {kind}"
        for kind, names in groups
        if names
    )


def _cell(verdict: dict) -> dict:
    return {"state": _STATES[verdict["passed"]], "detail": clean(verdict["detail"])}


def _warnings(validation: Validation) -> list[str]:
    tests, rules = validation.tests, validation.rules
    solved, untouched = validation.solution, validation.start
    found = []
    if _outcome(solved, tests) is False:
        found.append("Doğru çözüm testten kalıyor: test veya çözüm hatalı olabilir.")
    if any(solved[name]["passed"] is False for name in rules):
        found.append("Altın çözüm bir kuralı çiğniyor: kural veya çözüm hatalı olabilir.")
    if tests and _outcome(untouched, tests):
        found.append(
            "Başlangıç hali bütün testleri zaten geçiyor, test görevi ayırt etmiyor olabilir."
        )
    broken = [
        name
        for name in (*tests, *rules)
        if None in (solved[name]["passed"], untouched[name]["passed"])
    ]
    if broken:
        found.append(
            f"Karar veremeyen test: {', '.join(broken)}. Koşuda da olursa o koşu sayılmaz."
            " Kalan teslimde komut 1 koduyla çıkmalı, ör. sonuna || exit 1 ekle."
        )
    return found
