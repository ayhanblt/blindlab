"""Hakem kapta ne görür? Kolu ele veren hiçbir şey görmez, açamadığı kanıt rapora yazılır."""

import pytest

from blindlab.cli import main
from blindlab.core.results import load_results
from fake_judge import ALWAYS_FIRST, BY_ARM, SAY, asks, comparisons, setup

pytestmark = pytest.mark.docker


def test_judge_sees_nothing_that_identifies_the_arm(folder):
    dump = SAY + "cat; echo; env; ps ax 2>/dev/null; find / -xdev -newer /etc/hostname 2>/dev/null"
    dump += '; find /workspace -printf "%p %u %TY\\n"; find /workspace -type f | xargs cat'
    dump += "; echo; karar tie"
    setup(folder, dump, BY_ARM + "mkdir .git; echo gizlikol > .git/HEAD; echo gizlimodel >&2")
    folder.hidden_tests(gizlitest="echo gizlisonuc")
    folder.write("tasks/g1/brief.md", "gizliozet")  # yalnızca insan hakemi görür
    assert main(["run", str(folder.root)]) == 0
    found = asks(folder)
    assert len(found) == 2
    for ask in found:
        text = (ask / "stdout.log").read_text()
        assert "/workspace/A/delivery/cevap" in text and "görev g1" in text and "fazlasi" in text
        for secret in ("gizli", "KURALLAR", "agent_seconds", "pass@1", "2026"):
            assert secret not in text, secret
    assert comparisons(folder)[0].unseen == {}


def test_evidence_reaches_the_judge_and_the_unreadable_part_is_reported(folder, capsys):
    look = "cat > /dev/null; find A B -type f -path '*evidence*' | sort >&2; "
    setup(folder, SAY + look + "karar tie", BY_ARM)
    folder.write(
        "tasks/g1/tests/tests.toml",
        '[[evidence]]\nid = "ekran"\nrun = ["sh", "-c", '
        '"cat cevap; ln -s /workspace/cevap /output/bag.txt; '
        "printf 'a\\\\000b' > /output/film.mp4; echo not > /output/not.txt\"]\n",
    )
    assert main(["run", str(folder.root)]) == 0
    listed = (asks(folder)[0] / "stderr.log").read_text().split()
    names = ("files/not.txt", "stdout.log")
    assert listed == [f"{side}/evidence/ekran/{name}" for side in "AB" for name in names]
    shown = capsys.readouterr().out
    assert "g1 / gizlikol-bir / 1: evidence/ekran/files/film.mp4" in shown
    assert "g1 / gizlikol-iki / 1: evidence/ekran/files/film.mp4" in shown
    assert "g1 / gizlikol-bir / 1: evidence/ekran/files/bag.txt" in shown
    assert load_results(folder.results).runs[0].passed is None  # kanıt başarıyı belirlemez


def test_missing_judge_program_is_said_before_any_agent_runs(folder, capsys):
    setup(folder, ALWAYS_FIRST)
    folder.agent("true", "hakem", "{model}")
    text = (folder.root / "agents/hakem.toml").read_text()
    folder.write("agents/hakem.toml", text.replace("echo sahte 1", "exit 3"))
    assert main(["run", str(folder.root)]) != 0
    assert "judge = false" in capsys.readouterr().err
    assert folder.attempts(arm="gizlikol-bir") == []
