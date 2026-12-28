"""Var olan bir metin dosyasını yarım bırakmadan değiştirir."""

from __future__ import annotations

import os
import shutil
from pathlib import Path


def replace_text(path: Path, text: str) -> Path:
    """Yazma yarıda kesilirse eski dosya bozulmaz. Dosyanın erişim izinleri korunur."""
    partial = path.with_name(f"{path.name}.partial")
    partial.unlink(missing_ok=True)
    with partial.open("x", encoding="utf-8", newline="") as handle:
        if path.exists():  # içinde anahtar olabilir, daha yazarken başkasına açılmasın
            shutil.copymode(path, partial)
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    return partial.replace(path)
