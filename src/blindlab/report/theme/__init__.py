"""Raporun ve Studio'nun ortak görünümü. Dosyalar bu sırayla birleşir."""

from __future__ import annotations

from pathlib import Path

_FILES = ("tokens.css", "components.css", "report.css")
# Seçimi stil okur (`tokens.css`), betik gerekmez.
SWITCH = (
    '<label class="theme"><input type="checkbox" role="switch" id="theme" autocomplete="off">'
    "Koyu tema</label>"
)


def stylesheet() -> str:
    folder = Path(__file__).parent
    return "\n".join((folder / name).read_text(encoding="utf-8") for name in _FILES)
