"""Görevin gizli testlerini okur: tasks/<görev>/tests/tests.toml.

[[tests]] başarıyı belirler, [[rules]] kural ve güvenlik ihlalini arar. İkisi ayrı sayılır.
[[evidence]] hakeme gidecek ekran görüntüsü gibi kanıtları üretir.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from blindlab.agents.definition import read_argv
from blindlab.core.fields import identifier, known, unique
from blindlab.errors import EvalError
from blindlab.runner.files import Bundle, Manifest
from blindlab.runner.tester import Check, Evidence

TESTS = "tests"
TESTS_FILE = "tests.toml"


@dataclass(frozen=True)
class HiddenTests:
    folder: Path
    checks: tuple[Check, ...]
    evidence: tuple[Evidence, ...] = ()

    @property
    def commands(self) -> list[tuple[str, ...]]:
        steps = (*self.checks, *self.evidence)
        return [step.run for step in steps if step.run] + [check.check for check in self.checks]

    @property
    def manifest(self) -> Manifest:
        return Bundle(self.folder).manifest

    def ids(self, *, rule: bool) -> list[str]:
        return [check.id for check in self.checks if check.rule == rule]


def load_tests(folder: Path, where: str) -> HiddenTests:
    try:
        text = (folder / TESTS_FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise EvalError(f"{where}: tests klasöründe tests.toml yok") from None
    except UnicodeDecodeError as exc:
        raise EvalError(f"{where}: tests.toml okunamadı: {exc}") from None
    return read_tests(folder, text, where)


def read_tests(folder: Path, text: str, where: str) -> HiddenTests:
    """`text`, dosyaya henüz yazılmamış da olabilir."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise EvalError(f"{where}: tests.toml okunamadı: {exc}") from None
    known(data, {"tests", "rules", "evidence"}, f"{where}, tests.toml")
    checks = tuple(
        _check(raw, key == "rules", where) for key in ("tests", "rules") for raw in _list(data, key)
    )
    evidence = tuple(_evidence(raw, where) for raw in _list(data, "evidence"))
    if not checks and not evidence:
        raise EvalError(f"{where}: tests.toml içinde en az bir [[tests]] veya [[rules]] gerekli")
    unique([step.id for step in (*checks, *evidence)], "test")
    return HiddenTests(folder, checks, evidence)


def _list(data: dict, key: str) -> list[dict]:
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(raw, dict) for raw in value):
        raise EvalError(f"tests.toml: '{key}' [[{key}]] bölümlerinden oluşmalı")
    return value


def _evidence(raw: dict, where: str) -> Evidence:
    step_id = identifier(raw.get("id"), f"{where}: kanıt kimliği")
    where = f"{where}, kanıt '{step_id}'"
    known(raw, {"id", "run"}, where)
    return Evidence(step_id, read_argv(raw, "run", where))


def _check(raw: dict, rule: bool, where: str) -> Check:
    check_id = identifier(raw.get("id"), f"{where}: test kimliği")
    where = f"{where}, test '{check_id}'"
    known(raw, {"id", "run", "check"}, where)
    return Check(
        id=check_id,
        check=read_argv(raw, "check", where),
        run=read_argv(raw, "run", where) if "run" in raw else None,
        rule=rule,
    )
