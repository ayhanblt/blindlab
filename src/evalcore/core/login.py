"""Deneydeki bir ajanın resmî girişini, deneyin kendi imajında açar."""

from __future__ import annotations

from evalcore.core.experiment import Experiment
from evalcore.errors import EvalError
from evalcore.runner import docker, logins


def login_agent(experiment: Experiment, name: str) -> None:
    agents = {arm.agent.name: arm.agent for arm in experiment.arms}
    if name not in agents:
        raise EvalError(f"Bu deneyde '{name}' ajanı yok: {', '.join(sorted(agents))}")
    if (command := agents[name].login) is None:
        names = ", ".join(agents[name].credentials) or "yok"
        raise EvalError(f"'{name}' için giriş komutu yok. Kullanılan ortam değişkenleri: {names}")
    logins.login(name, docker.resolve_image(experiment.image), command)
