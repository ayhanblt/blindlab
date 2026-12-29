"""Formdaki Jev maddeleri ve basit gizli testler: yorumlar kalır, elle yazılan sessizce ezilmez."""

import pytest

from blindlab.core.experiment import load_experiment
from blindlab.errors import EvalError
from blindlab.studio.drafts import add_task, check_draft, read_draft, save_draft

LISTED = """\
# Jev'in soruları

# birim önemli
[[items]]
id = "birim"
question = "Birim var mı?"  # evet iyi

[[items]]
id = "dil"
question = "Türkçe mi?"
"""


@pytest.fixture
def root(folder):
    folder.experiment()
    folder.task("g1")
    folder.agent("true")
    return folder.root


def _edit(root, *, checklist=None, tests=(), replace=False, jev=None, act=save_draft):
    """Formu açıp yalnızca verilen alanları değiştirir."""
    draft = read_draft(root)
    task = draft["tasks"][0]
    known = [{"origin": index, **item} for index, item in enumerate(task["checklist"])]
    items = task["tests"]["items"] if tests == () else tests
    edit = {
        "checklist": known if checklist is None else checklist(known),
        "tests": {"items": items, "replace": replace},
    }
    if jev is not None:
        draft["form"]["jev"]["enabled"] = jev
    before = (draft["version"],) if act is save_draft else ()
    return act(root, *before, draft["form"], {}, {"g1": edit})


def _item(question, item_id="madde-1"):
    return {"origin": None, "id": item_id, "question": question}


def _test(command, test_id="test-1"):
    return {"id": test_id, "command": command}


def _files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_first_question_and_jev_are_saved_together(root):
    before = _files(root)
    _edit(root, checklist=lambda known: [_item(" Birim \n var mı? ")], jev=True, act=check_draft)
    assert _files(root) == before
    _edit(root, checklist=lambda known: [_item(" Birim \n var mı? ")], jev=True)
    experiment = load_experiment(root)
    assert experiment.jev and vars(experiment.tasks[0].checklist[0]) == {
        "id": "madde-1",
        "question": "Birim var mı?",
    }


def test_only_the_changed_question_is_rewritten(root):
    path = root / "tasks/g1/checklist.toml"
    path.write_text(LISTED)
    _edit(root)
    assert path.read_text() == LISTED
    _edit(root, checklist=lambda known: [known[0], known[1] | {"question": 'Dili "Türkçe" mi?'}])
    assert path.read_text() == LISTED.replace('"Türkçe mi?"', '"Dili \\"Türkçe\\" mi?"')
    _edit(root, checklist=lambda known: [known[0], _item("Yeni mi?")])
    text = path.read_text()
    assert "# birim önemli" in text and "# evet iyi" in text and 'id = "dil"' not in text
    assert [item.id for item in load_experiment(root).tasks[0].checklist] == ["birim", "madde-1"]


def test_last_question_leaves_only_with_jev(root):
    path = root / "tasks/g1/checklist.toml"
    _edit(root, checklist=lambda known: [_item("Var mı?")], jev=True)
    with pytest.raises(EvalError, match="jev"):
        _edit(root, checklist=lambda known: [])
    assert path.is_file()
    _edit(root, checklist=lambda known: [], jev=False)
    assert not path.exists() and load_experiment(root).jev is None


@pytest.mark.parametrize("items", [[_item(" ")], [_item("a"), _item("b")], [_item("a", "Büyük")]])
def test_invalid_question_is_refused(root, items):
    before = _files(root)
    with pytest.raises(EvalError):
        _edit(root, checklist=lambda known: items)
    assert _files(root) == before


def test_simple_test_is_written_edited_and_removed(root):
    command = """[ "$(cat /workspace/a.txt)" = '4\\2' ] # x"""
    _edit(root, tests=[_test(command), _test("true", "ikinci")])
    checks = load_experiment(root).tasks[0].tests.checks
    assert [(check.id, check.check, check.rule) for check in checks] == [
        ("test-1", ("sh", "-c", command), False),
        ("ikinci", ("sh", "-c", "true"), False),
    ]
    shown = read_draft(root)["tasks"][0]["tests"]
    assert shown == {
        "custom": False,
        "items": [_test(command), _test("true", "ikinci")],
        "files": [],
    }
    before = _files(root)
    _edit(root)
    assert _files(root) == before
    _edit(root, tests=[_test("false")])
    assert load_experiment(root).tasks[0].tests.commands == [("sh", "-c", "false")]
    _edit(root, tests=[])
    assert load_experiment(root).tasks[0].tests is None and not (root / "tasks/g1/tests").exists()


@pytest.mark.parametrize("tests", [[_test(" ")], [_test("a"), _test("b")], [_test("a", "../x")]])
def test_invalid_simple_test_is_refused(root, tests):
    before = _files(root)
    for act in (check_draft, save_draft):
        with pytest.raises(EvalError):
            _edit(root, tests=tests, act=act)
    assert _files(root) == before


