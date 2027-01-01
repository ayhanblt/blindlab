"""Kör A/B'de karşılığı olmayan dosyanın açıklaması. Tarayıcının kullandığı dosya sınanır."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "src/blindlab/studio/static/js/pairing.js"
SHOW = """
const sides = JSON.parse(process.argv[1]);
const all = rows(sides);
const cell = (row) => (side) => row[side]?.name ?? absence(side, row, sides, all);
const said = all.map((row) => SIDES.map(cell(row)));
console.log(JSON.stringify(said));
"""
FILM = "evidence/film/files"
NONE = "Farklı adla kaydedilmiş bir karşılığı da görünmüyor."

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="tarayıcı kodu Node ile sınanır")


def _side(*outputs, changed=(), deleted=()):
    shown = [{"kind": kind, "place": place, "name": name} for kind, place, name in outputs]
    return {"outputs": shown, "changes": {"added": [], "changed": changed, "deleted": deleted}}


def _rows(a, b):
    code = SCRIPT.read_text(encoding="utf-8") + SHOW
    command = ["node", "--input-type=module", "-e", code, json.dumps({"A": a, "B": b})]
    return json.loads(subprocess.check_output(command, text=True))


def test_same_names_meet_and_different_names_are_not_called_missing():
    a = _side(("picture", FILM, "1-start-0.5s.png"), ("picture", FILM, "2-end.png"))
    b = _side(("picture", FILM, "1-start-0.6s.png"), ("picture", FILM, "2-end.png"))
    other = "tarafında bu adla kanıt dosyası yok. Başka adlı 1 görsel ayrı satırda gösteriliyor."
    assert _rows(a, b) == [
        ["1-start-0.5s.png", f"B {other}"],
        ["2-end.png", "2-end.png"],
        [f"A {other}", "1-start-0.6s.png"],
    ]


def test_a_missing_frame_is_missing_even_if_the_side_has_other_pictures():
    start, end = ("picture", FILM, "1-start.png"), ("picture", FILM, "3-end.png")
    found = _rows(_side(start, end), _side(start, ("picture", FILM, "2-dragging.png"), end))
    assert found == [
        ["1-start.png", "1-start.png"],
        ["3-end.png", "3-end.png"],
        [f"A tarafında bu kanıt dosyası yok. {NONE}", "2-dragging.png"],
    ]


def test_missing_untouched_and_deleted_files_are_told_apart():
    a = _side(
        ("document", "delivery", "rapor.pdf"),
        ("table", "delivery", "veri.csv"),
        ("text", "delivery", "OKU.md"),
        ("text", "evidence/film", "stderr.log"),
        changed=["veri.csv", "OKU.md"],
    )
    b = _side(("picture", "delivery", "grafik.png"), deleted=["OKU.md"])
    none = f"tarafında bu dosya yok. {NONE}"
    assert _rows(a, b) == [  # tür tür dizilir, B'nin görseli sona düşmez
        [f"A {none}", "grafik.png"],
        ["veri.csv", "B bu dosyayı değiştirmedi, başlangıçtaki hali duruyor."],
        ["rapor.pdf", f"B {none}"],
        ["OKU.md", "B bu dosyayı sildi."],
        ["stderr.log", "B tarafında bu çıktı yok."],
    ]
