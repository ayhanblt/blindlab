"""Deney klasörünü okur ve denetler. Yazım hatası sessizce geçmez, deney başlamadan söylenir."""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from blindlab.agents.definition import DEFAULT_JUDGE, Agent, find_agent, read_env
from blindlab.core.checklist import CHECKLIST, Item, Jev, load_checklist, read_checklist, read_jev
from blindlab.core.descriptions import DEFINITION
from blindlab.core.fields import identifier, known, unique
from blindlab.core.hidden_tests import TESTS, TESTS_FILE, HiddenTests, load_tests, read_tests
from blindlab.errors import EvalError

RESULTS = "results"
DEFAULT_REPEATS = 1
DEFAULT_TIMEOUT_SECONDS = 900
_EXPERIMENT_KEYS = {"image", "repeats", "timeout_seconds", "arms", "judge", "jev"}
_ARM_KEYS = {
    *("id", "agent", "model", "files", "prompt_before", "prompt_after", "env"),
    "description",  # yalnızca rapor okur (`core/descriptions.py`), koşuya girmez
}
_JUDGE_KEYS = {"agent", "model", "image", "compare_failed"}
# Görev klasörlerindeki dosyaların henüz yazılmamış hali. Silinecekse None.
Unsaved = Mapping[Path, str | None]


@dataclass(frozen=True)
class Task:
    id: str
    prompt: str
    start: Path | None
    tests: HiddenTests | None = None
    checklist: tuple[Item, ...] = ()  # Jev'in evet/hayır soruları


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
class Judge:
    agent: Agent
    model: str | None
    image: str
    compare_failed: bool = False  # testi geçemeyen teslimler de kıyaslanır


@dataclass(frozen=True)
class Experiment:
    root: Path
    image: str
    repeats: int
    timeout_seconds: int
    arms: tuple[Arm, ...]
    tasks: tuple[Task, ...]
    judge: Judge | None = None  # kapalıysa veya tek kol varsa None
    jev: Jev | None = None  # yazılmadıysa kapalı
    records: str = RESULTS  # kayıtların deney klasöründeki yeri

    @property
    def results(self) -> Path:
        return self.root / self.records


def load_experiment(root: Path) -> Experiment:
    root = root.resolve()
    return build_experiment(root, read_definition(root)[1])


def read_definition(root: Path) -> tuple[str, dict]:
    """experiment.toml dosyasının metni ve içeriği."""
    try:
        text = (root / DEFINITION).read_text(encoding="utf-8")
        return text, tomllib.loads(text)
    except FileNotFoundError:
        raise EvalError(f"Deney klasöründe experiment.toml yok: {root}") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise EvalError(f"experiment.toml okunamadı: {exc}") from None


def build_experiment(root: Path, data: dict, unsaved: Unsaved | None = None) -> Experiment:
    """`data`, dosyaya henüz yazılmamış bir tanım da olabilir."""
    known(data, _EXPERIMENT_KEYS, "experiment.toml")

    image = _text(data, "image", "experiment.toml", required=True)
    if image.startswith("-"):
        raise EvalError("experiment.toml: 'image' geçerli bir Docker imajı adı olmalı")
    raw_arms = data.get("arms")
    if not isinstance(raw_arms, list) or not raw_arms:
        raise EvalError("experiment.toml: en az bir [[arms]] gerekli")
    arms = tuple(_arm(raw, root) for raw in raw_arms)
    unique([arm.id for arm in arms], "kol")
    tasks, jev = _tasks(root, unsaved or {}), read_jev(data.get("jev"))
    if jev and not any(task.checklist for task in tasks):
        raise EvalError(f"[jev] açık ama hiçbir görevde tasks/<görev>/{CHECKLIST} yok")
    return Experiment(
        root=root,
        image=image,
        repeats=_positive(data, "repeats", DEFAULT_REPEATS),
        timeout_seconds=_positive(data, "timeout_seconds", DEFAULT_TIMEOUT_SECONDS),
        arms=arms,
        tasks=tasks,
        judge=_judge(data.get("judge", {}), root, image) if len(arms) > 1 else None,
        jev=jev,
    )


def _arm(raw: object, root: Path) -> Arm:
    if not isinstance(raw, dict):
        raise EvalError("experiment.toml: 'arms' [[arms]] bölümlerinden oluşmalı")
    arm_id = identifier(raw.get("id"), "Kol kimliği")
    where = f"Kol '{arm_id}'"
    known(raw, _ARM_KEYS, where)
    _text(raw, "description", where)
    agent, model = _agent(raw, root, where)
    files = _text(raw, "files", where)
    return Arm(
        id=arm_id,
        agent=agent,
        model=model,
        files=_folder(root, files, where) if files else None,
        prompt_before=_text(raw, "prompt_before", where),
        prompt_after=_text(raw, "prompt_after", where),
        env=agent.env | read_env(raw, "env", where),
    )