HAND_WRITTEN = {
    "betikli": {"tests.toml": '[[tests]]\nid = "t"\ncheck = ["sh", "t.sh"]\n', "t.sh": "exit 0\n"},
    "yorumlu": {"tests.toml": '# not\n[[tests]]\nid = "t"\ncheck = ["sh", "-c", "true"]\n'},
    "kurallı": {"tests.toml": '[[rules]]\nid = "t"\ncheck = ["sh", "-c", "true"]\n'},
    "adımlı": {"tests.toml": '[[tests]]\nid = "t"\nrun = ["true"]\ncheck = ["sh", "-c", "true"]\n'},
    "yanında dosya": {
        "tests.toml": '[[tests]]\nid = "t"\ncheck = ["sh", "-c", "true"]\n',
        "input/a": "1",
    },
}


@pytest.mark.parametrize("files", HAND_WRITTEN.values(), ids=HAND_WRITTEN)
def test_hand_written_tests_change_only_with_consent(root, folder, files):
    for name, text in files.items():
        folder.write(f"tasks/g1/tests/{name}", text)
    written = {f"tasks/g1/tests/{name}": text.encode() for name, text in files.items()}
    shown = read_draft(root)["tasks"][0]["tests"]
    assert shown["custom"] and shown["items"] == [] and "tests.toml" in shown["files"]

    before = _files(root)
    _edit(root)  # formun başka yeri kaydedilince de testlere dokunulmaz
    for act in (check_draft, save_draft):
        with pytest.raises(EvalError, match="elle yazılmış"):
            _edit(root, tests=[_test("true")], act=act)
        with pytest.raises(EvalError, match="en az bir test"):
            _edit(root, tests=[], replace=True, act=act)
    assert _files(root) == before

    _edit(root, tests=[_test("true")], replace=True)
    now = _files(root)
    for name, content in written.items():
        assert now[name.replace("/tests/", "/tests-yedek-1/")] == content
    assert load_experiment(root).tasks[0].tests.ids(rule=False) == ["test-1"]
    assert not read_draft(root)["tasks"][0]["tests"]["custom"]
    folder.write("tasks/g1/tests/ek.sh", "exit 1\n")
    _edit(root, tests=[_test("true")], replace=True)
    assert (root / "tasks/g1/tests-yedek-2/ek.sh").is_file(), "ilk yedek ezilmemeli"
    assert (root / "tasks/g1/tests-yedek-1/tests.toml").is_file()


@pytest.mark.parametrize("name", ["checklist.toml", "tests/tests.toml"])
def test_file_changed_elsewhere_is_not_overwritten(root, folder, name):
    draft = read_draft(root)
    folder.write(f"tasks/g1/{name}", "elle yazılan")
    with pytest.raises(EvalError, match="kaydedilmedi"):
        save_draft(root, draft["version"], draft["form"], {}, {})
    with pytest.raises(EvalError, match="kaydedilmedi"):
        add_task(root, draft["version"], "g2", "x")
    assert (root / "tasks/g1" / name).read_text() == "elle yazılan"
    assert not (root / "tasks/g2").exists()


def test_unsaved_form_survives_a_new_task(root):
    draft = read_draft(root)
    draft["form"]["repeats"] = 3
    added = add_task(root, draft["version"], "g2", "ikinci")
    assert (added["task"]["id"], added["task"]["prompt"]) == ("g2", "ikinci")
    save_draft(root, added["version"], draft["form"], {"g2": "düzeltilmiş"})
    experiment = load_experiment(root)
    assert experiment.repeats == 3 and experiment.tasks[1].prompt == "düzeltilmiş"


def test_linked_task_is_never_written_but_does_not_block_the_form(root, tmp_path):
    (root / "tasks/g1").rename(tmp_path / "disari")
    (root / "tasks/g1").symlink_to(tmp_path / "disari")
    for change in ({"tests": [_test("true")]}, {"checklist": lambda known: [_item("Var mı?")]}):
        with pytest.raises(EvalError, match="symlink"):
            _edit(root, **change)
    assert [path.name for path in (tmp_path / "disari").iterdir()] == ["prompt.md"]
    draft = read_draft(root)
    draft["form"]["repeats"] = 2
    same = {"g1": {"checklist": [], "tests": {"items": [], "replace": False}}}
    save_draft(root, draft["version"], draft["form"], {}, same)
    assert load_experiment(root).repeats == 2


@pytest.mark.parametrize(
    "edits",
    [
        {"../g1": {"checklist": [], "tests": {"items": [], "replace": False}}},
        {"yok": {"checklist": [], "tests": {"items": [], "replace": False}}},
        {"g1": {"checklist": []}},
        {"g1": {"checklist": [_item("a") | {"origin": 7}], "tests": {"items": [], "replace": 0}}},
        {"g1": {"checklist": [], "tests": {"items": ["x"], "replace": False}}},
    ],
)
def test_broken_request_changes_nothing(root, edits):
    before, draft = _files(root), read_draft(root)
    with pytest.raises(EvalError):
        save_draft(root, draft["version"], draft["form"], {}, edits)
    assert _files(root) == before
