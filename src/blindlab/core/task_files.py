"""Görev klasörüne dosya koyar ve siler: yeni görev, başlangıç dosyaları (`start/`), altın çözüm
(`solution/`).

Yol denetimi yalnızca buradadır. Bağlantı (symlink) hiç izlenmez, var olan dosyanın üstüne yazılmaz.
Dosyalar yalnızca saklanır: çalıştırma izni verilmez, içeriği yorumlanmaz.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unicodedata
from pathlib import Path

from blindlab.core.fields import identifier
from blindlab.errors import EvalError

PROMPT = "prompt.md"
START = "start"
SOLUTION = "solution"  # yalnızca gizli testleri denemek içindir, hiçbir koşuya girmez
PLACES = (START, SOLUTION)
# Studio'dan eklenenler için. Daha büyüğü deney klasörüne elle konabilir.
MAX_FILE_BYTES = 10 * 1024**2
MAX_FILES = 1000
_MAX_NAME_BYTES = 255


def create_task(root: Path, task: str, prompt: str) -> None:
    """Yarıda kalırsa görev oluşmaz. Var olan klasöre dokunmaz."""
    identifier(task, "Görevin adı")
    if not prompt.strip():
        raise EvalError(f"Görev '{task}': istem boş")
    base = real_folder(root, "tasks")
    base.mkdir(exist_ok=True)
    target = base / task
    if os.path.lexists(target):
        raise EvalError(f"Bu adda bir görev klasörü zaten var: {task}")
    # tasks/ içinde olsaydı yarım klasör de görev sayılırdı.
    partial = Path(tempfile.mkdtemp(prefix=".gorev-", dir=root))
    try:
        partial.chmod(0o755)
        (partial / PROMPT).write_text(prompt, encoding="utf-8", newline="")
        partial.rename(target)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise


def task_folder(root: Path, task: str) -> Path:
    """Var olan görevin klasörü."""
    folder = real_folder(root, "tasks", identifier(task, "Görevin adı"))
    if not (folder / PROMPT).is_file():
        raise EvalError(f"Bu deneyde '{task}' görevi yok")
    return folder


def list_files(folder: Path, place: str) -> list[dict]:
    """`folder` görevin klasörüdür. Bağlantının boyutu None'dur, hedefi okunmaz."""
    top = folder / place
    found = []
    for base, folders, files in os.walk(top, followlinks=False):
        links = [name for name in folders if os.path.islink(os.path.join(base, name))]
        for name in sorted([*files, *links]):
            path = Path(base) / name
            if name != ".DS_Store":  # koşuya da girmez
                size = None if path.is_symlink() else path.stat().st_size
                found.append({"name": path.relative_to(top).as_posix(), "size": size})
    return sorted(found, key=lambda file: file["name"])


def add_file(root: Path, task: str, place: str, name: str, content: bytes) -> None:
    folder = task_folder(root, task)
    target = _path(folder, place, name)
    if len(content) > MAX_FILE_BYTES:
        raise EvalError(f"'{name}' çok büyük, bir dosya en çok {MAX_FILE_BYTES // 1024**2} MB olur")
    if os.path.lexists(target):
        raise EvalError(f"'{name}' zaten var. Değiştirmek için önce eskisini sil.")
    if len(list_files(folder, place)) >= MAX_FILES:
        raise EvalError(f"Bu klasörde en çok {MAX_FILES} dosya olabilir")
    # Yarım dosya klasörde görünmesin, o sırada başlayan koşuya girerdi.
    handle, partial = tempfile.mkstemp(prefix=".yukleme-", dir=folder)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(partial, 0o644)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.link(partial, target)  # bu arada aynı adla dosya oluştuysa üstüne yazmaz, hata verir
    except (FileExistsError, NotADirectoryError):
        raise EvalError(f"'{name}' eklenemedi, aynı adda bir dosya veya klasör var") from None
    finally:
        os.unlink(partial)


def delete_file(root: Path, task: str, place: str, name: str) -> None:
    folder = task_folder(root, task)
    target = _path(folder, place, name)
    if target.is_symlink() or not target.is_file():
        raise EvalError(f"Silinecek dosya bulunamadı: {name}")
    target.unlink()
    parent = target.parent
    while parent != folder and not any(parent.iterdir()):  # boşalan klasör de kalkar
        parent.rmdir()
        parent = parent.parent


def is_git(part: str) -> bool:
    """Git'in ayar klasörü mü? macOS büyük harfi ve görünmez karakteri aynı ad sayabilir."""
    seen = "".join(char for char in part if unicodedata.category(char) != "Cf")
    return unicodedata.normalize("NFKC", seen).casefold() == ".git"


def solution_folder(root: Path, task: str) -> Path:
    """Altın çözümün klasörü. Çözüm eklenmediyse hata verir."""
    folder = task_folder(root, task)
    if not list_files(folder, SOLUTION):
        raise EvalError(f"Görev '{task}': önce altın çözümün dosyalarını ekle")
    return real_folder(folder, SOLUTION)


def _path(folder: Path, place: str, name: str) -> Path:
    if place not in PLACES:
        raise EvalError(f"Dosya eklenebilen bir klasör değil: {place!r}")
    parts = name.split("/")
    if "\\" in name or not all(map(plain_name, parts)):
        raise EvalError(f"Dosya adı geçersiz, görevin {place} klasöründe kalmalı: {name!r}")
    return real_folder(folder, place, *parts[:-1]) / parts[-1]


def plain_name(part: str) -> bool:
    if part in ("", ".", "..", ".DS_Store"):
        return False
    # Denetim karakteri ve yarım karakter dosya adında olamaz.
    if any(unicodedata.category(char) in ("Cc", "Cs") for char in part):
        return False
    return len(part.encode()) <= _MAX_NAME_BYTES


def real_folder(base: Path, *parts: str) -> Path:
    """`base` altındaki yol. Üzerindeki hiçbir parça bağlantı olamaz."""
    path = base
    for part in parts:
        path /= part
        if path.is_symlink():
            raise EvalError(f"'{part}' bir bağlantı (symlink), buradan değiştirilemez")
    return path
