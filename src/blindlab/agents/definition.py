"""Bir CLI ajanının nasıl çalıştırılacağını TOML dosyasından okur."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath

from blindlab.agents.outputs import FORMATS
from blindlab.errors import EvalError

_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_BUILTIN = Path(__file__).parent / "builtin"
_PLACEHOLDER = re.compile(r"\{(prompt|model)\}")
_KEYS = {"command", "version", "network", "output", "login", "env", "credentials"}
_KEYS |= {"judge", "judge_env", "judge_home", "judge_index", "media", "provider", "assistant"}
_ASSISTANT = Path(__file__).parent / "assistant"  # sohbette komuta verilen yardımcı dosyalar
DEFAULT_JUDGE = ("claude", "claude-opus-5-6")
# Modelin adında geçen söz → ailesi. Bir ajan başka ailenin modelini de çalıştırabilir.
_FAMILIES = {"claude": "Anthropic", "gpt": "OpenAI", "gemini": "Google"}


@dataclass(frozen=True)
class Agent:
    name: str
    command: tuple[str, ...]
    version: tuple[str, ...]
    network: bool = True
    output: str | None = None
    login: tuple[str, ...] | None = None
    env: dict[str, str] = field(default_factory=dict)
    # Ortam değişkeninin adı → kullanıcıya gösterilen açıklaması. Biri yeterlidir.
    credentials: dict[str, str] = field(default_factory=dict)
    # Hakemken: komutu (yoksa `command`) ve metin dışında açabildiği dosya uzantıları.
    judge: tuple[str, ...] | None = None
    judge_env: dict[str, str] = field(default_factory=dict)  # `env` üstüne yazılır
    judge_home: dict[str, str] = field(default_factory=dict)  # ev klasöründeki yol → içerik
    judge_index: bool = False  # klasör listeleyemez, dosya listesi kabına konur
    media: tuple[str, ...] = ()
    provider: str | None = None  # model adından anlaşılmazsa ailesi
    # Studio'daki sohbette, kapta değil bu bilgisayarda çalışan araçsız komutu. Yalnızca yerleşik
    # tanımdaki kullanılır, deney klasöründeki tanım bilgisayarda komut çalıştıramaz.
    assistant: tuple[str, ...] | None = None

    @property
    def needs_model(self) -> bool:
        return any("{model}" in part for part in self.command)

    def as_judge(self) -> Agent:
        return replace(self, command=self.judge or self.command, env=self.env | self.judge_env)

    def assistant_command(self) -> tuple[str, ...]:
        """`{schema}` yanıtın biçimi, `{support}` yardımcı dosyaların klasörüdür."""
        schema = (_ASSISTANT / "answer.json").read_text(encoding="utf-8")
        values = (("{schema}", schema), ("{support}", str(_ASSISTANT)))
        command = self.assistant or ()
        for name, value in values:
            command = tuple(part.replace(name, value) for part in command)
        return command

    def family(self, model: str | None) -> str | None:
        name = (model or "").lower()
        return next((f for word, f in _FAMILIES.items() if word in name), self.provider)

    def invocation(self, prompt: str, model: str | None) -> tuple[tuple[str, ...], str | None]:
        """Argüman listesini ve stdin metnini döndürür.

        `{prompt}` komutta geçmiyorsa istem stdin'den verilir. Yer tutucular tek geçişte
        doldurulur, istemin içindeki `{model}` yazısı değişmez.
        """
        values = {"prompt": prompt, "model": model or ""}
        argv = tuple(_PLACEHOLDER.sub(lambda m: values[m[1]], part) for part in self.command)
        inline = any("{prompt}" in part for part in self.command)
        return argv, None if inline else prompt


def find_agent(folder: Path, name: str) -> Agent:
    """Deneyin kendi tanımını, yoksa yerleşik tanımı okur."""
    own, builtin = folder / f"{name}.toml", _BUILTIN / f"{name}.toml"
    return load_agent(builtin if builtin.is_file() and not own.exists() else own)


def available_agents(folder: Path) -> list[Agent]:
    """Deneyde kullanılabilecek ajanlar. Tanımı bozuk olan listeye girmez."""
    found = {path.stem for base in (folder, _BUILTIN) for path in base.glob("*.toml")}
    agents = []
    for name in sorted(found):
        try:
            agents.append(find_agent(folder, name))
        except EvalError:
            continue
    return agents


def builtin_agents() -> list[Agent]:
    return [load_agent(path) for path in sorted(_BUILTIN.glob("*.toml"))]


def load_agent(path: Path) -> Agent:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise EvalError(f"Ajan tanımı bulunamadı: {path}") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise EvalError(f"Ajan tanımı okunamadı: {path}: {exc}") from None
    if unknown := sorted(set(data) - _KEYS):
        raise EvalError(f"{path}: bilinmeyen alan: {', '.join(unknown)}")
    network = data.get("network", True)
    if not isinstance(network, bool):
        raise EvalError(f"{path}: 'network' true veya false olmalı")
    output = data.get("output")
    if output is not None and output not in FORMATS:
        raise EvalError(f"{path}: 'output' şunlardan biri olmalı: {', '.join(sorted(FORMATS))}")
    index = data.get("judge_index", False)
    if not isinstance(index, bool):
        raise EvalError(f"{path}: 'judge_index' true veya false olmalı")
    provider = data.get("provider")
    if provider is not None and not isinstance(provider, str):
        raise EvalError(f"{path}: 'provider' metin olmalı")
    return Agent(
        name=path.stem,
        command=read_argv(data, "command", str(path)),
        version=read_argv(data, "version", str(path)),
        network=network,
        output=output,
        login=read_argv(data, "login", str(path)) if "login" in data else None,
        env=read_env(data, "env", str(path)),
        credentials=read_env(data, "credentials", str(path)),
        judge=read_argv(data, "judge", str(path)) if "judge" in data else None,
        judge_env=read_env(data, "judge_env", str(path)),
        judge_home=_read_home(data, str(path)),
        judge_index=index,
        media=read_argv(data, "media", str(path)) if "media" in data else (),
        provider=provider,
        assistant=read_argv(data, "assistant", str(path)) if "assistant" in data else None,
    )


def read_env(data: dict, key: str, where: str) -> dict[str, str]:
    value = data.get(key, {})
    if not isinstance(value, dict) or not all(
        _ENV_NAME.fullmatch(name) and isinstance(text, str) for name, text in value.items()
    ):
        raise EvalError(f"{where}: '{key}' ad = \"metin\" çiftlerinden oluşmalı")
    return value


def _read_home(data: dict, where: str) -> dict[str, str]:
    value = data.get("judge_home", {})
    if not isinstance(value, dict) or not all(
        isinstance(text, str) and _inside_home(name) for name, text in value.items()
    ):
        raise EvalError(f"{where}: 'judge_home' ev klasörü içindeki yol = \"metin\" olmalı")
    return value


def _inside_home(name: str) -> bool:
    path = PurePosixPath(name)
    return bool(path.parts) and not path.is_absolute() and ".." not in path.parts


def read_argv(data: dict, key: str, where: str) -> tuple[str, ...]:
    value = data.get(key)
    if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
        raise EvalError(f"{where}: '{key}' metinlerden oluşan bir argüman listesi olmalı")
    if not value[0]:
        raise EvalError(f"{where}: '{key}' boş bir komutla başlıyor")
    return tuple(value)
