"""Her kolun ajanı hangi girişle çalışacak? Eksik giriş, deney başlamadan söylenir."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from evalcore.core.experiment import Arm, Experiment
from evalcore.errors import EvalError
from evalcore.runner import logins
from evalcore.runner.masking import secrets_in_home

# Ajanın girişi olmasa da adı şifre olduğunu söyleyen kol değerleri (ör. bir MCP anahtarı).
_SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD)(_|$)", re.I)
_SECRET_LENGTH = 12


@dataclass(frozen=True)
class Access:
    source: str | None = None  # kayda giren ad: "login" veya ortam değişkeninin adı
    credentials: dict[str, str] = field(default_factory=dict, repr=False)
    home: bytes | None = field(default=None, repr=False)
    secrets: tuple[bytes, ...] = field(default=(), repr=False)


def resolve_access(experiment: Experiment) -> dict[str, Access]:
    """Kol kimliği → giriş. Sıra: kolun kendi anahtarı, resmî giriş, ilk dolu ortam değişkeni.

    Kaba yalnızca seçilen giriş verilir, yoksa ajan kayıtta yazandan başkasını kullanabilir.
    """
    homes = {
        arm.agent.name: logins.saved_home(arm.agent.name)
        for arm in experiment.arms
        if arm.agent.login
    }
    found = {arm.id: _access(arm, homes.get(arm.agent.name)) for arm in experiment.arms}
    missing = {a.agent.name: _help(experiment, a) for a in experiment.arms if not found[a.id]}
    if missing:
        raise EvalError("\n".join(missing.values()))
    return found


def _access(arm: Arm, home: bytes | None) -> Access | None:
    agent = arm.agent
    named = tuple(
        value.encode()
        for name, value in arm.env.items()
        if _SECRET_NAME.search(name) and len(value) >= _SECRET_LENGTH
    )
    if own := {name: arm.env[name] for name in agent.credentials if arm.env.get(name)}:
        return _with_keys(own, named)
    if not agent.login and not agent.credentials:
        return Access(secrets=named)
    if home is not None:
        return Access("login", home=home, secrets=(*secrets_in_home(home), *named))
    for name in agent.credentials:
        if value := os.environ.get(name):
            return _with_keys({name: value}, named)
    return None


def _with_keys(keys: dict[str, str], named: tuple[bytes, ...]) -> Access:
    values = (value.encode() for value in keys.values())
    return Access(", ".join(keys), credentials=keys, secrets=(*values, *named))


def _help(experiment: Experiment, arm: Arm) -> str:
    agent = arm.agent
    ways = [f"{name} ortam değişkenini ayarla ({text})" for name, text in agent.credentials.items()]
    if agent.login:
        ways.insert(0, f"giriş yap: evalcore login {experiment.root} {agent.name}")
    return f"'{agent.name}' için giriş gerekli:\n" + "\n".join(f"  - {way}" for way in ways)
