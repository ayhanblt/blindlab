"""Sohbette önerilen dosyalar: önizleme diske dokunmaz, yalnızca izin verilen yerlere yazılır."""

import os
from pathlib import Path

import pytest

from blindlab.core import proposals
from blindlab.core.experiment import load_experiment
from blindlab.core.proposals import File, apply, definition_digest, preview
from blindlab.errors import EvalError

SECRET = 'gizli"deger-0123456789'
TOML = 'image = "ubuntu:24.04"\n[[arms]]\nid = "a"\nagent = "sahte"\n'
TESTS = '[[tests]]\nid = "t"\ncheck = ["sh", "t.sh"]\n'


@pytest.fixture
def root(folder):
    folder.experiment()
    folder.task("g1", a="ilk")
    folder.agent("true")
    return folder.root


def _tree(root):
    return {
        path.relative_to(root).as_posix(): path.read_bytes() if path.is_file() else None
        for path in root.rglob("*")
    }


def _files(**texts):
    return [File(path.replace("__", "/"), text) for path, text in texts.items()]


def _apply(root, files, *chosen, base=None):
    base = base or definition_digest(root)
    seen = preview(root, files, base).seen
    apply(root, files, base, chosen or [file.path for file in files], seen)


def test_new_task_is_previewed_then_only_the_chosen_files_are_written(root):
    files = [
        File("experiment.toml", TOML.replace("[[arms]]", "repeats = 3\n[[arms]]")),
        File("tasks/g2/prompt.md", "yeni istem\n"),
        File("tasks/g2/tests/tests.toml", TESTS),
        File("tasks/g2/tests/t.sh", "exit 0\n"),
        File("tasks/g2/start/src/a.py", "print(1)\n"),
        File("tasks/g1/start/a", "ikinci"),
        File("tasks/g1/prompt.md", "yap"),
    ]
    before = _tree(root)
    found = preview(root, files, "")
    assert _tree(root) == before and found.problem is None
    states = ["overwrite", "new", "new", "new", "new", "overwrite", "same"]
    assert [row.state for row in found.rows] == states
    assert "+repeats = 3" in found.rows[0].text and found.rows[0].diff
    assert found.rows[1].text == "yeni istem\n"
    assert found.rows[5].text.splitlines()[1:] == ["-ilk", "+ikinci"]

    _apply(root, files, *[file.path for file in files[:5]])
    experiment = load_experiment(root)
    assert experiment.repeats == 3 and [task.id for task in experiment.tasks] == ["g1", "g2"]
    assert experiment.tasks[1].tests.ids(rule=False) == ["t"]
    script = root / "tasks/g2/tests/t.sh"
    assert script.read_text() == "exit 0\n" and script.stat().st_mode & 0o777 == 0o644
    assert (root / "tasks/g1/start/a").read_text() == "ilk", "seçilmeyen dosya yazılmaz"
    assert not list(root.glob(".taslak-*"))


BAD_PATHS = [
    *("../x", "/etc/passwd", "results/current.json", "tasks/g1/solution/a.py", "solution/a.py"),
    *(".git/config", "tasks/g1/start/.git/config", "tasks/g1/start/alt/.GIT/hooks/x"),
    *("tasks/g1/start/.g\u200cit/config", "tasks/g1/start/../../../x", "tasks/../x/prompt.md"),
    *(
        "tasks/g1/start",
        "tasks/g1/tests",
        "tasks/g1",
        "tasks/g1/start/",
        "",
        ".",
        "tasks//prompt.md",
    ),
    *("tasks\\g1\\prompt.md", "tasks/g1/start/a\\b", "tasks/g1/start/a\nb", "tasks/g1/start/a\0b"),
    *("tasks/Büyük/prompt.md", "tasks/.gizli/prompt.md", "agents/sahte.toml", "prices.toml"),
    *("Experiment.toml", "./experiment.toml", "tasks/g1/not.md", "arms/a/CLAUDE.md"),
    *("tasks/g1/start/a/alt", "tasks/g1/start/" + "x" * 256, "tasks/g1/start/\ud800"),
    "tasks/yok/start/a",  # istemi olmayan görev
]


