"""Ajanların ekran çıktısından token, maliyet, çalışan model ve sağlayıcı hatasını okur.

Biçimler, kurulu CLI sürümleri sahte bir model sunucusuna bağlanarak çıkarıldı. Okunamayan değer
None kalır, sıfır sayılmaz.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum

from blindlab.agents.limits import claude_limit, codex_reset


class Problem(Enum):
    """Sağlayıcı hatasının türü. Yalnızca geçici olan yeniden denenir."""

    LOGIN = "giriş sorunu"
    QUOTA = "kota doldu"
    TEMPORARY = "sağlayıcı hatası"


@dataclass(frozen=True)
class Tokens:
    """`input` önbellekten okunanı, `output` düşünmeyi de içerir."""

    input: int
    cached_input: int
    output: int


@dataclass(frozen=True)
class Report:
    tokens: Tokens | None = None
    cost_usd: float | None = None
    models: tuple[str, ...] = ()
    problem: Problem | None = None
    # Ajan bitmedi ve son işareti, yeniden denediği bir sağlayıcı hatasıydı.
    waiting: Problem | None = None
    detail: str = ""
    resets_at: datetime | None = None  # dolan kotanın yenileneceği an, ajan yazdıysa
    cut: bool = False  # son satır yarım: çıktı kopmuş
    text: str = ""  # ajanın son mesajı


_QUOTA = re.compile(
    r"quota|usage limit|hit your .{0,40}limit|limit reached|credit balance|billing"
    r"|resource_exhausted|out of (extra |usage )?(usage|credits)|spend (cap|limit)",
    re.I,
)
_LOGIN = re.compile(
    r"unauthenticated|unauthorized|authenticat|api key not valid|(invalid|incorrect) api key"
    r"|not (logged|signed) in|(log|sign) ?in again|permission_denied"
    r"|to use codex with your chatgpt plan",  # hesabın planı Codex'i kapsamıyor
    re.I,
)
_TEMPORARY = re.compile(
    r"overloaded|rate.?limit|too many requests|unavailable|internal server|server_error"
    r"|stream (disconnected|closed)|error sending request|fetch failed"
    r"|connection (error|refused|reset|closed)|network error|econn|etimedout",
    re.I,
)
_GEMINI_RETRY = re.compile(r"Attempt \d+ failed")
# Hatanın devam satırları (yığın dökümü) ve açılış ölçümü, ajanın yeni bir işareti değildir.
_GEMINI_NOISE = (" ", "\t", "}", "[STARTUP]")
_STATUS = re.compile(r"\b(?:status|error|code)\b\W{0,3}([45]\d\d)\b", re.I)


def read_output(output: str | None, lines: Iterable[str], last_errors: str = "") -> Report:
    """`last_errors`, yalnızca ajan en son oraya yazdıysa stderr metnidir."""
    if output is None:
        return Report()
    events, last = [], None
    for line in lines:
        if line.strip():
            last = _event(line)
            if last:
                events.append(last)
    report = FORMATS[output](events)
    if report is None:
        final = events[-1] if events else {}
        waiting, detail = _waiting(final, last_errors)
        resets_at = None
        if output == "claude":
            rejected, resets_at = claude_limit(events)
            if rejected and waiting is Problem.TEMPORARY and final.get("error_status") == 429:
                waiting = Problem.QUOTA
        elif output == "codex":
            resets_at = codex_reset(final.get("message"), datetime.now(UTC))
        return Report(
            waiting=waiting,
            detail=detail,
            resets_at=resets_at,
            cut=bool(events) and last is None,
        )
    return report


def _waiting(event: dict, last_errors: str) -> tuple[Problem | None, str]:
    """Ajan kendi yeniden denemesinde mi kaldı? Atlatılmış eski hatalar sayılmaz."""
    step = _dict(event.get("step_update"))
    message, status = "", None
    if event.get("subtype") == "api_retry":  # Claude Code
        message, status = event.get("error") or "unknown", event.get("error_status")
    elif event.get("type") == "error":  # Codex
        message = event.get("message")
    elif step.get("step_type") == "error_message":  # agy, nedenini yazmaz
        message = "model isteği hata verdi, yeniden deneniyor"
    else:
        message = _gemini_retry(last_errors)
    if not message:
        return None, ""
    problem, detail = _provider(message, status)
    return problem or Problem.TEMPORARY, detail


def _gemini_retry(errors: str) -> str:
    """Son satır yeniden deneme değilse ajan o hatayı atlatmış, sonra başka şey yazmıştır."""
    signs = [ln for ln in errors.splitlines() if ln.strip() and not ln.startswith(_GEMINI_NOISE)]
    return signs[-1] if signs and _GEMINI_RETRY.match(signs[-1]) else ""


def _event(line: str) -> dict | None:
    try:
        value = json.loads(line)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _claude(events: list[dict]) -> Report | None:
    result = _last(events, "type", "result")
    if result is None:
        return None
    usage = _dict(result.get("modelUsage"))
    parts = [_dict(value) for value in usage.values()]
    cached = _sum(parts, "cacheReadInputTokens")
    fresh = _sum(parts, "inputTokens", "cacheCreationInputTokens")
    cost = result.get("total_cost_usd")
    problem, detail, resets_at = None, "", None
    if result.get("is_error") and result.get("terminal_reason") == "api_error":
        problem, detail = _provider(result.get("result"), result.get("api_error_status"))
        rejected, resets_at = claude_limit(events)
        if rejected and problem is Problem.TEMPORARY and result.get("api_error_status") == 429:
            problem = Problem.QUOTA
        if result.get("api_error") == "no_credential":
            problem = Problem.LOGIN
    return Report(
        tokens=_tokens(fresh, cached, _sum(parts, "outputTokens")) if parts else None,
        cost_usd=cost if parts and type(cost) in (int, float) else None,
        models=tuple(sorted(usage)),
        problem=problem,
        detail=detail,
        resets_at=resets_at,
        text=_text(result.get("result")),
    )


def _codex(events: list[dict]) -> Report | None:
    """Codex çalışan modeli ve maliyeti ekrana yazmaz, ikisi de bilinmiyor kalır."""
    if failed := _last(events, "type", "turn.failed"):
        message = _dict(failed.get("error")).get("message")
        problem, detail = _provider(message)
        resets_at = codex_reset(message, datetime.now(UTC))
        return Report(problem=problem, detail=detail, resets_at=resets_at)
    done = _last(events, "type", "turn.completed")
    if done is None:
        return None
    usage = _dict(done.get("usage"))
    total, cached = usage.get("input_tokens"), usage.get("cached_input_tokens")
    items = [_dict(event.get("item")) for event in events if event.get("type") == "item.completed"]
    message = _last(items, "type", "agent_message") or {}
    return Report(
        tokens=_tokens(_minus(total, cached), cached, usage.get("output_tokens")),
        text=_text(message.get("text")),
    )


def _gemini(events: list[dict]) -> Report | None:
    result = _last(events, "type", "result")
    if result is None:
        return None
    stats = _dict(result.get("stats"))
    total, sent = stats.get("total_tokens"), stats.get("input_tokens")
    cached = stats.get("cached")
    problem, detail = None, ""
    if result.get("status") != "success":
        problem, detail = _provider(_dict(result.get("error")).get("message"))
    used = {
        name
        for name, value in _dict(stats.get("models")).items()
        if _dict(value).get("total_tokens")
    }
    return Report(
        tokens=_tokens(_minus(sent, cached), cached, _minus(total, sent)) if used else None,
        models=tuple(sorted(used)),
        problem=problem,
        detail=detail,
        text="".join(
            _text(event.get("content"))
            for event in events
            if event.get("type") == "message" and event.get("role") == "assistant"
        ),
    )


def _agy(events: list[dict]) -> Report | None:
    result = _dict((_last(events, "event", "result") or {}).get("result"))
    if not result:
        return None
    usage = _dict(result.get("usage"))
    problem, detail = None, ""
    if result.get("status") != "SUCCESS":
        problem, detail = _provider(result.get("error"))
    model = _dict((_last(events, "event", "init") or {}).get("init")).get("model")
    used = bool(usage.get("total_tokens"))
    return Report(
        tokens=_tokens(
            usage.get("input_tokens"), usage.get("cache_read_tokens"), usage.get("output_tokens")
        )
        if used
        else None,
        models=(model,) if used and isinstance(model, str) else (),
        problem=problem,
        detail=detail,
        text=_text(result.get("response")),
    )


FORMATS: dict[str, Callable[[list[dict]], Report | None]] = {
    "claude": _claude,
    "codex": _codex,
    "gemini": _gemini,
    "agy": _agy,
}


def _provider(message: object, status: object = None) -> tuple[Problem | None, str]:
    """Ajanın son hata mesajı sağlayıcıdan mı? Değilse (None, mesaj) döner."""
    text = " ".join(str(message or "").split())[:300]
    if type(status) is not int:
        found = _STATUS.search(text)
        status = int(found[1]) if found else 0
    if status == 402 or _QUOTA.search(text):
        return Problem.QUOTA, text
    if status in (401, 403) or _LOGIN.search(text):
        return Problem.LOGIN, text
    if status in (408, 429) or status >= 500 or _TEMPORARY.search(text):
        return Problem.TEMPORARY, text
    return None, text


def _last(events: list[dict], key: str, value: str) -> dict | None:
    return next((event for event in reversed(events) if event.get(key) == value), None)


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _tokens(fresh: object, cached: object, output: object) -> Tokens | None:
    if any(type(value) is not int or value < 0 for value in (fresh, cached, output)):
        return None
    return Tokens(input=fresh + cached, cached_input=cached, output=output)


def _minus(total: object, part: object) -> int | None:
    return total - part if type(total) is int and type(part) is int else None


def _sum(parts: list[dict], *keys: str) -> int | None:
    values = [part.get(key) for part in parts for key in keys]
    return sum(values) if all(type(value) is int for value in values) else None
