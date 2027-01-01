"""Kör A/B ekranının verisi, gerçek kaplarla: körlük, çıktılar, karar ve devam etme."""

import json
from urllib.parse import urlencode

import pytest

from blindlab.cli import main
from blindlab.core.comparisons import State
from blindlab.core.experiment import load_experiment
from blindlab.core.outlook import outlook
from blindlab.core.records import read_current
from blindlab.core.results import load_results
from blindlab.report.verdicts import score
from fake_judge import ALWAYS_FIRST, JUDGE, rows, setup
from studio_client import opened

pytestmark = pytest.mark.docker

AGENT = r"""
case "$(cat)" in *gizliek*) kim=uzun ;; *) kim=kisa ;; esac
printf 'ad;tutar\n%s;1\n' $kim > tablo.csv
echo "print('$kim')" > kod.py; echo "$kim notu" > OKU.md; echo resim-$kim > grafik.png
echo ".$kim { color: red }" > stil.css; echo "<svg><!-- $kim --></svg>" > cizim.svg
echo "<link rel=stylesheet href=stil.css><script>alert(1)</script><p class=$kim>x" > site.html
echo xlsx-$kim > rapor.xlsx; echo pdf-$kim > rapor.pdf; echo makro > rapor.xlsm
printf 'a\0b' > arsiv.bin
[ ! -f KURALLAR.md ] || echo eklendi >> KURALLAR.md
mkdir .git; echo gizlikol > .git/HEAD; echo gizlimodel >&2
"""
EVIDENCE = """
[[tests]]
id = "gizlitest"
check = ["true"]
[[evidence]]
id = "kayit"
run = ["sh", "-c", "echo 0123456789 > /output/film.mp4; cat tablo.csv"]
"""


@pytest.fixture
def studio(folder, request):
    """`param`: tekrar sayısı. Birden çoksa AI hakemi kapalıdır, onu tek tekrarlı deney sınar."""
    repeats = getattr(request, "param", 1)
    setup(folder, ALWAYS_FIRST, AGENT, repeats=repeats, section=JUDGE if repeats == 1 else "")
    if repeats > 1:
        text = (folder.root / "experiment.toml").read_text()
        folder.write("experiment.toml", f"judge = false\n{text}")
    folder.write("tasks/g1/tests/tests.toml", EVIDENCE)
    assert main(["run", str(folder.root)]) == 0
    with opened(folder.root.parent) as client:
        key = client.post("experiments/open", path=str(folder.root))[1]["id"]
        yield client, f"experiments/{key}/review"


def _who(pair, side):
    """Test, kolu teslimin içeriğinden tanır."""
    table = next(o for o in pair["sides"][side]["outputs"] if o["name"] == "tablo.csv")
    return {"uzun": "gizlikol-bir", "kisa": "gizlikol-iki"}[table["rows"][1][0]]


def _choose(client, address, pair, choice, note="", seen=None):
    body = {"pair": pair["id"], "choice": choice, "note": note, "seen": seen}
    return client.post(address, **body)


def test_nothing_sent_to_the_browser_identifies_the_arm_or_its_result(studio):
    client, address = studio
    state = client.get(address)[1]
    pair = state["pair"]
    code = client.get(f"{address}/code", pair=pair["id"])[1]
    sent = json.dumps([state, code], ensure_ascii=False)
    for secret in ("gizli", "KURALLAR", "neden", "cost", "seconds", "passed", "winner", "hm"):
        assert secret not in sent, secret
    assert set(pair) == {
        *("id", "prompt", "brief", "sides", "number", "previous", "next", "decision")
    }
    assert pair["prompt"] == "görev g1" and pair["brief"] == ""

    kinds = [(o["kind"], o["name"]) for o in pair["sides"]["A"]["outputs"]]
    assert kinds == [
        ("picture", "cizim.svg"),
        ("picture", "grafik.png"),
        ("video", "film.mp4"),
        ("page", "site.html"),
        ("table", "tablo.csv"),
        ("document", "rapor.pdf"),
        ("document", "rapor.xlsx"),
        ("text", "stdout.log"),
        ("text", "OKU.md"),
    ]
    assert pair["sides"]["A"]["closed"] == ["arsiv.bin", "rapor.xlsm"]
    # Kod ilk yanıtta yoktur, yalnızca istenince gelir.
    assert "print(" not in json.dumps(state)
    assert [file["name"] for file in code["A"]["files"]] == [
        "cizim.svg",
        "kod.py",
        "rapor.xlsm",
        "site.html",
        "stil.css",
    ]


