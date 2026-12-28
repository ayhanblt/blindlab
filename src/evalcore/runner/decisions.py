"""Karar servisine (Jev) tek istek gönderir. Anahtar yalnızca istek başlığında bulunur."""

from __future__ import annotations

import json
import ssl
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from evalcore.errors import EvalError
from evalcore.runner.masking import mask_text

TIMEOUT_SECONDS = 120
# TypeSafe bu başlık olmadan 64 bin tokendan uzun isteği reddeder. Kısa istek ve fiyat aynı kalır:
# https://docs.typesafe.ai/models.md#long-context
_LONG_CONTEXT = {"TypeSafe-Danger-Zone-Long-Context": "true"}
_ANSWER_LIMIT = 16 << 20
_DETAIL_LENGTH = 300
_ACCOUNT = {401: "giriş sorunu", 402: "kredi bitti", 403: "erişim reddedildi"}
_TEMPORARY = {429, 500, 502, 503, 529}
# python.org kurulumunda sertifika listesi boş gelebilir, bu durumda sisteminki kullanılır.
_SYSTEM_CERTIFICATES = (Path("/etc/ssl/cert.pem"), Path("/etc/ssl/certs/ca-certificates.crt"))


class DecisionError(EvalError):
    def __init__(self, detail: str, *, temporary: bool = False, account: bool = False) -> None:
        super().__init__(detail)
        self.temporary = temporary  # aynı istek biraz sonra çalışabilir
        self.account = account  # anahtar veya kredi sorunu, sonraki istek de aynı yanıtı alır


class _NoRedirect(HTTPRedirectHandler):
    """Yönlendirme izlenirse anahtar başka bir adrese gider."""

    def redirect_request(self, *args: object) -> None:
        return None


def request_decisions(endpoint: str, key: str, payload: dict) -> str:
    """Yanıtın metni. İçinde anahtar geçerse yıldızla silinmiş olur."""
    secrets = (key.encode(),)
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    headers |= _LONG_CONTEXT
    request = Request(endpoint, json.dumps(payload).encode(), headers, method="POST")
    opener = build_opener(_NoRedirect, HTTPSHandler(context=_certificates()))
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as answer:
            text = answer.read(_ANSWER_LIMIT).decode(errors="replace")
    except HTTPError as exc:
        with exc:
            said = " ".join(exc.read(_ANSWER_LIMIT).decode(errors="replace").split())
        reason = _ACCOUNT.get(exc.code, "servis isteği kabul etmedi")
        detail = mask_text(f"{reason} (HTTP {exc.code}): {said}", secrets)[:_DETAIL_LENGTH]
        raise DecisionError(
            detail, temporary=exc.code in _TEMPORARY, account=exc.code in _ACCOUNT
        ) from None
    except TimeoutError:
        # İstek işlenmiş ve ücretlenmiş olabilir, kendiliğinden yeniden gönderilmez.
        raise DecisionError(f"servis {TIMEOUT_SECONDS} saniyede yanıt vermedi") from None
    except (URLError, HTTPException, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        late = isinstance(reason, TimeoutError)
        detail = mask_text(f"servise ulaşılamadı: {reason}", secrets)[:_DETAIL_LENGTH]
        raise DecisionError(detail, temporary=isinstance(exc, URLError) and not late) from None
    return mask_text(text, secrets)


def _certificates() -> ssl.SSLContext:
    context = ssl.create_default_context()
    if not context.cert_store_stats()["x509_ca"]:
        for path in _SYSTEM_CERTIFICATES:
            if path.is_file():
                context.load_verify_locations(path)
                break
    return context
