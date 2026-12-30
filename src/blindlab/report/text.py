"""Rapordaki sayı ve metinlerin ortak yazımı."""

from __future__ import annotations

from datetime import datetime
from fractions import Fraction

from blindlab.core.patience import RETRY_INTERVAL, Pause
from blindlab.report.summary import Ratio

ESTIMATE = "API karşılığı tahmin"


class Share(str):
    """Oranın yazısı. HTML raporu yanına çubuğunu da çizebilsin diye değerini taşır."""

    value: Fraction
    harm: bool  # yüksek olması kötü mü?


def share(value: Fraction | None, counts: str, *, harm: bool = False) -> str:
    if value is None:
        return "hesaplanamaz"
    text = Share(f"{percent(value)} ({counts})")
    text.value, text.harm = value, harm
    return text


def percent(value: Fraction) -> str:
    return f"%{float(value * 100):.1f}"


def pair(ratio: Ratio) -> str:
    return f"{ratio.part}/{ratio.whole}"


def dollars(value: float) -> str:
    return f"${value:.4f}"


def details(title: str, lines: list[str]) -> str:
    return "\n".join([f"{title}:", *(f"  {clean(line)}" for line in lines)]) if lines else ""


def clean(text: str) -> str:
    """Açıklamayı ajan etkileyebilir: tek satıra iner, terminali değiştiren karakterler atılır."""
    return "".join(c for c in " ".join(text.split()) if c.isprintable())


def holding(running: int) -> str:
    """Paralel koşuda bir koşu durunca (ör. kota) yazılan satır."""
    return f"Yeni koşu başlatılmıyor, süren {running} koşunun bitmesi bekleniyor."


def waiting(pause: Pause, now: datetime) -> str:
    """Kota beklenirken yazılan satır. Saat bu bilgisayarın saat dilimiyle yazılır."""
    hours, minutes = divmod(max(1, round((pause.until - now).total_seconds() / 60)), 60)
    parts = [f"{hours} saat"] if hours else []
    parts += [f"{minutes} dakika"] if minutes else []
    until = f"{pause.until.astimezone():%d.%m.%Y %H:%M} (yaklaşık {' '.join(parts)})"
    if pause.known:
        return f"Kotanın yenilenmesi bekleniyor: {until}."
    interval = f"{RETRY_INTERVAL.total_seconds() / 60:.0f} dakika aralıkla deneniyor"
    return f"Yenilenme saati bilinmiyor, {interval}. Sıradaki deneme: {until}."
