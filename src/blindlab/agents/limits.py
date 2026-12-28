"""Kota ne zaman yenilenir? Ajanın kendi çıktısından okunur, yazmıyorsa None döner.

Codex'in biçimi 0.180.0 sürümünün kaynağından (`protocol/src/error.rs`), Claude Code'unki gerçek
koşu kayıtlarındaki `rate_limit_event` olayından alındı.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

# Bugünse yalnızca saat, değilse tarih de yazar: "3:05 PM", "Jan 3rd, 2027 3:05 PM"
_CODEX = re.compile(
    r"try again at (?:([A-Z][a-z]{2} \d{1,2})(?:st|nd|rd|th), (\d{4}) )?(\d{1,2}:\d\d [AP]M)", re.I
)


def codex_reset(message: object, now: datetime) -> datetime | None:
    """Codex saati kabın saat dilimiyle yazar, kaplar UTC çalışır."""
    found = _CODEX.search(str(message or ""))
    if not found:
        return None
    day, year, clock = found.groups()
    date = f"{day} {year}" if day else f"{now.astimezone(UTC):%b %d %Y}"
    try:
        return datetime.strptime(f"{date} {clock}", "%b %d %Y %I:%M %p").replace(tzinfo=UTC)
    except ValueError:
        return None


def claude_limit(events: list[dict]) -> tuple[bool, datetime | None]:
    """Son bildirilen sınır isteği geri çevirdi mi, ne zaman yenileniyor?"""
    infos = [e.get("rate_limit_info") for e in events if e.get("type") == "rate_limit_event"]
    last = infos[-1] if infos and isinstance(infos[-1], dict) else {}
    if last.get("status") != "rejected":
        return False, None
    try:
        return True, datetime.fromtimestamp(last["resetsAt"], UTC)
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return True, None
