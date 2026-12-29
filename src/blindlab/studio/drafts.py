"""Deney Kur ekranının formu. experiment.toml dosyasını ve görevleri okur, denetler ve yazar."""

from __future__ import annotations

import hashlib
from copy import deepcopy
from pathlib import Path

from blindlab.agents.definition import available_agents
from blindlab.core.access import is_secret_name
from blindlab.core.checklist import CHECKLIST, DEFAULT_JEV, JEV_SERVICES
from blindlab.core.experiment import (
    DEFAULT_REPEATS,
    DEFAULT_TIMEOUT_SECONDS,
    DEFINITION,
    Experiment,
    build_experiment,
    read_definition,
    with_default_judge,
)
from blindlab.core.hidden_tests import TESTS, TESTS_FILE
from blindlab.core.storage import replace_text
from blindlab.core.task_files import MAX_FILE_BYTES, PROMPT, create_task
from blindlab.errors import EvalError
from blindlab.report.prices import load_prices
from blindlab.studio.task_drafts import find_changes, read_task, read_tasks
from blindlab.studio.toml_edit import revise

_ARM_TEXTS = ("model", "files", "prompt_before", "prompt_after")


def read_draft(root: Path) -> dict:
    """Formun açılış hali. Dosyada hata varsa nedeni `problem` içindedir."""
    draft = {"path": str(root), "form": None, "problem": None}
    draft |= {"version": _version(root), "tasks": read_tasks(root)}
    draft["max_file_bytes"] = MAX_FILE_BYTES
    draft["jev_services"] = [{"name": name, **jev} for name, jev in JEV_SERVICES.items()]
    draft["agents"] = [
        {"name": agent.name, "needs_model": agent.needs_model}
        for agent in available_agents(root / "agents")
    ]
    try:
        data = read_definition(root)[1]
        draft["models"] = sorted(load_prices(root))
        draft["form"] = _form(data)
        build_experiment(root, data)
    except EvalError as exc:
        draft["problem"] = str(exc)
    return draft


def check_draft(
    root: Path, form: dict, prompts: dict[str, str], tasks: dict[str, dict] | None = None
) -> Experiment:
    """Kaydedilse geçerli olur muydu? Dosyaya dokunmaz.

    `tasks`, görevlerin formdaki Jev maddeleri ve gizli testleridir, biçimi `task_drafts.py` içinde.
    """
    unsaved = find_changes(root, tasks or {}).texts
    experiment = build_experiment(root, _compose(read_definition(root)[1], form)[0], unsaved)
    for task, prompt in prompts.items():
        if task not in {known.id for known in experiment.tasks}:
            raise EvalError(f"Bu deneyde '{task}' görevi yok")
        if not prompt.strip():
            raise EvalError(f"Görev '{task}': istem boş")
    return experiment


def save_draft(
    root: Path,
    version: str,
    form: dict,
    prompts: dict[str, str],
    tasks: dict[str, dict] | None = None,
) -> None:
    """`version`, formun açıldığı haldir. Dosya bu arada değiştiyse üstüne yazılmaz."""
    _require_same(root, version)
    check_draft(root, form, prompts, tasks)
    changes = find_changes(root, tasks or {})
    text, data = read_definition(root)
    revised = revise(text, *_compose(data, form))
    for task, prompt in prompts.items():
        path = _prompt(root, task)
        if _plain(path.read_text(encoding="utf-8")) != _plain(prompt):
            replace_text(path, prompt)
    # Sıra önemli, kayıt yarıda kalırsa deney bozulmasın: Jev açılırken listesi önce yazılır,
    # kapanırken en son silinir.
    changes.write()
    if revised != text:
        replace_text(root / DEFINITION, revised)
    changes.remove()


def add_task(root: Path, version: str, task: str, prompt: str) -> dict:
    """Yeni görevi hemen kurar. Formun kaydedilmemiş kısmı yeni `version` ile sürer."""
    _require_same(root, version)
    create_task(root, task, prompt)
    return {"version": _version(root), "task": read_task(root / "tasks" / task)}


def _require_same(root: Path, version: str) -> None:
    if version != _version(root):
        raise EvalError(
            "Deney dosyaları bu sayfa açıldıktan sonra değişmiş. Hiçbir şey kaydedilmedi."
            " Sayfayı yenileyip değişikliğini yeniden yap."
        )


