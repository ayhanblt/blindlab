"""Bu bilgisayar deney çalıştırmaya hazır mı? Eksik imajları da buradan kurar.

Anahtarların yalnızca adı ve var olup olmadığı döner, değeri hiçbir sonuca girmez.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from blindlab import PACKAGE_NAME
from blindlab.agents.definition import Agent, builtin_agents
from blindlab.errors import DockerError, DockerUnavailable, EvalError
from blindlab.runner import docker, logins, network

AGENTS_IMAGE = f"{PACKAGE_NAME}-agents"
_RECIPE = Path(__file__).parents[3] / "images" / "agents"
_ANSWER_SECONDS = 10  # açılmakta olan Docker hiç yanıt vermeyebilir
_REASON_LINES = 20  # kurulumun bütün çıktısı yüzlerce satırdır, hatanın nedeni sondadır


@dataclass(frozen=True)
class AgentAccess:
    name: str
    official: bool  # kap içinde yapılan resmî girişi destekliyor mu?
    login: bool | None  # kayıtlı giriş var mı? Docker'a ulaşılamazsa bilinmez
    keys: dict[str, bool]  # ortam değişkeninin adı → dolu mu?


@dataclass(frozen=True)
class Environment:
    problem: str | None  # Docker'a neden ulaşılamıyor
    image: str
    image_ready: bool | None  # Docker'a ulaşılamazsa bilinmez
    network_ready: bool | None
    agents: list[AgentAccess]
    programs: dict[str, bool]  # bu bilgisayarda kurulu komutlar. Koşular bunları kullanmaz


def programs() -> dict[str, bool]:
    """Studio'daki sohbetin kullanabileceği CLI'lar. Bu bilgisayarda kurulular mı?"""
    commands = {agent.name: agent.assistant for agent in builtin_agents() if agent.assistant}
    return {name: shutil.which(command[0]) is not None for name, command in commands.items()}


def survey() -> Environment:
    """Hiçbir şeyi değiştirmez ve kurmaz."""
    problem = None
    try:
        docker.check(_ANSWER_SECONDS)
    except DockerUnavailable as exc:
        problem = str(exc)
    reachable = problem is None
    return Environment(
        problem=problem,
        image=AGENTS_IMAGE,
        image_ready=docker.image_id(AGENTS_IMAGE) is not None if reachable else None,
        network_ready=network.ready() if reachable else None,
        agents=[_access(agent, reachable) for agent in builtin_agents()],
        programs=programs(),
    )


def prepare() -> None:
    """Yerleşik ajanların imajını ve ağ kapısını, eksikse kurar."""
    docker.check()
    network.prepare()
    if docker.image_id(AGENTS_IMAGE):
        return
    if not _RECIPE.is_dir():
        raise EvalError(f"İmajın tarifi bulunamadı: {_RECIPE}")
    try:
        # `--quiet` olsaydı hata veren adımın kendi mesajı (ör. bağlantı yok) görünmezdi.
        docker.call("build", "--progress=plain", f"--tag={AGENTS_IMAGE}", str(_RECIPE))
    except DockerError as exc:
        reason = "\n".join(str(exc).splitlines()[-_REASON_LINES:])
        raise EvalError(f"{AGENTS_IMAGE} imajı kurulamadı, internet gerekli.\n{reason}") from None


def _access(agent: Agent, reachable: bool) -> AgentAccess:
    official = agent.login is not None
    return AgentAccess(
        name=agent.name,
        official=official,
        login=logins.has_login(agent.name) if official and reachable else None,
        keys={name: bool(os.environ.get(name)) for name in agent.credentials},
    )
