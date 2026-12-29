"""Ortam kartı: ne kurulu, hangi giriş var, eksik imajın kurulması.

Docker'ın yerine bir betik geçer. Kurulum ayrı süreçte yürüdüğü için PATH üzerinden değiştirilir.
"""

import os
import time

import pytest

from blindlab.core import environment
from studio_client import opened

KEYS = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "CODEX_API_KEY", "GEMINI_API_KEY")
DOCKER = """#!/bin/sh
cd "{folder}" && echo "$*" >> komutlar
case "$1" in
  version) [ ! -e donuk ] || exec sleep 30
           [ ! -e kapali ] || {{ echo "Cannot connect to the Docker daemon" >&2; exit 1; }} ;;
  image) [ -e "imaj-$5" ] && echo sha256:1 ;;
  ps) case "$*" in *login=codex*) echo kap ;; esac ;;
  build) [ ! -e yavas ] || {{ echo $$ > surec; exec sleep 30; }}
         [ ! -e bozuk ] || {{ seq 500 >&2; echo "npm: baglanti yok" >&2; exit 1; }}
         for part in "$@"; do
           case "$part" in --tag=*) touch "imaj-${{part#--tag=}}" ;; esac
         done ;;
esac
"""


class FakeDocker:
    def __init__(self, folder):
        self.folder = folder

    def set(self, name, on=True):
        path = self.folder / name
        path.touch() if on else path.unlink()

    def builds(self):
        lines = (self.folder / "komutlar").read_text().splitlines()
        return [line for line in lines if line.startswith("build")]


@pytest.fixture
def docker(tmp_path, monkeypatch):
    programs = tmp_path / "programlar"
    programs.mkdir()
    for name, script in (("docker", DOCKER.format(folder=tmp_path)), ("claude", "#!/bin/sh\n")):
        (programs / name).write_text(script)
        (programs / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{programs}:/usr/bin:/bin")
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)
    return FakeDocker(tmp_path)


@pytest.fixture
def client(tmp_path, docker):
    with opened(tmp_path / "deneyler") as client:
        yield client


def _until(client, condition, seconds=20):
    limit = time.monotonic() + seconds
    while not condition(found := client.get("environment")[1]):
        assert time.monotonic() < limit, f"beklenen durum oluşmadı: {found}"
        time.sleep(0.05)
    return found


def _finished(found):
    return found["installation"] and not found["installation"]["active"]


def test_browser_learns_only_whether_a_key_exists(client, monkeypatch):
    values = {key: f"gizli-deger-{index}-0123456789" for index, key in enumerate(KEYS)}
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("GEMINI_API_KEY", "")  # boş değişken giriş sayılmaz
    status, _, content = client.raw("GET", "/api/environment")
    assert status == 200 and b"gizli-deger" not in content
    found = client.get("environment")[1]
    keys = {name: there for agent in found["agents"] for name, there in agent["keys"].items()}
    assert keys == dict.fromkeys(KEYS, True) | {"GEMINI_API_KEY": False}


def test_saved_logins_and_local_programs_are_listed(client):
    found = client.get("environment")[1]
    logins = {agent["name"]: (agent["official"], agent["login"]) for agent in found["agents"]}
    assert logins == {
        "agy": (True, False),
        "claude": (False, None),
        "codex": (True, True),
        "gemini": (False, None),
    }
    assert found["programs"] == {"claude": True, "codex": False, "gemini": False}


def test_closed_docker_is_said_and_the_rest_is_unknown(client, docker):
    docker.set("kapali")
    found = client.get("environment")[1]
    assert "Docker çalışmıyor" in found["problem"]
    assert found["image_ready"] is None and found["network_ready"] is None
    assert {agent["login"] for agent in found["agents"]} == {None}


def test_docker_that_never_answers_does_not_hang_the_card(client, docker, monkeypatch):
    monkeypatch.setattr(environment, "_ANSWER_SECONDS", 1)
    docker.set("donuk")
    assert "yanıt vermedi" in client.get("environment")[1]["problem"]


def test_missing_images_are_installed_once_in_the_background(client, docker):
    found = client.get("environment")[1]
    assert (found["image_ready"], found["network_ready"]) == (False, False)
    assert docker.folder.joinpath("komutlar").exists() and docker.builds() == []
    for _ in range(2):  # ikinci tıklama yeni kurulum açmaz
        assert client.post("environment/prepare")[0] == 200
    found = _until(client, _finished)
    assert found["installation"]["state"] == "done"
    assert (found["image_ready"], found["network_ready"]) == (True, True)
    network, agents = docker.builds()
    assert "blindlab-guard" in network and "--tag=blindlab-agents " in agents
    assert agents.endswith("images/agents")


def test_failed_installation_says_why_and_can_be_repeated(client, docker):
    docker.set("bozuk")
    client.post("environment/prepare")
    failed = _until(client, _finished)["installation"]
    assert failed["state"] == "failed" and "npm: baglanti yok" in failed["message"]
    docker.set("bozuk", on=False)
    client.post("environment/prepare")
    assert _until(client, _finished)["installation"]["state"] == "done"


def test_closing_the_studio_stops_the_installation(docker, tmp_path):
    docker.set("yavas")
    with opened(tmp_path / "deneyler") as client:
        client.post("environment/prepare")
        _until(client, lambda found: (tmp_path / "surec").exists())
        assert client.get("environment")[1]["installation"]["active"]
    with pytest.raises(ProcessLookupError):
        os.kill(int((tmp_path / "surec").read_text()), 0)
