"""Deney Kur'daki "AI ile Hazırla" sohbeti. Yalnızca bellekte durur, Studio kapanınca silinir."""

from __future__ import annotations

import threading
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path

from blindlab.core import environment, proposals
from blindlab.core.assistant import Answer, Message
from blindlab.core.proposals import File
from blindlab.errors import EvalError
from blindlab.studio import worker
from blindlab.studio.background import Background


class Turn(Background):
    """CLI'a sorulan tek soru."""

    def __init__(self, chat: Chat, program: str, question: Message) -> None:
        self.chat, self.question = chat, question
        messages = (*chat.messages, question)
        super().__init__(worker.converse, chat.root, program, messages, chat.files)

    def _follow(self, event: Answer) -> None:
        self.chat.answered(self.question, event)


class Chat:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.program: str | None = None
        self.messages: tuple[Message, ...] = ()  # yanıtı gelmiş olanlar
        self.files: tuple[File, ...] = ()  # önerilmiş, henüz uygulanmamış
        self.turn: Turn | None = None
        self._base = ""  # son öneri istendiğinde deney tanımının özeti
        self._lock = threading.Lock()

    def send(self, program: str, text: str) -> None:
        if not text.strip():
            raise EvalError("Mesaj boş")
        if not environment.programs().get(program):
            raise EvalError(
                f"'{program}' bu bilgisayarda kurulu değil veya sohbette kullanılamıyor"
            )
        with self._lock:
            self._require_idle()
            self.program = program
            self.turn = Turn(self, program, Message("user", text.strip()))

    def answered(self, question: Message, answer: Answer) -> None:
        with self._lock:
            paths = tuple(file.path for file in answer.files)
            reply = Message("assistant", answer.reply, paths)
            self.messages = (*self.messages, question, reply)
            if answer.files:  # yalnızca konuşan yanıt, bekleyen taslağı silmez
                self.files, self._base = answer.files, answer.base

    def apply(self, paths: Iterable[str], seen: str) -> None:
        with self._lock:
            self._require_idle()
            chosen = set(paths)
            proposals.apply(self.root, self.files, self._base, chosen, seen)
            self.files = tuple(file for file in self.files if file.path not in chosen)

    def clear(self) -> None:
        with self._lock:
            self._require_idle()
            self.messages, self.files, self.turn = (), (), None

    def stop(self) -> None:
        if self.turn:
            self.turn.stop()

    def view(self) -> dict:
        with self._lock:
            turn, files, base = self.turn, self.files, self._base
            messages = [asdict(message) for message in self.messages]
        active = bool(turn and turn.active)
        return {
            "program": self.program,
            "messages": messages,
            "turn": turn and turn.view() | {"question": turn.question.text},
            # Yanıt beklenirken eski taslak uygulanamaz, her saniye yeniden hesaplanmaz.
            "preview": asdict(proposals.preview(self.root, files, base))
            if files and not active
            else None,
        }

    def _require_idle(self) -> None:
        if self.turn and self.turn.active:
            raise EvalError("Önceki mesajın yanıtı bekleniyor. Bitmesini bekle veya durdur.")