@pytest.mark.parametrize("path", BAD_PATHS)
def test_forbidden_path_is_refused_and_nothing_is_written(root, path):
    files = [File(path, "x"), File("tasks/g1/start/iyi", "y")]
    before = _tree(root.parent)
    found = preview(root, files, "")
    assert [row.state for row in found.rows] == ["rejected", "new"] and found.rows[0].reason
    with pytest.raises(EvalError, match="yazılamaz"):
        _apply(root, files)
    assert _tree(root.parent) == before


def test_links_are_not_followed(root, tmp_path):
    outside = tmp_path / "disari"
    outside.mkdir()
    (outside / "sir").write_text("dokunma")
    (root / "tasks/g1/start/klasor").symlink_to(outside)
    (root / "tasks/g1/start/dosya").symlink_to(outside / "sir")
    (root / "tasks/g1/checklist.toml").symlink_to(outside / "yeni")
    (root / "tasks/g2").symlink_to(outside)
    paths = ("start/klasor/yeni", "start/klasor/sir", "start/dosya", "checklist.toml")
    for path in [*(f"tasks/g1/{path}" for path in paths), "tasks/g2/prompt.md"]:
        [row] = preview(root, [File(path, "x")], "").rows
        assert row.state == "rejected" and "symlink" in row.reason and "dokunma" not in row.text
        with pytest.raises(EvalError, match="symlink"):
            _apply(root, [File(path, "x")])
    assert {path.name: path.read_text() for path in outside.iterdir()} == {"sir": "dokunma"}


