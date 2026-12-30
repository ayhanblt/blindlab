"""Studio'nun HTTP sunucusu. Yalnızca bu bilgisayara açılır, başka sitelerin isteğini reddeder."""

from __future__ import annotations

import json
import re
import sys
import traceback
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from blindlab import PRODUCT_NAME
from blindlab.errors import EvalError
from blindlab.report import theme
from blindlab.studio.api import ROUTES
from blindlab.studio.library import Library
from blindlab.studio.request import File, Request, Studio

ADDRESS, PORT = "127.0.0.1", 8321
_STATIC = Path(__file__).parent / "static"
_KINDS = {
    ".html": "text/html",
    ".css": "text/css",
    ".js": "text/javascript",
    ".svg": "image/svg+xml",
}
_RANGE = re.compile(r"bytes=(\d*)-(\d*)")
_BODY_LIMIT = 16 << 20
_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self';"
        " media-src 'self'; frame-src 'self';"
        " connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}
# Ajanın yazdığı sayfa: betik çalışmaz, ağa çıkamaz, Studio'nun adresini ve verisini kullanamaz.
_LOCKED = {
    "Content-Security-Policy": (
        "sandbox; default-src 'none'; style-src 'unsafe-inline' data:; img-src data:;"
        " font-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
    ),
}


def serve(folder: Path, *others: Path) -> None:
    """Ctrl+C gelene kadar çalışır. Kapanırken açık deneyleri durdurur, kapları kalmaz."""
    studio = Studio(Library(folder, *others))
    server = open_server(studio)
    address = f"http://{ADDRESS}:{server.server_port}"
    print(f"{PRODUCT_NAME} Studio: {address}\nKapatmak için Ctrl+C", flush=True)
    webbrowser.open(address)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        if studio.sessions.close():
            print("\nÇalışan deney durduruldu, kaldığı yerden devam edebilir.", file=sys.stderr)


def open_server(studio: Studio, port: int = PORT) -> ThreadingHTTPServer:
    handler = type("Handler", (_Handler,), {"studio": studio})
    try:
        return ThreadingHTTPServer((ADDRESS, port), handler)
    except OSError:  # kapı dolu, büyük ihtimalle başka bir Studio açık
        return ThreadingHTTPServer((ADDRESS, 0), handler)


