"""Studio'daki "AI ile Hazırla" sohbeti: soruyu hazırlar, yerel CLI'a sorar, taslağı okur.

CLI her soruda sıfırdan başlar, konuşma ve deneyin kayıtlı hali sorunun içinde gider. Diske hiçbir
şey yazılmaz. Önerilen dosyaları `proposals` denetler ve yazar.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from blindlab.agents.definition import available_agents, builtin_agents
from blindlab.agents.outputs import Problem, read_output
from blindlab.core.access import SECRET_LENGTH, is_secret_name
from blindlab.core.checklist import CHECKLIST
from blindlab.core.experiment import DEFAULT_TIMEOUT_SECONDS, DEFINITION
from blindlab.core.hidden_tests import TESTS
from blindlab.core.hiding import hide
from blindlab.core.proposals import File, definition_digest
from blindlab.core.task_files import PROMPT, START, list_files
from blindlab.errors import EvalError
from blindlab.runner import assistant as runner

_GUIDE = Path(__file__).with_name("assistant_guide.md")
_FILE_LIMIT = 60_000  # karakter. Uzun dosya kesilmez, hiç verilmez ki yarım hali geri yazılmasın
_TOTAL_LIMIT = 400_000
_REASON_LENGTH = 600
_NAMES_SHOWN = 200
_FENCE = re.compile(r"\A```(?:json)?\s*\n(.*)\n```\Z", re.S)


@dataclass(frozen=True)
class Message:
    role: str  # "user" veya "assistant"
    text: str
    files: tuple[str, ...] = ()  # yanıtta önerilen dosyaların yolları


@dataclass(frozen=True)
class Answer:
    reply: str
    files: tuple[File, ...]
    base: str  # soru sorulduğu andaki deney tanımının özeti


def ask(
    root: Path,
    program: str,
    messages: Collection[Message],
    waiting: Collection[File],
    models: Collection[str],
) -> Answer:
    """`waiting`, önerilmiş ama henüz uygulanmamış dosyalar. `messages` yeni soruyla biter."""
    agent = next((a for a in builtin_agents() if a.name == program and a.assistant), None)
    if agent is None:
        raise EvalError(f"Sohbet bu CLI ile yapılamaz: {program}")
    base = definition_digest(root)
    question = _question(root, messages, waiting, models)
    secrets = [
        value.encode()
        for name, value in os.environ.items()
        if is_secret_name(name) and len(value) >= SECRET_LENGTH
    ]
    reply = runner.ask(
        agent.assistant_command(), question, os.environ, secrets, DEFAULT_TIMEOUT_SECONDS
    )
    report = read_output(agent.output, reply.output.splitlines(), reply.errors)
    if problem := report.problem or report.waiting:
        hint = (
            f"\nTerminalde `{program}` komutunu açıp giriş yap." if problem is Problem.LOGIN else ""
        )
        raise EvalError(f"{program}: {problem.value}. {report.detail}{hint}")
    if reply.exit_code or not report.text:
        reason = (report.detail or reply.errors.strip() or report.text)[-_REASON_LENGTH:]
        raise EvalError(f"{program} yanıt vermeden kapandı (kod {reply.exit_code}).\n{reason}")
    return Answer(*read_answer(report.text), base)


def read_answer(text: str) -> tuple[str, tuple[File, ...]]:
    """Biçimi tutmayan yanıttan hiçbir dosya alınmaz."""
    text = text.strip()
    if fenced := _FENCE.match(text):
        text = fenced[1]
    try:
        data = json.loads(text)
        reply, files = data["reply"], tuple(File(f["path"], f["content"]) for f in data["files"])
        values = [reply, *(value for file in files for value in (file.path, file.content))]
        if not all(isinstance(value, str) for value in values):
            raise TypeError
    except (ValueError, KeyError, TypeError, RecursionError):
        raise EvalError(
            "Yanıt beklenen biçimde gelmedi, hiçbir dosya alınmadı. Yeniden göndermeyi dene."
        ) from None
    return reply, files


def _question(
    root: Path, messages: Collection[Message], waiting: Collection[File], models: Collection[str]
) -> str:
    *earlier, last = messages
    agents = {agent.name: agent.needs_model for agent in available_agents(root / "agents")}
    known = {"ajanlar (model ister mi)": agents, "fiyatı bilinen modeller": list(models)}
    talk = [{"kim": message.role, "mesaj": message.text} for message in earlier]
    proposed = {file.path: file.content for file in waiting}
    parts = (
        _GUIDE.read_text(encoding="utf-8"),
        "# Bu bilgisayardaki seçenekler\n" + _json(known),
        "# Deneyin diskteki hali\n" + _json(describe(root)),
        "# Önerdiğin ama kullanıcının henüz uygulamadığı dosyalar\n" + _json(proposed),
        "# Önceki konuşma\n" + _json(talk),
        "# Kullanıcının yeni mesajı\n" + last.text,
    )
    return "\n\n".join(parts) + "\n"


def describe(root: Path) -> dict:
    """Sağlayıcıya giden dosyalar. Başlangıç dosyalarının ve altın çözümün içeriği gitmez."""
    files: dict[str, str] = {}
    left = [root / DEFINITION]
    start = []
    base = root / "tasks"
    folders = sorted(base.iterdir()) if base.is_dir() and not base.is_symlink() else []
    for folder in folders:
        if folder.is_symlink() or not folder.is_dir():
            continue
        left += [folder / PROMPT, folder / CHECKLIST]
        if not (folder / TESTS).is_symlink():
            left += [folder / TESTS / file["name"] for file in list_files(folder, TESTS)]
        if not (folder / START).is_symlink():
            names = [file["name"] for file in list_files(folder, START)]
            start += [f"tasks/{folder.name}/{START}/{name}" for name in names]
    room = _TOTAL_LIMIT
    for path in left:
        if path.is_symlink() or not path.is_file():
            continue
        name = path.relative_to(root).as_posix()
        text = _content(path, min(room, _FILE_LIMIT))
        files[name] = "(içeriği verilmedi, üstüne yazma)" if text is None else text
        room -= len(text or "")
    if len(start) > _NAMES_SHOWN:
        start[_NAMES_SHOWN:] = [f"ve {len(start) - _NAMES_SHOWN} dosya daha"]
    return {"dosyalar": files, "içeriği verilmeyen başlangıç dosyaları": start}


def _content(path: Path, limit: int) -> str | None:
    if path.stat().st_size > limit * 4:  # bir karakter en çok 4 bayttır
        return None
    try:
        text = path.read_bytes().decode()
        text = hide(text)[0] if path.name == DEFINITION else text
    except (UnicodeDecodeError, EvalError):
        return None
    return text if len(text) <= limit else None


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=1)
