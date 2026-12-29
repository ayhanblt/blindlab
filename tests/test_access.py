"""Gerçek kapta: ajan bu bilgisayara ulaşamaz, giriş bilgisi hiçbir yere sızmaz."""

import json
import os
import pty
import socket
import subprocess
import sys
import tarfile
import threading
import uuid

import pytest

from blindlab import FORMER_NAME
from blindlab.core.engine import run_experiment
from blindlab.core.experiment import load_experiment
from blindlab.runner import docker, logins, network

pytestmark = pytest.mark.docker

SECRET = "deneme-" * 4 + "42"  # uydurma değer


def _run(folder):
    return run_experiment(load_experiment(folder.root), lambda progress: None)


def _delivered(attempt, name):
    with tarfile.open(attempt / "delivery.tar") as tar:
        return tar.extractfile(f"workspace/{name}").read().decode()


def _everything_saved(folder):
    return b"".join(path.read_bytes() for path in folder.results.rglob("*") if path.is_file())


@pytest.fixture
def local_service():
    """Bu bilgisayarda, her ağ adresinden ulaşılabilen küçük bir servis."""
    with socket.create_server(("0.0.0.0", 0)) as server:

        def serve():
            while True:
                try:
                    server.accept()[0].close()
                except OSError:
                    return

        threading.Thread(target=serve, daemon=True).start()
        yield server.getsockname()[1]


@pytest.fixture
def neighbour():
    """Docker'ın içinde çalışan başka bir servis."""
    network.prepare()
    listen = ("nc", "-lk", "-p", "5000", "-e", "true")
    container = docker.call("run", "--detach", "--rm", network._IMAGE, *listen)
    address = "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"
    yield docker.call("inspect", "--format", address, container)
    docker.remove(container)


def test_agent_reaches_the_internet_but_not_this_computer(folder, local_service, neighbour):
    targets = {
        "bilgisayar": ("host.docker.internal", local_service),
        "kopru": ("172.17.0.1", local_service),
        "komsu": (neighbour, 5000),
        "internet": ("example.com", 443),
    }
    probe = "".join(
        f"timeout 5 bash -c 'exec 3<>/dev/tcp/{host}/{port}' 2>/dev/null && echo {name};"
        for name, (host, port) in targets.items()
    )
    # Korumasız kapta hedefler gerçekten açık mı? Değilse test bir şey kanıtlamaz.
    plain = docker.call("run", "--rm", "ubuntu:24.04", "bash", "-c", f"{probe} true").split()
    assert {"bilgisayar", "komsu", "internet"} <= set(plain)

    folder.experiment()
    folder.task()
    folder.agent(f"{{ {probe} }} > ulasilan; true", extra="network = true\n")
    [record] = _run(folder)
    assert record["failure"] is None
    [attempt] = folder.attempts()
    assert _delivered(attempt, "ulasilan").split() == ["internet"]
    assert folder.containers() == []


def test_environment_reaches_the_agent_but_not_the_process_list(folder, docker_calls):
    values = {"GIZLI": SECRET, "COK_SATIRLI": f"a\n{SECRET}\n", "BOS": "", "BOSLUKLU": " x # y "}
    lines = ", ".join(f"{key} = {json.dumps(value)}" for key, value in values.items())
    folder.experiment(f'[[arms]]\nid = "a"\nagent = "sahte"\nenv = {{ {lines} }}\n')
    folder.task()
    folder.agent('for k in GIZLI COK_SATIRLI BOS BOSLUKLU; do printenv "$k" > "$k"; done; true')
    _run(folder)
    [attempt] = folder.attempts()
    assert {key: _delivered(attempt, key)[:-1] for key in values} == values
    calls = docker_calls.read_text()
    assert "--env=COK_SATIRLI" in calls and SECRET not in calls


def test_credential_is_erased_from_everything_saved(folder, docker_calls, monkeypatch):
    monkeypatch.setenv("SAHTE_ANAHTAR", SECRET)
    folder.experiment()
    folder.task()
    folder.agent(
        'test ${#SAHTE_ANAHTAR} = 30 && echo "anahtar $SAHTE_ANAHTAR son" | tee /dev/stderr dosya;'
        "head -c 65520 /dev/zero | tr '\\0' x > sinir; printf %s \"$SAHTE_ANAHTAR\" >> sinir",
        extra='[credentials]\nSAHTE_ANAHTAR = ""\n',
    )
    [record] = _run(folder)
    assert record["failure"] is None and record["access"] == "SAHTE_ANAHTAR"
    [attempt] = folder.attempts()
    erased = f"anahtar {'*' * len(SECRET)} son\n"
    assert _delivered(attempt, "dosya") == erased
    assert _delivered(attempt, "sinir") == "x" * 65520 + "*" * len(SECRET)
    assert (attempt / "stdout.log").read_text() == erased == (attempt / "stderr.log").read_text()
    assert SECRET.encode() not in _everything_saved(folder)
    assert SECRET not in docker_calls.read_text()