class _Handler(BaseHTTPRequestHandler):
    studio: Studio
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        self._answer("GET")

    def do_POST(self) -> None:
        self._answer("POST")

    def _answer(self, method: str) -> None:
        url = urlsplit(self.path)
        try:
            if problem := self._stranger(method):
                self._error(HTTPStatus.FORBIDDEN, problem)
            elif url.path.startswith("/api/"):
                self._api(method, url.path, dict(parse_qsl(url.query, keep_blank_values=True)))
            else:
                self._static(url.path)
        except EvalError as exc:
            self._error(HTTPStatus.BAD_REQUEST, str(exc))
        except (KeyError, TypeError, ValueError):
            traceback.print_exc()
            self._error(HTTPStatus.BAD_REQUEST, "İstek eksik veya bozuk geldi")
        except ConnectionError:  # tarayıcı sekmesi kapandı
            self.close_connection = True
        except OSError as exc:
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, f"Dosya işlemi yapılamadı: {exc}")
        except Exception:
            traceback.print_exc()
            message = "Beklenmeyen bir hata oldu. Ayrıntısı Studio'nun terminalinde."
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, message)

    def _stranger(self, method: str) -> str:
        """Açık bir web sitesi, tarayıcı üzerinden bu adrese istek gönderebilir.

        Ad denetimi, kendi adını bu bilgisayara yönlendiren siteyi de durdurur (DNS rebinding).
        """
        own = {f"{name}:{self.server.server_port}" for name in (ADDRESS, "localhost")}
        if self.headers.get("Host") not in own:
            return "Studio yalnızca bu bilgisayardan açılır"
        origin = self.headers.get("Origin")
        if origin is not None and origin.removeprefix("http://") not in own:
            return "Bu istek başka bir siteden geldi"
        if self.headers.get("Sec-Fetch-Site", "none") not in ("same-origin", "none"):
            # Adres çubuğundan veya bir bağlantıdan açılan sayfanın kendisi veri taşımaz.
            if method != "GET" or urlsplit(self.path).path.startswith("/api/"):
                return "Bu istek başka bir siteden geldi"
        if method == "POST" and self.headers.get_content_type() != "application/json":
            return "İstek JSON olmalı"
        return ""

    def _api(self, method: str, path: str, query: dict[str, str]) -> None:
        for known, address, handler in ROUTES:
            if known == method and (found := address.fullmatch(path)):
                key = found[1] if found.groups() else None
                self._reply(handler(Request(self.studio, key, query, self._body(method))))
                return
        self._error(HTTPStatus.NOT_FOUND, "Böyle bir adres yok")

    def _body(self, method: str) -> dict:
        if method != "POST":
            return {}
        size = int(self.headers.get("Content-Length", 0))
        if not 0 <= size <= _BODY_LIMIT:
            self.close_connection = True
            raise ValueError("istek çok büyük")
        body = json.loads(self.rfile.read(size) or b"{}")
        if not isinstance(body, dict):
            raise TypeError("istek bir nesne olmalı")
        return body

    def _static(self, path: str) -> None:
        if path == "/theme.css":
            self._send(HTTPStatus.OK, "text/css; charset=utf-8", theme.stylesheet().encode())
            return
        if path == "/logo.svg":
            self._send(HTTPStatus.OK, _KINDS[".svg"], theme.LOGO.read_bytes())
            return
        name = "index.html" if path == "/" else path.lstrip("/")
        file = (_STATIC / name).resolve()
        if not file.is_relative_to(_STATIC.resolve()) or not file.is_file():
            self._error(HTTPStatus.NOT_FOUND, "Böyle bir sayfa yok")
            return
        content = file.read_bytes()
        if name == "index.html":
            content = content.replace(b"<!-- theme -->", theme.SWITCH.encode())
            content = content.replace(b"<!-- brand -->", theme.brand().encode())
            content = content.replace(b"<!-- product -->", PRODUCT_NAME.encode())
        self._send(HTTPStatus.OK, f"{_KINDS[file.suffix]}; charset=utf-8", content)

    def _reply(self, answer: dict | File) -> None:
        if isinstance(answer, File):
            self._file(answer)
        else:
            self._json(HTTPStatus.OK, answer)

    def _file(self, file: File) -> None:
        """Tarayıcı videoyu parça parça ister, istenen aralık verilmezse Safari hiç oynatmaz."""
        headers = {"Accept-Ranges": "bytes"}
        if file.locked:
            headers |= _LOCKED
        if file.disposition:
            headers["Content-Disposition"] = file.disposition
        size, asked = len(file.content), _RANGE.fullmatch(self.headers.get("Range", ""))
        if not asked or not any(asked.groups()):
            self._send(HTTPStatus.OK, file.kind, file.content, headers)
            return
        first, last = asked.groups()
        start = int(first) if first else max(0, size - int(last))
        end = min(int(last), size - 1) if first and last else size - 1
        if start > end:
            headers["Content-Range"] = f"bytes */{size}"
            self._send(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, file.kind, b"", headers)
            return
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        part = file.content[start : end + 1]
        self._send(HTTPStatus.PARTIAL_CONTENT, file.kind, part, headers)

    def _error(self, status: HTTPStatus, message: str) -> None:
        self.close_connection = True  # okunmamış gövde sonraki isteğe karışmasın
        self._json(status, {"error": message})

    def _json(self, status: HTTPStatus, data: dict) -> None:
        self._send(status, "application/json", json.dumps(data, ensure_ascii=False).encode())

    def _send(
        self, status: HTTPStatus, kind: str, content: bytes, headers: dict[str, str] | None = None
    ) -> None:
        self.send_response(status)
        for name, value in (_HEADERS | (headers or {})).items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *args: object) -> None:
        """Terminal yalnızca adresi ve hataları gösterir."""
