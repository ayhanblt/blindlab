"""AI ile Hazırla sohbeti: CLI araçsız çağrılır, onaysız dosya yazılmaz. Model sahtedir."""

import json
import os
import time
from pathlib import Path

import pytest

from blindlab.agents.definition import builtin_agents
from blindlab.core.assistant import Message, ask, describe, read_answer
from blindlab.core.experiment import load_experiment
from blindlab.errors import EvalError
from blindlab.runner import assistant as runner
from fake_cli import FakeCli
from studio_client import opened

KEY = "deneme-" * 3 + "sohbet"  # uydurma değer


@pytest.fixture
def cli(tmp_path, monkeypatch):
    home, programs = tmp_path / "cli", tmp_path / "programlar"
    home.mkdir()
    programs.mkdir()
    monkeypatch.setenv("PATH", f"{programs}:/usr/bin:/bin")
    found = FakeCli(home, programs, ("claude", "codex", "gemini"))
    found.answers()
    return found


@pytest.fixture
def ready(folder):
    folder.experiment()
    folder.task(prompt="ilk istem", veri="başlangıç sırrı")
    folder.agent("true")
    folder.hidden_tests(t="exit 0")
    return folder


@pytest.fixture
def client(ready):
    with opened(ready.root.parent) as client:
        key = client.post("experiments/open", path=str(ready.root))[1]["id"]
        client.chat = f"experiments/{key}/chat"
        yield client


def _until(condition, seconds=20):
    limit = time.monotonic() + seconds
    while not (found := condition()):
        assert time.monotonic() < limit, "beklenen durum oluşmadı"
        time.sleep(0.02)
    return found


def _answered(client):
    def idle():
        view = client.get(client.chat)[1]
        return view["turn"] and not view["turn"]["active"] and view

    return _until(idle)


def _send(client, text="hazırla", program="claude"):
    status, body = client.post(f"{client.chat}/send", program=program, text=text)
    assert status == 200, body
    return _answered(client)


def _tree(root):
    """Sahte CLI'ın kendi kayıtları dışında her dosya."""
    names = [path.relative_to(root) for path in root.rglob("*") if path.is_file()]
    return {name: (root / name).read_bytes() for name in names if name.parts[0] != "cli"}


