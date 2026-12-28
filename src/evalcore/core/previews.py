"""HTML çıktısının kilitli önizlemesi: tek başına açılan, hiçbir yere bağlanmayan bir kopya.

Önizlemeyi tarayıcı kilitler (Studio'nun `LOCKED` başlığı): betik çalışmaz, ağ kapalıdır. Kilitli
sayfa yanındaki stil, görsel ve yazı tipi dosyalarını da isteyemez. Bunlar burada sayfanın içine
konur, yoksa iki site de bozuk görünür ve karşılaştırma yanıltır.
"""

from __future__ import annotations

import posixpath
import re
from base64 import b64encode
from collections.abc import Callable
from html import escape
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

from evalcore.core.inspection import PICTURES

SVG = {".svg": "image/svg+xml"}
_STYLE = {".css": "text/css"}
_FONTS = {".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf"}
_EMBEDDED = PICTURES | SVG | _STYLE | _FONTS
_CSS_URL = re.compile(
    r"""url\(\s*(["']?)(?P<url>[^"')]{1,2000})\1\s*\)|(?<=@import)\s*(["'])(?P<sheet>[^"']{1,2000})\3""",
    re.IGNORECASE,
)
# Görsel adresi taşıyan özellikler. `srcset` ayrı işlenir.
_PICTURES = {"img": ("src",), "video": ("poster",), "image": ("href", "xlink:href")}
_LINKS = ("href", "xlink:href")
_TOTAL_LIMIT = 64 << 20  # bayt. Birbirini çağıran stiller sayfayı sınırsız büyütemesin

Load = Callable[[str], bytes | None]  # aynı teslimdeki dosya, yoksa None


def standalone(page: str, name: str, load: Load) -> str:
    """`name`, sayfanın teslimdeki yoludur."""
    embed = _Embedder(load)
    page = embed.styles(page, name)
    tags = _Tags(page, lambda value: embed.address(value, name))
    return tags.rewritten()


class _Embedder:
    def __init__(self, load: Load) -> None:
        self.load = load
        self.left = _TOTAL_LIMIT

    def address(self, value: str, owner: str, within: tuple[str, ...] = ()) -> str | None:
        """Dosyanın içeriğini taşıyan adres. Teslimde bulunmayan dosyada None.

        `within`, bu dosyayı çağıran stil dosyalarıdır. Biri kendini çağırırsa döngü burada biter.
        """
        try:
            url = urlsplit(value.strip())
        except ValueError:
            return None
        path = unquote(url.path)
        kind = _EMBEDDED.get(PurePosixPath(path).suffix.lower())
        if url.scheme or url.netloc or not kind or self.left < 0:
            return None
        folder = posixpath.dirname(owner)
        # "/stil.css" sitenin kökünü gösterir, kök teslimin kendisi veya sayfanın klasörüdür.
        places = ["", folder] if path.startswith("/") else [folder]
        for place in places:
            found = posixpath.normpath(posixpath.join(place, path.lstrip("/")))
            if found not in within and (data := self.load(found)) is not None:
                if kind == _STYLE[".css"]:
                    style = data.decode("utf-8-sig", errors="replace")
                    data = self.styles(style, found, (*within, found)).encode()
                self.left -= len(data)
                if self.left < 0:
                    return None
                return f"data:{kind};base64,{b64encode(data).decode()}"
        return None

    def styles(self, text: str, owner: str, within: tuple[str, ...] = ()) -> str:
        def one(match: re.Match[str]) -> str:
            address = self.address(match["url"] or match["sheet"], owner, within)
            return f" url({address})" if address else match[0]

        return _CSS_URL.sub(one, text)


class _Tags(HTMLParser):
    """Yalnızca değişen etiketi yeniden yazar, sayfanın kalanı olduğu gibi durur."""

    def __init__(self, page: str, address: Callable[[str], str | None]) -> None:
        super().__init__()
        self.page, self.address = page, address
        self.lines = [0]
        for line in page.split("\n"):
            self.lines.append(self.lines[-1] + len(line) + 1)
        self.changes: list[tuple[int, int, str]] = []

    def rewritten(self) -> str:
        self.feed(self.page)
        self.close()
        parts, end = [], 0
        for start, stop, tag in self.changes:
            parts += [self.page[end:start], tag]
            end = stop
        return "".join([*parts, self.page[end:]])

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        wanted = self._attributes(tag, attrs)
        if wanted == attrs:
            return
        line, column = self.getpos()
        start, raw = self.lines[line - 1] + column, self.get_starttag_text()
        written = "".join(
            f" {name}" if value is None else f' {name}="{escape(value)}"' for name, value in wanted
        )
        closing = " /" if raw.endswith("/>") else ""
        self.changes.append((start, start + len(raw), f"<{tag}{written}{closing}>"))

    def _attributes(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> list[tuple[str, str | None]]:
        given = dict(attrs)
        if tag in ("a", "area"):
            # Tıklanınca önizleme başka sayfaya gitmesin.
            return [
                (name, "#" if name in _LINKS and not (value or "#").startswith("#") else value)
                for name, value in attrs
            ]
        if tag == "link" and given.get("href"):
            found = self.address(given["href"])
            kept = [(name, value) for name, value in attrs if name != "href"]
            return [*kept, ("href", found)] if found else kept
        found = {
            name: address
            for name in _PICTURES.get(tag, ())
            if given.get(name) and (address := self.address(given[name]))
        }
        if tag in ("img", "source") and given.get("srcset") and "data:" not in given["srcset"]:
            # Kilitli sayfa listedeki dosyaları isteyemez. İlk bulunan içine konur, yoksa liste
            # kalkar ki tarayıcı `src` içindeki görsele dönsün.
            names = [part.split()[0] for part in given["srcset"].split(",") if part.strip()]
            found["srcset"] = next(filter(None, map(self.address, names)), None)
        changed = [(name, found.get(name, value)) for name, value in attrs]
        return [pair for pair in changed if pair != ("srcset", None)]
