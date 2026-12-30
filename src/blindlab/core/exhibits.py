"""İnsan hakeminin göreceği iki teslim: önce üretilen çıktılar, istenirse kod.

Kol adı, model, süre, maliyet, test sonucu ve AI hakeminin kararı burada hiç bulunmaz. Dosyalar
AI hakemininkiyle aynı ayıklamadan geçer.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import PurePosixPath

from blindlab.core import clips
from blindlab.core.experiment import Experiment
from blindlab.core.inspection import PICTURES
from blindlab.core.previews import SVG, standalone
from blindlab.core.records import read_current, read_record
from blindlab.core.reviews import Review
from blindlab.core.sides import blind_side
from blindlab.core.traces import locate
from blindlab.errors import EvalError
from blindlab.runner.materials import LOGS, SIDES, Side, is_text
from blindlab.runner.pieces import DELIVERY, Piece, pieces, read_pieces

VIDEOS = clips.VIDEOS | {".mov": "video/quicktime"}
_OFFICE = "application/vnd.openxmlformats-officedocument"
DOCUMENTS = {
    ".pdf": "application/pdf",
    ".xlsx": f"{_OFFICE}.spreadsheetml.sheet",
    ".docx": f"{_OFFICE}.wordprocessingml.document",
    ".pptx": f"{_OFFICE}.presentationml.presentation",
    ".ods": "application/vnd.oasis.opendocument.spreadsheet",
    ".odt": "application/vnd.oasis.opendocument.text",
    ".odp": "application/vnd.oasis.opendocument.presentation",
}
_TABLES = (".csv", ".tsv")
_NOTES = (".md", ".txt")
_PAGES = (".html", ".htm")
# Makro taşıyabildiği için açılmayanlar. Aslında metinse "Kodu gör" altında okunur.
_UNSAFE = (".xls", ".xlsm", ".doc", ".docm", ".ppt", ".pptm")
_KINDS = ("picture", "video", "page", "table", "document", "text")  # ekrandaki sıra
_ROWS, _COLUMNS, _LENGTH, _FILES = 100, 30, 20_000, 60


@dataclass(frozen=True)
class Opened:
    """Ekranda açılan bir dosya."""

    kind: str
    content: bytes
    saved: bool = False  # sayfada görünmez, indirilir
    locked: bool = False  # içinde betik olabilir, tarayıcı kilitleyerek açmalı


def exhibit(experiment: Experiment, review: Review) -> dict:
    """Çiftin ekranda ilk görünen hali."""
    task = next(task for task in experiment.tasks if task.id == review.task)
    sides = {letter: _exhibit_side(*_side(experiment, review, letter)) for letter in SIDES}
    return {"id": review.id, "prompt": task.prompt.strip(), "sides": sides}


def source_code(experiment: Experiment, review: Review) -> dict:
    """Ajanın yazdığı metin dosyaları. Tablo ve notlar zaten okunur halde görünür."""
    found = {}
    for letter in SIDES:
        side, changes = _side(experiment, review, letter)
        wanted = [piece for piece in _written(side, changes) if _is_code(piece)]
        contents = read_pieces(side, wanted[:_FILES])
        texts = [_text(data) | {"name": p.name} for p, data in contents if is_text(data)]
        found[letter] = {"files": texts, "more": max(0, len(wanted) - _FILES)}
    return found


def exhibit_file(
    experiment: Experiment, review: Review, letter: str, place: str, name: str
) -> Opened:
    """Görsel, video, sayfa veya belge."""
    if letter not in SIDES:
        raise EvalError("Böyle bir dosya yok")
    side, changes = _side(experiment, review, letter)
    for piece in _outputs(side, changes):
        if (piece.place, piece.name) == (place, name):
            suffix = _suffix(name)
            if suffix in _PAGES:
                page = standalone(_decode(_read(side, piece)), name, _neighbours(side, place))
                return Opened("text/html; charset=utf-8", page.encode(), locked=True)
            if kind := (PICTURES | SVG | VIDEOS | DOCUMENTS).get(suffix):
                saved = suffix in DOCUMENTS and suffix != ".pdf"
                return Opened(kind, _read(side, piece), saved, locked=suffix in SVG)
    raise EvalError("Böyle bir dosya yok")


def _read(side: Side, piece: Piece) -> bytes:
    return next(data for _, data in read_pieces(side, [piece]))


def _neighbours(side: Side, place: str) -> Callable[[str], bytes | None]:
    """Sayfanın yanındaki dosyalar. Kolun kendi dosyaları burada da yoktur."""
    known = {piece.name: piece for piece in pieces(side) if piece.place == place}

    @cache  # aynı görsel sayfada çok kez geçebilir
    def load(name: str) -> bytes | None:
        if name in known:
            return _read(side, known[name])
        original = side.restored.get(name) if place == DELIVERY else None
        return original and original.read_bytes()

    return load


def _side(experiment: Experiment, review: Review, letter: str) -> tuple[Side, dict]:
    """Teslim ve ajanın değiştirdikleri. Kolun kendi dosyaları ikisinde de yoktur."""
    arm_id = review.shown[SIDES.index(letter)]
    task = next(task for task in experiment.tasks if task.id == review.task)
    arm = next(arm for arm in experiment.arms if arm.id == arm_id)
    place = review.task, arm_id, review.repeat
    runs = read_current(experiment.results)["runs"]
    run = next(run for run in runs if (run["task"], run["arm"], run["repeat"]) == place)
    side, _ = blind_side(experiment, task, arm, run)
    changes = read_record(locate(experiment.results, run)[0])["changes"]
    visible = {piece.name for piece in pieces(side) if piece.place == DELIVERY}
    shown = {kind: [n for n in changes[kind] if n in visible] for kind in ("added", "changed")}
    shown["deleted"] = [name for name in changes["deleted"] if name not in side.hidden]
    return side, shown


def _exhibit_side(side: Side, changes: dict) -> dict:
    outputs = []
    found = _outputs(side, changes)
    readable = [piece for piece in found if _kind(piece) in ("table", "text")]
    contents = dict(read_pieces(side, readable))
    for piece in found:
        kind = _kind(piece)
        output = {"kind": kind, "place": piece.place, "name": piece.name}
        if kind == "table":
            output |= _table(contents[piece], _suffix(piece.name)) or {"kind": "text"}
        if output["kind"] == "text":
            output |= _text(contents[piece])
        outputs.append(output)
    outputs.sort(key=lambda o: (_KINDS.index(o["kind"]), o["place"] == DELIVERY, o["name"]))
    return {"changes": changes, "outputs": outputs, "closed": _closed(side, changes)}


def _closed(side: Side, changes: dict) -> list[str]:
    """Ekranda açılamayan çıktılar. Gizlenirse kullanıcı görmediğini bilmeden karar verir."""
    evidence = [piece for piece in pieces(side) if piece.place != DELIVERY]
    left = [piece for piece in (*evidence, *_written(side, changes)) if _kind(piece) is None]
    return sorted(
        piece.name
        for piece, data in read_pieces(side, left)
        if piece.place != DELIVERY or _suffix(piece.name) in _UNSAFE or not is_text(data)
    )


def _outputs(side: Side, changes: dict) -> list[Piece]:
    evidence = [piece for piece in pieces(side) if piece.place != DELIVERY]
    return [piece for piece in (*evidence, *_written(side, changes)) if _kind(piece)]


def _written(side: Side, changes: dict) -> list[Piece]:
    names = {*changes["added"], *changes["changed"]}
    return [piece for piece in pieces(side) if piece.place == DELIVERY and piece.name in names]


def _kind(piece: Piece) -> str | None:
    """None: çıktı değil, kod veya tanınmayan dosya."""
    suffix = _suffix(piece.name)
    if suffix in PICTURES or suffix in SVG:
        return "picture"
    if suffix in _PAGES:
        return "page"
    if suffix in VIDEOS:
        return "video"
    if suffix in _TABLES:
        return "table"
    if suffix in DOCUMENTS:
        return "document"
    printed = piece.place != DELIVERY and piece.name in LOGS
    return "text" if suffix in _NOTES or printed else None


def _is_code(piece: Piece) -> bool:
    return _kind(piece) is None or _suffix(piece.name) in (*SVG, *_PAGES)


def _table(data: bytes, suffix: str) -> dict | None:
    """Okunamayan tablo None'dır, metin olarak gösterilir."""
    text = _decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:_LENGTH], ",;\t|")
    except csv.Error:
        dialect = csv.excel_tab if suffix == ".tsv" else csv.excel
    rows = []
    try:
        for row in csv.reader(io.StringIO(text, newline=""), dialect):
            if row:
                rows.append(row)
    except csv.Error:
        return None
    if not rows:
        return None
    wide = max(map(len, rows)) > _COLUMNS
    shown = [[cell[:300] for cell in row[:_COLUMNS]] for row in rows[: _ROWS + 1]]
    return {"rows": shown, "count": len(rows), "cut": wide or len(rows) > _ROWS + 1}


def _text(data: bytes) -> dict:
    text = _decode(data)
    return {"text": text[:_LENGTH], "cut": len(text) > _LENGTH}


def _decode(data: bytes) -> str:
    """Excel, Türkçe tabloyu çoğu zaman Windows kodlamasıyla kaydeder."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1254", errors="replace")


def _suffix(name: str) -> str:
    return PurePosixPath(name).suffix.lower()
