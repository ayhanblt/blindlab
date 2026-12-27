"""Deney klasörleri: örnekten kurma, açma ve adla dışarı çıkamama."""

import pytest

from evalcore.core.experiment import load_experiment
from evalcore.errors import EvalError
from evalcore.studio.library import Library


@pytest.fixture
def library(tmp_path):
    return Library(tmp_path / "yeni" / "deneyler")


def test_example_becomes_a_working_experiment_without_old_results(library):
    first = library.templates()[0]
    assert (first["id"], first["online"]) == ("merhaba", False)  # kota harcamayan önce gelir
    root = library.root(library.create("merhaba", " ilk deney "))
    assert root == library.folder / "ilk deney"
    assert not (root / "results").exists() and load_experiment(root).arms
    assert [found["name"] for found in library.experiments()] == ["ilk deney"]


def test_existing_folder_is_never_overwritten(library):
    root = library.root(library.create("merhaba", "bir"))
    (root / "not.txt").write_text("benim")
    with pytest.raises(EvalError, match="zaten var"):
        library.create("merhaba", "bir")
    assert (root / "not.txt").read_text() == "benim"


@pytest.mark.parametrize("name", ["", "../disari", "a/b", ".gizli", "a\nb", "x" * 81])
def test_name_cannot_leave_the_folder(library, name):
    with pytest.raises(EvalError, match="Deney adı"):
        library.create("merhaba", name)
    with pytest.raises(EvalError, match="Örnek bulunamadı"):
        library.create(name or "..", "iyi-ad")


def test_only_experiment_folders_open_and_only_known_ids_resolve(library, folder):
    folder.experiment()
    assert library.root(library.open(str(folder.root))) == folder.root
    for path in ("", "goreli/yol", str(folder.root.parent)):
        with pytest.raises(EvalError):
            library.open(path)
    with pytest.raises(EvalError, match="açık değil"):
        library.root("0" * 12)


def test_broken_experiment_is_listed_with_its_reason(library):
    root = library.root(library.create("merhaba", "bozuk"))
    (root / "experiment.toml").write_text("image = ")
    assert library.experiments()[0]["problem"]