def test_size_count_and_clashes_are_limited(root):
    before = _tree(root)
    exact = File("tasks/g1/start/tam", "ğ" * (proposals.MAX_BYTES // 2))
    big = File("tasks/g1/start/buyuk", exact.content + "x")
    assert [row.state for row in preview(root, [exact, big], "").rows] == ["new", "rejected"]
    many = [File(f"tasks/g1/start/{n}", "") for n in range(31)]
    found = preview(root, many, "")
    assert found.rows == () and "31 dosya" in found.problem
    with pytest.raises(EvalError):
        _apply(root, many)
    assert len(preview(root, many[:30], "").rows) == 30
    clash = _files(tasks__g1__start__b="1", tasks__g1__start__B="2")
    assert {row.state for row in preview(root, clash, "").rows} == {"rejected"}
    nested = _files(tasks__g1__start__c="1", tasks__g1__start__c__d="2")
    assert preview(root, nested, "").rows[0].state == "rejected"
    assert _tree(root) == before


def test_change_after_the_preview_stops_the_apply(root):
    files = _files(tasks__g1__start__a="yeni", tasks__g1__start__b="b")
    base = definition_digest(root)
    seen = preview(root, files, base).seen
    (root / "tasks/g1/start/a").write_text("editörde yazılan")
    with pytest.raises(EvalError, match="önizlemeden sonra değişmiş"):
        apply(root, files, base, ["tasks/g1/start/a"], seen)
    assert (root / "tasks/g1/start/a").read_text() == "editörde yazılan"
    for chosen in ([], ["tasks/g1/start/yok"]):
        with pytest.raises(EvalError, match="seçilmedi"):
            apply(root, files, base, chosen, preview(root, files, base).seen)


def test_new_task_cannot_be_written_without_its_prompt(root):
    files = _files(tasks__g2__prompt="x", tasks__g2__start__a="b")
    files[0] = File("tasks/g2/prompt.md", "istem")
    assert [row.state for row in preview(root, files, "").rows] == ["new", "new"]
    with pytest.raises(EvalError, match="önce görevin istemi"):
        _apply(root, files, "tasks/g2/start/a")
    assert not (root / "tasks/g2").exists()


def test_failure_halfway_undoes_everything(root, monkeypatch):
    files = [
        File("tasks/g2/prompt.md", "istem"),
        File("tasks/g1/start/a", "yeni"),
        File("tasks/g2/start/alt/b", "b"),
        File("experiment.toml", TOML),
    ]
    os.chmod(root / "experiment.toml", 0o600)
    before, real = _tree(root), Path.replace

    def broken(path, target):
        if Path(target).name == "experiment.toml" and path.name.startswith("yeni"):
            raise OSError("disk doldu")
        return real(path, target)

    monkeypatch.setattr(Path, "replace", broken)
    with pytest.raises(OSError, match="disk doldu"):
        _apply(root, files)
    assert _tree(root) == before
    monkeypatch.undo()
    _apply(root, files)
    assert (root / "experiment.toml").read_text() == TOML
    assert (root / "experiment.toml").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize(
    ("path", "text", "problem"),
    [
        ("experiment.toml", "image = ", "okunamadı"),
        ("experiment.toml", TOML.replace("sahte", "yok"), "yok"),
        ("tasks/g1/tests/tests.toml", "[[tests]]\n", "test kimliği"),
        ("tasks/g1/tests/t.sh", "exit 0", "tests.toml yok"),
        ("tasks/g1/checklist.toml", "x = 1", "bilinmeyen alan"),
    ],
)
def test_draft_that_would_break_the_experiment_is_warned_about(root, path, text, problem):
    found = preview(root, [File(path, text)], "")
    assert problem in found.problem and found.rows[0].state in ("new", "overwrite")


class TestSecrets:
    @pytest.fixture
    def secret(self, folder, root):
        env = 'env = { API_KEY = \'gizli"deger-0123456789\', DIL = "tr" }'
        folder.write("experiment.toml", f"# eski: {SECRET}\n{TOML}{env}\n")
        return root

    def test_value_is_hidden_and_put_back_only_in_its_place(self, secret):
        shown = proposals.hiding.hide((secret / "experiment.toml").read_text())[0]
        assert SECRET not in shown and "gizli-1" in shown and 'DIL = "tr"' in shown
        files = [File("experiment.toml", shown.replace('"tr"', '"en"'))]
        found = preview(secret, files, definition_digest(secret))
        assert found.problem is None and SECRET not in str(found)
        _apply(secret, files)
        assert load_experiment(secret).arms[0].env == {"API_KEY": SECRET, "DIL": "en"}

    @pytest.mark.parametrize(
        "change",
        [
            lambda text: text.replace("DIL", "ACIK").replace('"tr"', '"<<gizli-1>>"'),
            lambda text: text.replace('"tr"', '"x <<gizli-1>>"'),
            lambda text: text.replace("API_KEY", "BASKA_KEY"),
            lambda text: text.replace("<<gizli-1>>", "<<gizli-7>>"),
            lambda text: text.replace("<<gizli-1>>", "sk-uydurma-anahtar"),
            lambda text: text + "bozuk = ",
        ],
    )
    def test_value_cannot_be_moved_or_invented(self, secret, change):
        shown = proposals.hiding.hide((secret / "experiment.toml").read_text())[0]
        [row] = preview(
            secret, [File("experiment.toml", change(shown))], definition_digest(secret)
        ).rows
        assert row.state == "rejected" and SECRET not in str(row)

    def test_stale_placeholder_and_unreadable_file_are_refused(self, secret):
        shown = proposals.hiding.hide((secret / "experiment.toml").read_text())[0]
        assert preview(secret, [File("experiment.toml", shown)], "eski").rows[0].state == "rejected"
        path = secret / "experiment.toml"
        path.write_text(path.read_text() + "bozuk = ")
        [row] = preview(secret, [File("experiment.toml", TOML)], "").rows
        assert row.state == "rejected" and SECRET not in str(row)
