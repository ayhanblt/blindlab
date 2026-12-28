"""Raporun küçük HTML parçaları. `text`, metni sayfaya girmeden önce güvenli hale getirir."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from blindlab.report.marks import MARKS
from blindlab.report.text import Share

Text = Callable[[str], str]
_NUMBER = re.compile(r"[%$\d]")  # sayıyla başlayan hücre eş genişlikli yazılır


def section(title: str, body: str, *, card: bool = False) -> str:
    if not body:
        return ""
    body = f'<div class="card">{body}</div>' if card else body
    return f"<section><h2>{title}</h2>{body}</section>"


def table(head: list[str], rows: Iterable[str], text: Text) -> str:
    titles = "".join(f'<th scope="col">{text(title)}</th>' for title in head)
    return (
        f'<div class="scroll"><table><thead><tr>{titles}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def row(title: str, cells: Iterable[str], text: Text) -> str:
    return raw_row(titled(title, text), (cell(value, text) for value in cells))


def titled(value: str, text: Text) -> str:
    """ "ad (açıklaması)" biçimindeki yazının açıklaması ikinci satıra gelir."""
    main, found, basis = value.partition(" (")
    return f"{text(main)} <small>({text(basis)}</small>" if found else text(main)


def raw_row(title: str, cells: Iterable[str]) -> str:
    """Hücreleri önceden hazırlanmış satır."""
    shown = "".join(f"<td>{value}</td>" for value in cells)
    return f'<tr><th scope="row">{title}</th>{shown}</tr>'


def cell(value: str, text: Text) -> str:
    """ "değer (dayanağı)" biçimindeki hücrenin dayanağı ikinci satıra, oranın çubuğu alta gelir."""
    shown = titled(value, text)
    if not _NUMBER.match(value):
        shown = f'<span class="words">{shown}</span>'
    return shown + (_meter(value) if isinstance(value, Share) else "")


def items(lines: Iterable[str], kind: str = "") -> str:
    shown = "".join(f"<li>{line}</li>" for line in lines)
    attribute = f' class="{kind}"' if kind else ""
    return f"<ul{attribute}>{shown}</ul>" if shown else ""


def details(title: str, lines: list[str]) -> str:
    if not lines:
        return ""
    return f"<details open><summary>{title} ({len(lines)})</summary>{items(lines)}</details>"


def mark(name: str, hint: str = "") -> str:
    """Koşunun durum simgesi. `hint` güvenli hale getirilmiş açıklamadır."""
    label = f"{hint}: {MARKS[name].label}" if hint else MARKS[name].label
    return (
        f'<span class="mark {name}" role="img" aria-label="{label}" title="{label}">'
        f"{MARKS[name].icon}</span>"
    )


def legend(names: Iterable[str]) -> str:
    return items((f"{mark(name)}{MARKS[name].label}" for name in names), "legend")


def _meter(value: Share) -> str:
    kind = "meter harm" if value.harm else "meter"
    return (
        f'<svg class="{kind}" viewBox="0 0 100 4" preserveAspectRatio="none" aria-hidden="true">'
        '<rect class="track" width="100" height="4"/>'
        f'<rect class="fill" width="{float(value.value * 100):.1f}" height="4"/></svg>'
    )
