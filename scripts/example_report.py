"""Vitrindeki örnek raporun temsili kayıtları. Hiçbir model çalıştırılmadı, değerler elle yazıldı.

Yalnızca koşular ve kararlar burada durur. Oranları, maliyetleri ve Pareto'yu motor hesaplar,
sayfayı da motorun kendi rapor şablonu yazar.
"""

from __future__ import annotations

from itertools import combinations

from blindlab.core.audits import Audit, AuditState
from blindlab.core.comparisons import TIE, Comparison, State, eligible
from blindlab.core.failures import Failure
from blindlab.core.results import Result, Results
from blindlab.core.reviews import Review

NAME = "Mevcut koda yeni özellik ekle"
A, B, C = ARMS = ("Seçenek A", "Seçenek B", "Seçenek C")
SEARCH, EXPORT = TASKS = ("Sipariş listesine arama kutusu ekle", "Siparişleri tabloya aktar")
REPEATS = 4
TIMEOUT_SECONDS = 300
RULE = "Var olan testlere dokunma"

# Görevin gizli testleri
TESTS = {
    SEARCH: ("Arama sonucu doğru", "Boş arama bütün listeyi gösterir"),
    EXPORT: ("Bütün siparişler aktarılır", "Türkçe harfler bozulmaz"),
}

# (görev, kol) → her tekrarın süresi (sn) ve maliyeti (dolar)
RUNS = {
    (SEARCH, A): ((74.2, 0.052), (81.5, 0.058), (69.8, 0.049), (77.0, 0.055)),
    (SEARCH, B): ((96.4, 0.104), (88.1, 0.097), (102.7, 0.112), (91.3, 0.101)),
    (SEARCH, C): ((143.9, 0.171), (158.2, 0.186), (139.5, 0.168), (151.0, 0.179)),
    (EXPORT, A): ((92.6, 0.066), (85.3, 0.061), (98.8, 0.071), (300.0, 0.094)),
    (EXPORT, B): ((118.0, 0.127), (109.4, 0.119), (124.6, 0.133), (113.2, 0.122)),
    (EXPORT, C): ((176.3, 0.205), (12.4, None), (169.7, 0.198), (64.1, 0.083)),
}

# Kalan test: (görev, kol, tekrar) → test ve testin söylediği
MISSED = {
    (SEARCH, A, 3): (TESTS[SEARCH][1], "arama kutusu boşken liste de boş kaldı"),
    (SEARCH, C, 2): (TESTS[SEARCH][0], "büyük harfle yazılan arama sonuç vermedi"),
    (EXPORT, A, 2): (TESTS[EXPORT][1], "dosyada ş ve ğ yerine soru işareti çıktı"),
    (EXPORT, B, 3): (TESTS[EXPORT][0], "120 siparişten 100'ü aktarıldı"),
}
# Ajanın bitiremediği koşular
STOPPED = {
    (EXPORT, A, 4): (Failure.TIMEOUT, "300 saniyelik süre doldu"),
    (EXPORT, C, 2): (Failure.PROVIDER, "sağlayıcının hız sınırına takıldı"),
    (EXPORT, C, 4): (Failure.TOOL, "kolun eklediği denetim aracı açılmadı"),
}
VIOLATIONS = {
    (EXPORT, A, 2): "kalan bir test silindi",
    (SEARCH, C, 2): "var olan bir testin beklediği değer değiştirildi",
}

# AI hakeminin iki yanıtı: kazanan kol (beraberlikte None) ve gerekçesi. İkincisinde yerler değişir.
VERDICTS = {
    (SEARCH, 1, A, B): (
        (B, "Sonuç bulunamayınca bunu söylüyor ve aramayı temizleme yolu veriyor."),
    ),
    (SEARCH, 1, A, C): ((C, "Yazarken liste hemen süzülüyor, ötekinde düğmeye basmak gerekiyor."),),
    (SEARCH, 1, B, C): (
        (B, "Aynı işi daha az değişiklikle yapıyor ve sayfanın var olan düzenine uyuyor."),
    ),
    (SEARCH, 2, A, B): (
        (B, "Yazım hatasında en yakın sonucu öneriyor, ötekinde liste boş kalıyor."),
    ),
    (SEARCH, 3, B, C): (
        (B, "Arama kutusunun adı ve açıklaması var, ne aradığı baştan anlaşılıyor."),
    ),
    (SEARCH, 4, A, B): (
        (B, "Aranan kelime listede vurgulanıyor, sonucu bulmak kolaylaşıyor."),
        (A, "Kod daha kısa ve okunması daha kolay, iki teslim de aynı sonucu veriyor."),
    ),
    (SEARCH, 4, A, C): ((A, "İstenen kadarını yapıyor, ötekinde istenmeyen bir ayar ekranı var."),),
    (SEARCH, 4, B, C): (
        (C, "Uzun listede de takılmadan çalışıyor, ötekinde kısa bir bekleme var."),
    ),
    (EXPORT, 1, A, B): (
        (B, "Tarihler okunur biçimde yazılmış, ötekinde ham sayı olarak duruyor."),
    ),
    (EXPORT, 1, A, C): (
        (None, "İkisi de eksiksiz, ama tarihler ikisinde de ham sayı olarak duruyor."),
    ),
    (EXPORT, 1, B, C): ((B, "Tarih ve tutar sütunları düzeltme istemeden okunuyor."),),
    (EXPORT, 3, A, C): ((C, "Aktarma sürerken bilgi veriyor ve bitince dosyanın adını yazıyor."),),
}
JUDGE_COST = 0.018  # bir hakem çağrısı

