"""Kör hakem gerçek kapta, sahte hakemle: kota harcamaz, her sayı önceden bilinir."""

import json

import pytest

from blindlab.cli import main
from blindlab.core.comparisons import State
from blindlab.core.records import read_record
from blindlab.core.results import load_results
from blindlab.runner import jobs
from fake_judge import (
    ALWAYS_FIRST,
    ARMS,
    BY_ARM,
    JUDGE,
    LONGER,
    SAY,
    USED,
    asks,
    comparisons,
    rows,
    setup,
)
from fake_runner import failed_turn

pytestmark = pytest.mark.docker


def test_identical_arms_never_get_a_winner_from_a_position_biased_judge(folder, capsys):
    setup(folder, ALWAYS_FIRST, repeats=2)
    assert main(["run", str(folder.root)]) == 0
    shown, table = rows(capsys)
    # 2 tekrar = 2 kıyas, ikisi de beraberlik: (0 + 2/2) / 2
    assert table["Hakem: kazanma oranı"] == ["%50.0", "(1/2", "kıyas)"] * 2
    assert table["Hakem: kazanma/beraberlik/kaybetme"] == ["0/2/0", "0/2/0"]
    assert all(c.contradictory and c.winner is None for c in comparisons(folder))
    # Çağrı başına 1 milyon token × 2 dolar, 4 çağrı. Kolların maliyetine karışmaz.
    assert "Hakem maliyeti: $8.0000, 4 çağrı" in shown
    assert table["Başarı başına maliyet"] == ["ölçülmedi", "ölçülmedi"]

    # Biten kıyas yeniden sorulmaz.
    before = asks(folder)
    assert main(["run", str(folder.root)]) == 0
    assert asks(folder) == before and folder.containers() == []


@pytest.mark.parametrize("options", [[], ["--parallel", "2"]])
def test_better_arm_wins_in_both_orders_and_failed_pairs_stay_out(folder, capsys, options):
    agent = BY_ARM + 'case "$1" in *iki) [ -e bozuk ] && rm cevap ;; esac; true'
    setup(folder, LONGER, agent, tasks=("g1", "g2"))
    folder.task("g2", prompt="görev g2", bozuk="1")
    for task in ("g1", "g2"):
        folder.hidden_tests(task, var="[ -e /workspace/cevap ]")
    assert main(["run", *options, str(folder.root)]) == 0
    shown, table = rows(capsys)
    assert table["Hakem: kazanma/beraberlik/kaybetme"] == ["1/0/0", "0/0/1"]
    assert "testten geçmediği için kıyaslanmadı: 1" in shown
    assert table["Başarı (pass@1)"][0] == "%100.0" and "%50.0" in table["Başarı (pass@1)"]
    assert len(asks(folder)) == 2
    passed = [run.passed for run in load_results(folder.results).runs]

    folder.experiment(ARMS + JUDGE + "compare_failed = true\n")
    assert main(["run", str(folder.root)]) == 0
    shown, table = rows(capsys)
    assert "maliyetini artırır" in shown and len(asks(folder)) == 4
    assert table["Hakem: kazanma/beraberlik/kaybetme"] == ["2/0/0", "0/0/2"]
    assert [run.passed for run in load_results(folder.results).runs] == passed


def test_unreadable_answer_is_undecided_and_asked_again_next_time(folder, capsys):
    setup(folder, SAY + "cat > /dev/null; say 'bilemedim'")
    assert main(["run", str(folder.root)]) == 1
    [comparison] = comparisons(folder)
    assert comparison.state is State.UNDECIDED and comparison.winner is None
    shown = capsys.readouterr().out
    assert "tool: hakemin yanıtı okunamadı" in shown and "hesaplanamaz" in shown
    assert "$4.0000, 2 çağrı" in shown

    assert main(["run", str(folder.root)]) == 1
    found = asks(folder)
    assert [path.name for path in found] == ["attempt-1", "attempt-2"] * 2
    assert "$8.0000, 4 çağrı" in capsys.readouterr().out  # ilk sorular da para harcadı
    assert not any(read_record(path)["answer"] for path in found)


def test_changing_the_hidden_test_keeps_the_answers(folder):
    setup(folder, LONGER, BY_ARM)
    folder.hidden_tests(bir="true")
    assert main(["run", str(folder.root)]) == 0
    before = asks(folder)
    folder.hidden_tests(iki="true")
    assert main(["run", str(folder.root)]) == 0
    assert asks(folder) == before
    assert json.loads((folder.results / "current.json").read_text())["comparisons"]


def test_quota_during_judging_is_waited_out_and_the_question_is_asked_again(folder, monkeypatch):
    setup(folder, LONGER, BY_ARM)
    real, waited, limited = jobs.run_job, [], [failed_turn("Quota exceeded.")[0]]

    def run_job(job, place, owner):
        ended = real(job, place, owner)
        if not job.keep_delivery and limited:  # yalnızca hakemin ilk sorusu
            (place / "stdout.log").write_text(limited.pop())
        return ended

    monkeypatch.setattr(jobs, "run_job", run_job)
    monkeypatch.setattr("blindlab.cli._wait", waited.append)
    assert main(["run", "--auto-wait", str(folder.root)]) == 0
    assert len(waited) == 1 and "hakem" in waited[0].reason
    assert [path.name for path in asks(folder)] == ["attempt-1", "attempt-2", "attempt-1"]
    [comparison] = comparisons(folder)
    assert comparison.state is State.DECIDED and not comparison.contradictory


def test_judge_gets_its_own_settings_and_file_list(folder):
    ready = '[ "$(cat "$HOME/.ayar/kural")" = salt-oku ] && [ "$KIP" = hakem ]'
    listed = "grep -qx /workspace/B/delivery/cevap files.txt"
    setup(folder, LONGER, BY_ARM)
    extra = (
        'output = "codex"\njudge_index = true\n[env]\nKIP = "kol"\n'
        '[judge_env]\nKIP = "hakem"\n[judge_home]\n".ayar/kural" = "{}"\n'
    )
    judge = f"{SAY}cat > /dev/null; {ready} && {listed} && karar A; echo '{USED}'"
    folder.agent(judge, "hakem", "{model}", extra=extra.format("salt-oku"))
    assert main(["run", str(folder.root)]) == 0
    assert [c.state for c in comparisons(folder)] == [State.DECIDED]

    # Hakemin ayar dosyası değişince eski yanıtı geçmez.
    folder.agent(judge, "hakem", "{model}", extra=extra.format("baska"))
    assert main(["run", str(folder.root)]) == 1
    assert len(asks(folder)) == 4
