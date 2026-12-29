"""Yeni görev ve başlangıç dosyaları: klasörün dışına çıkılamaz, var olanın üstüne yazılmaz."""

import pytest

from blindlab.core import task_files
from blindlab.core.experiment import load_experiment
from blindlab.core.task_files import (
    PLACES,
    SOLUTION,
    START,
    add_file,
    create_task,
    delete_file,
    list_files,
)
from blindlab.errors import EvalError


@pytest.fixture
def root(folder):
    folder.experiment()
    folder.task("g1", a="ilk")
    folder.agent("true")
    return folder.root


def _tree(root):
    return {path.relative_to(root).as_posix() for path in root.rglob("*")}


def _names(root, task="g1"):
    return [file["name"] for file in list_files(root / "tasks" / task, START)]


def test_file_is_stored_as_data_and_removed_with_its_empty_folder(root):
    before = _tree(root)
    add_file(root, "g1", START, "src/alt/betik.sh", b"#!/bin/sh\n\x00\xff")
    stored = root / "tasks/g1/start/src/alt/betik.sh"
    assert stored.read_bytes() == b"#!/bin/sh\n\x00\xff"
    assert stored.stat().st_mode & 0o111 == 0, "yüklenen dosya çalıştırılabilir olmamalı"
    assert list_files(root / "tasks/g1", START) == [
        {"name": "a", "size": 3},
        {"name": "src/alt/betik.sh", "size": 12},
    ]
    assert load_experiment(root).tasks[0].start == root / "tasks/g1/start"

    delete_file(root, "g1", START, "src/alt/betik.sh")
    assert _tree(root) == before  # boş klasör ve geçici dosya kalmaz
    delete_file(root, "g1", START, "a")
    assert not (root / "tasks/g1/start").exists() and load_experiment(root).tasks[0].start is None


@pytest.mark.parametrize(
    "name",
    ["../x", "a/../../x", "..", ".", "", "/etc/x", "//x", "a//b", "a/", "./x", "..\\x", "a\nb"]
    + ["a\0b", "\ud800", ".DS_Store", "x" * 256],
)
@pytest.mark.parametrize("place", PLACES)
def test_name_cannot_leave_its_folder(root, place, name):
    before = _tree(root.parent)
    for act in (
        lambda: add_file(root, "g1", place, name, b"x"),
        lambda: delete_file(root, "g1", place, name),
    ):
        with pytest.raises(EvalError, match="Dosya adı geçersiz"):
            act()
    assert _tree(root.parent) == before


@pytest.mark.parametrize("place", ["tests", "", "..", "../g1/start", "/tmp", None])
def test_files_go_only_into_the_two_known_folders(root, place):
    before = _tree(root.parent)
    with pytest.raises(EvalError, match="klasör değil"):
        add_file(root, "g1", place, "x", b"x")
    with pytest.raises(EvalError, match="klasör değil"):
        delete_file(root, "g1", place, "a")
    assert _tree(root.parent) == before


def test_solution_obeys_the_same_rules_and_stays_out_of_the_runs(root, tmp_path, monkeypatch):
    before = load_experiment(root).tasks
    add_file(root, "g1", SOLUTION, "src/cevap", b"42")
    stored = root / "tasks/g1/solution/src/cevap"
    assert stored.read_bytes() == b"42" and stored.stat().st_mode & 0o111 == 0
    assert _names(root) == ["a"] and load_experiment(root).tasks == before
    with pytest.raises(EvalError, match="zaten var"):
        add_file(root, "g1", SOLUTION, "src/cevap", b"")
    monkeypatch.setattr(task_files, "MAX_FILE_BYTES", 4)
    monkeypatch.setattr(task_files, "MAX_FILES", 1)
    with pytest.raises(EvalError, match="çok büyük"):
        add_file(root, "g1", SOLUTION, "b", b"12345")
    with pytest.raises(EvalError, match="en çok 1"):
        add_file(root, "g1", SOLUTION, "b", b"")
    delete_file(root, "g1", SOLUTION, "src/cevap")
    (root / "tasks/g1/solution").symlink_to(tmp_path)
    with pytest.raises(EvalError, match="symlink"):
        add_file(root, "g1", SOLUTION, "kacak", b"x")
    assert not (tmp_path / "kacak").exists()


