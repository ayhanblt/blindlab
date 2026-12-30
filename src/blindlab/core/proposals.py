"""Sohbette önerilen dosyalar: denetim, önizleme ve kullanıcının seçtiklerini yazma.

Önizleme diske dokunmaz. Yalnızca deney tanımı ve görevlerin istem, Jev, test ve başlangıç
dosyaları önerilebilir. Yol denetimi `task_files` içindekiyle aynıdır, bağlantı izlenmez.
"""

from __future__ import annotations

import difflib
import hashlib
import os
import tempfile
import tomllib
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from pathlib import Path

from blindlab.core import hiding
from blindlab.core.checklist import CHECKLIST
from blindlab.core.experiment import DEFINITION, build_experiment, read_definition
from blindlab.core.fields import identifier
from blindlab.core.hidden_tests import TESTS
from blindlab.core.task_files import (
    MAX_FILES,
    PROMPT,
    START,
    is_git,
    list_files,
    plain_name,
    real_folder,
)
from blindlab.errors import EvalError

MAX_BYTES = 1024**2
MAX_PROPOSED = 30
NEW, OVERWRITE, SAME, REJECTED = "new", "overwrite", "same", "rejected"
_SHOWN = 20_000  # önizlemede bir dosyadan gösterilen en fazla karakter
_COMPARED = 5_000  # daha çok satırda fark çıkarmak çok yavaşlar


@dataclass(frozen=True)
class File:
    path: str
    content: str


@dataclass(frozen=True)
class Row:
    path: str
    state: str
    reason: str = ""  # neden yazılamaz
    text: str = ""  # yeni dosyanın içeriği veya var olanla farkı
    diff: bool = False
    cut: bool = False  # metnin yalnızca başı gösteriliyor


@dataclass(frozen=True)
class Preview:
    rows: tuple[Row, ...]
    problem: str | None  # taslağın tamamı uygulanırsa deney neden çalışmaz
    seen: str  # önizlenen halin özeti


@dataclass(frozen=True)
class _Checked:
    file: File
    target: Path
    current: bytes | None  # diskteki hali
    content: str  # diske yazılacak hali, içinde anahtar olabilir


def definition_digest(root: Path) -> str:
    path = root / DEFINITION
    return hashlib.sha256(path.read_bytes() if path.is_file() else b"").hexdigest()


def preview(root: Path, files: Collection[File], base: str) -> Preview:
    """`base`, öneri istendiği andaki deney tanımının özetidir."""
    if len(files) > MAX_PROPOSED:
        problem = f"Taslakta {len(files)} dosya var, en çok {MAX_PROPOSED} olabilir."
        return Preview((), f"{problem} Hiçbiri alınmadı.", "")
    rows, accepted = [], []
    for file, found in _check(root, files, base):
        if isinstance(found, str):
            rows.append(Row(file.path, REJECTED, found))
        else:
            rows.append(_row(root, found))
            accepted.append(found)
    return Preview(tuple(rows), _problem(root, accepted), _seen(files, accepted))


def apply(root: Path, files: Collection[File], base: str, chosen: Iterable[str], seen: str) -> None:
    """Seçilenlerin hepsi yazılır veya hiçbiri. `seen`, kullanıcının gördüğü önizlemeninkidir."""
    chosen = set(chosen)
    found = preview(root, files, base)
    if not chosen or not chosen <= {row.path for row in found.rows}:
        raise EvalError("Uygulanacak dosya seçilmedi veya taslakta yok")
    if seen != found.seen:
        raise EvalError(
            "Deney dosyaları önizlemeden sonra değişmiş. Hiçbir şey yazılmadı."
            " Yenilenen önizlemeye bakıp yeniden uygula."
        )
    for row in found.rows:
        if row.path in chosen and row.state == REJECTED:
            raise EvalError(f"'{row.path}' yazılamaz: {row.reason}")
    picked = [file for file in files if file.path in chosen]
    ready = []
    for file, checked in _check(root, picked, base):  # istemi seçilmeyen yeni görev burada takılır
        if isinstance(checked, str):
            raise EvalError(f"'{file.path}' yazılamaz: {checked}")
        ready.append(checked)
    _write(root, ready)


def _check(root: Path, files: Collection[File], base: str) -> list[tuple[File, _Checked | str]]:
    names = [file.path.casefold() for file in files]
    added: dict[Path, int] = {}
    found = []
    for file in files:
        try:
            name = file.path.casefold()
            if names.count(name) > 1 or any(other.startswith(f"{name}/") for other in names):
                raise EvalError("aynı taslaktaki başka bir dosyayla çakışıyor")
            found.append((file, _checked(root, file, files, base, added)))
        except EvalError as exc:
            found.append((file, str(exc)))
    return found


def _checked(
    root: Path, file: File, files: Collection[File], base: str, added: dict[Path, int]
) -> _Checked:
    target = _target(root, file.path)
    try:
        size = len(file.content.encode())
    except UnicodeEncodeError:
        raise EvalError("içeriği geçerli bir metin değil") from None
    if size > MAX_BYTES:
        raise EvalError(f"çok büyük, bir dosya en çok {MAX_BYTES // 1024**2} MB olur")
    current = target.read_bytes() if target.exists() else None
    if file.path == DEFINITION:
        return _Checked(file, target, current, _definition(root, file, base))
    task = root.joinpath(*Path(file.path).parts[:2])
    prompt = f"tasks/{task.name}/{PROMPT}"
    if not (task / PROMPT).is_file() and prompt not in {other.path for other in files}:
        raise EvalError(f"önce görevin istemi gerekir: {prompt}")
    if target.name == PROMPT and target.parent == task and not file.content.strip():
        raise EvalError("istem boş")
    if current is None and target.is_relative_to(task / START):
        added[task] = added.get(task, 0) + 1
        if len(list_files(task, START)) + added[task] > MAX_FILES:
            raise EvalError(f"bu klasörde en çok {MAX_FILES} dosya olabilir")
    return _Checked(file, target, current, file.content)