def test_credential_in_names_and_links_is_erased(folder, monkeypatch):
    monkeypatch.setenv("SAHTE_ANAHTAR", SECRET)
    folder.experiment()
    folder.task()
    long = "u" * 120  # uzun ad, pakette ayrı bir başlıkta da yazılır
    folder.agent(
        f'k=$SAHTE_ANAHTAR; touch "ad-$k" "{long}-$k"; ln -s "/{long}/$k" bag; mkdir "d-$k"',
        extra='[credentials]\nSAHTE_ANAHTAR = ""\n',
    )
    [record] = _run(folder)
    stars = "*" * len(SECRET)
    assert record["changes"]["added"] == sorted([f"ad-{stars}", "bag", f"{long}-{stars}"])
    assert SECRET.encode() not in _everything_saved(folder)


def _login(folder, agent):
    """Komutu gerçek bir terminalde çalıştırır."""
    main, terminal = pty.openpty()
    command = [sys.executable, "-m", "blindlab", "login", str(folder.root), agent]
    with subprocess.Popen(command, stdin=terminal, stdout=terminal, stderr=terminal) as process:
        os.close(terminal)
        shown = b""
        try:
            while data := os.read(main, 4096):
                shown += data
        except OSError:
            pass
    os.close(main)
    return process.returncode, shown.decode()


@pytest.fixture
def agent_with_login(folder):
    name = f"test-{uuid.uuid4().hex[:8]}"
    token = "t0" * 30
    folder.experiment(f'[[arms]]\nid = "a"\nagent = "{name}"\n', repeats=2)
    folder.task()
    script = f'test -t 0 && mkdir -p $HOME/.sahte && echo \'{{"k":"{token}"}}\' > $HOME/.sahte/g'
    folder.agent(
        "cat $HOME/.sahte/g > goren; cat $HOME/iz > iz 2>/dev/null; echo KALINTI > $HOME/iz;"
        "echo degisti > $HOME/.sahte/g; true",
        name,
        extra=f"login = {json.dumps(['sh', '-c', script])}\n",
    )
    yield folder, name, token
    for container in logins._containers(name):
        docker.remove(container)


def test_login_is_reused_erased_and_never_changed_by_a_run(agent_with_login):
    folder, name, token = agent_with_login
    with pytest.raises(Exception, match=f"blindlab login .* {name}"):
        _run(folder)
    code, shown = _login(folder, name)
    assert code == 0, shown
    assert logins.has_login(name)
    assert _login(folder, name)[0] == 0
    assert len(logins._containers(name)) == 1

    records = _run(folder)
    assert [(record["failure"], record["access"]) for record in records] == [(None, "login")] * 2
    for attempt in folder.attempts():
        assert json.loads(_delivered(attempt, "goren")) == {"k": "*" * len(token)}
        assert _delivered(attempt, "iz") == ""
    assert token.encode() not in _everything_saved(folder)


def test_login_made_under_the_former_name_still_works_until_renewed(agent_with_login):
    folder, name, token = agent_with_login
    script = f"mkdir -p /home/agent/.sahte && echo {token} > /home/agent/.sahte/g"
    label = f"--label={FORMER_NAME}.login={name}"
    docker.call("run", label, "ubuntu:24.04", "sh", "-c", script)
    records = _run(folder)
    assert [(record["failure"], record["access"]) for record in records] == [(None, "login")] * 2
    assert _delivered(folder.attempts()[0], "goren").strip() == "*" * len(token)
    [old] = logins._containers(name)
    assert _login(folder, name)[0] == 0
    [new] = logins._containers(name)
    assert new != old


def test_key_of_the_arm_replaces_the_saved_login(agent_with_login, monkeypatch):
    """Kaba iki giriş birden giderse ajan, kayıtta yazandan başkasını kullanabilir."""
    folder, name, _ = agent_with_login
    assert _login(folder, name)[0] == 0
    path = folder.root / "agents" / f"{name}.toml"
    shows = path.read_text().replace("cat $HOME/.sahte/g > goren", "env; ls -A $HOME")
    path.write_text(shows + '[credentials]\nBIR = ""\nIKI = ""\n')
    monkeypatch.setenv("BIR", "ortamdaki-anahtar-0123456789")
    other = "mcp-anahtari-0123456789"
    env = f'env = {{ IKI = "{SECRET}", MCP_API_KEY = "{other}", SECENEK = "gorunur-secenek" }}'
    folder.experiment(f'[[arms]]\nid = "a"\nagent = "{name}"\n{env}\n')
    [record] = _run(folder)
    said = (folder.attempts()[0] / "stdout.log").read_text()
    assert record["access"] == "IKI" and record["env_names"] == ["MCP_API_KEY", "SECENEK"]
    assert f"IKI={'*' * len(SECRET)}" in said and "SECENEK=gorunur-secenek" in said
    assert "BIR=" not in said and ".sahte" not in said
    saved = _everything_saved(folder)
    assert SECRET.encode() not in saved and other.encode() not in saved


def test_failed_login_leaves_nothing_behind(agent_with_login):
    folder, name, _ = agent_with_login
    folder.agent("true", name, extra='login = ["false"]\n')
    code, shown = _login(folder, name)
    assert code == 2 and "tamamlanmadı" in shown
    assert logins._containers(name) == [] and not logins.has_login(name)
