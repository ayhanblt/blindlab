"""Görevin gizli testlerini okur: tasks/<görev>/tests/tests.toml.

[[tests]] başarıyı belirler, [[rules]] kural ve güvenlik ihlalini arar. İkisi ayrı sayılır.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from evalcore.agents.definition import read_argv
from evalcore.core.fields import identifier, known, unique
from evalcore.errors import EvalError
from evalcore.runner.files import Bundle, Manifest
from evalcore.runner.tester import Check


@dataclass(frozen=True)
class HiddenTests:
    folder: Path
    checks: tuple[Check, ...]

    @property
    def manifest(self) -> Manifest:
        return Bundle(self.folder).manifest

    def ids(self, *, rule: bool) -> list[str]:
        return [check.id for check in self.checks if check.rule == rule]


def load_tests(folder: Path, where: str) -> HiddenTests:
    path = folder / "tests.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise EvalError(f"{where}: tests klasöründe tests.toml yok") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise EvalError(f"{where}: tests.toml okunamadı: {exc}") from None
    known(data, {"tests", "rules"}, f"{where}, tests.toml")
    checks = tuple(
        _check(raw, key == "rules", where) for key in ("tests", "rules") for raw in _list(data, key)
    )
    if not checks:
        raise EvalError(f"{where}: tests.toml içinde en az bir [[tests]] veya [[rules]] gerekli")
    unique([check.id for check in checks], "test")
    return HiddenTests(folder, checks)


def _list(data: dict, key: str) -> list[dict]:
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(raw, dict) for raw in value):
        raise EvalError(f"tests.toml: '{key}' [[{key}]] bölümlerinden oluşmalı")
    return value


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
