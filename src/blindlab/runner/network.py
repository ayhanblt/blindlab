"""Ajanın internete açık ama bu bilgisayara ve yerel ağa kapalı bağlantısı.

Her koşunun ağını, ajandan ayrı bir kapı kabı kurar. Güvenlik duvarı kuralları orada yazılır,
ajan o ağa sonradan ve hiçbir yetkisi olmadan katılır, bu yüzden kuralları değiştiremez.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager

from blindlab import PACKAGE_NAME
from blindlab.errors import DockerError, EvalError
from blindlab.runner import docker

_DOCKERFILE = "FROM alpine:3.22\nRUN apk add --no-cache iptables\n"
_IMAGE = f"{PACKAGE_NAME}-guard:{hashlib.sha256(_DOCKERFILE.encode()).hexdigest()[:12]}"

# Bu bilgisayar, Docker'ın iç ağı, ev veya iş ağı, VPN ve bulut bilgi servisi bu aralıklardadır.
_LOCAL = (
    "0.0.0.0/8",
    "10.0.0.0/8",
    "100.64.0.0/10",
    "169.254.0.0/16",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "224.0.0.0/4",
    "240.0.0.0/4",
)

# Ad çözümleme sunucusu yerel bir adreste olabilir, ona yalnızca 53 numaralı kapıdan izin var.
_RULES = f"""
set -eu
iptables -A OUTPUT -o lo -j ACCEPT
for server in $(awk '$1 == "nameserver" && $2 !~ /:/ {{print $2}}' /etc/resolv.conf); do
    iptables -A OUTPUT -d "$server" -p udp --dport 53 -j ACCEPT
    iptables -A OUTPUT -d "$server" -p tcp --dport 53 -j ACCEPT
done
for range in {" ".join(_LOCAL)}; do
    iptables -A OUTPUT -d "$range" -j REJECT
done
ip6tables -A OUTPUT -o lo -j ACCEPT
ip6tables -A OUTPUT -j REJECT
"""


def ready() -> bool:
    return docker.image_id(_IMAGE) is not None


def prepare() -> None:
    """Kapı imajını yoksa bir kez kurar. İnternet gerekir."""
    if ready():
        return
    try:
        docker.call("build", "--quiet", f"--tag={_IMAGE}", "-", data=_DOCKERFILE.encode())
    except DockerError as exc:
        raise EvalError(f"Ağ kapısının imajı kurulamadı, internet gerekli.\n{exc}") from None


@contextmanager
def guarded(owner: str) -> Iterator[str]:
    """Kuralları yazılmış bir ağ açar, kabın katılacağı `--network` değerini verir."""
    guard = docker.open_container(
        "run",
        "--detach",
        "--init",
        f"--label={owner}",
        "--cap-drop=ALL",
        "--cap-add=NET_ADMIN",
        "--security-opt=no-new-privileges",
        _IMAGE,
        "sleep",
        "infinity",
    )
    try:
        docker.call("exec", guard, "sh", "-c", _RULES)
        yield f"container:{guard}"
        if docker.call("inspect", "--format", "{{.State.Running}}", guard) != "true":
            raise DockerError("Ağ kapısı koşu sırasında kapandı")
    finally:
        docker.remove(guard)
