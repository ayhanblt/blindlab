"""Deney dosyalarındaki alanların ortak denetimi."""

from __future__ import annotations

import re

from blindlab.errors import EvalError

_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


def identifier(value: object, what: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise EvalError(f"{what} küçük harf, rakam, '-' ve '_' içerebilir: {value!r}")
    return value


def known(data: dict, keys: set[str], where: str) -> None:
    if unknown := sorted(set(data) - keys):
        raise EvalError(f"{where}: bilinmeyen alan: {', '.join(unknown)}")


def unique(ids: list[str], what: str) -> None:
    if repeated := sorted({i for i in ids if ids.count(i) > 1}):
        raise EvalError(f"Aynı {what} kimliği birden çok kez kullanılmış: {', '.join(repeated)}")
