"""Deney dosyalarını yorumlarını ve düzenini koruyarak istenen içeriğe getirir.

Python'un kendi kütüphanesi TOML'u yalnızca okur. Burada yalnızca değişen satırlar yeniden yazılır,
sonuç geri okunup istenen içerikle karşılaştırılır. Aynı değilse dosyaya dokunulmaz.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, replace

from blindlab.errors import EvalError

ARMS = "arms"
TABLES = ("judge", "jev")  # kendi bölümü olan ayarlar


@dataclass(frozen=True)
class _Line:
    """Bir atama, yorum veya boş satır. Çok satırlı değer tek parçadır."""

    text: str
    key: str | None = None


@dataclass
class _Section:
    header: str = ""  # üstündeki yorumlarla birlikte başlık satırı. Dosyanın başında boştur
    name: str = ""
    lines: list[_Line] = field(default_factory=list)

    def render(self) -> str:
        return self.header + "".join(line.text for line in self.lines)

    def set(self, key: str, value: object) -> None:
        text = f"{key} = {_literal(value)}"
        for index, line in enumerate(self.lines):
            if line.key == key:
                self.lines[index] = _Line(f"{text}{_comment(line.text)}\n", key)
                return
        last = max((i for i, line in enumerate(self.lines) if line.key), default=-1)
        self.lines.insert(last + 1, _Line(f"{text}\n", key))

    def drop(self, key: str) -> None:
        self.lines = [line for line in self.lines if line.key != key]


def revise(text: str, target: dict, origins: list[int | None]) -> str:
    """`origins`, istenen her kolun dosyadaki eski sırasıdır, yeni kolda None."""
    old = tomllib.loads(text)
    if old == target:
        return text
    top, arms, rest = _split(text if text.endswith("\n") or not text else f"{text}\n")
    if len(arms) != len(old.get(ARMS, [])):
        raise _unsupported()
    skip = {ARMS, *TABLES}
    _amend(top, _without(old, skip), _without(target, skip))
    groups = []
    for origin, wanted in zip(origins, target[ARMS], strict=True):
        group = [_Section("\n[[arms]]\n", ARMS)] if origin is None else _copy(arms[origin])
        before = {} if origin is None else old[ARMS][origin]
        for key in [key for key in before if before[key] != wanted.get(key)]:
            group = [part for part in group if not _belongs(part, f"{ARMS}.{key}")]
        _amend(group[0], before, wanted)
        groups += group
    for name in TABLES:
        rest = _table(name, top, rest, old.get(name), target.get(name))
    return _render([top, *groups, *rest], target)


def revise_list(text: str, name: str, wanted: list[dict], origins: list[int | None]) -> str:
    """Yalnızca [[name]] bölümlerinden oluşan dosya. `origins`: bkz. `revise`."""
    old = tomllib.loads(text).get(name, [])
    if old == wanted:
        return text
    top, _, parts = _split(text if text.endswith("\n") or not text else f"{text}\n")
    if len(parts) != len(old):
        raise _unsupported()
    groups = []
    for origin, item in zip(origins, wanted, strict=True):
        known = [_Section(f"\n[[{name}]]\n", name)] if origin is None else _copy([parts[origin]])
        _amend(known[0], {} if origin is None else old[origin], item)
        groups += known
    return _render([top, *groups], {name: wanted}).lstrip("\n")


def _render(sections: list[_Section], target: dict) -> str:
    """Yazılacak metin. Geri okununca istenen içeriği vermiyorsa kullanılmaz."""
    text = "".join(section.render() for section in sections)
    try:
        same = tomllib.loads(text) == target
    except tomllib.TOMLDecodeError:
        same = False
    if not same:
        raise _unsupported()
    return text


def _table(
    name: str, top: _Section, rest: list[_Section], old: object, new: object
) -> list[_Section]:
    """`new` None ise bölüm kalkar, tablo değilse (ör. false) dosyanın başına yazılır."""
    if old == new:
        return rest
    if not isinstance(new, dict):
        top.drop(name) if new is None else top.set(name, new)
        return [_only_notes(part) if _belongs(part, name) else part for part in rest]
    top.drop(name)
    found = next((part for part in rest if part.name == name), None)
    if found is None:
        found = _Section(f"\n[{name}]\n", name)
        rest = [*rest, found]
    _amend(found, old if isinstance(old, dict) else {}, new)
    return rest


def _only_notes(section: _Section) -> _Section:
    """Kalkan bölümden geriye üstündeki ve içindeki yorumlar kalır, onları kullanıcı yazmıştır."""
    above = "".join(section.header.splitlines(keepends=True)[:-1])
    notes = above + "".join(line.text for line in section.lines if line.key is None)
    return _Section(f"{notes.rstrip()}\n" if notes.strip() else "")


def _amend(section: _Section, old: dict, new: dict) -> None:
    for key in old.keys() - new.keys():
        section.drop(key)
    for key, value in new.items():
        if key not in old or old[key] != value:
            section.set(key, value)


def _split(text: str) -> tuple[_Section, list[list[_Section]], list[_Section]]:
    """Dosyanın başı, her kolun bölümleri ve kalan bölümler."""
    top = _Section()
    arms: list[list[_Section]] = []
    rest: list[_Section] = []
    current = top
    for line in _statements(text):
        if not line.text.lstrip().startswith("["):
            current.lines.append(line)
            continue
        name = line.text.split("#")[0].strip().strip("[]").replace(" ", "")
        current, lead = _Section(name=name), _trailing_notes(current)
        current.header = lead + line.text
        if name == ARMS:
            arms.append([current])
        elif name.startswith(f"{ARMS}.") and arms:
            arms[-1].append(current)
        else:
            rest.append(current)
    return top, arms, rest


def _statements(text: str) -> list[_Line]:
    """Metni atamalara böler. Bir parça, kendi başına geçerli TOML olunca tamamlanmıştır."""
    found, waiting = [], ""
    for line in text.splitlines(keepends=True):
        waiting += line
        try:
            data = tomllib.loads(waiting)
        except tomllib.TOMLDecodeError:
            continue
        header = waiting.lstrip().startswith("[")
        found.append(_Line(waiting, None if header else next(iter(data), None)))
        waiting = ""
    if waiting:
        raise _unsupported()
    return found


def _trailing_notes(section: _Section) -> str:
    """Bölümün sonundaki boş satırdan sonraki yorumlar, sonraki bölümün üstüne yazılmıştır."""
    index = len(section.lines)
    while index and section.lines[index - 1].key is None:
        index -= 1
    notes = section.lines[index:]
    blank = next((i for i, line in enumerate(notes) if not line.text.strip()), len(notes))
    section.lines = section.lines[: index + blank]
    return "".join(line.text for line in notes[blank:])


def _comment(line: str) -> str:
    """Atamanın yanındaki yorum, önündeki boşlukla."""
    value = tomllib.loads(line)
    for index, char in enumerate(line):
        if char == "#":
            try:
                if tomllib.loads(line[:index]) == value:
                    before = line[:index]
                    return before[len(before.rstrip()) :] + line[index:].rstrip()
            except tomllib.TOMLDecodeError:
                continue
    return ""


def _literal(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(map(_string, value)) + "]"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k} = {_string(v)}" for k, v in value.items()) + " }"
    if "\n" in value:
        return f'"""\n{_escape(value, keep="\n\t")}"""'
    return _string(value)


def _string(value: str) -> str:
    return f'"{_escape(value)}"'


def _escape(value: str, keep: str = "") -> str:
    def one(char: str) -> str:
        if char in '\\"':
            return f"\\{char}"
        if char not in keep and (ord(char) < 32 or ord(char) == 127):
            return f"\\u{ord(char):04x}"
        return char

    return "".join(map(one, value))


def _belongs(section: _Section, name: str) -> bool:
    return section.name == name or section.name.startswith(f"{name}.")


def _copy(group: list[_Section]) -> list[_Section]:
    return [replace(part, lines=list(part.lines)) for part in group]


def _without(data: dict, keys: set[str]) -> dict:
    return {key: value for key, value in data.items() if key not in keys}


def _unsupported() -> EvalError:
    return EvalError(
        "Deney dosyası buradan düzenlenemeyen bir biçimde yazılmış. Dosya değiştirilmedi,"
        " bu değişikliği deney klasöründe elle yap."
    )
