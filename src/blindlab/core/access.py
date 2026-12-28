"""Her kolun ajanı hangi girişle çalışacak? Eksik giriş, deney başlamadan söylenir."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from blindlab.agents.definition import Agent
from blindlab.core.experiment import Experiment
from blindlab.errors import EvalError
from blindlab.runner import logins
from blindlab.runner.masking import secrets_in_home

# Ajanın girişi olmasa da adı şifre olduğunu söyleyen kol değerleri (ör. bir MCP anahtarı).
_SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD)(_|$)", re.I)
_SECRET_LENGTH = 12
JUDGE = "_judge"  # hakemin kol kimlikleri arasındaki yeri. Kol kimliği alt çizgiyle başlayamaz
_OTHER_JUDGE = (
    "\n  Bu giriş hakem için de gerekli. experiment.toml içindeki [judge] bölümünden başka bir"
    " hakem seçebilir veya dosyanın başına\n  `judge = false` yazıp hakemi kapatabilirsin."
)


@dataclass(frozen=True)
class Access:
    source: str | None = None  # kayda giren ad: "login" veya ortam değişkeninin adı
    credentials: dict[str, str] = field(default_factory=dict, repr=False)
    home: bytes | None = field(default=None, repr=False)
    secrets: tuple[bytes, ...] = field(default=(), repr=False)


def is_secret_name(name: str) -> bool:
    return bool(_SECRET_NAME.search(name))


def resolve_access(experiment: Experiment) -> dict[str, Access]:
    """Kol kimliği (hakem için JUDGE) → giriş.

    Sıra: kolun kendi anahtarı, resmî giriş, ilk dolu ortam değişkeni.

    Kaba yalnızca seçilen giriş verilir, yoksa ajan kayıtta yazandan başkasını kullanabilir.
    """
    users = {arm.id: (arm.agent, arm.env) for arm in experiment.arms}
    if judge := experiment.judge:
        users[JUDGE] = (judge.agent, judge.agent.env)
    names = {agent.name for agent, _ in users.values() if agent.login}
    homes = {name: logins.saved_home(name) for name in names}
    found = {who: _access(agent, env, homes.get(agent.name)) for who, (agent, env) in users.items()}
    missing = {}
    for who, (agent, _) in users.items():
        if not found[who]:
            missing.setdefault(agent.name, _help(experiment, agent))
            if who == JUDGE:
                missing[agent.name] += _OTHER_JUDGE
    if missing:
        raise EvalError("\n".join(missing.values()))
    return found


def _access(agent: Agent, env: dict[str, str], home: bytes | None) -> Access | None:
    named = tuple(
        value.encode()
        for name, value in env.items()
        if is_secret_name(name) and len(value) >= _SECRET_LENGTH
    )
    if own := {name: env[name] for name in agent.credentials if env.get(name)}:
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


def _help(experiment: Experiment, agent: Agent) -> str:
    ways = [f"{name} ortam değişkenini ayarla ({text})" for name, text in agent.credentials.items()]
    if agent.login:
        ways.insert(0, f"giriş yap: blindlab login {experiment.root} {agent.name}")
    return f"'{agent.name}' için giriş gerekli:\n" + "\n".join(f"  - {way}" for way in ways)
