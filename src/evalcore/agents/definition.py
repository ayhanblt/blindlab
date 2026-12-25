"""Bir CLI ajanının nasıl çalıştırılacağını TOML dosyasından okur."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from evalcore.errors import EvalError

_PLACEHOLDER = re.compile(r"\{(prompt|model)\}")
_KEYS = {"command", "version", "network"}


@dataclass(frozen=True)
class Agent:
    name: str
    command: tuple[str, ...]
    version: tuple[str, ...]
    network: bool = True

    @property
    def needs_model(self) -> bool:
        return any("{model}" in part for part in self.command)

    def invocation(self, prompt: str, model: str | None) -> tuple[tuple[str, ...], str | None]:
        """Argüman listesini ve stdin metnini döndürür.

        `{prompt}` komutta geçmiyorsa istem stdin'den verilir. Yer tutucular tek geçişte
        doldurulur, istemin içindeki `{model}` yazısı değişmez.
        """
        values = {"prompt": prompt, "model": model or ""}
        argv = tuple(_PLACEHOLDER.sub(lambda m: values[m[1]], part) for part in self.command)
        inline = any("{prompt}" in part for part in self.command)
        return argv, None if inline else prompt


def load_agent(path: Path) -> Agent:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise EvalError(f"Ajan tanımı bulunamadı: {path}") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise EvalError(f"Ajan tanımı okunamadı: {path}: {exc}") from None
    if unknown := sorted(set(data) - _KEYS):
        raise EvalError(f"{path}: bilinmeyen alan: {', '.join(unknown)}")
    network = data.get("network", True)
    if not isinstance(network, bool):
        raise EvalError(f"{path}: 'network' true veya false olmalı")
    return Agent(path.stem, _argv(data, "command", path), _argv(data, "version", path), network)


def _argv(data: dict, key: str, path: Path) -> tuple[str, ...]:
    value = data.get(key)
    if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
        raise EvalError(f"{path}: '{key}' metinlerden oluşan bir argüman listesi olmalı")
    if not value[0]:
        raise EvalError(f"{path}: '{key}' boş bir komutla başlıyor")
    return tuple(value)
