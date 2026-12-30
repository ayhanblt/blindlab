"""claude, codex ve gemini yerine geçen betikler. Gerçek model çağrılmaz.

Betik aldığı argümanları, soruyu ve klasörünü kaydeder. `yanit` dosyasındaki metni kendi CLI'ının
biçiminde yazar. `donuk` varsa bir çocuk işlem açıp bekler.
"""

import json
import sys

SCRIPT = """#!{python}
import json, os, subprocess, sys, time
from pathlib import Path
home, name = Path({home!r}), {name!r}
(home / "soru").write_text(sys.stdin.read())
(home / "cagri").write_text(json.dumps([sys.argv[1:], os.getcwd(), os.listdir()]))
if (home / "donuk").exists():
    child = subprocess.Popen(["sleep", "60"])
    (home / "surecler").write_text(f"{{os.getpid()}} {{child.pid}}")
    time.sleep(60)
if (home / "sel").exists():
    while True:
        print("x" * 65536)
text = (home / "yanit").read_text()
if (home / "hata").exists():
    print((home / "hata").read_text(), file=sys.stderr)
    sys.exit(3)
events = {{
    "claude": [{{"type": "result", "result": text, "is_error": False}}],
    "codex": [
        {{"type": "item.completed", "item": {{"type": "agent_message", "text": text}}}},
        {{"type": "turn.completed", "usage": {{}}}},
    ],
    "gemini": [
        {{"type": "message", "role": "assistant", "content": text}},
        {{"type": "result", "status": "success"}},
    ],
}}
for event in events[name]:
    print(json.dumps(event))
"""


class FakeCli:
    def __init__(self, home, programs, names):
        self.home = home
        for name in names:
            script = SCRIPT.format(python=sys.executable, home=str(home), name=name)
            (programs / name).write_text(script)
            (programs / name).chmod(0o755)

    def answers(self, reply="tamam", **files):
        """Dosya adındaki `__` klasör ayracıdır."""
        listed = [{"path": k.replace("__", "/"), "content": v} for k, v in files.items()]
        self.says(json.dumps({"reply": reply, "files": listed}))

    def proposes(self, files):
        self.says(json.dumps({"reply": "tamam", "files": files}))

    def says(self, text):
        (self.home / "yanit").write_text(text)

    def set(self, name, text=""):
        (self.home / name).write_text(text)

    @property
    def question(self):
        return (self.home / "soru").read_text()

    @property
    def call(self):
        return json.loads((self.home / "cagri").read_text())
