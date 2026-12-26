"""Sonucu önceden bilinen deney baştan sona: beş hata sınıfı, terminal ve HTML sayıları."""

import pytest

from evalcore.cli import main
from evalcore.core.results import load_results
from evalcore.report import page

pytestmark = pytest.mark.docker

# İstem, sahte ajana ne yapacağını söyler. Kullanım, Codex biçiminde yazılır.
AGENT = """
used='{"type":"turn.completed","usage":{"input_tokens":1000000,"cached_input_tokens":400000,"output_tokens":100000}}'
case "$(cat)" in
  saglayici) echo '{"type":"turn.failed","error":{"message":"status 503"}}'; exit 1 ;;
  gecer|bozuk) echo 42 > cevap ;;
  kalir) echo 41 > cevap; touch yasak ;;
  coker) echo 42 > cevap; echo "$used"; exit 3 ;;
  takilir) echo "$used"; sleep 300 ;;
esac
echo "$used"
"""
ANSWER = '[ "$(cat /workspace/cevap 2>/dev/null)" = 42 ] || { echo "cevap 42 degil"; exit 1; }'
RULE = "[ ! -e /workspace/yasak ]"


def test_five_failure_classes_and_every_number_in_the_terminal(folder, capsys):
    arm = '[[arms]]\nid = "a"\nagent = "sahte"\nmodel = "m"\n'
    folder.experiment(arm, timeout_seconds=5)
    folder.agent(AGENT, "sahte", "{model}", extra='output = "codex"\n')
    folder.write("prices.toml", '"m" = { input = 1, cached_input = 0.1, output = 10 }')
    for task in ("gecer", "kalir", "coker", "takilir", "saglayici", "bozuk"):
        folder.task(task, prompt=task)
        folder.hidden_tests(task, cevap="exit 2" if task == "bozuk" else ANSWER, kural=RULE)

    assert main(["run", str(folder.root)]) == 1
    shown = capsys.readouterr().out
    failures = {
        run.task: run.failure and run.failure["class"] for run in load_results(folder.results).runs
    }
    assert failures == {
        "gecer": None,
        "kalir": "task",
        "coker": "tool",
        "takilir": "timeout",
        "saglayici": "provider",
        "bozuk": "infra",
    }
    rows = dict(line.split("  ", 1) for line in shown.splitlines() if "  " in line.strip())
    rows = {title: value.strip() for title, value in rows.items()}
    assert rows["Başarı (pass@1)"] == "%25.0 (1/4 koşu)"
    # Sağlayıcı hatasında teslim denetlenmez. Bozuk testli koşunun kuralı yine denetlenir.
    assert rows["Kural ve güvenlik ihlali"] == "%20.0 (1/5 koşu)"
    # Koşu başına 0,6 × 1 + 0,4 × 0,1 + 0,1 × 10 = 1,64. Dört geçerli koşu, bir başarı.
    assert rows["Başarı başına maliyet"] == "$6.5600 ($6.5600 / 1)"
    assert rows["Geçerli koşu"] == "4/6"
    assert rows["Başarısız"] == "tool 1, timeout 1, task 1"
    assert rows["Dışarıda kalan"] == "infra 1, provider 1"
    assert "Tutarlılık" not in shown and "API karşılığı tahmin" in shown
    assert "gecer / a / 1: geçti, 1 dosya değişti" in shown
    assert "kalir / a / 1: task: cevap: cevap 42 degil" in shown

    # Paylaşılacak dosya da aynı sayıları taşır, deneyin bu bilgisayardaki yerini taşımaz.
    html = (folder.results / page.FILE).read_text(encoding="utf-8")
    for value in ("%25.0 <small>(1/4 koşu)", "$6.5600 <small>($6.5600 / 1)", "<td>4/6</td>"):
        assert value in html
    assert str(folder.root) not in html and str(folder.root) in shown

    # Rapor aynı kayıtlardan, koşu başlatmadan aynı sayıları verir.
    for _ in range(2):
        assert main(["report", str(folder.root)]) == 0
        assert capsys.readouterr().out.strip() in shown
    assert folder.containers() == []