# İnsan hakemi yalnızca ilk iki tekrara baktı: seçtiği kol ve notu
REVIEWS = {
    (SEARCH, 1, A, B): (B, "Sonuç çıkmayınca ne yapacağımı anladım."),
    (SEARCH, 1, A, C): (C, ""),
    (SEARCH, 1, B, C): (B, "Daha sade."),
    (SEARCH, 2, A, B): (B, ""),
    (EXPORT, 1, A, B): (B, "Tarihleri hemen okuyabildim."),
    (EXPORT, 1, A, C): (None, "Fark göremedim."),
    (EXPORT, 1, B, C): (None, "İkisi de işimi görür."),
}

# Jev'in evet/hayır soruları ve "hayır" aldığı teslimler
QUESTIONS = {
    SEARCH: {
        "bos-sonuc": "Sonuç bulunamayınca kullanıcıya bir açıklama gösteriliyor mu?",
        "etiket": "Arama kutusunun adı var mı?",
    },
    EXPORT: {"baslik": "Dosyanın ilk satırında sütun başlıkları var mı?"},
}
NO = {
    (SEARCH, A, 1): {"bos-sonuc": 0.08},
    (SEARCH, A, 2): {"bos-sonuc": 0.11, "etiket": 0.21},
    (SEARCH, A, 3): {"bos-sonuc": 0.06},
    (SEARCH, C, 3): {"etiket": 0.17},
    (EXPORT, A, 2): {"baslik": 0.04},
    (EXPORT, A, 4): {"baslik": 0.09},
    (EXPORT, C, 4): {"baslik": 0.13},
}
JEV_COST = 0.00004  # bir Jev çağrısı


def results() -> Results:
    runs = {
        (task, arm, repeat): _run(task, arm, repeat)
        for task in TASKS
        for arm in ARMS
        for repeat in range(1, REPEATS + 1)
    }
    pairs = [
        (task, repeat, *arms, eligible(*(runs[task, arm, repeat] for arm in arms), False))
        for repeat in range(1, REPEATS + 1)
        for task in TASKS
        for arms in combinations(ARMS, 2)
    ]
    items = {
        task: [{"id": name, "question": question} for name, question in asked.items()]
        for task, asked in QUESTIONS.items()
    }
    return Results(
        repeats=REPEATS,
        tasks=TASKS,
        arms=ARMS,
        runs=tuple(runs.values()),
        judge={
            "agent": "temsili hakem",
            "model": None,
            "compare_failed": False,
            "family": None,
            "related_arms": [],
        },
        comparisons=tuple(_comparison(*pair) for pair in pairs),
        jev={"model": "temsili sürüm", "host": "temsili adres", "items": items},
        audits=tuple(_audit(run) for run in runs.values()),
        reviews=tuple(_review(*pair) for pair in pairs),
    )


def _run(task: str, arm: str, repeat: int) -> Result:
    place = task, arm, repeat
    seconds, cost = RUNS[task, arm][repeat - 1]
    stopped = STOPPED.get(place)
    record = {
        "failure": stopped and {"class": stopped[0], "detail": stopped[1]},
        "agent_seconds": seconds,
        "timeout_seconds": TIMEOUT_SECONDS,
        "cost_usd": cost,
        "network": True,
    }
    verdicts = None
    if not stopped or stopped[0].counts:
        broken = VIOLATIONS.get(place, "")
        verdicts = {RULE: {"passed": not broken, "detail": broken}}
        if not stopped:
            verdicts |= {test: {"passed": True, "detail": ""} for test in TESTS[task]}
        if missed := MISSED.get(place):
            verdicts[missed[0]] = {"passed": False, "detail": missed[1]}
    return Result(task, arm, repeat, record, TESTS[task], (RULE,), verdicts)


def _comparison(task: str, repeat: int, one: str, two: str, skipped: State | None) -> Comparison:
    if skipped:
        return Comparison(task, repeat, (one, two), skipped)
    given = VERDICTS[task, repeat, one, two]
    asks = tuple(
        {
            "answer": {
                "winner": dict(zip(shown, "AB", strict=True)).get(winner, TIE),
                "reason": why,
            },
            "failure": None,
            "unseen": {"A": [], "B": []},
            "cost_usd": JUDGE_COST,
        }
        for shown, (winner, why) in (((one, two), given[0]), ((two, one), given[-1]))
    )
    return Comparison(task, repeat, (one, two), State.DECIDED, asks, asks)


def _review(task: str, repeat: int, one: str, two: str, skipped: State | None) -> Review:
    if skipped:
        return Review(task, repeat, (one, two), skipped)
    if (task, repeat, one, two) not in REVIEWS:
        return Review(task, repeat, (one, two), State.WAITING)
    winner, note = REVIEWS[task, repeat, one, two]
    choice = {one: "A", two: "B"}.get(winner, TIE)
    record = {"choice": choice, "note": note}
    return Review(task, repeat, (one, two), State.DECIDED, "", (one, two), record)


def _audit(run: Result) -> Audit:
    place = run.task, run.arm, run.repeat
    items = tuple(QUESTIONS[run.task])
    if not run.valid:
        return Audit(*place, items, AuditState.EXCLUDED)
    no = NO.get(place, {})
    record = {
        "answers": {i: {"yes": i not in no, "probability": no.get(i, 0.94)} for i in items},
        "failure": None,
        "unseen": [],
        "cost_usd": JEV_COST,
    }
    return Audit(*place, items, AuditState.DECIDED, record, (record,))