def _target(root: Path, path: str) -> Path:
    parts = path.split("/")
    if "\\" in path or not all(map(plain_name, parts)) or any(map(is_git, parts)):
        raise EvalError("dosya yolu geçersiz")
    match parts:
        case [name] if name == DEFINITION:
            pass
        case ["tasks", task, name] if name in (PROMPT, CHECKLIST):
            identifier(task, "Görevin adı")
        case ["tasks", task, place, _, *_] if place in (TESTS, START):
            identifier(task, "Görevin adı")
        case _:
            raise EvalError("sohbetten yalnızca deney tanımı ve görev dosyaları yazılabilir")
    target = real_folder(root, *parts)
    if target.exists() and not target.is_file():
        raise EvalError("aynı adda bir klasör var")
    folder = target.parent
    while folder != root:
        if folder.exists() and not folder.is_dir():
            raise EvalError(f"'{folder.name}' klasör değil, bir dosya")
        folder = folder.parent
    return target


def _definition(root: Path, file: File, base: str) -> str:
    path = root / DEFINITION
    hidden = hiding.hide(_text(path.read_bytes()))[1] if path.is_file() else {}
    if hiding.has_placeholder(file.content) and definition_digest(root) != base:
        raise EvalError("deney tanımı bu taslaktan sonra değişmiş, taslağı sohbette yeniden iste")
    return hiding.restore(file.content, hidden)


def _row(root: Path, found: _Checked) -> Row:
    path, content = found.file.path, found.file.content
    if found.current is None:
        return Row(path, NEW, text=content[:_SHOWN], cut=len(content) > _SHOWN)
    if found.current == found.content.encode():
        return Row(path, SAME)
    old = _text(found.current)
    if path == DEFINITION:
        old = hiding.hide(old)[0]
    before, after = old.splitlines(), content.splitlines()
    if max(len(before), len(after)) > _COMPARED:
        return Row(path, OVERWRITE, text=content[:_SHOWN], cut=len(content) > _SHOWN)
    lines = list(difflib.unified_diff(before, after, lineterm="", n=2))[2:]
    text = "\n".join(lines) or "Yalnızca satır sonları değişiyor."
    return Row(path, OVERWRITE, text=text[:_SHOWN], diff=True, cut=len(text) > _SHOWN)


def _problem(root: Path, accepted: list[_Checked]) -> str | None:
    """Anahtarların yer tutuculu hali denetlenir, hata metnine değerleri giremez."""
    texts = {found.target: found.file.content for found in accepted}
    if not texts:
        return None
    definition = texts.pop(root / DEFINITION, None)
    try:
        data = read_definition(root)[1] if definition is None else tomllib.loads(definition)
        build_experiment(root, data, texts)
    except tomllib.TOMLDecodeError as exc:
        return f"experiment.toml okunamadı: {exc}"
    except EvalError as exc:
        return str(exc)
    except UnicodeDecodeError:
        return "Bir görevin istemi metin olarak okunamadı"
    return None


def _seen(files: Collection[File], accepted: list[_Checked]) -> str:
    digest = hashlib.sha256()
    for file in files:
        digest.update(f"{len(file.path)}:{file.path}{len(file.content)}:".encode(errors="replace"))
        digest.update(file.content.encode(errors="replace"))
    for found in accepted:
        state = "yok" if found.current is None else hashlib.sha256(found.current).hexdigest()
        digest.update(state.encode())
    return digest.hexdigest()


def _text(content: bytes) -> str:
    return content.decode(errors="replace")


def _write(root: Path, ready: list[_Checked]) -> None:
    """Önce hepsi yan klasöre yazılır, sonra yerine konur. Hata olursa yapılanlar geri alınır."""
    undo: list[Callable[[], object]] = []
    # İstem önce gelsin ki görev klasörü istemsiz kalmasın, deney tanımı en son değişsin.
    ready = sorted(ready, key=lambda f: (f.file.path == DEFINITION, f.target.name != PROMPT))
    with tempfile.TemporaryDirectory(prefix=".taslak-", dir=root) as folder:
        for index, found in enumerate(ready):
            with open(Path(folder, f"yeni-{index}"), "xb") as stream:
                stream.write(found.content.encode())
                stream.flush()
                os.fsync(stream.fileno())
            mode = 0o644 if found.current is None else found.target.stat().st_mode & 0o777
            os.chmod(stream.name, mode)
        try:
            for index, found in enumerate(ready):
                new, old = Path(folder, f"yeni-{index}"), Path(folder, f"eski-{index}")
                target = found.target
                _target(root, found.file.path)  # bu arada bağlantıya dönüşmüş olabilir
                _make_folders(target.parent, undo)
                if found.current is None:
                    os.link(new, target)  # bu arada oluşan dosyanın üstüne yazmaz, hata verir
                    undo.append(target.unlink)
                else:
                    os.link(target, old)
                    new.replace(target)
                    undo.append(lambda old=old, target=target: old.replace(target))
        except BaseException:
            for step in reversed(undo):
                step()
            raise


def _make_folders(folder: Path, undo: list[Callable[[], object]]) -> None:
    if folder.is_dir():
        return
    _make_folders(folder.parent, undo)
    folder.mkdir()
    undo.append(folder.rmdir)
