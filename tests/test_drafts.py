"""Deney Kur formu: geçersiz form dosyaya dokunmaz, anahtar değeri tarayıcıya gitmez."""

import json
import os

import pytest

from blindlab.core.experiment import load_experiment
from blindlab.errors import EvalError
from blindlab.report.prices import load_prices
from blindlab.studio.drafts import check_draft, read_draft, save_draft

SECRET = "gizli deger"
ARMS = f"""\
[[arms]]
id = "a"  # ilk kol
agent = "sahte"
env = {{ API_KEY = "{SECRET}", DIL = "tr" }}
"""


@pytest.fixture
def root(folder):
    folder.experiment(ARMS)
    folder.task("g1", prompt="ilk istem\n")
    folder.agent("true")
    return folder.root


def _files(root):
    return [(root / name).read_text() for name in ("experiment.toml", "tasks/g1/prompt.md")]


def _save(root, draft, **prompts):
    save_draft(root, draft["version"], draft["form"], prompts)


def test_secret_value_never_reaches_the_browser_but_survives_saving(root):
    draft = read_draft(root)
    assert SECRET not in json.dumps(draft)
    draft["form"]["repeats"] = 4
    draft["form"]["arms"][0]["env"][1]["value"] = "en"
    _save(root, draft)
    experiment = load_experiment(root)
    assert experiment.repeats == 4
    assert experiment.arms[0].env == {"API_KEY": SECRET, "DIL": "en"}
    assert "# ilk kol" in _files(root)[0]


def test_unchanged_form_writes_nothing(root):
    before = _files(root)
    _save(root, read_draft(root), g1="ilk istem\r\n")  # tarayıcının satır sonu
    assert _files(root) == before


def test_prompt_is_saved_and_file_permissions_stay(root):
    prompt = root / "tasks/g1/prompt.md"
    os.chmod(prompt, 0o600)
    _save(root, read_draft(root), g1="yeni istem")
    assert prompt.read_text() == "yeni istem" and prompt.stat().st_mode & 0o777 == 0o600
    assert not list(root.rglob("*.partial"))


def test_edit_made_elsewhere_is_not_overwritten(root):
    draft = read_draft(root)
    (root / "tasks/g1/prompt.md").write_text("editörde yazılan")
    with pytest.raises(EvalError, match="kaydedilmedi"):
        _save(root, draft, g1="tarayıcıda yazılan")
    assert _files(root)[1] == "editörde yazılan"


@pytest.mark.parametrize(
    ("change", "prompts", "problem"),
    [
        (lambda form: form.update(repeats=0), {}, "repeats"),
        (lambda form: form["arms"][0].update(agent="yok"), {}, "yok"),
        (lambda form: form["arms"][0].update(files="../disari"), {}, "disari"),
        (lambda form: form["arms"].append(form["arms"][0]), {}, "a"),
        (lambda form: form.pop("judge"), {}, "bozuk"),
        (lambda form: None, {"g1": "  "}, "istem boş"),
        (lambda form: None, {"../../kacak": "x"}, "görevi yok"),
    ],
)
def test_invalid_form_is_refused_and_files_stay(root, change, prompts, problem):
    before, draft = _files(root), read_draft(root)
    change(draft["form"])
    with pytest.raises(EvalError, match=problem):
        check_draft(root, draft["form"], prompts)
    with pytest.raises(EvalError, match=problem):
        _save(root, draft, **prompts)
    assert _files(root) == before


@pytest.mark.parametrize("name", ["experiment.toml", "prices.toml"])
def test_broken_file_is_explained_instead_of_crashing(root, name):
    (root / name).write_text("image = ")
    draft = read_draft(root)
    assert draft["problem"] and draft["form"] is None


def test_jev_can_be_opened_and_closed_without_touching_the_rest(root):
    (root / "tasks/g1/checklist.toml").write_text('[[items]]\nid = "m"\nquestion = "Var mı?"\n')
    before, draft = _files(root), read_draft(root)
    assert draft["form"]["jev"]["enabled"] is False
    assert draft["tasks"][0]["checklist"] == [{"id": "m", "question": "Var mı?"}]

    draft["form"]["jev"] |= {"enabled": True, "key": "BENIM_ANAHTARIM"}
    _save(root, draft)
    jev = load_experiment(root).jev
    assert (jev.model, jev.key) == ("typesafe/jev-1.14", "BENIM_ANAHTARIM")
    opened, draft = _files(root), read_draft(root)
    _save(root, draft)
    assert _files(root) == opened and "# ilk kol" in opened[0]

    draft["form"]["jev"]["enabled"] = False
    _save(root, draft)
    assert load_experiment(root).jev is None
    assert _files(root)[0].strip() == before[0].strip()


def test_jev_services_offered_by_the_form_are_complete_and_priced(root):
    (root / "tasks/g1/checklist.toml").write_text('[[items]]\nid = "m"\nquestion = "Var mı?"\n')
    names = []
    for service in read_draft(root)["jev_services"]:
        names.append(service.pop("name"))
        draft = read_draft(root)
        draft["form"]["jev"] = {"enabled": True, **service}
        _save(root, draft)
        jev = load_experiment(root).jev
        assert vars(jev) == service and jev.model in load_prices(root)
    assert names == ["OpenRouter", "TypeSafe"]
    assert (jev.host, jev.key) == ("api.typesafe.ai", "TYPESAFE_API_KEY")


def test_jev_without_a_checklist_is_refused_before_saving(root):
    before, draft = _files(root), read_draft(root)
    draft["form"]["jev"]["enabled"] = True
    with pytest.raises(EvalError, match="checklist"):
        _save(root, draft)
    assert _files(root) == before
