"""İnsan için yazılan isteğe bağlı kısa metinler: kolların açıklaması ve görevin özeti.

Kol açıklamasını yalnızca rapor, görev özetini yalnızca kör A/B ekranı gösterir. İkisi de ajana,
hakeme ve Jev'e gitmez, koşu özetine girmez. Her açılışta yeniden okunur, bu yüzden sonradan
eklenen metin için koşu yapmak gerekmez.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

DEFINITION = "experiment.toml"
BRIEF = "brief.md"  # tasks/<görev>/ içinde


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


def read_brief(root: Path, task: str) -> str:
    """Görevin insan için özeti, yazılmadıysa boş. Bağlantı (symlink) izlenmez."""
    path = root / "tasks" / task / BRIEF
    if path.is_symlink() or not path.is_file():
        return ""
    return path.read_text(encoding="utf-8-sig", errors="replace").strip()