def test_ordinary_names_are_accepted(root):
    names = ["Ekran Görüntüsü 5.00\u202fPM.png", ".gitignore", "-rf", "..gizli", "veri (1).csv"]
    for name in names:
        add_file(root, "g1", START, name, b"")
    assert _names(root) == sorted(["a", *names])


def test_links_are_never_followed(root, tmp_path):
    outside = tmp_path / "disari"
    outside.mkdir()
    (outside / "sir").write_text("dokunma")
    start = root / "tasks/g1/start"
    (start / "klasor").symlink_to(outside)
    (start / "dosya").symlink_to(outside / "sir")
    assert {"name": "klasor", "size": None} in list_files(root / "tasks/g1", START)
    assert "klasor/sir" not in _names(root)
    for name in ("klasor/yeni", "klasor/sir", "dosya", "klasor"):
        with pytest.raises(EvalError):
            add_file(root, "g1", START, name, b"x")
        with pytest.raises(EvalError):
            delete_file(root, "g1", START, name)

    (root / "tasks/g2").symlink_to(outside)
    (outside / "prompt.md").write_text("x")
    (root / "tasks/g3").mkdir()
    (root / "tasks/g3/prompt.md").write_text("x")
    (root / "tasks/g3/start").symlink_to(outside)
    for task in ("g2", "g3"):
        with pytest.raises(EvalError, match="symlink"):
            add_file(root, task, START, "yeni", b"x")
        with pytest.raises(EvalError, match="symlink"):
            delete_file(root, task, START, "sir")
    assert {path.name for path in outside.iterdir()} == {"sir", "prompt.md"}
    assert (outside / "sir").read_text() == "dokunma"


def test_existing_file_is_not_overwritten(root):
    for name in ("a", "a/b"):
        with pytest.raises(EvalError, match="var"):
            add_file(root, "g1", START, name, b"yeni")
    assert (root / "tasks/g1/start/a").read_text() == "ilk"
    assert _names(root) == ["a"] and not list((root / "tasks/g1").glob(".yukleme-*"))


def test_size_and_count_are_limited(root, monkeypatch):
    monkeypatch.setattr(task_files, "MAX_FILE_BYTES", 4)
    monkeypatch.setattr(task_files, "MAX_FILES", 2)
    with pytest.raises(EvalError, match="çok büyük"):
        add_file(root, "g1", START, "b", b"12345")
    add_file(root, "g1", START, "b", b"1234")
    with pytest.raises(EvalError, match="en çok 2"):
        add_file(root, "g1", START, "c", b"")
    assert _names(root) == ["a", "b"]


@pytest.mark.parametrize("task", ["../g1", "", "..", "a/b", "/tmp", "Büyük", "yok"])
def test_files_go_only_into_a_known_task(root, task):
    before = _tree(root.parent)
    with pytest.raises(EvalError):
        add_file(root, task, START, "x", b"x")
    with pytest.raises(EvalError):
        delete_file(root, task, START, "a")
    assert _tree(root.parent) == before


def test_new_task_works_and_existing_one_is_kept(root):
    create_task(root, "g2", "yeni istem\n")
    assert [task.id for task in load_experiment(root).tasks] == ["g1", "g2"]
    before = _tree(root.parent)
    (root / "tasks/bos").mkdir()
    for task in ("g1", "bos"):
        with pytest.raises(EvalError, match="zaten var"):
            create_task(root, task, "baska")
    for task in ("../kacak", "a/b", "", "..", ".gizli", "/tmp/kacak"):
        with pytest.raises(EvalError, match="Görevin adı"):
            create_task(root, task, "x")
    with pytest.raises(EvalError, match="istem boş"):
        create_task(root, "g3", " \n")
    assert (root / "tasks/g1/prompt.md").read_text() == "yap"
    assert _tree(root.parent) == before | {"deney/tasks/bos"}
