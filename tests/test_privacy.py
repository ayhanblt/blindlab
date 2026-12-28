"""Paylaşılan sayfaya kişisel klasör yolu ve anahtar girmez, işe yarar yazı bozulmaz."""

from pathlib import Path

import pytest

from blindlab.core.comparisons import State
from blindlab.core.results import Results
from blindlab.report import page, terminal
from blindlab.report.privacy import Redactor
from fake_runs import JUDGE, WRONG, ask, compare, run

ROOT = Path("/srv/Gizli Müşteri/deney")
KEY = "sk-ant-oat01-" + "Ab3" * 12
SECRETS = {
    "Benim": "cp /Users/ayse/Benim Projem/cevap.txt: yok",
    "ayse": "'/Users/ayse' açılamadı",
    "Acme": "/Users/ayse/Müşteri (Acme)/x.py bozuk",
    "Gizli1": "/Users/ayse/Proje(1)/Gizli1/x.py bozuk",
    "Gizli2": "/Users/ayse/Acme, Ltd/Gizli2/x.py bozuk",
    "Gizli3": "/Users/ayse/Ali'nin [özel]; Projesi/Gizli3/x.py bozuk",
    "mehmet": "file:///home/mehmet/x ve /mnt/c/Users/mehmet/y",
    "Veli": r"C:\Users\Veli\Desktop\x.py",
    "Gizli4": 'open "/Users/ayse/Yeni Gizli4": no such file',
    "Gizli5": "[Errno 2] No such file or directory: '/Users/ayse/Acme Gizli5 teklif.pdf'",
    "zz9": "/private/var/folders/zz9/T/tmp1",
    "Disk": "/Volumes/Disk/is",
    "Müşteri": f"{ROOT}/results/selam",
    KEY: f"401 {KEY} geçersiz",
    "AIza": "AIza" + "Sy4" * 12,
    "gizlideger": "SERVIS_API_KEY=gizlideger1",
    "acikparola": "password: 'acikparola'",
    "tasiyici": "Authorization: Bearer tasiyici-deger",
    "sifre9": "https://ali:sifre9@ornek.com/x",
    "0f1e2d3c": "0f1e2d3c" * 5,
    "aB3dE6": "aB3dE6" * 7,
}


@pytest.mark.parametrize(("secret", "text"), SECRETS.items())
def test_personal_paths_and_keys_never_reach_the_page(secret, text):
    trap = {"passed": False, "detail": text}
    failed = run("g1", 1, arm="b", failure="provider")
    failed.record["failure"]["detail"] = text
    broken = compare(2, ask("A", 0.1), ask(None, None, failure="tool"), State.UNDECIDED)
    broken.asks[1]["failure"]["detail"] = text
    runs = (run("g1", 1, rule=trap), failed, run("g1", 2, rule=trap | {"passed": None}))
    asked = compare(1, ask("A", 0.1, text, unseen=[text]), ask("A", 0.1, text))
    judge = JUDGE | {"model": text, "family": text}
    results = Results(2, ("g1",), ("a", "b"), runs, judge, (asked, broken))
    assert terminal.render("deney", results, {}).count(secret) >= 8  # tuzaklar gerçekten kuruldu
    assert secret not in page.render("deney", results, {}, ROOT)


def test_home_folder_with_an_unusual_place_is_hidden(monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: Path("/veri/ayse"))
    results = Results(1, ("g1",), ("a",), (run("g1", 1, rule=WRONG | {"detail": "/veri/ayse/x"}),))
    assert "ayse" not in page.render("deney", results, {}, ROOT)


@pytest.mark.parametrize(
    "text",
    [
        "/workspace/cevap 42 degil",
        "/home/agent/.codex okunamadı",
        "GET /users/42 404",
        "src/home/index.html bozuk",
        "evidence/ekran/files/2026-12-27-masaustu-gorunumu-uzun-ad.png",
        "gorev-1 / claude-opus-5-6-high-effort-with-hooks-and-memory-2 / 3: kural",
        "risk-degerlendirme-raporu-cok-uzun eksik, %50.0 (1/2 koşu)",
    ],
)
def test_useful_text_is_not_damaged(text):
    assert Redactor(ROOT)(text) == text


def test_only_the_path_is_removed_from_the_message():
    text = "Dosya hatası: '/Users/ayse/Ali'nin Yeni Projesi' yok, /Users/ayse/a: /workspace/x bozuk"
    expected = "Dosya hatası: '[klasör]' yok, [klasör] /workspace/x bozuk"
    assert Redactor(ROOT)(text) == expected
