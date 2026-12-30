"""Koşulardan önceki iki denetimin ekran verisi: V0 pilotu ve altın çözüm."""

from __future__ import annotations

from pathlib import Path

from blindlab.core.experiment import load_experiment
from blindlab.core.golden import Validation, Verdicts, is_current
from blindlab.core.pilot import REPEATS, agent_runs_left, last_repeats, pilot_of
from blindlab.core.results import read_results
from blindlab.report import live
from blindlab.report import pilot as report
from blindlab.report.marks import PASSED
from blindlab.report.prices import load_prices
from blindlab.report.summary import Ratio
from blindlab.report.text import clean, pair
from blindlab.studio.library import online_agents
from blindlab.studio.monitor import plan_of, session_view
from blindlab.studio.sessions import Check, Session

_STATES = {True: PASSED, False: "task", None: "infra"}  # report/marks.py içindeki adlar


def pilot_view(root: Path, session: Session | None, repeats: int | None) -> dict:
    """`repeats` seçilmediyse son pilotunki. Pilot sürerken onunki geçerlidir."""
    experiment = load_experiment(root)
    if session and session.active:
        repeats = session.pilot_repeats
    pilot = pilot_of(experiment, repeats or last_repeats(experiment))
    results, prices = read_results(pilot.results, plan_of(pilot, session)), load_prices(root)
    left = agent_runs_left(pilot)
    return {
        "arm": pilot.arms[0].id,
        "repeats": pilot.repeats,
        "choices": REPEATS,
        "warning": _quota_warning(online_agents(pilot), left, len(results.runs)),
        "started": any(run.record for run in results.runs),
        "unfinished": not all(run.valid for run in results.runs),
        "rows": report.rows(results, prices),
        "totals": live.totals(results, prices),
        "session": session and session_view(session),
    }


def _quota_warning(online: list[str], left: int, total: int) -> str:
    if not left:
        return (
            "Bütün pilot koşuları zaten bitmiş, yeni model çağrısı yapılmaz (yalnız sonuç"
            " yenilenir). Yalnızca Docker imajı değiştiyse koşular baştan yapılır."
        )
    if online:
        text = f"Gerçek model çalıştırır, kota harcar ({left} koşu, ajan: {', '.join(online)})."
    else:
        text = f"Bu kolun ajanı internete çıkmıyor, kota harcamaz ({left} koşu)."
    if left < total:
        text += " Biten koşular yeniden yapılmaz, yalnızca Docker imajı değiştiyse baştan yapılır."
    return text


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
