"""Jev baştan sona, gerçek kapla ve sahte servisle: istek, kayıt, sayılar, devam etme."""

from types import SimpleNamespace

import pytest

from blindlab.cli import main
from blindlab.core import jev
from blindlab.core.results import load_results
from blindlab.studio import worker
from fake_jev import KEY, nouls, serving
from fake_judge import rows, setup

pytestmark = pytest.mark.docker

AGENT = """
case "$(cat)" in *gizliek*) echo uzun-cevap > cevap ;; *) echo kisa > cevap ;; esac
printf 'a\\000b' > resim.bin; mkdir .git; echo gizlikol > .git/HEAD; echo gizlimodel >&2
"""
LIST = """
[[items]]
id = "uzun"
question = "Cevap uzun mu?"
[[items]]
id = "dolu"
question = "Cevap dolu mu?"
"""


def _answer(request):
    long = "uzun" in request["state"]["added_or_changed_files"]["cevap"]
    return nouls(0.001, uzun=0.9 if long else 0.2, dolu=1)


@pytest.fixture
def asked(folder, monkeypatch):
    monkeypatch.setenv("SAHTE_JEV", KEY)
    monkeypatch.setattr(jev, "_WAIT_SECONDS", 0)
    with serving(_answer) as fake:
        setup(folder, "exit 1", AGENT, section=fake.section())
        text = (folder.root / "experiment.toml").read_text()
        folder.write("experiment.toml", f"judge = false\n{text}")
        folder.write("tasks/g1/checklist.toml", LIST)
        folder.write("tasks/g1/brief.md", "gizliozet")  # yalnızca insan hakemi görür
        folder.write("tasks/g1/start/veri.txt", "başlangıç")
        yield fake


@pytest.mark.parametrize("options", [[], ["--parallel", "2"]])
def test_every_delivery_is_asked_blind_and_the_numbers_match(folder, asked, capsys, options):
    assert main(["run", *options, str(folder.root)]) == 0
    shown, table = rows(capsys)
    # Kural tutan kol 2/2, diğeri 1/2 madde sağladı. İki çağrı, 2 × 0,001 dolar.
    assert table["Jev: sağlanan madde"] == "%100.0 (2/2 madde) %50.0 (1/2 madde)".split()
    assert "Jev maliyeti: $0.002000, 2 çağrı" in shown and "127.0.0.1 adresine" in shown
    assert "g1 / gizlikol-iki / 1: uzun: hayır (evet olasılığı %20.0)" in shown
    assert "g1 / gizlikol-bir / 1: resim.bin" in shown  # Jev'in göremediği dosya söylenir

    assert len(asked.requests) == 2
    state = asked.requests[0]["state"]
    assert state["task"] == "görev g1" and state["all_file_names"] == [
        "cevap",
        "resim.bin",
        "veri.txt",
    ]
    assert "başlangıç" not in str(asked.requests)  # değişmeyen dosyanın içeriği gitmez
    assert "gizli" not in str(asked.requests) and "KURALLAR" not in str(asked.requests)

    # Anahtar hiçbir dosyada, raporda veya ekranda yoktur.
    for path in folder.root.rglob("*"):
        assert not path.is_file() or KEY.encode() not in path.read_bytes(), path
    assert KEY not in shown

    # Yeniden başlatınca sorulmaz, liste değişince ajan çalışmadan yalnızca Jev'e sorulur.
    before = folder.attempts(arm="gizlikol-bir")
    assert main(["run", str(folder.root)]) == 0 and len(asked.requests) == 2
    folder.write("tasks/g1/checklist.toml", LIST.replace("Cevap uzun mu?", "Uzun mu?"))
    assert main(["run", str(folder.root)]) == 0 and len(asked.requests) == 4
    assert folder.attempts(arm="gizlikol-bir") == before


def test_temporary_error_is_retried_and_unanswered_one_is_asked_again_later(folder, asked, capsys):
    asked.answer = lambda request: (503, "yogun") if len(asked.requests) < 3 else _answer(request)
    assert main(["run", str(folder.root)]) == 0 and len(asked.requests) == 4
    asked.answer = lambda request: (400, "çok uzun")
    folder.write("tasks/g1/checklist.toml", LIST.replace("dolu mu", "boş mu"))
    assert main(["run", str(folder.root)]) == 1 and len(asked.requests) == 6
    shown, table = rows(capsys)
    assert "Jev karar veremedi:" in shown and "HTTP 400" in shown
    assert table["Jev: sağlanan madde"] == ["hesaplanamaz", "hesaplanamaz"]
    asked.answer = _answer
    assert main(["run", str(folder.root)]) == 0 and len(asked.requests) == 8


def test_account_problem_stops_after_the_runs_are_saved(folder, asked, capsys, monkeypatch):
    asked.answer = lambda request: (402, "kredi yok")
    assert main(["run", str(folder.root)]) == 2 and len(asked.requests) == 1
    error = capsys.readouterr().err
    assert "kredi bitti" in error and "aynı komutla kaldığı yerden devam eder" in error
    assert all(run.valid for run in load_results(folder.results).runs)

    # Studio terminaldeki komutu değil kendi düğmesini söyler.
    monkeypatch.setattr(worker.signal, "signal", lambda *args: None)
    monkeypatch.setattr(worker, "_stop_with_parent", lambda: None)
    sent = []
    worker.run(SimpleNamespace(send=sent.append), folder.root, False)
    message = sent[-1][2]
    assert "kredi bitti" in message and '"Devam et" düğmesiyle' in message
    assert "komut" not in message


def test_missing_key_is_said_before_any_agent_runs(folder, asked, monkeypatch, capsys):
    monkeypatch.delenv("SAHTE_JEV")
    assert main(["run", str(folder.root)]) == 2
    assert "SAHTE_JEV" in capsys.readouterr().err and folder.attempts(arm="gizlikol-bir") == []
