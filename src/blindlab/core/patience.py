"""Kota dolunca bekleme (`--auto-wait`). Beklerken açık kap yoktur, biten kayıtlar durur."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from blindlab.errors import QuotaReached

Wait = Callable[[QuotaReached], None]

# Sağlayıcı saati dakikaya yuvarlayarak yazıyor, erken deneme boşa gitmesin.
_MARGIN = timedelta(minutes=1)
RETRY_INTERVAL = timedelta(minutes=15)  # yenilenme saati bilinmiyorsa bu aralıkla yeniden denenir
_SLICE_SECONDS = 30


@dataclass(frozen=True)
class Pause:
    reason: str
    until: datetime  # yeniden deneme anı
    known: bool  # bu an, sağlayıcının yazdığı saate mi dayanıyor?


def patiently[T](work: Callable[[], T], wait: Wait | None) -> T:
    """Kota doldukça bekleyip işi baştan yapar. `wait` yoksa deney kota dolunca durur."""
    while True:
        try:
            return work()
        except QuotaReached as stop:
            if wait is None:
                raise
            wait(stop)


def resume_time(resets_at: datetime | None, now: datetime) -> tuple[datetime, bool]:
    """Yeniden deneme anı ve bunun sağlayıcının yazdığı saate dayanıp dayanmadığı."""
    if resets_at is not None and resets_at > now:
        return resets_at + _MARGIN, True
    return now + RETRY_INTERVAL, False


def latest(stops: Iterable[QuotaReached]) -> QuotaReached:
    """Aynı anda kotaya takılan işler için tek bekleme yeter: en geç yenileneninki."""
    return max(stops, key=lambda stop: resume_time(stop.resets_at, stop.seen_at)[0])


def wait_for_quota(stop: QuotaReached, announce: Callable[[Pause], None]) -> None:
    """Ne kadar bekleneceğini haber verir, sonra bekler."""
    # Kotanın dolduğu ana göre: paralel koşuda bekleme, süren koşular bitince başlar.
    pause = Pause(stop.reason, *resume_time(stop.resets_at, stop.seen_at))
    announce(pause)
    sleep_until(pause.until)


def sleep_until(moment: datetime) -> None:
    """Saate bakarak bekler: bilgisayar uyursa `time.sleep` o süreyi saymaz."""
    while (left := (moment - datetime.now(UTC)).total_seconds()) > 0:
        time.sleep(min(left, _SLICE_SECONDS))