def _agent(raw: dict, root: Path, where: str) -> tuple[Agent, str | None]:
    if not raw.get("agent"):
        raise EvalError(f"{where}: ajan seçilmemiş")
    agent = find_agent(root / "agents", identifier(raw.get("agent"), f"{where} ajanı"))
    model = _text(raw, "model", where) or None
    if agent.needs_model and not model:
        raise EvalError(f"{where}: '{agent.name}' ajanı 'model' istiyor")
    if model and not agent.needs_model:
        raise EvalError(f"{where}: '{agent.name}' ajanının komutunda {{model}} yok, seçim etkisiz")
    return agent, model


def _judge(raw: object, root: Path, image: str) -> Judge | None:
    """Yazılmamışsa varsayılan hakem çalışır, `judge = false` kapatır."""
    if raw is False:
        return None
    if not isinstance(raw, dict):
        raise EvalError("experiment.toml: 'judge' [judge] bölümü veya false olmalı")
    known(raw, _JUDGE_KEYS, "[judge]")
    raw = with_default_judge(raw)
    agent, model = _agent(raw, root, "[judge]")
    compare_failed = raw.get("compare_failed", False)
    if not isinstance(compare_failed, bool):
        raise EvalError("[judge]: 'compare_failed' true veya false olmalı")
    image = _text(raw, "image", "[judge]") or image
    if image.startswith("-"):
        raise EvalError("[judge]: 'image' geçerli bir Docker imajı adı olmalı")
    return Judge(agent.as_judge(), model, image, compare_failed)


def with_default_judge(raw: dict) -> dict:
    """[judge] bölümünde yazılmayan ajan ve model."""
    name, model = DEFAULT_JUDGE
    raw = {"agent": name} | raw
    return {"model": model} | raw if raw["agent"] == name else raw


def _tasks(root: Path, unsaved: Unsaved) -> tuple[Task, ...]:
    base = root / "tasks"
    known = {path for path in base.iterdir() if path.is_dir()} if base.is_dir() else set()
    planned = {base / path.relative_to(base).parts[0] for path in unsaved}
    folders = sorted(known | planned)
    if not folders:
        raise EvalError(f"Deneyde görev yok: {base}")
    tasks = []
    for folder in folders:
        task_id = identifier(folder.name, "Görev klasörü adı")
        where = f"Görev '{task_id}'"
        prompt = _prompt(folder / "prompt.md", where, unsaved)
        start = folder / "start"
        if start.exists():
            start = _folder(root, f"tasks/{task_id}/start", where)
        elif not _planned(start, unsaved):
            start = None
        tests = _tests(root, folder, where, unsaved)
        checklist = _checklist(folder, where, unsaved)
        tasks.append(Task(task_id, prompt, start, tests, checklist))
    return tuple(tasks)


def _prompt(path: Path, where: str, unsaved: Unsaved) -> str:
    try:
        prompt = unsaved.get(path) or path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise EvalError(f"{where}: prompt.md yok") from None
    if not prompt.strip():
        raise EvalError(f"{where}: prompt.md boş")
    return prompt


def _planned(folder: Path, unsaved: Unsaved) -> bool:
    return any(path.is_relative_to(folder) for path in unsaved)


def _tests(root: Path, task: Path, where: str, unsaved: Unsaved) -> HiddenTests | None:
    folder = task / TESTS
    if (path := folder / TESTS_FILE) in unsaved:
        text = unsaved[path]
        return None if text is None else read_tests(folder, text, where)
    if not folder.exists():  # tests.toml taslakta da yoksa bunu load_tests söyler
        return load_tests(folder, where) if _planned(folder, unsaved) else None
    return load_tests(_folder(root, f"tasks/{task.name}/{TESTS}", where), where)


def _checklist(task: Path, where: str, unsaved: Unsaved) -> tuple[Item, ...]:
    if (path := task / CHECKLIST) in unsaved:
        text = unsaved[path]
        return () if text is None else read_checklist(text, where)
    return load_checklist(task, where)


def _folder(root: Path, relative: str, where: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or path == root:
        raise EvalError(f"{where}: '{relative}' deney klasörünün dışına çıkıyor")
    if not path.is_dir():
        raise EvalError(f"{where}: klasör bulunamadı: {relative}")
    return path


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
