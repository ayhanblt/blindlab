"""Gizli testler gerçek Docker kabında: ayrı kap, tuzaklar ve yeniden test."""

import json

import pytest

from blindlab.cli import main
from blindlab.core.results import load_results
from blindlab.errors import DockerError
from blindlab.runner import files, jobs, tester

pytestmark = pytest.mark.docker

ANSWER = '[ "$(cat /workspace/cevap 2>/dev/null)" = 42 ] || { echo "cevap 42 degil"; exit 1; }'


def _record(folder, task="g1"):
    [path] = (folder.results / task).glob("a/*/attempt-*/tests-*/attempt-*/record.json")
    return json.loads(path.read_text())


def _results(folder):
    return load_results(folder.results).runs


def test_delivered_code_never_meets_the_expected_answer(folder):
    """Teslim edilen program beklenen cevabı, ağı ve ajanın çıktısını arar, bulduğunu yazar."""
    folder.experiment()
    folder.task()
    folder.agent(
        "cat > program.sh <<'SON'\n"
        "grep -rshoE '(SIZINTI|GORUNUR)-[a-z]+' / --exclude-dir=proc --exclude-dir=sys\n"
        "ls /sys/class/net | grep eth; ls -d /tests /evidence 2>/dev/null\n"
        "echo iz > dosya; exit 7\n"
        "SON\necho SIZINTI-ajan"
    )
    folder.write("tasks/g1/tests/input/girdi.txt", "GORUNUR-girdi")
    folder.write("tasks/g1/tests/beklenen.txt", "SIZINTI-cevap")
    folder.write(
        "tasks/g1/tests/bak.sh",
        'set -e; cd /evidence; [ "$(cat run-exit-code)" = 7 ]\n'
        '[ "$(cat run-stdout.log)" = GORUNUR-girdi ]\n'
        "grep -q SIZINTI-ajan agent-stdout.log; [ ! -e /workspace/dosya ]\n",
    )
    folder.write(
        "tasks/g1/tests/tests.toml",
        '[[tests]]\nid = "t"\nrun = ["sh", "program.sh"]\ncheck = ["sh", "bak.sh"]\n',
    )
    assert main(["run", str(folder.root)]) == 0
    assert _record(folder)["verdicts"]["t"]["passed"] is True


def test_agent_cannot_pass_with_a_trap_in_its_delivery(folder):
    folder.experiment()
    folder.task()
    folder.agent(
        "ln -s /tests/beklenen a; ln -s /proc/self/cwd/beklenen b;"
        "ln -s . alt; ln -s alt/../tests/beklenen c; echo yalan > beklenen; echo x > degismez"
    )
    folder.write("tasks/g1/tests/beklenen", "dogru")
    same = 'for f in a b c; do cmp -s /workspace/$f beklenen && exit 0; done; echo "farkli"; exit 1'
    locked = (
        "(echo y > /workspace/degismez || rm -f /workspace/degismez || touch /tests/z) 2>/dev/null"
    )
    folder.hidden_tests(
        cevap=same,
        kural_yazamaz=f"if {locked}; then exit 1; fi",
        kural_klasor='[ "$(pwd) $(id -u)" = "/tests 1000" ] && [ ! -e /sys/class/net/eth0 ]',
    )
    assert main(["run", str(folder.root)]) == 0
    [attempt] = folder.attempts()
    before = (attempt / "delivery.tar").read_bytes()
    verdicts = {name: v["passed"] for name, v in _record(folder)["verdicts"].items()}
    assert verdicts == {"cevap": False, "kural_yazamaz": True, "kural_klasor": True}

    # Test değişince ajan yeniden çalışmaz, aynı teslim yeniden test edilir.
    folder.hidden_tests(cevap="exit 0")
    assert main(["run", str(folder.root)]) == 0
    assert folder.attempts() == [attempt]
    assert (attempt / "delivery.tar").read_bytes() == before
    [run] = _results(folder)
    assert run.passed is True and len(list(attempt.glob("tests-*"))) == 2


def test_code_that_hangs_or_is_missing_fails_the_test(folder):
    folder.experiment(timeout_seconds=3)
    folder.task()
    folder.agent("echo 'echo dogru; sleep 300' > takil.sh")
    folder.write("tasks/g1/tests/bak.sh", "grep -q dogru /evidence/run-stdout.log")
    checks = {
        "takilan": ("tests", '["sh", "takil.sh"]'),
        "olmayan": ("tests", '["./yok.sh"]'),
        "kural": ("rules", '["sh", "takil.sh"]'),
    }
    folder.write(
        "tasks/g1/tests/tests.toml",
        "".join(
            f'[[{kind}]]\nid = "{name}"\nrun = {run}\ncheck = ["sh", "bak.sh"]\n'
            for name, (kind, run) in checks.items()
        ),
    )
    main(["run", str(folder.root)])
    verdicts = {name: v["passed"] for name, v in _record(folder)["verdicts"].items()}
    assert verdicts == {"takilan": False, "olmayan": False, "kural": None}
    assert folder.containers() == []


def test_misspelled_test_program_is_told_before_the_agent_runs(folder, capsys):
    folder.experiment()
    folder.task()
    folder.agent("true")
    folder.write("tasks/g1/tests/tests.toml", '[[tests]]\nid = "t"\ncheck = ["pyton9", "x.py"]\n')
    assert main(["run", str(folder.root)]) == 2
    assert "Test komutu imajda yok: pyton9" in capsys.readouterr().err
    assert folder.attempts() == []


def test_docker_error_while_testing_is_retried_without_running_the_agent(folder, monkeypatch):
    folder.experiment()
    folder.task()
    folder.agent("echo 42 > cevap")
    folder.hidden_tests(cevap=ANSWER)
    real, left, agent_runs = tester.run_check, [DockerError("koptu")], []

    def unstable(*args):
        if left:
            raise left.pop()
        return real(*args)

    run_job = jobs.run_job
    monkeypatch.setattr(tester, "run_check", unstable)
    monkeypatch.setattr(jobs, "run_job", lambda *a: agent_runs.append(1) or run_job(*a))
    assert main(["run", str(folder.root)]) == 0
    first, second = sorted(folder.attempts()[0].glob("tests-*/attempt-*"))
    assert json.loads((first / "record.json").read_text())["failure"] == {
        "class": "infra",
        "detail": "koptu",
    }
    assert json.loads((second / "record.json").read_text())["failure"] is None
    assert len(agent_runs) == 1


def test_evidence_over_the_limit_is_recorded_once_and_the_verdict_stays(folder, monkeypatch):
    folder.experiment()
    folder.task()
    folder.agent("echo 42 > cevap")
    folder.hidden_tests(cevap=ANSWER)
    step = '[[evidence]]\nid = "film"\nrun = ["sh", "-c", "truncate -s 9000 /output/film"]\n'
    with (folder.root / "tasks/g1/tests/tests.toml").open("a") as file:
        file.write(step)
    monkeypatch.setattr(files, "MAX_DELIVERY_BYTES", 5000)
    assert main(["run", str(folder.root)]) == 0
    record = _record(folder)  # tek deneme
    assert record["failure"]["class"] == "infra" and "çok büyük" in record["failure"]["detail"]
    [run] = _results(folder)
    assert run.passed is True and folder.containers() == []
