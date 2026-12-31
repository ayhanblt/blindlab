"""Kabın içinde çalışan sahte Gemini API'si. `gemini` ve `agy` gerçek halleriyle buna bağlanır.

CALLS içindeki araç çağrılarını sırayla ister, sonra kararı yazar. CLI'ın modele gönderdiklerini
stderr'e tek satır JSON olarak yazar.
"""

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

calls = json.loads(os.environ["CALLS"])
ANSWER = {"text": '{"winner": "tie", "reason": "sahte"}'}
USAGE = {"promptTokenCount": 10, "candidatesTokenCount": 5, "totalTokenCount": 15}


class Api(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self._body())
        print(json.dumps({"model_request": body}), file=sys.stderr, flush=True)
        part = ANSWER
        if body.get("tools") and calls:
            name, args = calls.pop(0)
            call = {"name": name, "args": args, "id": f"c{len(calls)}"}
            part = {"functionCall": call, "thoughtSignature": "c2ln"}
        content = {"role": "model", "parts": [part]}
        candidate = {"content": content, "finishReason": "STOP", "index": 0}
        data = json.dumps({"candidates": [candidate], "usageMetadata": USAGE})
        if "alt=sse" in self.path:
            data = f"data: {data}\r\n\r\n"
        self.send_response(200)
        self.send_header("Content-Length", str(len(data.encode())))
        kind = "text/event-stream" if "alt=sse" in self.path else "application/json"
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(data.encode())

    def _body(self):
        if "chunked" not in self.headers.get("Transfer-Encoding", ""):
            return self.rfile.read(int(self.headers["Content-Length"]))
        data = b""
        while size := int(self.rfile.readline(), 16):
            data += self.rfile.read(size)
            self.rfile.readline()
        self.rfile.readline()
        return data


HTTPServer(("127.0.0.1", 8099), Api).serve_forever()
