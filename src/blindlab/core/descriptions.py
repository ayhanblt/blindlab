"""Kolların isteğe bağlı kısa açıklaması: raporun başındaki "Ne kıyaslandı?" satırları.

Yalnızca rapor okur. Ajana, hakeme, Jev'e ve kör A/B ekranına gitmez. Fiyat listesi gibi her
raporda yeniden okunur, bu yüzden sonradan eklenen açıklama için koşu yapmak gerekmez.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

DEFINITION = "experiment.toml"


def read_descriptions(root: Path) -> dict[str, str]:
    """Kol → açıklaması. Tanım silinmiş veya bozuksa boş döner, eski rapor yine açılır."""
    try:
        arms = tomllib.loads((root / DEFINITION).read_text(encoding="utf-8")).get("arms")
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
        return {}
    found = {}
    for arm in arms if isinstance(arms, list) else ():
        if isinstance(arm, dict) and isinstance(text := arm.get("description"), str):
            if text.strip():
                found[str(arm.get("id"))] = " ".join(text.split())
    return found