def test_files_open_blind_and_only_the_listed_ones(studio):
    client, address = studio
    pair = client.get(address)[1]["pair"]
    place = {"pair": pair["id"], "side": "A", "place": "delivery"}

    def fetch(headers=None, **query):
        return client.raw("GET", f"/api/{address}/file?{urlencode(place | query)}", **headers or {})

    status, headers, content = fetch(name="rapor.xlsx")
    assert status == 200 and content.startswith(b"xlsx-")
    assert headers["Content-Disposition"] == "attachment; filename*=UTF-8''A-rapor.xlsx"
    status, headers, _ = fetch(name="rapor.pdf")
    assert headers["Content-Type"] == "application/pdf" and not headers["Content-Disposition"]
    for query in (
        {"name": "KURALLAR.md"},
        {"name": "rapor.xlsm"},
        {"name": ".git/HEAD"},
        {"name": "../record.json"},
        {"name": "film.mp4", "place": "evidence/../../x"},
        {"name": "rapor.pdf", "side": "C"},
        {"name": "rapor.pdf", "pair": "0" * 12},
    ):
        status, _, content = fetch(**query)
        assert status == 400 and b"gizlikol" not in content, query

    # Ajanın sayfası ve çizimi tarayıcıda kilitli açılır, sayfa kendi stilini yanında getirir.
    for name in ("site.html", "cizim.svg"):
        policy = fetch(name=name)[1].get_all("Content-Security-Policy")
        assert len(policy) == 1 and policy[0].startswith("sandbox; default-src 'none'")
        assert "script" not in policy[0] and "self" not in policy[0].split("frame-ancestors")[0]
    assert b"data:text/css;base64," in fetch(name="site.html")[2]

    film = {"name": "film.mp4", "place": "evidence/kayit/files"}
    for asked, expected, part in (
        ("bytes=2-4", 206, b"234"),
        ("bytes=8-", 206, b"89\n"),
        ("bytes=-3", 206, b"89\n"),
        ("bytes=99-", 416, b""),
        ("saçma".encode().decode("latin-1"), 200, b"0123456789\n"),
    ):
        status, headers, content = fetch({"Range": asked}, **film)
        assert (status, content) == (expected, part)
        assert headers["Content-Type"] == "video/mp4"


