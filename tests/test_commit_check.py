"""Commit mesajı kontrolü: yapay zeka kendini ortak yazar ekleyemez, insanlar ekleyebilir."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "commit-check.mjs"
AI = ("Co-Authored-By: Claude <noreply@anthropic.com>", "co-authored-by: Opus <x@Anthropic.com>")
HUMAN = "Co-Authored-By: Umit Koysu <umit.koysu@example.com>"

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="commit kontrolü Node ister")


@pytest.fixture
def commit(tmp_path):
    """Hook'lar kurulu boş bir depoda gerçek commit dener."""
    # Commit sırasında çalışırken dıştaki deponun GIT_* değişkenleri buraya karışmasın.
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    def run(*command):
        return subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, text=True)

    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts")
    run("git", "init", "--quiet")
    assert run("node", "scripts/commit-check.mjs", "--install").returncode == 0
    assert (tmp_path / ".git/hooks/pre-commit").is_file()
    (tmp_path / ".git/hooks/pre-commit").unlink()  # şifre taraması bu testin konusu değil
    author = ("-c", "user.name=ayhanblt", "-c", "user.email=a@example.com")
    return lambda message: run("git", *author, "commit", "--allow-empty", "-m", message)


def test_ai_cannot_add_itself_as_co_author(commit):
    for line in AI:
        refused = commit(f"Fix the report\n\n{HUMAN}\n{line}")
        assert refused.returncode != 0 and line in refused.stderr and HUMAN not in refused.stderr


def test_people_and_ordinary_messages_pass(commit):
    for message in (f"Fix the report\n\n{HUMAN}", "Read the Claude Code limit, see Anthropic docs"):
        assert commit(message).returncode == 0
