"""Ücret harcamayan Jev servisi: yalnızca bu bilgisayarda dinler, isteği kurala göre yanıtlar."""

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer

KEY = "deneme-" * 3 + "jev"  # uydurma değer


class Jev:
    def __init__(self, answer):
        self.answer = answer  # istek → (durum, yanıt) veya yalnızca yanıt
        self.requests, self.headers, self.port = [], [], 0

    @property
    def endpoint(self):
        return f"http://127.0.0.1:{self.port}/v1/decisions"

    def section(self):
        return f'\n[jev]\nmodel = "jm"\nendpoint = "{self.endpoint}"\nkey = "SAHTE_JEV"\n'


def nouls(cost=0.001, **chances):
    """Madde → evet olasılığı."""
    answers = {name.replace("_", "-"): {"type": "noul", "noul": p} for name, p in chances.items()}
    usage = {"cost": cost, "input_tokens": 100, "output_tokens": 5}
    return {"model": "jm-20261227", "answers": answers, "usage": usage}


@contextmanager
def serving(answer):
    fake = Jev(answer)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            fake.requests.append(request)
            fake.headers.append(dict(self.headers))
            found = fake.answer(request)
            status, body = found if isinstance(found, tuple) else (200, found)
            data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
            self.send_response(status)
            if status in (301, 302, 307, 308):
                self.send_header("Location", body)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    fake.port = server.server_port
    thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
    thread.start()
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
