"""experiment.toml düzenlenirken yorumlar ve dokunulmayan satırlar olduğu gibi kalır."""

import tomllib
from copy import deepcopy

import pytest

from evalcore.errors import EvalError
from evalcore.studio.toml_edit import revise

TEXT = """\
# Deneyin açıklaması
image = "ubuntu:24.04"
repeats = 2   # az tekrar

[[arms]]
id = "a"
agent = "sahte" # yerleşik değil
prompt_after = '''
iki satırlı
[metin] # yorum değil
'''

# b kolunun notu
[[arms]]
id = "b"
agent = "sahte"
[arms.env]
DIL = "tr" # dil

# hakemin notu
[judge]
agent = "h"
# model = "..."
"""


def _revise(change, origins=(0, 1), text=TEXT):
    target = deepcopy(tomllib.loads(text))
    change(target)
    revised = revise(text, target, list(origins))
    assert tomllib.loads(revised) == target
    return revised


def test_nothing_changes_when_the_content_is_the_same():
    assert _revise(lambda data: None) == TEXT


def test_only_the_changed_line_is_rewritten():
    revised = _revise(lambda data: data.update(repeats=5))
    assert revised == TEXT.replace("repeats = 2   #", "repeats = 5   #")
    revised = _revise(lambda data: data["arms"][0].update(agent="yeni"))
    assert revised == TEXT.replace('"sahte" # yerleşik', '"yeni" # yerleşik')


def test_new_setting_goes_into_its_own_section():
    revised = _revise(
        lambda data: (data.update(timeout_seconds=9), data["judge"].update(model="m"))
    )
    assert revised.index("timeout_seconds = 9") < revised.index("[[arms]]")
    assert revised.index('model = "m"') > revised.index("[judge]")
    assert "# hakemin notu" in revised and '# model = "..."' in revised


def test_arms_can_be_removed_added_and_reordered_with_their_notes():
    assert "# b kolunun notu" not in _revise(lambda data: data["arms"].pop(), [0])

    def swap(data):
        data["arms"] = [data["arms"][1], {"id": "c", "agent": "sahte"}, data["arms"][0]]

    revised = _revise(swap, [1, None, 0])
    assert revised.index("# b kolunun notu") < revised.index('id = "b"') < revised.index('id = "c"')
    assert revised.index('id = "c"') < revised.index('id = "a"') < revised.index("[judge]")


def test_copied_arm_keeps_the_source_untouched():
    revised = _revise(
        lambda data: data["arms"].append(data["arms"][0] | {"id": "kopya"}), [0, 1, 0]
    )
    assert [arm["id"] for arm in tomllib.loads(revised)["arms"]] == ["a", "b", "kopya"]


def test_judge_can_be_closed_and_opened_again():
    closed = _revise(lambda data: data.update(judge=False))
    assert "[judge]" not in closed
    opened = _revise(lambda data: data.update(judge={"agent": "yeni"}), text=closed)
    assert "judge = false" not in opened


@pytest.mark.parametrize(
    "value",
    ['tırnak " ve \\ ters', "çok\nsatır\n", 'üç """ tırnak\n', "\r\n\t\x00\x7f", "'tek' # kare"],
)
def test_any_text_survives_and_stays_a_value(value):
    _revise(lambda data: data["arms"][0].update(prompt_after=value))
    _revise(lambda data: data["arms"][1].update(env={"DIL": value.replace("\n", " "), "X": "1"}))


def test_unusual_layout_is_refused_instead_of_damaged():
    text = 'image = "i"\narms = [{ id = "a", agent = "s" }]\n'
    target = tomllib.loads(text)
    target["arms"][0]["id"] = "b"
    with pytest.raises(EvalError, match="elle yap"):
        revise(text, target, [0])


@pytest.mark.parametrize("name", ["jev", "judge"])
def test_notes_survive_when_a_section_is_opened_and_closed(name):
    text = 'image = "i"\n\n[[arms]]\nid = "a"\n\n# açıklama\n# [x]\n\n# kendi notum\n'
    opened = _revise(lambda data: data.update({name: {"agent": "s"}}), [0], text)
    noted = opened.replace("agent =", "# içteki not\nagent =")
    assert _revise(lambda data: data.pop(name), [0], opened) == text
    closed = _revise(lambda data: data.pop(name), [0], noted)
    assert all(note in closed for note in ("# açıklama", "# [x]", "# kendi notum", "# içteki not"))
