"""Studio sunucusunu boş bir kapıda açar ve ona tarayıcı gibi istek gönderir."""

import json
import threading
from contextlib import contextmanager
from http.client import HTTPConnection
from urllib.parse import urlencode

from blindlab.studio.library import Library
from blindlab.studio.request import Studio
from blindlab.studio.server import ADDRESS, open_server


class Client:
    def __init__(self, port, studio):
        self.port, self.studio = port, studio

    def raw(self, method, path, body=None, **headers):
        """Durum, başlıklar ve içerik. Başlık adındaki alt çizgi tire olur."""
        connection = HTTPConnection(ADDRESS, self.port, timeout=30)
        try:
            names = {name.replace("_", "-"): value for name, value in headers.items()}
            connection.request(method, path, body, names)
            answer = connection.getresponse()
            return answer.status, answer.headers, answer.read()
        finally:
            connection.close()

    def get(self, path, /, **query):
        status, _, content = self.raw("GET", f"/api/{path}?{urlencode(query)}")
        return status, json.loads(content)

    def post(self, path, /, **body):
        kind = {"Content_Type": "application/json"}
        status, _, content = self.raw("POST", f"/api/{path}", json.dumps(body), **kind)
        return status, json.loads(content)


@contextmanager
def opened(folder):
    studio = Studio(Library(folder))
    server = open_server(studio, 0)
    thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
    thread.start()
    try:
        yield Client(server.server_port, studio)
    finally:
        server.shutdown()
        server.server_close()
        studio.sessions.close()
        thread.join()
