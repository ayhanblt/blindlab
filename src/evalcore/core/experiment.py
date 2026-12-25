"""Deney klasörünü okur ve denetler. Yazım hatası sessizce geçmez, deney başlamadan söylenir."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from evalcore.agents.definition import Agent, load_agent
from evalcore.errors import EvalError

DEFAULT_TIMEOUT_SECONDS = 900
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
_ENV = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_EXPERIMENT_KEYS = {"image", "repeats", "timeout_seconds", "arms"}
_ARM_KEYS = {"id", "agent", "model", "files", "prompt_before", "prompt_after", "env"}


@dataclass(frozen=True)
class Task:
    id: str
    prompt: str
    start: Path | None


@dataclass(frozen=True)
class Arm:
    id: str
    agent: Agent
    model: str | None = None
    files: Path | None = None
    prompt_before: str = ""
    prompt_after: str = ""
    env: dict[str, str] = field(default_factory=dict)

    def prompt_for(self, task: Task) -> str:
        parts = (self.prompt_before, task.prompt, self.prompt_after)
        return "\n\n".join(part.strip() for part in parts if part.strip()) + "\n"


@dataclass(frozen=True)
class Experiment:
    root: Path
    image: str
    repeats: int
    timeout_seconds: int
    arms: tuple[Arm, ...]
    tasks: tuple[Task, ...]

    @property
    def results(self) -> Path:
        return self.root / "results"


def load_experiment(root: Path) -> Experiment:
    root = root.resolve()
    path = root / "experiment.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise EvalError(f"Deney klasöründe experiment.toml yok: {root}") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise EvalError(f"experiment.toml okunamadı: {exc}") from None
    _known(data, _EXPERIMENT_KEYS, "experiment.toml")

    image = _text(data, "image", "experiment.toml", required=True)
    if image.startswith("-"):
        raise EvalError("experiment.toml: 'image' geçerli bir Docker imajı adı olmalı")
    raw_arms = data.get("arms")
    if not isinstance(raw_arms, list) or not raw_arms:
        raise EvalError("experiment.toml: en az bir [[arms]] gerekli")
    arms = tuple(_arm(raw, root) for raw in raw_arms)
    _unique([arm.id for arm in arms], "kol")
    return Experiment(
        root=root,
        image=image,
        repeats=_positive(data, "repeats", 1),
        timeout_seconds=_positive(data, "timeout_seconds", DEFAULT_TIMEOUT_SECONDS),
        arms=arms,
        tasks=_tasks(root),
    )


def _arm(raw: object, root: Path) -> Arm:
    if not isinstance(raw, dict):
        raise EvalError("experiment.toml: 'arms' [[arms]] bölümlerinden oluşmalı")
    arm_id = _identifier(raw.get("id"), "Kol kimliği")
    where = f"Kol '{arm_id}'"
    _known(raw, _ARM_KEYS, where)
    agent = load_agent(root / "agents" / f"{_identifier(raw.get('agent'), where + ' ajanı')}.toml")
    model = _text(raw, "model", where) or None
    if agent.needs_model and not model:
        raise EvalError(f"{where}: '{agent.name}' ajanı 'model' istiyor")
    if model and not agent.needs_model:
        raise EvalError(f"{where}: '{agent.name}' ajanının komutunda {{model}} yok, seçim etkisiz")
    env = raw.get("env", {})
    if not isinstance(env, dict) or not all(
        _ENV.fullmatch(key) and isinstance(value, str) for key, value in env.items()
    ):
        raise EvalError(f"{where}: 'env' ad = \"metin\" çiftlerinden oluşmalı")
    files = _text(raw, "files", where)
    return Arm(
        id=arm_id,
        agent=agent,
        model=model,
        files=_folder(root, files, where) if files else None,
        prompt_before=_text(raw, "prompt_before", where),
        prompt_after=_text(raw, "prompt_after", where),
        env=env,
    )


def _tasks(root: Path) -> tuple[Task, ...]:
    base = root / "tasks"
    folders = sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []
    if not folders:
        raise EvalError(f"Deneyde görev yok: {base}")
    tasks = []
    for folder in folders:
        task_id = _identifier(folder.name, "Görev klasörü adı")
        try:
            prompt = (folder / "prompt.md").read_text(encoding="utf-8")
        except FileNotFoundError:
            raise EvalError(f"Görev '{task_id}': prompt.md yok") from None
        if not prompt.strip():
            raise EvalError(f"Görev '{task_id}': prompt.md boş")
        start = folder / "start"
        where = f"Görev '{task_id}'"
        start = _folder(root, f"tasks/{task_id}/start", where) if start.exists() else None
        tasks.append(Task(task_id, prompt, start))
    return tuple(tasks)


def _folder(root: Path, relative: str, where: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or path == root:
        raise EvalError(f"{where}: '{relative}' deney klasörünün dışına çıkıyor")
    if not path.is_dir():
        raise EvalError(f"{where}: klasör bulunamadı: {relative}")
    return path


def _identifier(value: object, what: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise EvalError(f"{what} küçük harf, rakam, '-' ve '_' içerebilir: {value!r}")
    return value


def _known(data: dict, keys: set[str], where: str) -> None:
    if unknown := sorted(set(data) - keys):
        raise EvalError(f"{where}: bilinmeyen alan: {', '.join(unknown)}")


def _text(data: dict, key: str, where: str, *, required: bool = False) -> str:
    value = data.get(key, "")
    if not isinstance(value, str) or (required and not value):
        raise EvalError(f"{where}: '{key}' {'gerekli bir ' if required else ''}metin olmalı")
    return value


def _positive(data: dict, key: str, default: int) -> int:
    value = data.get(key, default)
    if type(value) is not int or value < 1:
        raise EvalError(f"experiment.toml: '{key}' 1 veya daha büyük bir tam sayı olmalı")
    return value


def _unique(ids: list[str], what: str) -> None:
    if repeated := sorted({i for i in ids if ids.count(i) > 1}):
        raise EvalError(f"Aynı {what} kimliği birden çok kez kullanılmış: {', '.join(repeated)}")
