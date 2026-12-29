"""Jev'in ayarı ve görevlerin kontrol listesi: tasks/<görev>/checklist.toml.

Her madde "evet" cevabı istenen şey olan bir evet/hayır sorusudur. Ajan listeyi görmez.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from blindlab.core.fields import identifier, known, unique
from blindlab.errors import EvalError

CHECKLIST = "checklist.toml"
DEFAULT_JEV = {
    "model": "typesafe/jev-1.14",
    "endpoint": "https://openrouter.ai/api/v1/decisions",
    "key": "OPENROUTER_API_KEY",
}
# Studio'da tek tıkla seçilen servisler. Listede olmayan servis elle yazılır.
JEV_SERVICES = {
    "OpenRouter": DEFAULT_JEV,
    "TypeSafe": {
        "model": "jev-1.14.0",
        "endpoint": "https://api.typesafe.ai/v1/systemone",
        "key": "TYPESAFE_API_KEY",
    },
}
_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_LOCAL = ("127.0.0.1", "localhost")


@dataclass(frozen=True)
class Item:
    id: str
    question: str


@dataclass(frozen=True)
class Jev:
    model: str
    endpoint: str
    key: str  # anahtarı taşıyan ortam değişkeninin adı

    @property
    def host(self) -> str:
        return urlsplit(self.endpoint).hostname or ""


def read_jev(raw: object) -> Jev | None:
    """[jev] bölümü yazılmadıysa kapalıdır."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise EvalError("experiment.toml: 'jev' [jev] bölümü olmalı")
    known(raw, set(DEFAULT_JEV), "[jev]")
    values = DEFAULT_JEV | raw
    if not all(isinstance(value, str) and value.strip() for value in values.values()):
        raise EvalError("[jev]: 'model', 'endpoint' ve 'key' boş olmayan metin olmalı")
    if not _ENV_NAME.fullmatch(values["key"]):  # anahtarın kendisi yazılmış olabilir, gösterilmez
        raise EvalError("[jev]: 'key' anahtarın kendisi değil, ortam değişkeninin adı olmalı")
    if not _safe(values["endpoint"]):
        raise EvalError("[jev]: 'endpoint' şifresiz ve soru işaretsiz bir https adresi olmalı")
    return Jev(**values)


def _safe(endpoint: str) -> bool:
    try:
        url = urlsplit(endpoint)
        _ = url.port  # sayı değilse ValueError verir
        local = url.scheme == "http" and url.hostname in _LOCAL
        plain = not (url.username or url.password or url.query or url.fragment)
        return bool(url.hostname) and plain and (url.scheme == "https" or local)
    except ValueError:
        return False


def load_checklist(folder: Path, where: str) -> tuple[Item, ...]:
    """Dosya yoksa bu görevde Jev çalışmaz."""
    try:
        text = (folder / CHECKLIST).read_text(encoding="utf-8")
    except FileNotFoundError:
        return ()
    except UnicodeDecodeError as exc:
        raise EvalError(f"{where}: {CHECKLIST} okunamadı: {exc}") from None
    return read_checklist(text, where)


def read_checklist(text: str, where: str) -> tuple[Item, ...]:
    """`text`, dosyaya henüz yazılmamış da olabilir."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise EvalError(f"{where}: {CHECKLIST} okunamadı: {exc}") from None
    where = f"{where}, {CHECKLIST}"
    known(data, {"items"}, where)
    raw = data.get("items")
    if not isinstance(raw, list) or not raw or not all(isinstance(item, dict) for item in raw):
        raise EvalError(f"{where}: en az bir [[items]] gerekli")
    items = tuple(_item(item, where) for item in raw)
    unique([item.id for item in items], "madde")
    return items


def _item(raw: dict, where: str) -> Item:
    item_id = identifier(raw.get("id"), f"{where}: madde kimliği")
    known(raw, {"id", "question"}, f"{where}, madde '{item_id}'")
    question = raw.get("question")
    if not isinstance(question, str) or not question.strip():
        raise EvalError(f"{where}, madde '{item_id}': 'question' gerekli bir metin olmalı")
    return Item(item_id, " ".join(question.split()))
