"""experiment.toml içindeki anahtar değerlerini sohbetten ve önizlemeden saklar.

Değerin yerine `<<gizli-1>>` gibi bir yer tutucu geçer. Taslak uygulanırken yalnızca aynı addaki
değişkenin değeri olarak duran yer tutucu asıl değere döner.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Iterator

from blindlab.core.access import SECRET_LENGTH, is_secret_name
from blindlab.errors import EvalError
from blindlab.runner.masking import mask_text

Hidden = dict[str, tuple[str, str]]  # yer tutucu → değişkenin adı ve asıl değeri
_PLACEHOLDER = re.compile(r"<<gizli-\d+>>")
_QUOTED = re.compile(r"""(["'])(<<gizli-\d+>>)\1""")
_ASSIGNMENT = re.compile(
    r"""(?P<head>(?P<name>[A-Za-z_][A-Za-z0-9_]*)["']?[ \t]*=[ \t]*)"""
    r"""(?P<value>"(?:\\.|[^"\\\n])*"|'[^'\n]*')"""
)
_UNSAFE = "experiment.toml içindeki anahtar gizlenemedi, dosya sohbette kullanılamaz"


def hide(text: str) -> tuple[str, Hidden]:
    """Gizlenemeyen anahtar varsa EvalError verir, dosya hiç gösterilmez."""
    try:
        wanted = {(name, value) for name, value in _secrets(tomllib.loads(text)) if value}
    except tomllib.TOMLDecodeError:
        if re.search(r"\benv\b", text):  # hangisinin anahtar olduğu bilinemez
            raise EvalError(_UNSAFE) from None
        return text, {}
    hidden: Hidden = {}

    def replace(found: re.Match[str]) -> str:
        value = tomllib.loads(f"x = {found['value']}")["x"]
        if (found["name"], value) not in wanted:
            return found[0]
        key = f"<<gizli-{len(hidden) + 1}>>"
        hidden[key] = (found["name"], value)
        return f'{found["head"]}"{key}"'

    if wanted:
        text = _ASSIGNMENT.sub(replace, text)
        # Aynı değer bir yorumda da geçebilir.
        long = [value.encode() for _, value in wanted if len(value) >= SECRET_LENGTH]
        text = mask_text(text, long)
        if any(value and value not in hidden for _, value in _secrets(tomllib.loads(text))):
            raise EvalError(_UNSAFE)
    return text, hidden


def has_placeholder(text: str) -> bool:
    return bool(_PLACEHOLDER.search(text))


def restore(text: str, hidden: Hidden) -> str:
    """Önerilen experiment.toml metninin diske yazılacak hali."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        if has_placeholder(text):
            raise EvalError("Dosya okunamıyor, içindeki gizli değer yerine konamaz") from None
        return text
    for env in _envs(data):
        for name, value in env.items():
            if not isinstance(value, str) or not is_secret_name(name) or not value:
                continue
            if hidden.get(value, ("",))[0] != name:
                raise EvalError(
                    f"'{name}' bir anahtar gibi görünüyor, değeri sohbetten yazılamaz."
                    " Formda kolun ortam değişkenlerine kendin ekle."
                )
            env[name] = hidden[value][1]
    if has_placeholder(json.dumps(data, default=str)):
        raise EvalError("Gizli bir değer başka bir alana taşınmış")
    text = _QUOTED.sub(
        lambda found: (
            json.dumps(hidden[found[2]][1], ensure_ascii=False) if found[2] in hidden else found[0]
        ),
        text,
    )
    try:
        same = tomllib.loads(text) == data
    except tomllib.TOMLDecodeError:
        same = False
    if not same:
        raise EvalError("Gizli değer yerine konamadı")
    return text


def _secrets(data: dict) -> Iterator[tuple[str, str]]:
    for env in _envs(data):
        for name, value in env.items():
            if is_secret_name(name) and isinstance(value, str):
                yield name, value


def _envs(data: dict) -> Iterator[dict]:
    arms = data.get("arms")
    for arm in arms if isinstance(arms, list) else []:
        if isinstance(arm, dict) and isinstance(arm.get("env"), dict):
            yield arm["env"]