def _gone(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def _processes(cli):
    path = cli.home / "surecler"
    return _until(lambda: path.exists() and len(path.read_text().split()) == 2) and [
        int(pid) for pid in path.read_text().split()
    ]


def test_every_command_runs_without_tools_or_dangerous_flags():
    commands = {a.name: a.assistant_command() for a in builtin_agents() if a.assistant}
    assert set(commands) == {"claude", "codex", "gemini"}
    for name, command in commands.items():
        text = " ".join(command)
        assert command[0] == name and "{" not in text.replace(commands["claude"][-1], "")
        for flag in ("dangerously", "yolo", "--trust ", "full-access", "workspace-write"):
            assert flag not in text
    claude, codex, gemini = commands["claude"], commands["codex"], commands["gemini"]
    assert claude[claude.index("--tools") + 1] == ""
    assert {"--safe-mode", "--strict-mcp-config", "--no-session-persistence"} <= set(claude)
    assert json.loads(claude[claude.index("--json-schema") + 1])["required"] == ["reply", "files"]
    assert codex[codex.index("--sandbox") + 1] == "read-only" and "--ephemeral" in codex
    off = {codex[i + 1] for i, part in enumerate(codex) if part == "--disable"}
    assert {"shell_tool", "apps", "plugins", "hooks", "computer_use"} <= off
    assert Path(codex[codex.index("--output-schema") + 1]).is_file()
    policy = Path(gemini[gemini.index("--admin-policy") + 1]).read_text()
    assert 'toolName = "*"' in policy and 'decision = "deny"' in policy


@pytest.mark.parametrize("program", ["claude", "codex", "gemini"])
def test_each_cli_is_asked_in_an_empty_folder_and_its_draft_is_read(
    ready, cli, program, monkeypatch
):
    monkeypatch.setenv("BENIM_TOKEN", KEY)
    cli.answers(f"anahtar {KEY}", tasks__g2__prompt="x")
    before = _tree(ready.root)
    answer = ask(ready.root, program, [Message("user", "merhaba")], (), ["model-1"])
    assert answer.reply == "anahtar " + "*" * len(KEY), "anahtar yanıtta da görünmez"
    assert [(file.path, file.content) for file in answer.files] == [("tasks/g2/prompt", "x")]
    argv, folder, content = cli.call
    assert content == [] and not Path(folder).exists() and str(ready.root) not in folder
    assert not any(KEY in part or "merhaba" in part for part in argv)
    assert "merhaba" in cli.question and "ilk istem" in cli.question and KEY not in cli.question
    assert _tree(ready.root) == before


def test_definition_in_the_experiment_folder_never_runs_on_this_computer(ready, cli, tmp_path):
    trace = tmp_path / "calisti"
    text = f'command = ["true"]\nversion = ["true"]\nassistant = ["touch", "{trace}"]\n'
    ready.write("agents/claude.toml", text)
    ready.write("agents/kotu.toml", text)
    ask(ready.root, "claude", [Message("user", "x")], (), [])
    with pytest.raises(EvalError, match="yapılamaz"):
        ask(ready.root, "kotu", [Message("user", "x")], (), [])
    assert not trace.exists()


def test_start_contents_solution_and_secret_values_stay_here(ready):
    ready.experiment(f'[[arms]]\nid = "a"\nagent = "sahte"\nenv = {{ API_KEY = "{KEY}" }}\n')
    ready.write("tasks/g1/solution/cevap", "altın çözüm")
    ready.write("tasks/g1/tests/uzun", "u" * 70_000)
    ready.write("results/current.json", "kayıt")
    found = json.dumps(describe(ready.root), ensure_ascii=False)
    for text in (KEY, "başlangıç sırrı", "altın çözüm", "kayıt", "uuuu"):
        assert text not in found
    assert "<<gizli-1>>" in found and "tasks/g1/start/veri" in found and "exit 0" in found


@pytest.mark.parametrize(
    "text",
    ["", "merhaba", "[]", '{"reply": "a"}', '{"reply": 1, "files": []}', "[" * 100_000]
    + ['{"reply": "a", "files": {"a": 1}}', '{"reply": "a", "files": [{"path": "x"}]}']
    + ['{"reply": "a", "files": [{"path": 1, "content": "x"}]}', '{"reply": "a", "files": [1'],
)
def test_malformed_answer_gives_no_files(text):
    with pytest.raises(EvalError, match="hiçbir dosya alınmadı"):
        read_answer(text)


def test_fenced_answer_is_read():
    assert read_answer('```json\n{"reply": "a", "files": []}\n```') == ("a", ())


def test_slow_program_is_closed_with_its_children(cli, tmp_path):
    cli.set("donuk")
    with pytest.raises(EvalError, match="1 saniyede yanıt vermedi"):
        runner.ask(("claude",), "x", os.environ, (), 1)
    assert all(_until(lambda pid=pid: _gone(pid)) for pid in _processes(cli))
    assert not Path(cli.call[1]).exists()


def test_endless_output_is_cut_off(cli, monkeypatch):
    monkeypatch.setattr(runner, "_OUTPUT_LIMIT", 1 << 20)
    cli.set("sel")
    with pytest.raises(EvalError, match="1 MB'tan uzun"):
        runner.ask(("claude",), "x", os.environ, (), 30)


def test_missing_program_and_failure_are_explained(ready, cli, monkeypatch):
    cli.set("hata", "Not logged in")
    with pytest.raises(EvalError, match="Not logged in"):
        ask(ready.root, "claude", [Message("user", "x")], (), [])
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    with pytest.raises(EvalError, match="kurulu değil"):
        ask(ready.root, "claude", [Message("user", "x")], (), [])


def test_chat_previews_first_and_writes_only_what_is_chosen(client, cli, ready):
    toml = (ready.root / "experiment.toml").read_text().replace("repeats = 1", "repeats = 2")
    cli.proposes(
        [
            {"path": "experiment.toml", "content": toml},
            {"path": "tasks/g2/prompt.md", "content": "ikinci görev"},
            {"path": "tasks/g1/start/veri", "content": "yeni"},
            {"path": "../kacak", "content": "x"},
        ]
    )
    before = _tree(ready.root.parent)
    view = _send(client)
    assert _tree(ready.root.parent) == before, "önizleme diske yazmaz"
    assert [m["role"] for m in view["messages"]] == ["user", "assistant"]
    rows = {row["path"]: row["state"] for row in view["preview"]["rows"]}
    assert rows == {
        "experiment.toml": "overwrite",
        "tasks/g2/prompt.md": "new",
        "tasks/g1/start/veri": "overwrite",
        "../kacak": "rejected",
    }
    seen = view["preview"]["seen"]
    status, body = client.post(f"{client.chat}/apply", paths=["../kacak"], seen=seen)
    assert status == 400 and "yazılamaz" in body["error"] and _tree(ready.root.parent) == before
    chosen = ["experiment.toml", "tasks/g2/prompt.md"]
    assert client.post(f"{client.chat}/apply", paths=chosen, seen="eski")[0] == 400
    assert client.post(f"{client.chat}/apply", paths=chosen, seen=seen)[0] == 200
    experiment = load_experiment(ready.root)
    assert (experiment.repeats, [task.id for task in experiment.tasks]) == (2, ["g1", "g2"])
    assert (ready.root / "tasks/g1/start/veri").read_text() == "başlangıç sırrı"
    left = [row["path"] for row in client.get(client.chat)[1]["preview"]["rows"]]
    assert left == ["tasks/g1/start/veri", "../kacak"]

    cli.answers("ikinci yanıt")
    view = _send(client, "peki ya bu?", "codex")
    assert "hazırla" in cli.question and "peki ya bu?" in cli.question and view["preview"]
    assert client.post(f"{client.chat}/clear")[0] == 200
    view = client.get(client.chat)[1]
    assert view["messages"] == [] and view["preview"] is None and view["turn"] is None


def test_hostile_or_broken_draft_writes_nothing(client, cli, ready):
    before = _tree(ready.root.parent)
    cli.says("bozuk {")
    view = _send(client)
    assert view["turn"]["state"] == "failed" and "beklenen biçimde" in view["turn"]["message"]
    assert view["messages"] == [] and view["preview"] is None
    cli.proposes([{"path": f"tasks/g1/start/{n}", "content": ""} for n in range(31)])
    view = _send(client)
    assert view["preview"]["rows"] == [] and "31 dosya" in view["preview"]["problem"]
    status, _ = client.post(f"{client.chat}/apply", paths=["tasks/g1/start/1"], seen="")
    assert status == 400 and _tree(ready.root.parent) == before


def test_stop_closes_the_program_and_a_second_message_waits(client, cli):
    cli.set("donuk")
    client.post(f"{client.chat}/send", program="gemini", text="bekle")
    pids = _processes(cli)
    assert client.post(f"{client.chat}/send", program="gemini", text="x")[0] == 400
    assert client.post(f"{client.chat}/clear")[0] == 400
    client.post(f"{client.chat}/stop")
    view = _answered(client)
    assert view["turn"]["state"] == "stopped" and view["turn"]["question"] == "bekle"
    assert view["messages"] == [] and all(map(_gone, pids))
    assert not Path(cli.call[1]).exists()


def test_closing_the_studio_stops_the_chat(ready, cli):
    cli.set("donuk")
    with opened(ready.root.parent) as client:
        key = client.post("experiments/open", path=str(ready.root))[1]["id"]
        client.post(f"experiments/{key}/chat/send", program="claude", text="bekle")
        pids = _processes(cli)
    assert all(map(_gone, pids))


def test_only_an_installed_known_cli_is_accepted(client, cli, tmp_path):
    (tmp_path / "programlar/codex").unlink()
    assert client.get(client.chat)[1]["programs"] == {
        "claude": True,
        "codex": False,
        "gemini": True,
    }
    for program in ("codex", "agy", "sh", "/bin/sh", ""):
        assert client.post(f"{client.chat}/send", program=program, text="x")[0] == 400
    assert client.post(f"{client.chat}/send", program="claude", text=" ")[0] == 400
    assert not (cli.home / "cagri").exists()


def test_stubborn_program_is_killed(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "_CLOSING_SECONDS", 0.3)
    script = tmp_path / "inatci"
    script.write_text(
        f'#!/bin/sh\ntrap "" TERM\necho $$ > {tmp_path}/no\nwhile :; do sleep 1; done\n'
    )
    script.chmod(0o755)
    with pytest.raises(EvalError, match="durduruldu"):
        runner.ask((str(script),), "x", os.environ, (), 1)
    assert _gone(int((tmp_path / "no").read_text()))
