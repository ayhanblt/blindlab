"""Görevlerin formdaki hali: istem, başlangıç dosyaları, Jev maddeleri ve basit gizli testler.

Formdan gelen görev: {"checklist": [{"origin", "id", "question"}],
"tests": {"items": [{"id", "command"}], "replace": bool}}. `origin`, maddenin dosyadaki eski
sırasıdır, yeni maddede None.

Basit test tek satırlık bir kabuk komutudur. Elle yazılmış testler formda düzenlenmez: `replace`
gelmedikçe dokunulmaz, gelince silinmez, yanına yedek olarak taşınır.
"""

from __future__ import annotations

import shutil
import tomllib
from dataclasses import dataclass, field
from itertools import count
from pathlib import Path

from blindlab.core.checklist import CHECKLIST, load_checklist
from blindlab.core.fields import identifier
from blindlab.core.hidden_tests import TESTS, TESTS_FILE
from blindlab.core.storage import replace_text
from blindlab.core.task_files import PROMPT, SOLUTION, START, list_files, task_folder
from blindlab.errors import EvalError
from blindlab.studio.toml_edit import revise_list

_SHELL = ["sh", "-c"]
_FILES_SHOWN = 20


@dataclass
class Changes:
    texts: dict[Path, str | None] = field(default_factory=dict)  # None: dosya silinecek
    replaced: list[Path] = field(default_factory=list)  # yedeğe taşınacak test klasörleri

    def write(self) -> None:
        for path, text in self.texts.items():
            if text is None:
                continue
            if path.name == TESTS_FILE and self._needs_folder(path.parent):
                self._place_tests(path.parent, text)
            else:
                replace_text(path, text)

    def remove(self) -> None:
        for path, text in self.texts.items():
            if text is None:
                path.unlink()
                if path.name == TESTS_FILE:
                    (path.parent / ".DS_Store").unlink(missing_ok=True)
                    path.parent.rmdir()

    def _needs_folder(self, tests: Path) -> bool:
        return tests in self.replaced or not tests.exists()

    def _place_tests(self, folder: Path, text: str) -> None:
        """Klasör tek adımda yerine geçer, içi boş test klasörü deneyi bozardı."""
        partial = folder.with_name(f".{TESTS}.partial")
        shutil.rmtree(partial, ignore_errors=True)
        partial.mkdir()
        replace_text(partial / TESTS_FILE, text)
        if folder in self.replaced:
            folder.rename(_free_backup(folder))
        partial.rename(folder)


def read_tasks(root: Path) -> list[dict]:
    base = root / "tasks"
    folders = sorted(path for path in base.iterdir() if path.is_dir()) if base.is_dir() else []
    return [read_task(folder) for folder in folders if (folder / PROMPT).is_file()]


def read_task(folder: Path) -> dict:
    simple = _simple_tests(folder / TESTS)
    return {
        "id": folder.name,
        "prompt": (folder / PROMPT).read_text(encoding="utf-8"),
        **{place: list_files(folder, place) for place in (START, SOLUTION)},
        "tests": {
            "custom": simple is None,  # elle yazılmış, formda düzenlenmez
            "items": simple or [],
            "files": _names(folder / TESTS) if simple is None else [],
        },
        "checklist": _checklist(folder),
    }


def find_changes(root: Path, tasks: dict[str, dict]) -> Changes:
    """Formun dosyalardan farkı. Dosyaya dokunmaz."""
    changes = Changes()
    for task, wanted in tasks.items():
        folder = root / "tasks" / identifier(task, "Görevin adı")
        if not (folder / PROMPT).is_file():
            raise EvalError(f"Bu deneyde '{task}' görevi yok")
        known = len(changes.texts)
        try:
            _compare_checklist(changes, folder, wanted["checklist"])
            _compare_tests(changes, folder, **wanted["tests"])
        except (KeyError, TypeError, IndexError, AttributeError):
            raise EvalError("Form eksik veya bozuk geldi, sayfayı yenile") from None
        if len(changes.texts) > known:
            task_folder(root, task)  # bağlantı olan görev klasörüne yazılmaz
    return changes


def _compare_checklist(changes: Changes, folder: Path, wanted: list[dict]) -> None:
    path = folder / CHECKLIST
    known = load_checklist(folder, f"Görev '{folder.name}'")
    items = [{"id": raw["id"], "question": " ".join(raw["question"].split())} for raw in wanted]
    if items == [vars(item) for item in known]:
        return
    if not items:
        changes.texts[path] = None
        return
    text = path.read_text(encoding="utf-8") if known else ""
    origins = [raw.get("origin") for raw in wanted]
    changes.texts[path] = revise_list(text, "items", items, origins)


def _compare_tests(changes: Changes, folder: Path, items: list[dict], replace: bool) -> None:
    path = folder / TESTS / TESTS_FILE
    where = f"Görev '{folder.name}'"
    items = [{"id": raw["id"], "command": raw["command"].strip()} for raw in items]
    known = _simple_tests(folder / TESTS)
    if known is None and replace is not True:
        if items:
            raise EvalError(
                f"{where}: gizli testler elle yazılmış, onayın olmadan değiştirilmez."
                " Sayfayı yenileyip yeniden dene."
            )
        return
    if items == known:
        return
    if blank := next((item["id"] for item in items if not item["command"]), None):
        raise EvalError(f"{where}, test '{blank}': komut boş")
    if known is None:
        if not items:
            raise EvalError(f"{where}: elle yazılmış testlerin yerine en az bir test yaz")
        changes.replaced.append(path.parent)
    changes.texts[path] = _render_tests(items) if items else None


def _simple_tests(folder: Path) -> list[dict] | None:
    """Formda kayıpsız düzenlenebilen testler. None: elle yazılmış."""
    if folder.is_symlink():
        return None
    names = _names(folder)
    path = folder / TESTS_FILE
    if not names:
        return []
    if names != [TESTS_FILE] or path.is_symlink():
        return None
    try:
        text = path.read_text(encoding="utf-8")
        found = tomllib.loads(text)[TESTS]
        items = [{"id": test["id"], "command": test["check"][len(_SHELL)]} for test in found]
        return items if _render_tests(items) == text else None
    except (EvalError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None


def _render_tests(items: list[dict]) -> str:
    tests = [{"id": item["id"], "check": [*_SHELL, item["command"]]} for item in items]
    return revise_list("", TESTS, tests, [None] * len(tests))


def _names(folder: Path) -> list[str]:
    if not folder.is_dir():
        return []
    names = sorted(path.name for path in folder.iterdir() if path.name != ".DS_Store")
    left = len(names) - _FILES_SHOWN
    return [*names[:_FILES_SHOWN], f"ve {left} dosya daha"] if left > 0 else names


def _free_backup(folder: Path) -> Path:
    paths = (folder.with_name(f"{folder.name}-yedek-{number}") for number in count(1))
    return next(path for path in paths if not path.exists())


def _checklist(folder: Path) -> list[dict]:
    """Dosya bozuksa hatayı deneyin denetimi zaten söyler."""
    try:
        return [vars(item) for item in load_checklist(folder, folder.name)]
    except EvalError:
        return []