def _form(data: dict) -> dict:
    judge = data.get("judge", {})
    chosen = with_default_judge(judge) if isinstance(judge, dict) else with_default_judge({})
    arms = data.get("arms", [])
    if not isinstance(arms, list) or not all(isinstance(arm, dict) for arm in arms):
        raise EvalError("experiment.toml: 'arms' [[arms]] bölümlerinden oluşmalı")
    if not all(isinstance(arm.get("env", {}), dict) for arm in arms):
        raise EvalError("experiment.toml: 'env' ad = \"metin\" çiftlerinden oluşmalı")
    return {
        "image": data.get("image", ""),
        "repeats": data.get("repeats", DEFAULT_REPEATS),
        "timeout_seconds": data.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS),
        "arms": [
            {
                "origin": index,
                "id": arm.get("id", ""),
                "agent": arm.get("agent", ""),
                **{key: arm.get(key, "") for key in _ARM_TEXTS},
                "env": [_variable(name, value) for name, value in arm.get("env", {}).items()],
            }
            for index, arm in enumerate(arms)
        ],
        "judge": {
            "enabled": judge is not False,
            "agent": chosen["agent"],
            "model": chosen.get("model", ""),
            "image": chosen.get("image", ""),
            "compare_failed": chosen.get("compare_failed", False),
        },
        "jev": {"enabled": "jev" in data} | DEFAULT_JEV | _table(data.get("jev")),
    }


def _table(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _variable(name: str, value: str) -> dict:
    """Anahtar olduğu adından anlaşılan değer tarayıcıya gönderilmez."""
    secret = is_secret_name(name)
    return {"name": name, "value": None if secret else value, "secret": secret}


def _compose(data: dict, form: dict) -> tuple[dict, list[int | None]]:
    """Formdan dosyanın istenen içeriği ve her kolun eski sırası. Formda olmayan alan korunur."""
    target = deepcopy(data)
    try:
        _put(target, "image", form["image"], "")
        _put(target, "repeats", form["repeats"], DEFAULT_REPEATS)
        _put(target, "timeout_seconds", form["timeout_seconds"], DEFAULT_TIMEOUT_SECONDS)
        origins = [arm.get("origin") for arm in form["arms"]]
        target["arms"] = [_arm(data["arms"], arm) for arm in form["arms"]]
        judge = _judge(data.get("judge", {}), form["judge"])
        jev = _jev(_table(data.get("jev")), form["jev"])
    except (KeyError, TypeError, IndexError, AttributeError):
        raise EvalError("Form eksik veya bozuk geldi, sayfayı yenile") from None
    if judge is not None:
        target["judge"] = judge
    target.pop("jev", None)
    if jev is not None:
        target["jev"] = jev
    return target, origins


def _arm(known: list[dict], arm: dict) -> dict:
    origin = arm.get("origin")
    old = deepcopy(known[origin]) if origin is not None else {}
    saved = old.get("env", {})
    old["id"], old["agent"] = arm["id"], arm["agent"]
    for key in _ARM_TEXTS:
        _put(old, key, arm[key], "")
    names = [variable["name"] for variable in arm["env"]]
    if len(set(names)) != len(names):
        raise EvalError(f"Kol '{arm['id']}': aynı ortam değişkeni iki kez yazılmış")
    env = {}
    for variable in arm["env"]:
        name, value = variable["name"], variable["value"]
        if value is None and name not in saved:
            raise EvalError(f"Kol '{arm['id']}': '{name}' değişkeninin değeri boş")
        env[name] = saved[name] if value is None else value
    _put(old, "env", env, {})
    return old


def _judge(old: object, form: dict) -> dict | bool | None:
    """None: dosyadaki hali zaten bu."""
    if not form["enabled"]:
        return None if old is False else False
    wanted = {"agent": form["agent"]}
    for key, default in (("model", ""), ("image", ""), ("compare_failed", False)):
        _put(wanted, key, form[key], default)
    same = isinstance(old, dict) and with_default_judge(old) == with_default_judge(wanted)
    return None if same else wanted


def _jev(old: dict, form: dict) -> dict | None:
    """None: kapalı. Varsayılan değer dosyada yazmıyorsa yazılmaz."""
    if not form["enabled"]:
        return None
    wanted = dict(old)
    for key, default in DEFAULT_JEV.items():
        if key in old or form[key] != default:
            wanted[key] = form[key]
    return wanted


def _put(data: dict, key: str, value: object, default: object) -> None:
    """Varsayılan değer dosyada yazmıyorsa yazılmaz."""
    if data.get(key, default) == value:
        return
    if value == default:
        data.pop(key, None)
    else:
        data[key] = value


def _prompt(root: Path, task: str) -> Path:
    return root / "tasks" / task / PROMPT


def _version(root: Path) -> str:
    digest = hashlib.sha256()
    names = (PROMPT, CHECKLIST, f"{TESTS}/{TESTS_FILE}")
    found = [path for name in names for path in sorted((root / "tasks").glob(f"*/{name}"))]
    for path in [root / DEFINITION, *found]:
        content = path.read_bytes() if path.is_file() else b""
        place = path.relative_to(root).as_posix()
        digest.update(f"{place}:{len(content)}:".encode() + content)
    return digest.hexdigest()


def _plain(text: str) -> str:
    """Tarayıcı satır sonlarını değiştirir, bu fark değişiklik sayılmaz."""
    return text.replace("\r\n", "\n")
