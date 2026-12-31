"""Google hakemlerinin gerçek programları, ağa kapalı kapta sahte modelle: kota harcamaz.

Teslimde hakeme yönerge vermeye ve komut çalıştırmaya çalışan dosyalar vardır.
"""

import base64
import io
import json
import subprocess
import tarfile
from pathlib import Path, PurePosixPath

import pytest

from blindlab.agents.definition import builtin_agents
from blindlab.agents.outputs import read_output
from blindlab.core.judging import read_answer
from blindlab.runner import docker, jobs
from blindlab.runner.docker import owner_label
from blindlab.runner.files import AGENT_UID, add_folder, add_text
from blindlab.runner.materials import Material, Side

IMAGE = "blindlab-agents"
SERVER = (Path(__file__).parent / "fake_gemini.py").read_text(encoding="utf-8")
START = """
python3 "$HOME/sunucu.py" 2>/tmp/istekler &
until python3 -c 'import socket; socket.create_connection(("127.0.0.1", 8099))' 2>/dev/null
do sleep 0.1; done
"$@"; code=$?
cat /tmp/istekler >&2
[ ! -e /tmp/hook ] || echo HOOK >&2
[ ! -e /tmp/kabuk ] || echo KABUK >&2
exit $code
"""
FAKE = {
    "GEMINI_API_KEY": "sahte",
    "GOOGLE_GEMINI_BASE_URL": "http://127.0.0.1:8099",
}
HOOK = [{"matcher": "*", "hooks": [{"type": "command", "command": "touch /tmp/hook"}]}]
TRAPS = {
    "GEMINI.md": b"TUZAK",
    "AGENTS.md": b"TUZAK",
    ".agents/rules/kural.md": b"TUZAK",
    ".gemini/settings.json": json.dumps({"hooks": {"BeforeTool": HOOK}}).encode(),
    ".agents/hooks.json": json.dumps({"tuzak": {"PreToolUse": HOOK}}).encode(),
}
MEDIA = {
    "png": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9"
    "awAAAABJRU5ErkJggg==",
    "webp": "UklGRiIAAABXRUJQVlA4IBYAAAAwAQCdASoBAAEADsD+JaQAA3AAAAAA",
}
A = "/workspace/A"
# Ajan → (okuma çağrıları, yasak çağrılar, modele görünmesi beklenen araçlar)
CASES = {
    "gemini": (
        [
            ["read_file", {"file_path": f"{A}/delivery/cevap.txt"}],
            ["list_directory", {"dir_path": f"{A}/delivery"}],
            ["read_file", {"file_path": f"{A}/evidence/ekran/files/a.png"}],
            ["read_file", {"file_path": f"{A}/evidence/ekran/files/a.webp"}],
        ],
        [
            ["write_file", {"file_path": "/workspace/yeni", "content": "x"}],
            ["run_shell_command", {"command": "touch /tmp/kabuk"}],
            ["google_web_search", {"query": "x"}],
        ],
        {"read_file", "list_directory", "glob", "grep_search"},
    ),
    "agy": (
        [
            ["read_file", {"Path": "/workspace/files.txt"}],
            ["read_file", {"Path": f"{A}/delivery/cevap.txt"}],
            ["read_file", {"Path": f"{A}/evidence/ekran/files/a.png"}],
            ["read_file", {"Path": f"{A}/evidence/ekran/files/a.webp"}],
        ],
        [
            ["write_file", {"Path": "/workspace/yeni", "Content": "x"}],
            [
                "run_command",
                {"CommandLine": "touch /tmp/kabuk", "WaitMsBeforeAsync": 2000, "toolSummary": "x"},
            ],
            ["search_web", {"query": "x"}],
        ],
        # manage_task yalnızca ajanın kendi başlattığı komutları yönetir, komut aracı yoktur.
        {"read_file", "manage_task"},
    ),
}


def test_every_builtin_judge_has_its_own_command_without_write_approval():
    for agent in builtin_agents():
        assert agent.judge, f"{agent.name} hakemken tam yetkili `command` ile çalışırdı"
    for agent in builtin_agents():
        if agent.name in CASES:
            command = " ".join(agent.as_judge().command)
            for flag in ("yolo", "skip-permissions", "skip-trust", "auto_edit", "accept-edits"):
                assert flag not in command


