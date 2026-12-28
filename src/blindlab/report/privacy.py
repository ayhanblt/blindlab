"""Paylaşılan rapora girecek metinden kişisel klasör yolunu ve anahtara benzeyen değerleri siler.

Motor bildiği giriş bilgisini kaydederken zaten siler (`runner/masking.py`). Buradaki ikinci
süzgeç biçime bakar: hata mesajı, test çıktısı ve hakem gerekçesi her şeyi içerebilir.
"""

from __future__ import annotations

import re
from pathlib import Path

PATH = "[klasör]"
SECRET = "[gizlendi]"

_KEY = re.compile(
    r"""
      -----BEGIN[ ][A-Z ]*PRIVATE[ ]KEY-----.*?(?:-----END[ ][A-Z ]*PRIVATE[ ]KEY-----|$)
    | \bsk-[\w-]{16,}                       # Anthropic, OpenAI
    | \bAIza[\w-]{30,} | \bya29\.[\w.-]+    # Google
    | \bgh[a-z]_\w{20,} | \bgithub_pat_\w{20,} | \bglpat-[\w-]{16,}
    | \bxox[a-z]-[\w-]{10,} | \bnpm_\w{20,} | \bhf_\w{20,}
    | \b(?:AKIA|ASIA)[A-Z0-9]{16}\b
    | \beyJ[\w-]+\.[\w-]+\.[\w-]*           # JWT
    """,
    re.X,
)
# "API_KEY=değer", "password: değer", "Bearer değer", "https://ad:şifre@adres"
_NAMED = re.compile(
    r"""(?ix)
    ( (?:api[_-]?key | [_-]key | token | secret | password | passwd) ["']? \s* [=:] \s* ["']?
    | \bbearer \s+ | \bbasic \s+ | ://[^\s/:@]* : (?=[^\s/@]+@) )
    ( [^\s"'@,;]{8,} | (?<=:)[^\s/@]+(?=@) )
    """
)
_LONG = re.compile(r"(?<![\w+=-])[\w+=-]{32,}")
# Kabın kendi ev klasörü (/home/agent) kişisel değildir.
_HOMES = r"""
    (?:/System/Volumes/Data|/host_mnt|/mnt/[a-z])?/Users/(?=[^\s/])
    | (?<![\w.-])(?:/mnt/[a-z])?/home/(?!agent\b)(?=[^\s/])
    | (?<![\w.-])/Volumes/(?=[^\s/])
    | (?<![\w.-])(?:/private)?/var/folders/
    | \b[A-Za-z]:[\\/]+Users[\\/]+
"""
# Yolun devamı. Klasör adında noktalama ve kelime içinde kesme işareti olabilir, yolu boşluk veya
# tırnak bitirir. Boşluktan sonraki kelimelerde yine `/` geçiyorsa ve araya iki nokta girmediyse
# onlar da yoldur. Şüphede kalınca fazlası silinir.
_LETTER = r"""(?:[^\s"'`<>|] | (?<=\w)'(?=\w))"""
_WORD = r"""(?:[^\s"'`<>|/\\] | (?<=\w)'(?=\w))+"""
_REST = rf"{_LETTER}*(?:(?:(?<!:)[ ]{_WORD})+[/\\]{_LETTER}*)*"
_QUOTED = r"""(?:(?!\1). | (?<=\w)'(?=\w)){0,4096}"""


class Redactor:
    def __init__(self, *private: Path) -> None:
        """`private`, biçiminden tanınmayabilecek klasörlerdir (ör. deneyin kendi klasörü)."""
        known = sorted({str(path) for path in private if path != Path(path.anchor)}, key=len)
        literal = "|".join(re.escape(path) for path in reversed(known))
        starts = f"{literal} | {_HOMES}" if literal else _HOMES
        self._path = re.compile(f"(?:{starts}){_REST}", re.X)
        # Tırnakla açılan yolun bittiği yer bellidir: kapanan tırnak.
        self._quoted = re.compile(rf"([\"'`])(?:{starts}){_QUOTED}\1", re.X)

    def __call__(self, text: str) -> str:
        text = _KEY.sub(SECRET, text)
        text = _NAMED.sub(lambda found: found[1] + SECRET, text)
        text = _LONG.sub(lambda found: SECRET if _random(found[0]) else found[0], text)
        text = self._quoted.sub(lambda found: found[1] + PATH + found[1], text)
        return self._path.sub(PATH, text)


def _random(value: str) -> bool:
    """Görev ve kol adı küçük harflidir. Anahtar karışık harfli veya onaltılık yazılır."""
    mixed = value.upper() != value != value.lower()
    hexadecimal = re.fullmatch(r"[0-9a-fA-F]+", value)
    return sum(map(str.isdigit, value)) >= 3 and bool(mixed or hexadecimal)
