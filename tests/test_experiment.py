"""Deney tanımı: doğru okunur, yanlış tanım koşu başlamadan reddedilir."""

import pytest

from blindlab.core.experiment import load_experiment
from blindlab.core.plan import plan_runs
from blindlab.errors import EvalError

TWO_ARMS = '[[arms]]\nid = "a"\nagent = "sahte"\n[[arms]]\nid = "b"\nagent = "sahte"\n'


def test_arm_text_surrounds_the_task_prompt(folder):
    arm = '[[arms]]\nid = "a"\nagent = "sahte"\nprompt_before = "önce"\nprompt_after = "sonra"\n'
    folder.experiment(arm)
    folder.task(prompt="görev\n")
    folder.agent("true")
    experiment = load_experiment(folder.root)
    assert experiment.arms[0].prompt_for(experiment.tasks[0]) == "önce\n\ngörev\n\nsonra\n"


def test_prompt_is_one_argument_and_its_braces_stay(folder):
    folder.experiment('[[arms]]\nid = "a"\nagent = "sahte"\nmodel = "m1"\n')
    folder.task()
    folder.agent("true", "sahte", "--model={model}", "{prompt}")
    agent = load_experiment(folder.root).arms[0].agent
    argv, stdin = agent.invocation('"; rm -rf / {model}', "m1")
    assert argv[-2:] == ("--model=m1", '"; rm -rf / {model}')
    assert stdin is None


def test_arm_environment_overrides_the_agent_environment(folder):
    folder.experiment('[[arms]]\nid = "a"\nagent = "sahte"\nenv = { B = "kol" }\n')
    folder.task()
    folder.agent("true", extra='[env]\nA = "ajan"\nB = "ajan"\n')
    assert load_experiment(folder.root).arms[0].env == {"A": "ajan", "B": "kol"}


def test_every_combination_runs_and_first_arm_alternates(folder):
    folder.experiment(TWO_ARMS, repeats=2)
    folder.task("g1")
    folder.task("g2")
    folder.agent("true")
    runs = [(r.repeat, r.task.id, r.arm.id) for r in plan_runs(load_experiment(folder.root))]
    assert len(set(runs)) == 8
    assert [arm for _, _, arm in runs] == ["a", "b", "b", "a", "b", "a", "a", "b"]


@pytest.mark.parametrize(
    ("arms", "settings", "message"),
    [
        (TWO_ARMS.replace('"b"', '"a"'), {}, "birden çok"),
        ('[[arms]]\nid = "../x"\nagent = "sahte"\n', {}, "Kol kimliği"),
        ('[[arms]]\nid = "a"\nagent = "yok"\n', {}, "bulunamadı"),
        ('[[arms]]\nid = "a"\nagent = "sahte"\nfiles = "../.."\n', {}, "dışına"),
        ('[[arms]]\nid = "a"\nagent = "sahte"\nfile = "x"\n', {}, "bilinmeyen alan: file"),
        ('[[arms]]\nid = "a"\nagent = "sahte"\nmodel = "m"\n', {}, "etkisiz"),
        ('[[arms]]\nid = "a"\nagent = "sahte"\nenv = { "A B" = "x" }\n', {}, "'env'"),
        (TWO_ARMS, {"repeats": 0}, "repeats"),
        (TWO_ARMS, {"image": "--privileged"}, "image"),
    ],
)
def test_wrong_definition_is_rejected(folder, arms, settings, message):
    folder.experiment(arms, **settings)
    folder.task()
    folder.agent("true")
    with pytest.raises(EvalError, match=message):
        load_experiment(folder.root)


@pytest.mark.parametrize(
    ("definition", "message"),
    [
        (None, "tests.toml yok"),
        ("", "en az bir"),
        ('[[test]]\nid = "a"\ncheck = ["x"]\n', "bilinmeyen alan: test"),
        ('[[tests]]\nid = "a"\nrun = ["x"]\n', "'check'"),
        ('[[tests]]\nid = "a"\ncheck = "x y"\n', "'check'"),
        ('[[tests]]\nid = "../a"\ncheck = ["x"]\n', "test kimliği"),
        ('[[tests]]\nid = "a"\ncheck = ["x"]\n[[rules]]\nid = "a"\ncheck = ["x"]\n', "birden çok"),
    ],
)
def test_wrong_hidden_test_is_rejected(folder, definition, message):
    folder.experiment()
    folder.task()
    folder.agent("true")
    folder.write("tasks/g1/tests/not.txt", "x")
    if definition is not None:
        folder.write("tasks/g1/tests/tests.toml", definition)
    with pytest.raises(EvalError, match=message):
        load_experiment(folder.root)
