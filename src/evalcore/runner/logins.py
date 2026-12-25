"""Ajanın kendi resmî girişini kap içinde yaptırır ve sonucunu koşulara verir.

Giriş, durmuş bir kabın içinde kalır. Motor onu bilgisayara dosya olarak yazmaz. Her koşu taze bir
kopyasını alır ve koşudan geriye bir şey yazılmaz, böylece ajan sonraki koşuya iz bırakamaz.
"""

from __future__ import annotations

from evalcore import PRODUCT_NAME
from evalcore.errors import EvalError
from evalcore.runner import docker, network
from evalcore.runner.files import HOME, Bundle
from evalcore.runner.jobs import Job, base_options, fill


def login(agent: str, image_id: str, argv: tuple[str, ...]) -> None:
    """Resmî giriş komutunu kullanıcının terminalinde açar."""
    label = _label(agent)
    job = Job(image_id, argv, None, Bundle(), timeout_seconds=0)
    network.prepare()
    guard_label = f"{PRODUCT_NAME}.login-guard={agent}"
    docker.remove_leftovers(guard_label)
    with network.guarded(guard_label) as net:
        options = [*base_options(job, label, net), "--interactive", "--tty"]
        container = docker.create(options, image_id, argv[1:], job.full_env)
        try:
            fill(container, job)
            if docker.attach_terminal(container) != 0:
                raise EvalError(f"'{agent}' girişi tamamlanmadı")
        except BaseException:
            docker.remove(container)
            raise
    for old in _containers(agent):
        if not container.startswith(old):
            docker.remove(old)


def saved_home(agent: str) -> bytes | None:
    """Son başarılı girişin ev klasörü (tar). Giriş yapılmamışsa None."""
    found = _containers(agent, "--filter=status=exited", "--filter=exited=0")
    return docker.copy_out(found[0], f"/{HOME}", lambda stream: stream.read()) if found else None


def _containers(agent: str, *filters: str) -> list[str]:
    return docker.call(
        "ps", "--all", "--quiet", f"--filter=label={_label(agent)}", *filters
    ).split()


def _label(agent: str) -> str:
    return f"{PRODUCT_NAME}.login={agent}"
