"""Bir koşunun durumu: adı, anlamı ve simgesi. Rapor da Studio'nun matrisi de bunu kullanır."""

from __future__ import annotations

from dataclasses import dataclass

from evalcore.core.failures import Failure
from evalcore.core.results import Result


@dataclass(frozen=True)
class Mark:
    label: str
    meaning: str
    shape: str  # 16 × 16 çizim

    @property
    def icon(self) -> str:
        return f'<svg viewBox="0 0 16 16" aria-hidden="true">{self.shape}</svg>'


PASSED, FINISHED, WAITING, RUNNING = "passed", "finished", "waiting", "running"
MARKS: dict[str, Mark] = {
    PASSED: Mark("Geçti", "Bütün başarı testlerini geçti", '<path d="M3 8.5l3.2 3.2L13 5"/>'),
    FINISHED: Mark("Bitti", "Ajan bitirdi, görevin başarı testi yok", '<path d="M3 8h10"/>'),
    Failure.TASK: Mark(
        "Test geçmedi", "Ajan işi bitirdi ama test geçmedi", '<path d="M4 4l8 8M12 4l-8 8"/>'
    ),
    Failure.TIMEOUT: Mark(
        "Süre doldu",
        "Süre sınırı aşıldı",
        '<circle cx="8" cy="8" r="6"/><path d="M8 4.5V8l2.5 2"/>',
    ),
    Failure.TOOL: Mark(
        "Araç bozuldu",
        "Kolun ajan programı, hook'u veya aracı bozuldu",
        '<path d="M8 2l6.5 11.5h-13zM8 6.5v3M8 11.6v.1"/>',
    ),
    Failure.PROVIDER: Mark(
        "Sağlayıcı hatası",
        "Kota, hız sınırı, sunucu hatası veya giriş sorunu",
        '<path d="M4.5 12.5h7a2.8 2.8 0 000-5.6 3.8 3.8 0 00-7.3.8 2.4 2.4 0 00.3 4.8z"/>',
    ),
    Failure.INFRA: Mark(
        "Altyapı hatası",
        "Docker, disk veya motorun kendi hatası",
        '<path d="M2.5 3h11v4h-11zM2.5 9h11v4h-11zM5 5v0M5 11v0"/>',
    ),
    WAITING: Mark("Bekliyor", "Henüz yapılmadı", '<path d="M8 8v0"/>'),
    RUNNING: Mark("Çalışıyor", "Şu anda çalışıyor", '<path d="M8 2a6 6 0 106 6"/>'),
}


def mark_of(run: Result) -> str:
    """Durumun MARKS içindeki adı."""
    if not run.done:
        return WAITING
    if run.failure:
        return Failure(run.failure["class"])
    return PASSED if run.passed else FINISHED