@pytest.mark.parametrize("studio", [3], indirect=True)
def test_choices_are_kept_corrected_counted_and_resumed(studio, folder, capsys):
    client, address = studio
    wins = {"gizlikol-bir": 0, "gizlikol-iki": 0}
    first = client.get(address)[1]
    assert (first["total"], first["decided"]) == (3, 0) and client.get(address)[1] == first
    assert load_results(folder.results).reviews == ()

    pair = first["pair"]
    wins[_who(pair, "A")] += 1
    kept = _choose(client, address, pair, "A", "  daha\n düzenli " * 60)[1]
    # Karar kaydedilince aynı çift ekranda kalır, sıradaki ayrıca istenir.
    assert kept["decided"] == 1 and kept["pair"]["id"] == pair["id"]
    assert kept["pair"]["decision"]["choice"] == "A" and kept["pair"]["next"]
    second = client.get(address)[1]
    assert second["pair"]["id"] == pair["next"]
    # Çift tıklama ilk kararı değiştirmez, geçersiz seçim yazılmaz.
    assert _choose(client, address, pair, "B")[0] == 400 and client.get(address)[1] == second
    assert _choose(client, address, second["pair"], "C")[0] == 400
    assert _choose(client, address, {"id": "yok"}, "A")[0] == 400

    # Studio kapanıp açılınca kaldığı yerden devam eder.
    with opened(folder.root.parent) as other:
        other.post("experiments/open", path=str(folder.root))
        resumed = other.get(address)[1]
        assert resumed == second
        wins[_who(resumed["pair"], "B")] += 1
        _choose(other, address, resumed["pair"], "B")
        third = other.get(address)[1]
    _choose(client, address, third["pair"], "B")
    last = client.get(address)[1]
    assert last["pair"] is None and last["decided"] == 3

    # Son karar düzeltilir: aynı yan yana diziliş, yeni seçim ve not kalır.
    old = client.get(address, pair=third["pair"]["id"])[1]["pair"]
    assert old["sides"] == third["pair"]["sides"] and old["decision"]["choice"] == "B"
    fixed = _choose(client, address, old, "tie", "fikrim değişti", old["decision"]["seen"])[1]
    assert fixed["decided"] == 3 and fixed["pair"]["id"] == old["id"]
    given = fixed["pair"]["decision"]
    assert (given["choice"], given["note"]) == ("tie", "fikrim değişti")
    assert _choose(client, address, old, "A", "", old["decision"]["seen"])[0] == 400
    # Seçim aynı kalıp yalnızca not değişince de kaydedilir.
    noted = _choose(client, address, old, "tie", "yalnızca not", given["seen"])[1]["pair"][
        "decision"
    ]
    assert (noted["choice"], noted["note"]) == ("tie", "yalnızca not")
    order = [client.get(address, pair=first["first"])[1]["pair"]]
    while following := order[-1]["next"]:
        order.append(client.get(address, pair=following)[1]["pair"])
    assert [pair["number"] for pair in order] == [1, 2, 3]
    assert [pair["previous"] for pair in order] == [None, order[0]["id"], order[1]["id"]]

    reviews = load_results(folder.results).reviews
    assert " ".join(["daha düzenli"] * 60) in {review.note for review in reviews}
    for arm, count in wins.items():
        found = score(reviews, arm)
        assert (found.wins, found.ties, found.losses) == (count, 1, 2 - count)
    capsys.readouterr()
    assert main(["report", str(folder.root)]) == 0
    shown, table = rows(capsys)
    counts = [f"{n}/1/{2 - n}" for n in wins.values()]
    assert table["İnsan: kazanma/beraberlik/kaybetme"] == counts
    assert "Not: daha düzenli" in shown and "daha düzenli" in (
        folder.results / "report.html"
    ).read_text(encoding="utf-8")


def test_brief_is_shown_only_to_the_human_and_changes_no_record(studio, folder, tmp_path):
    client, address = studio
    before, planned = client.get(address)[1], outlook(load_experiment(folder.root))
    folder.write("tasks/g1/brief.md", "\n- Kart doğru yere düşüyor mu?\n- Akıcı mı?\n")
    after = client.get(address)[1]
    assert after["pair"].pop("brief") == "- Kart doğru yere düşüyor mu?\n- Akıcı mı?"
    assert before["pair"].pop("brief") == "" and after == before
    assert outlook(load_experiment(folder.root)) == planned
    assert read_current(folder.results) == planned | {"schema": 1}

    outside = tmp_path / "baska.md"
    outside.write_text("dışarıdaki dosya")
    (folder.root / "tasks/g1/brief.md").unlink()
    (folder.root / "tasks/g1/brief.md").symlink_to(outside)
    assert client.get(address)[1]["pair"]["brief"] == ""


def test_changed_or_failing_deliveries_are_not_asked(studio, folder):
    client, address = studio
    pair = client.get(address)[1]["pair"]
    _choose(client, address, pair, "A")
    folder.write("arms/bir/KURALLAR.md", "başka")
    changed = client.get(address)[1]
    assert "yeniden çalıştır" in changed["problem"] and changed["pair"] is None
    folder.write("arms/bir/KURALLAR.md", "gizlikural")
    assert client.get(address)[1]["decided"] == 1

    folder.write("tasks/g1/tests/tests.toml", EVIDENCE.replace('"true"', '"false"'))
    assert main(["run", str(folder.root)]) == 0
    state = client.get(address)[1]
    assert state["total"] == 0 and "testi geçen çift yok" in state["problem"]
    assert {r.state for r in load_results(folder.results).reviews} == {State.FAILED}