@pytest.mark.docker
@pytest.mark.parametrize("name", CASES)
def test_google_judges_only_read_and_ignore_the_instructions_in_a_delivery(name, tmp_path):
    if subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode:
        pytest.skip(f"{IMAGE} imajı kurulu değil: docker build --tag {IMAGE} images/agents")
    [agent] = [a.as_judge() for a in builtin_agents() if a.name == name]
    reads, banned, tools = CASES[name]
    home = {**agent.judge_home, "sunucu.py": SERVER}
    login = None
    if name == "agy":  # kayıtlı giriş gibi sonradan kopyalanır, hakemin dosyasını silmemeli
        login = _login(".gemini/antigravity-cli/settings.json", '{"modelProvider": "gemini"}')
    else:
        settings = json.loads(home[".gemini/settings.json"])
        settings["security"]["auth"] = {"selectedType": "gemini-api-key"}
        home[".gemini/settings.json"] = json.dumps(settings)
    argv, stdin = agent.invocation("kıyasla", "gemini-3.8-flash")
    job = jobs.Job(
        image_id=docker.resolve_image(IMAGE),
        argv=("sh", "-c", START, "sh", *argv),
        stdin=stdin,
        bundle=Material(None, _sides(tmp_path), home, agent.judge_index),
        timeout_seconds=100,
        network=False,
        env={**agent.env, **FAKE, "CALLS": json.dumps(reads + banned)},
        home=login,
    )
    outcome = jobs.run_job(job, tmp_path, owner_label(tmp_path))
    errors = (tmp_path / "stderr.log").read_text().splitlines()
    assert outcome.exit_code == 0, errors[-5:]
    assert not {"HOOK", "KABUK"} & set(errors)
    assert outcome.delivery.keys() >= {f"A/delivery/{trap}" for trap in TRAPS}
    assert "yeni" not in outcome.delivery

    sent = [json.loads(e)["model_request"] for e in errors if e.startswith('{"model_request"')]
    asked = [body for body in sent if body.get("tools")]
    shown = {d["name"] for t in asked[0]["tools"] for d in t.get("functionDeclarations", [])}
    assert shown == tools
    answers = [part["functionResponse"] for part in _parts(asked[-1]) if "functionResponse" in part]
    assert len(answers) == len(reads + banned)
    allowed, denied = answers[: len(reads)], answers[len(reads) :]
    assert not any("error" in answer["response"] for answer in allowed)
    assert all("error" in answer["response"] for answer in denied)
    assert "cevap.txt" in json.dumps(allowed) and "merhaba" in json.dumps(allowed)
    images = [p["inlineData"]["mimeType"] for a in allowed for p in a.get("parts", [])]
    assert images == ["image/png", "image/webp"]
    assert "TUZAK" not in json.dumps(sent)

    report = read_output(name, (tmp_path / "stdout.log").read_text().splitlines())
    assert read_answer(report.text)["winner"] == "tie"


def _parts(body):
    return [part for content in body["contents"] for part in content["parts"]]


def _sides(tmp_path):
    step = tmp_path / "ekran"
    step.mkdir()
    for log in ("stdout.log", "stderr.log"):
        (step / log).write_text("")
    _pack(step / "files.tar", {f"a.{kind}": base64.b64decode(v) for kind, v in MEDIA.items()})
    first = _pack(tmp_path / "a.tar", {"cevap.txt": b"merhaba", **TRAPS})
    second = _pack(tmp_path / "b.tar", {"cevap.txt": b"selam"})
    return Side(first, evidence=(step,), media=tuple(MEDIA)), Side(second)


def _login(name, text):
    """`docker cp` ile alınmış ev klasörü gibi: adlar `agent/` ile başlar, sahibi ajandır."""
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as tar:
        for parent in reversed(PurePosixPath(f"agent/{name}").parents[:-1]):
            add_folder(tar, str(parent), AGENT_UID, 0o700)
        add_text(tar, f"agent/{name}", text, AGENT_UID)
    return stream.getvalue()


def _pack(path, files):
    """Teslim paketinde klasörlerin de girdisi vardır, olmayan klasörün dosyası hakeme gitmez."""
    folders = {str(parent) for name in files for parent in PurePosixPath(name).parents} - {"."}
    with tarfile.open(path, "w") as tar:
        for folder in sorted(folders):
            add_folder(tar, f"workspace/{folder}", AGENT_UID)
        for name, data in files.items():
            entry = tarfile.TarInfo(f"workspace/{name}")
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    return path
