"""Deney klasörleri: boş ve örnekten kurma, açma ve adla dışarı çıkamama."""

import pytest

from blindlab.core.experiment import load_experiment
from blindlab.errors import EvalError
from blindlab.studio.drafts import add_task, check_draft, read_draft, save_draft
from blindlab.studio.library import Library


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


def test_blank_experiment_opens_in_the_form_and_says_what_is_missing(library):
    root = library.root(library.create_blank(" bos deney "))
    assert root == library.folder / "bos deney"
    assert [path.name for path in root.iterdir()] == ["experiment.toml"]
    draft = read_draft(root)
    assert "ajan seçilmemiş" in draft["problem"] and draft["tasks"] == []
    draft["form"]["arms"][0]["agent"] = "codex"
    draft["form"]["arms"][0]["model"] = "m"
    with pytest.raises(EvalError, match="görev yok"):
        check_draft(root, draft["form"], {})
    added = add_task(root, draft["version"], "ilk", "yap")
    save_draft(root, added["version"], draft["form"], {})
    assert [arm.agent.name for arm in load_experiment(root).arms] == ["codex"]


def test_existing_folder_is_never_overwritten(library, tmp_path):
    root = library.root(library.create("merhaba", "bir"))
    (root / "not.txt").write_text("benim")
    (library.folder / "bos-klasor").mkdir()
    (library.folder / "kirik").symlink_to(tmp_path / "yok")
    before = sorted(library.folder.rglob("*"))
    for name in ("bir", "bos-klasor", "kirik"):
        with pytest.raises(EvalError, match="zaten var"):
            library.create("merhaba", name)
        with pytest.raises(EvalError, match="zaten var"):
            library.create_blank(name)
    assert (root / "not.txt").read_text() == "benim"
    assert sorted(library.folder.rglob("*")) == before


@pytest.mark.parametrize(
    "name", ["", "..", "../disari", "/tmp/kacak", "a/b", ".gizli", "a\nb", "x" * 81]
)
def test_name_cannot_leave_the_folder(library, name):
    with pytest.raises(EvalError, match="Deney adı"):
        library.create("merhaba", name)
    with pytest.raises(EvalError, match="Deney adı"):
        library.create_blank(name)
    assert not library.folder.exists()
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
